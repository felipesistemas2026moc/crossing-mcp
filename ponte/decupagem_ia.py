"""Compile typed shot lists against trusted local renderers. No client graphs or URLs."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import tempfile
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

import filme as f
import intencoes
import midia
import neural
import tomadas


class Plano(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    acao:str=Field(default='',max_length=2500)
    segundos:int=Field(strict=True,ge=1,le=7)
    motor:Literal['auto','espaco','comfyui']='auto'
    fluxo:str|None=Field(default=None,min_length=1,max_length=80)
    camera:str=Field(default='',max_length=200)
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
        texto='. '.join(filter(None,(p.acao,p.camera)))
        if not texto and not p.referencia and not prev and not any((p.guia,p.pose,p.profundidade)):
            raise ValueError('Informe a ação ou a mídia da tomada.')
        params=dict(texto=texto,movimento=p.movimento,**{k:getattr(p,k) for k in neural.MIDIAS})
        info=neural._recomendar(**params,inventario=inv,anterior=prev)
        for d in info['recomendacoes']:
            if not d['disponivel'] or (p.fluxo and d['id']!=p.fluxo):
                continue
            # A camera recipe with a hard-wired trajectory must be an explicit choice.
            if not p.fluxo and d['modelo']=='cameractrl':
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
            graph,src=neural._pedido(op,ctx['catalogo'],anterior=prev)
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
    ctx=dict(saida=[w,h],anterior=None)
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
        x,y=r['nativa']
        ctx['anterior']=dict(largura=x,altura=y,formato='vertical' if y>x*1.18 else
                              'horizontal' if x>y*1.18 else 'quadrado')
        start+=p.segundos
        jobs.append(job)
    plan=dict(motor=jobs[0].resumo['motor'] if len({j.resumo['motor'] for j in jobs})==1 else 'sequencia',
              tomadas=[j.resumo for j in jobs],segundos=total,saida=[w,h],fps=24,
              experimental=any(j.grafo for j in jobs),cache=False,
              audio='faixa fornecida' if op.get('audio_continuo') else 'dos clipes ou silêncio')
    # Exclude volatile VRAM readings. Pin graph, actual media and output policy.
    files={v for j in jobs for v in j.fontes.values()}
    if op.get('audio_continuo'):
        files.add(f.recurso(op['audio_continuo'],f.AUDIOS))
    stamps=sorted((str(v),v.stat().st_size,v.stat().st_mtime_ns) for v in files)
    plan['assinatura']=_hash([op['roteiro'],op['semente'],op['qualidade'],[j.grafo for j in jobs],stamps,[w,h],
                              [(r['motor'],r.get('fluxo')) for r in plan['tomadas']]])
    return plan,jobs,ctx


def produzir_roteiro(roteiro:list[Plano],formato:Literal['16:9','9:16','1:1']='16:9',
                      qualidade:Literal['previa','producao','alta']='producao',semente:int=42,
                      audio_continuo:f.Arquivo|None=None,validar_apenas:bool=True,
                      assinatura_esperada:str|None=None)->dict:
    """Validate or render typed shots in order. Defaults to preflight only. 1–7 s per shot, 120 s total.
    Use acao for action, camera for text direction, fluxo to pin an approved ComfyUI workflow.
    continuar uses the previous shot's last frames as the next reference. Media are library handles.
    Send validar_apenas=false with assinatura_esperada from plano.assinatura to lock the plan."""
    import tarefas
    from versao import conferir
    conferir()
    op=dict(roteiro=[Plano.model_validate(p).model_dump(exclude_defaults=True) for p in roteiro],
            formato=formato,qualidade=qualidade,semente=semente,audio_continuo=audio_continuo)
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
    if op['refazer']:
        raise ValueError('refazer exige o cache local. Reenvie o roteiro da tomada.')
    if not 1<=op['segundos']<=120 or type(op['segundos'])!=int:
        raise ValueError('Duração inválida.')
    if any(x in op['prompt'] for x in ('|','→','->')):
        raise ValueError('Envie cortes e ligações explicitamente em produzir_roteiro.')
    shots=[]
    for start in range(0,op['segundos'],2):
        ref=fotos[0] if fotos and start==0 else None
        shots.append(Plano(acao=op['prompt'],motor='comfyui',referencia=ref,
                           segundos=min(2,op['segundos']-start),continuar=bool(start)))
    return produzir_roteiro(shots,op['formato'],op['qualidade'],op['semente'],
                            op['audio_continuo'],validar_apenas)


def executar(op,progress,cancel):
    import autonomia as au
    import emendas
    plan,jobs,ctx=compilar(op)
    au.exige(plan['assinatura']==op.get('assinatura'),'PLANO_ALTERADO: valide novamente.')
    seconds=plan['segundos']
    w,h=ctx['saida']
    audio=f.recurso(op['audio_continuo'],f.AUDIOS) if op.get('audio_continuo') else None
    with tempfile.TemporaryDirectory(prefix='crossing-shots-') as tmp:
        parts=[]
        for i,job in enumerate(jobs):
            if cancel():
                raise InterruptedError()
            arquivo=Path(tmp)/f'shot-{i}.mp4'
            r=job.resumo
            prev=parts[-1][0] if parts else None
            cb=au._span(progress,.90*i/len(jobs),.90*(i+1)/len(jobs))
            ADAPTADORES[r['adaptador']].renderizar(job,ctx,arquivo,prev,cb,cancel)
            ctx['relogio']=(r['quadros'],r['fps'])
            review=au._review(arquivo,cancel,neural=bool(job.grafo))
            if (review.get('estabilidade') or {}).get('revisar_quadros'):
                review['revisar']=True
            au.exige(review['quadros']==r['quadros'] and abs(review['fps']-r['fps'])<.05,
                     f'Tomada {i+1}: cadência de origem divergente.')
            if r['continuar']:
                cut=emendas.avaliar(prev,arquivo,cancel)
                review.update(emenda=cut['estado'],revisar=review['revisar'] or cut['revisar'])
            r['auditoria']=review
            parts.append((arquivo,r['segundos'],r['motor']))
        progress(.92,'Conferindo montagem e duração')
        dest=Path(tmp)/'final.mp4'
        rate=au._join(parts,dest,w,h,seconds,None,0,cancel,audio=audio)
        info=midia.sondar(dest)
        final=au._review(dest,cancel)
        au.exige(final['quadros']==seconds*rate and final['fps']==rate and abs(info['duracao']-seconds)<.09
                 and (info['largura'],info['altura'])==(w,h) and info['audio'],'MP4 final divergente.')
        if cancel():
            raise InterruptedError()
        sha=au._digest(dest,cancel)
        source=midia.publicar(dest,f.pasta('gerados')/('crossing-'+f.uid()+'.mp4'))
        return dict(fonte=source,duracao=seconds,motor=plan['motor'],planos=plan['tomadas'],sha256=sha,
                    video_final=final,assinatura=plan['assinatura'],experimental=plan['experimental'],
                    revisar=[r['plano'] for r in plan['tomadas'] if r['auditoria']['revisar']],
                    aviso='Verifique identidade, anatomia e intenção. A inspeção automática é indicativa.')
