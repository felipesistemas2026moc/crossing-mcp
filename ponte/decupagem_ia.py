"""Compile typed shot lists against trusted local renderers. No client graphs or URLs."""
from __future__ import annotations

from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextvars import copy_context
import hashlib
import json
import os
import re
from pathlib import Path
import tempfile
import threading
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

import filme as f
import intencoes
import midia
import neural
import tomadas


class Direcao(BaseModel):
    """Visual cues go to the workflow. Approval, recovery and sound notes are for the editor."""
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    objetivo:str=Field(default='',max_length=120)
    elenco:str=Field(default='',max_length=120)
    inicio:str=Field(default='',max_length=120)
    expressao:str=Field(default='',max_length=100)
    fim:str=Field(default='',max_length=120)
    efeitos:str=Field(default='',max_length=120)
    som:str=Field(default='',max_length=100)
    aprovar_se:str=Field(default='',max_length=180)
    recuperar:str=Field(default='',max_length=150)


class Plano(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    acao:str=Field(default='',max_length=2500)
    segundos:int=Field(strict=True,ge=1,le=7)
    motor:Literal['auto','espaco','comfyui']='auto'
    fluxo:str|None=Field(default=None,min_length=1,max_length=80)
    camera:str=Field(default='',max_length=200)
    direcao:Direcao|None=None
    negativo:str=Field(default='',max_length=1200)
    referencia:f.Arquivo|None=None
    final:f.Arquivo|None=None
    guia:f.Arquivo|None=None
    pose:f.Arquivo|None=None
    profundidade:f.Arquivo|None=None
    movimento:float|None=Field(default=None,ge=0,le=1)
    continuar:bool=False
    lora:str|None=Field(default=None,min_length=1,max_length=80)
    forca_lora:float=Field(default=1,ge=0,le=2)


def _hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()


@dataclass
class Trabalho:
    resumo:dict
    op:dict
    grafo:dict
    fontes:dict


class SemFluxo(ValueError):
    """No installed, compatible recipe. No rendering attempted."""


class Espaco:
    @staticmethod
    def preparar(p,ctx):
        if p.motor=='comfyui':
            return
        filtros=p.model_dump(exclude_defaults=True,exclude={'motor','segundos','acao'})
        kind=None if filtros else intencoes.espaco(p.acao,p.segundos)
        if not kind:
            if p.motor=='espaco':
                raise ValueError('Cena espacial incompatível com a descrição ou com os controles.')
            return
        w,h=ctx['saida']
        return Trabalho(dict(motor=kind,nativa=[w,h],fps=24,quadros=24*p.segundos),
                        dict(acao=p.acao),{},{})

    @staticmethod
    def renderizar(job,ctx,arquivo,anterior,progress,cancel):
        import cenas_autonomas
        r=job.resumo
        extra={'orbital':True} if r['motor']=='buraco_negro' and intencoes.orbital(job.op['acao']) else {}
        cenas_autonomas.renderizar(r['motor'],arquivo,r['segundos'],*r['nativa'],r['semente'],
                                   progresso=progress,cancelar=cancel,**extra)


class Comfy:
    @staticmethod
    def preparar(p,ctx):
        if 'catalogo' not in ctx:
            ctx['catalogo']=neural._catalogo()
            ctx['inventario']=neural.diagnostico()
        inv=ctx['inventario']
        prev=ctx['anterior'] if p.continuar else None
        if p.continuar and (not prev or p.referencia):
            raise ValueError('Continuar exige um plano anterior e dispensa outra referência.')
        cues=[p.acao,p.camera]
        if p.direcao:
            directions=p.direcao.model_dump()
            cues.extend(label+': '+directions[k] for k,label in
                        [('objetivo','Intent'),('elenco','Cast'),('inicio','Start'),('expressao','Expression'),
                         ('fim','End'),('efeitos','Effects')] if directions[k])
        texto='. '.join(s.rstrip('.') for s in cues if s)
        if len(texto)>3000:
            raise ValueError('Resuma ação, câmera e direção visual em até 3000 caracteres no total.')
        if not texto and not p.referencia and not prev and not any((p.guia,p.pose,p.profundidade)):
            raise ValueError('Informe a ação ou a mídia da tomada.')
        params=dict(texto=texto,movimento=p.movimento,**{k:getattr(p,k) for k in neural.MIDIAS})
        info=neural._recomendar(**params,inventario=inv,anterior=prev,formato=ctx['formato'])
        for d in info['recomendacoes']:
            if not d['disponivel'] or (p.fluxo and d['id']!=p.fluxo):
                continue
            # A camera recipe with a hard-wired trajectory must be an explicit choice.
            if not p.fluxo and d['modelo']=='cameractrl' and d['id']!=neural.camera_solicitada(texto):
                continue
            if d['id'] not in ('wan-texto-5b','wan-foto-5b') and abs(p.segundos*d['fps']-d['quadros'])>1:
                continue
            if d['id'] in ('wan-texto-5b','wan-foto-5b') and p.segundos>2:
                continue
            if p.lora and not any(l['id']==p.lora and d['id'] in l['fluxos'] and l['disponivel']
                                  for l in inv['loras']):
                continue
            op=dict(**params,fluxo=d['id'],semente=ctx['semente'],negativo=p.negativo,
                    experimentar=False,lora=p.lora,forca_lora=p.forca_lora)
            graph,src=neural._pedido(op,ctx['catalogo'],anterior=prev,formato=ctx['formato'])
            if d['id'] in ('wan-texto-5b','wan-foto-5b'):
                graph['quadros']=24*p.segundos+1
                graph['grafo']['6']['inputs']['length']=graph['quadros']
            for origem in src.values():
                if origem.suffix.lower() in f.VIDEOS and midia.sondar(origem)['duracao']+.05<p.segundos:
                    raise ValueError('Vídeo de controle mais curto que o plano.')
            r=dict(motor='comfyui',fluxo=d['id'],modelo=d['modelo'],nativa=[d['largura'],d['altura']],
                   fps=graph['fps'],quadros=graph['quadros'],avisos=d['avisos'],
                   controles=[k for k in neural.MIDIAS if params[k]]+(['anterior'] if prev else []))
            return Trabalho(r,op,graph,src)
        possiveis=[f"{x['id']} ({x['quadros']}q, {x['fps']}fps)" for x in info['recomendacoes'][:6]]
        raise SemFluxo('FLUXO_INDISPONIVEL: confirme duração, LoRA, pesos, GPU e controles em recomendar_fluxo. '
                       'Compatibilidade de entradas: '+(', '.join(possiveis) or 'nenhuma'))

    @staticmethod
    def renderizar(job,ctx,arquivo,anterior,progress,cancel):
        if job.resumo['continuar']:
            from continuidade_auto import condicionar
            anchor=arquivo.with_suffix('.png')
            report=condicionar(anterior,anchor,cancel,esperado=ctx['relogio'])
            job.fontes['referencia']=anchor
            job.resumo['contexto']=report
        neural._executar(job.op,ctx['catalogo'],job.grafo,job.fontes,progress,cancel,destino=arquivo)


# Only operator-shipped code implements adapters. Remote callers select data, never Python.
ADAPTADORES={'espaco':Espaco,'comfyui':Comfy}


def compilar(op):
    import autonomia as au
    planos=[Plano.model_validate(p) for p in op['roteiro']]
    total=sum(p.segundos for p in planos)
    au.exige(1<=len(planos)<=64 and 1<=total<=120,'Use até 64 tomadas e 120 segundos.')
    au.exige(type(op['semente'])==int and 0<=op['semente']<=au.SEEDS and op['formato'] in au.RATIOS
             and op['qualidade'] in au.STEPS,'Formato, semente ou qualidade inválidos.')
    if op.get('audio_continuo'):
        au._preflight_audio(op['audio_continuo'],total)
    w,h=au.RATIOS[op['formato']]
    if op['qualidade']=='previa' and min(w,h)>360:
        w,h=w//2,h//2
    ctx=dict(saida=[w,h],anterior=None,formato=op['formato'])
    refazer=au._refazer(op.get('refazer'),len(planos))
    revision=os.getenv('CROSSING_COMFY_REVISION','').strip()
    from versao import VERSAO
    anterior=None
    if op.get('comparar_com'):
        anterior=f.recurso(op['comparar_com'],f.VIDEOS)
        dados=midia.sondar(anterior)
        au.exige(abs(dados['duracao']-total)<.09,'A versão de comparação deve ter a mesma duração.')
        ctx['comparar']=anterior
    jobs=[]
    start=0
    for i,p in enumerate(planos):
        ctx['semente']=(op['semente']+1009*i)%(au.SEEDS+1)
        for key,adapter in ADAPTADORES.items():
            if p.motor not in ('auto',key):
                continue
            try:
                job=adapter.preparar(p,ctx)
            except SemFluxo as exc:
                raise SemFluxo(f'Plano {i+1}: {exc}') from exc
            except ValueError as exc:
                raise ValueError(f'Plano {i+1}: {exc}') from exc
            if job is not None:
                break
        else:
            raise SemFluxo('Nenhum adaptador compatível.')
        r=job.resumo
        r.update(plano=i+1,adaptador=key,inicio=start,segundos=p.segundos,continuar=p.continuar,
                 semente=ctx['semente'],acao=p.acao,camera=p.camera)
        if p.direcao:
            r['direcao']=p.direcao.model_dump(exclude_defaults=True)
        x,y=r['nativa']
        if p.continuar and i in refazer:
            refazer.add(i+1)
        r.update(fim=start+p.segundos,inicio_quadro=start*24+1,fim_quadro=(start+p.segundos)*24,
                 margem_pct=round(100*neural._margens(x/y,w/h),2),
                 cache=bool(op.get('reutilizar',True) and (not job.grafo or revision)),
                 refazer=i+1 in refazer)
        ctx['anterior']=dict(largura=x,altura=y,formato='vertical' if y>x*1.18 else
                              'horizontal' if x>y*1.18 else 'quadrado')
        start+=p.segundos
        jobs.append(job)
    plan=dict(motor=jobs[0].resumo['motor'] if len({j.resumo['motor'] for j in jobs})==1 else 'sequencia',
              tomadas=[j.resumo for j in jobs],segundos=total,saida=[w,h],fps=24,
              experimental=any(j.grafo for j in jobs),cache=any(j.resumo['cache'] for j in jobs),
              versao=VERSAO,paralelismo=_limite_cpu(jobs),
              previa_visual=bool(op.get('previa_visual') or anterior),
              audio='faixa fornecida' if op.get('audio_continuo') else 'dos clipes ou silêncio')
    # Exclude volatile VRAM readings. Pin graph, actual media and output policy.
    files={v for j in jobs for v in j.fontes.values()}
    if anterior:
        files.add(anterior)
    if op.get('audio_continuo'):
        files.add(f.recurso(op['audio_continuo'],f.AUDIOS))
    stamps=sorted((str(v),v.stat().st_size,v.stat().st_mtime_ns) for v in files)
    plan['assinatura']=_hash([VERSAO,revision if plan['experimental'] else '',op['roteiro'],op['semente'],
                              op['qualidade'],[j.grafo for j in jobs],stamps,[w,h],
                              [(r['motor'],r.get('fluxo')) for r in plan['tomadas']]])
    if op.get('editar'):
        # Library handles stay in the requesting workspace. Never return paths or graphs.
        plan['edicao']={k:op[k] for k in ('roteiro','semente','formato','qualidade','audio_continuo')
                         if op.get(k) is not None}
        plan['edicao'].update(editar=True,versao_anterior=plan['assinatura'])
    if op.get('versao_anterior'):
        if not re.fullmatch('[0-9a-f]{64}',op['versao_anterior']):
            raise ValueError('Informe a assinatura da versão anterior.')
        plan['versao_anterior']=op['versao_anterior']
    return plan,jobs,ctx


def produzir_roteiro(roteiro:list[Plano],formato:Literal['16:9','9:16','1:1']='16:9',
                      qualidade:Literal['previa','producao','alta']='producao',semente:int=42,
                      audio_continuo:f.Arquivo|None=None,validar_apenas:bool=True,
                      assinatura_esperada:str|None=None,reutilizar:bool=True,refazer:list[int]|None=None,
                      previa_visual:bool=False,comparar_com:f.Arquivo|None=None,
                      editar:bool=False,versao_anterior:str|None=None)->dict:
    """Validate or render typed shots in order. Defaults to preflight only. 1–7 s per shot, 120 s total.
    Use acao for action, camera for text direction, fluxo to pin an approved ComfyUI workflow.
    continuar uses the previous shot's last frames as the next reference. Media are library handles.
    Send validar_apenas=false with assinatura_esperada from plano.assinatura to lock the plan.
    refazer=[2] bypasses shot 2 and its continuations. reutilizar=false disables cache.
    previa_visual adds a contact sheet. comparar_com is a same-duration MP4 from the library.
    editar returns reusable inputs with a parent signature. Edit plano.edicao.roteiro and validate again.
    direcao.som, aprovar_se and recuperar are editorial notes. Supply audio_continuo for sound."""
    import tarefas
    from versao import conferir
    conferir()
    op=dict(roteiro=[Plano.model_validate(p).model_dump(exclude_defaults=True) for p in roteiro],
            formato=formato,qualidade=qualidade,semente=semente,audio_continuo=audio_continuo,
            reutilizar=reutilizar,refazer=refazer,previa_visual=previa_visual,comparar_com=comparar_com,
            editar=editar,versao_anterior=versao_anterior)
    plan,_,_=compilar(op)
    if assinatura_esperada is not None and assinatura_esperada!=plan['assinatura']:
        raise ValueError('PLANO_ALTERADO: valide novamente antes de renderizar.')
    op['assinatura']=plan['assinatura']
    if validar_apenas:
        return dict(plano=plan,validacao='Sem renderização, envio de mídia ou instalação.')
    return dict(**tarefas.iniciar('autonomo',op),plano=plan)


def automatico(op,validar_apenas):
    """Wan has a 4n+1 frame clock. Split in seconds without time-stretching."""
    fotos=op['fotos']
    if len(fotos)>1 or op['video'] or op['coreografia']!='livre' or op['inicio']:
        raise ValueError('Para controles de vídeo ou poses use produzir_roteiro.')
    if not 1<=op['segundos']<=120 or type(op['segundos'])!=int:
        raise ValueError('Duração inválida.')
    import direcao_roteiro
    shots=direcao_roteiro.planejar(op)
    return produzir_roteiro(shots,op['formato'],op['qualidade'],op['semente'],
                            op['audio_continuo'],validar_apenas,reutilizar=op['reutilizar'],
                            refazer=op['refazer'],editar=validar_apenas)


def _limite_cpu(jobs):
    # Never overlap GPU submissions, control media or dependent scenes.
    if len(jobs)<2 or any(j.resumo['adaptador']!='espaco' or j.resumo['continuar'] for j in jobs):
        return 1
    cpus=getattr(os,'process_cpu_count',os.cpu_count)() or 1
    default=2 if cpus>=4 else 1
    try:
        return min(4,len(jobs),max(1,int(os.getenv('CROSSING_CPU_JOBS',str(default)))))
    except ValueError:
        return 1


def _cache_key(job,plan,op,prev,cancel,hashes):
    import autonomia as au
    import retomada_tomadas as cache
    def dig(path):
        if path not in hashes:
            hashes[path]=au._digest(path,cancel)
        return hashes[path]
    r=job.resumo
    if r['adaptador']=='espaco':
        return au._chave_espaco(r['motor'],r['acao'],r['quadros'],*r['nativa'],op['qualidade'],r['semente'])
    return cache.chave(dict(versao=plan['versao'],motor=r['motor'],nativa=r['nativa'],
                            fps=r['fps'],quadros=r['quadros'],qualidade=op['qualidade'],
                            semente=r['semente'],grafo=job.grafo,acao=r['acao'],camera=r['camera'],
                            revisao=os.getenv('CROSSING_COMFY_REVISION','').strip() if job.grafo else None,
                            fontes={k:dig(v) for k,v in job.fontes.items()},
                            anterior=dig(prev) if r['continuar'] else None))


def _renderizar(plan,jobs,ctx,op,folder,progress,cancel):
    import autonomia as au
    import emendas
    import retomada_tomadas as cache
    files=[folder/f'shot-{i}.mp4' for i in range(len(jobs))]
    done=[0.]*len(jobs)
    lock=threading.Lock()
    # The private on-disk lock is deliberately non-blocking across processes.
    # Sibling threads must queue around it or they miss each other's hits.
    cache_lock=threading.Lock()
    stop=threading.Event()
    hashes={}

    def cancelled():
        return stop.is_set() or cancel()

    def render(i):
        if cancelled():
            raise InterruptedError()
        start=time.monotonic()
        job=jobs[i]
        r=job.resumo
        arquivo=files[i]
        prev=files[i-1] if r['continuar'] else None
        def cb(p,label):
            with lock:
                done[i]=max(done[i],min(1.,p))
                progress(.90*sum(done)/len(jobs),f'{i+1}/{len(jobs)} · {label}')
        key=_cache_key(job,plan,op,prev,cancelled,hashes) if r['cache'] else None
        with cache_lock:
            hit=bool(key and not r['refazer'] and cache.recuperar(key,arquivo))
        if not hit:
            ADAPTADORES[r['adaptador']].renderizar(job,ctx,arquivo,prev,cb,cancelled)
        review=au._review(arquivo,cancelled,neural=bool(job.grafo))
        if (review.get('estabilidade') or {}).get('revisar_quadros'):
            review['revisar']=True
        au.exige(review['quadros']==r['quadros'] and abs(review['fps']-r['fps'])<.05,
                 f'Tomada {i+1}: cadência de origem divergente.')
        if job.grafo:
            dados=midia.sondar(arquivo)
            real=[dados['largura'],dados['altura']]
            margem=neural._margens(real[0]/real[1],ctx['saida'][0]/ctx['saida'][1])
            review.update(resolucao_real=real,margem_pct=round(100*margem,2))
            if real!=r['nativa'] or margem>.15:
                review.update(revisar=True,aviso_formato='Confira a resolução real e as margens da geração.')
        if prev:
            cut=emendas.avaliar(prev,arquivo,cancelled)
            review.update(emenda=cut['estado'],revisar=review['revisar'] or cut['revisar'])
        if cancelled():
            raise InterruptedError()
        with cache_lock:
            saved=bool(key and not hit and not review['revisar'] and cache.guardar(key,arquivo))
        r.update(auditoria=review,reutilizada=hit,armazenada=saved,tempo_s=round(time.monotonic()-start,3))
        cb(1.,'Tomada conferida')

    if plan['paralelismo']==1:
        for i,j in enumerate(jobs):
            render(i)
            ctx['relogio']=(j.resumo['quadros'],j.resumo['fps'])
    else:
        with ThreadPoolExecutor(max_workers=plan['paralelismo']) as pool:
            # ContextVar carries the authorized library. New threads must inherit it.
            futures=[pool.submit(copy_context().run,render,i) for i in range(len(jobs))]
            try:
                for fut in as_completed(futures):
                    fut.result()
            except BaseException:
                stop.set()
                for fut in futures:
                    fut.cancel()
                raise
    return [(p,r['segundos'],r['motor']) for p,r in zip(files,plan['tomadas'])]


def _revisar(shots,cadencia,final):
    ids={s['plano'] for s in shots if s['auditoria']['revisar']}
    ids.update(c['plano'] for c in cadencia if c.get('revisar'))
    if final['revisar']:
        timing=final.get('cadencia_visual') or {}
        spans=timing.get('intervalos',[])
        if not spans or len(spans)<timing.get('total_intervalos',0):
            ids.update(s['plano'] for s in shots)
        else:
            ids.update(s['plano'] for s in shots if any(
                x['inicio_quadro']<=s['fim_quadro'] and x['fim_quadro']>=s['inicio_quadro']
                for x in spans))
    return sorted(ids)


def executar(op,progress,cancel):
    import autonomia as au
    start=time.monotonic()
    plan,jobs,ctx=compilar(op)
    au.exige(plan['assinatura']==op.get('assinatura'),'PLANO_ALTERADO: valide novamente.')
    seconds=plan['segundos']
    w,h=ctx['saida']
    audio=f.recurso(op['audio_continuo'],f.AUDIOS) if op.get('audio_continuo') else None
    with au._vaga(plan,progress,cancel),tempfile.TemporaryDirectory(prefix='crossing-shots-') as tmp:
        parts=_renderizar(plan,jobs,ctx,op,Path(tmp),progress,cancel)
        progress(.92,'Conferindo montagem e duração')
        dest=Path(tmp)/'final.mp4'
        cadencia=[]
        montagem=time.monotonic()
        rate=au._join(parts,dest,w,h,seconds,None,0,cancel,audio=audio,
                      qualidade=op['qualidade'],relatorio=cadencia)
        info=midia.sondar(dest)
        final=au._review(dest,cancel)
        au.exige(final['quadros']==seconds*rate and final['fps']==rate and abs(info['duracao']-seconds)<.09
                 and (info['largura'],info['altura'])==(w,h) and info['audio'],'MP4 final divergente.')
        if cancel():
            raise InterruptedError()
        sha=au._digest(dest,cancel)
        revisar=_revisar(plan['tomadas'],cadencia,final)
        visual=None
        if plan['previa_visual']:
            from revisao_roteiro import previa
            visual=previa(dest,plan['tomadas'],ctx.get('comparar'),cancel)
        try:
            if cancel():
                raise InterruptedError()
            source=midia.publicar(dest,f.pasta('gerados')/('crossing-'+f.uid()+'.mp4'))
        except BaseException:
            if visual:
                try:
                    f.recurso(visual['fonte'],('.jpg',)).unlink(missing_ok=True)
                except (OSError,ValueError):
                    pass
            raise
        return dict(fonte=source,duracao=seconds,motor=plan['motor'],planos=plan['tomadas'],sha256=sha,
                    video_final=final,assinatura=plan['assinatura'],experimental=plan['experimental'],
                    versao_anterior=plan.get('versao_anterior'),
                    revisar=revisar,revisao_necessaria=bool(revisar),cadencia=cadencia,previa_visual=visual,
                    reutilizadas=sum(r['reutilizada'] for r in plan['tomadas']),paralelismo=plan['paralelismo'],
                    tempo_s=round(time.monotonic()-start,3),finalizacao_s=round(time.monotonic()-montagem,3),
                    aviso='Verifique identidade, anatomia e intenção. A inspeção automática é indicativa.')
