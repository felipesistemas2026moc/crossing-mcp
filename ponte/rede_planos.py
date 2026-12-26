"""Parallel shot rendering on operator-configured loopback ComfyUI endpoints."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import ExitStack
from collections import Counter
import hashlib
import threading
import os
import httpx


def portas():
    raw=os.environ.get('CROSSING_REDRAW_PORTS','').strip()
    if not raw:return []
    items=raw.split(',')
    if not 2<=len(items)<=16 or any(not i.strip().isascii() or not i.strip().isdigit() or
                                    not 1024<=int(i)<=65535 for i in items):
        raise ValueError('Configure CROSSING_REDRAW_PORTS com 2–16 portas de trabalhadores locais.')
    ports=list(map(int,items))
    if len(set(ports))!=len(ports):raise ValueError('Use portas distintas por trabalhador.')
    return ports


def cliente(porta):
    if porta not in portas():raise ValueError('Trabalhador fora da lista do operador.')
    return httpx.Client(base_url=f'http://127.0.0.1:{porta}',timeout=25,follow_redirects=False,trust_env=False)


def dividir(d,n,fps,chave):
    ports=portas()
    cortes=sorted({round(t*fps) for t in d['cortes']} - {0})
    if not ports or not cortes or cortes[-1]>=n or d['motor']!='comfyui':
        raise ValueError('Distribuição requer ComfyUI, dois trabalhadores configurados e um corte interno.')
    # Balance by actual length, with a hard boundary on an authored cut.
    starts=[0]
    for j in range(1,min(len(ports),len(cortes)+1)):
        candidates=[i for i in cortes if i>starts[-1] and len(cortes)-cortes.index(i)>=min(len(ports),len(cortes)+1)-j]
        starts.append(min(candidates,key=lambda t:abs(t-j*n/min(len(ports),len(cortes)+1))))
    return [(a,b,p,hashlib.sha256(f'{chave}:{a}:{b}'.encode()).hexdigest())
            for a,b,p in zip(starts,starts[1:]+[n],ports)]


def conferir(d,n,fps,chave,info):
    import redesenho as r
    reports=[]
    for a,b,_,key in dividir(d,n,fps,chave):
        item=r._inspecionar(key,b-a,info)
        reports.append(dict(inicio=a,fim=b,**item))
    return dict(total=n,verificados=sum(v['verificados'] for v in reports),
                estavel=all(v['estavel'] for v in reports),partes=reports,estado='distribuido')


def pintar(base,chave,path,info,n,fps,d,modelo,progress,controlar):
    import redesenho as r
    parts=dividir(d,n,fps,chave)
    lock=threading.Lock()
    stop=threading.Event()
    done=[0.]*len(parts)
    with ExitStack() as stack:
        bases=[stack.enter_context(r._reserva(key,controlar)) for a,b,p,key in parts]
        def run(j):
            a,b,port,key=parts[j]
            def check():
                if stop.is_set():raise InterruptedError('Trabalhador cancelado por falha em outro plano.')
                return controlar()
            def update(q,msg):
                with lock:
                    done[j]=q*(b-a)
                    progress(.01+.89*sum(done)/n,f'Nó {j+1}/{len(parts)}, início {a}. {msg}')
            cfg=d|dict(cortes=[t-a/float(fps) for t in d['cortes'] if a<round(t*fps)<b])
            try:
                return r._pintar(bases[j],key,path,info,b-a,fps,cfg,modelo,update,check,
                                 intervalo=(a,n),porta=port)
            except r.wan.FalhaComfy as exc:
                exc.falha.update(trabalhador=j+1,inicio=a,fim=b)
                raise
        results=[None]*len(parts)
        with ThreadPoolExecutor(max_workers=len(parts)) as pool:
            from contextvars import copy_context
            futures={pool.submit(copy_context().run,run,j):j for j in range(len(parts))}
            try:
                for fut in as_completed(futures):
                    results[futures[fut]]=fut.result()
            finally:
                stop.set()
        # Never trust a partial shard. Commit to the existing single-sequence
        # publisher only after all ranges completed on this exact source.
        digest=bytes.fromhex(chave)
        counts=Counter()
        hosts=[]
        resumed=0
        r._marco(base,chave,n,0,digest)
        for j,(a,b,port,key) in enumerate(parts):
            cached,methods,gpu,summary=results[j]
            counts.update(methods)
            resumed+=cached
            hosts.append(dict(no=j+1,inicio=a,fim=b,gpu=gpu))
            chain=bytes.fromhex(key)
            for i in range(b-a):
                controlar()
                record=r._recuperar(bases[j],i,chain,info['largura'],info['altura'])
                if record is None:raise ValueError('Quadro de trabalhador inválido. Retome a tarefa.')
                frame,method,chain=record
                digest=r._guardar(base,a+i,digest,frame,'manual' if a and not i else method)
            if chain.hex()!=summary['sequencia_sha256']:raise ValueError('Parte modificada antes da montagem.')
            r._marco(base,chave,n,b,digest)
        return resumed,dict(counts),dict(trabalhadores=hosts),r._resumo(n,n,digest)


def limpar(d,n,fps,chave):
    import redesenho as r
    for a,b,p,key in dividir(d,n,fps,chave):
        with r._reserva(key,lambda:False) as base:
            r._remover_concluidos(base,b-a)
