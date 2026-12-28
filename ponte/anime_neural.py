"""One reference per continuous shot. The 2D stage never supplies the output frames."""
import math
from pathlib import Path
import re
import tempfile
import time

from PIL import Image
import cv2 as cv
import numpy as np
import autonomia as au
import filme as f
import midia
import planos2d as p2
import producao_dirigida as pd
import retomada_tomadas as cache
import tomadas


_ACTIONS={
    'avanco':'sprints forward with pumping arms and a rising knee',
    'guarda':'raises both hands into a defensive stance',
    'lamina':'swings a short blade and the opponent parries',
    'giro':'pivots and swings a high roundhouse kick as the opponent ducks',
    'golpe':'throws a straight punch and the opponent slips sideways',
    'esquiva':'ducks swiftly and shifts weight to one side',
    'queda':'lands on one knee and braces against the ground',
    'reacao':'narrows the eyes and turns toward the danger',
    'selos':'brings both hands together into a precise hand seal',
    'virada':'spins and counterattacks',
    'tecnica':'draws energy into the hands and releases it',
}
_FX={'raio':'blue arcs of lightning from the palm','cone_fogo':'a jet of flames from the mouth',
     'chama_negra':'swirling black fire','corvos':'a flock of black crows scattering'}


def orientacao(t,scene,request):
    action=_ACTIONS.get(t['acao'],str(t['acao']).replace('_',' '))
    effect=t.get('efeito')
    fx=' Effect: '+_FX.get(effect,effect.replace('_',' '))+'.' if effect else ''
    return (f"Hand-drawn 2D anime. One continuous shot. {t['ator']} {action}.{fx} "
            f"Setting: {scene}. Preserve the reference design, costumes and proportions. "
            "Natural weight shift, hair and cloth follow through, stable background. "
            f"Shot: {t['enquadramento']}. Direction: {request}")[:2500]


def ancora(stage,first,count):
    """Prefer visible upper bodies during the wind-up. Allow cropped feet."""
    def score(frame):
        second=frame/pd.FPS
        poses,_=stage.grafo.estados(second)
        lens=pd._camera(stage,second)
        scores=[]
        for layer in stage.camadas:
            if layer.c.papel!='ator':continue
            state=poses.get(layer.c.nome)
            if state is None or state.alfa<.08:continue
            w,h=state.dim
            crop=layer.img[state.y:state.y+h,state.x:state.x+w,3]
            x,y,dx,dy=cv.boundingRect(np.uint8(crop>60))
            if dx*dy==0:continue
            points=np.array([[x,y,1],[x+dx,y,1],[x,y+dy,1],[x+dx,y+dy,1]])
            coords=(points@state.m.T@lens[:,:2].T+lens[:,2])/[stage.w,stage.h]
            left,top=coords.min(axis=0)
            right,bottom=coords.max(axis=0)
            if right<=0 or left>=1 or top>=1 or bottom<=0:continue
            loss=max(0,-left)+max(0,right-1)+1.5*max(0,-top)
            scores.append(max(0,1-loss)*state.alfa)
        return sum(scores)-.05*(frame-first)/count
    return max(range(first,first+min(count,1+int(count*.3))),key=score)


def _mascaras(stage,frame,size):
    """Project the visible cast at the reference time, including letterboxing."""
    w,h=size
    second=frame/pd.FPS
    states,_=stage.grafo.estados(second)
    lens=pd._camera(stage,second)
    scale=min(w/stage.w,h/stage.h)
    lens=lens*scale
    lens[:,2]+=[(w-stage.w*scale)/2,(h-stage.h*scale)/2]
    result={}
    for layer in stage.camadas:
        if layer.c.papel!='ator':continue
        state=states.get(layer.c.nome)
        if state is None or state.alfa<.08:continue
        dx,dy=state.dim
        alpha=layer.img[state.y:state.y+dy,state.x:state.x+dx,3]
        matrix=lens@np.vstack((state.m,[0,0,1]))
        mask=cv.warpAffine(alpha,matrix,(w,h))>90
        if mask.sum()>=max(40,w*h*.004):result[layer.c.nome]=mask
    return result


def _atividade(video,masks,cancel):
    """Measure change inside initial silhouettes. A warning cannot verify identity."""
    if not masks:return {}
    h,w=next(iter(masks.values())).shape
    background=~np.logical_or.reduce(list(masks.values()))
    values={name:[] for name in masks}
    outside=[]
    cap=cv.VideoCapture(str(video))
    try:
        first=None
        while True:
            if cancel():raise InterruptedError()
            ok,frame=cap.read()
            if not ok:break
            img=cv.GaussianBlur(cv.resize(frame,(w,h),interpolation=cv.INTER_AREA),(3,3),.7)
            if first is None:
                first=img
                continue
            change=cv.absdiff(first,img).max(axis=2)>22
            for name,mask in masks.items():values[name].append(float(change[mask].mean()))
            if background.any():outside.append(float(change[background].mean()))
    finally:cap.release()
    def pct(items):return round(float(np.percentile(items,85))*100,2) if items else None
    movement={k:pct(v) for k,v in values.items()}
    return dict(mudanca_ator_pct=movement,mudanca_externa_pct=pct(outside),
                pouca_acao=[k for k,v in movement.items() if v is not None and v<8])


def preparar(text,seconds,ratio,seed,internal,profile,gerador='fastwan'):
    text=re.sub(r'^\s*anime\s+neural\s*:\s*','',text,flags=re.I)
    au.exige(text.strip(),'Descreva a ação após Anime neural:.')
    plan=pd.preparar(text,seconds,ratio,seed,internal,profile,revisoes=False)
    parts=[]
    start=0
    for take in plan['tomadas']:
        n=take['quadros']
        cuts=sorted({0,n,*(x for x in take['cortes_internos'] if 0<x<n)})
        for a,b in zip(cuts,cuts[1:]):
            # Do not let a diffusion window span a camera cut.
            au.exige(b-a>=2,'ANIME_CORTE: aumente a duração do plano de um quadro.')
            for length in tomadas.dividir(b-a,5*pd.FPS):
                parts.append(dict(plano=len(parts)+1,plano_diretor=take['plano'],inicio=start/pd.FPS,
                                  quadro_local=a,quadros=length,segundos=length/pd.FPS,
                                  quadros_rede=4*math.ceil(length/6)+1,motor=gerador,
                                  ator=take['ator'],acao=take['acao'],efeito=take.get('efeito'),
                                  instrucao=orientacao(take,plan['cenario'],text)))
                a+=length
                start+=length
    au.exige(start==seconds*pd.FPS and 0<len(parts)<=tomadas.MAX_TOMADAS,
             'ANIME_PLANOS: divida o roteiro em capítulos de até 64 tomadas.')
    plan.update(motor='anime-neural',gerador=gerador,experimental=True,tomadas=parts,enquadramentos=len(parts),
                assinatura=cache.chave(dict(direcao=plan['assinatura'],tomadas=parts)),
                observacao=f'Uma referência de acervo por tomada, movimento gerado por {au.NOMES[gerador]}. Revise os rostos e os contatos.')
    return plan


def produzir(plan,op,w,h,progress,cancel,audio):
    panels,data,hashes=plan['_direcao']
    opts=plan['tomadas']
    motor=plan['gerador']
    nome=au.NOMES[motor]
    redo=au._refazer(op.get('refazer'),len(opts))
    use=op.get('reutilizar',True)
    au.exige(type(use)==bool,'Informe reutilizar como booleano.')
    seconds,seed,q=op['segundos'],op.get('semente',42),op.get('qualidade','producao')
    layers=pd.Camadas()
    parts=[]
    reports=[]
    cadence=[]
    with au._vaga(plan,progress,cancel),tempfile.TemporaryDirectory(prefix='crossing-neural-') as tmp:
        work=Path(tmp).resolve()
        for i,t in enumerate(opts):
            if cancel():raise InterruptedError()
            folder=work/str(i)
            folder.mkdir()
            shot=panels[t['plano_diretor']-1]
            path=folder/'referencia.png'
            stage=p2.Palco(shot,w,h,cache=layers)
            index=ancora(stage,t['quadro_local'],t['quadros'])
            rgb=stage.quadro(index/pd.FPS)
            Image.fromarray(rgb).save(path)
            masks={}
            if t['acao'] in ('avanco','lamina','giro','golpe','esquiva','queda','virada'):
                size=tuple(x//2 for x in au._size(w,h,q))
                masks=_mascaras(stage,index,size)
            del stage
            ref=au._digest(path,cancel)
            key=(seed+i*1009+(2 if i+1 in redo else 0))%au.SEEDS
            signature=cache.chave(dict(v=1,tomada=t,referencia=ref,semente=key,qualidade=q,
                                      modelo=au._modelo(motor,False)))
            log=au._span(progress,.02+.86*i/len(opts),.02+.86*(i+1)/len(opts))
            def tick(v,msg):
                log(v,f"{nome} {i+1}/{len(opts)} · {t['acao']} · {msg}")
            tick(0.,'Conferindo referência')
            start=time.monotonic()
            video=folder/'cache.mp4'
            hit=use and i+1 not in redo and cache.recuperar(signature,video)
            if not hit:
                opts_rede={'fast':True} if motor=='fastwan' else {'anime':motor}
                video=au._wan(t['instrucao'],path,folder,t['segundos'],w,h,q,key,tick,cancel,**opts_rede)
            review=au._review(video,cancel,True)
            au.exige(review['quadros']==t['quadros_rede'] and review['fps']==16 and not review['sem_contornos'],
                     f'ANIME_SAIDA: vídeo inconsistente na tomada {i+1}.')
            if masks:
                review.update(_atividade(video,masks,cancel))
                if review['pouca_acao']:
                    review['revisar']=True
                    review['alerta_acao']='Pouca mudança nas silhuetas iniciais. Confira a ação de cada ator.'
            if use and not hit and not review['revisar']:cache.guardar(signature,video)
            parts.append((video,t['segundos'],motor))
            reports.append(dict(**t,referencia_sha256=ref,quadro_ancora=index,semente=key,reutilizada=hit,analise=review,
                                tempo_s=round(time.monotonic()-start,2)))
        progress(.9,'Conferindo as tomadas neurais')
        for name,expected in hashes.items():
            au.exige(au._digest(f.recurso(name,f.FOTOS),cancel)==expected,'A biblioteca mudou durante a produção.')
        mix=audio or pd._som(work/'mix.wav',data,pd.FPS*seconds,seed,cancel)
        out=work/'final.mp4'
        au._join(parts,out,w,h,seconds,None,0,cancel,audio=mix,qualidade=q,relatorio=cadence)
        info=midia.sondar(out)
        final=au._review(out,cancel)
        au.exige(final['fps']==pd.FPS and final['quadros']==pd.FPS*seconds and
                 (info['largura'],info['altura'])==(w,h) and abs(info['duracao']-seconds)<.09
                 and info['audio'],'ANIME_MP4: falha de duração, dimensão ou áudio.')
        sha=au._digest(out,cancel)
        if cancel():raise InterruptedError()
        source=midia.publicar(out,f.pasta('gerados')/('crossing-'+f.uid()+'.mp4'))
        return dict(fonte=source,sha256=sha,motor='anime-neural',gerador=motor,elenco=plan['elenco'],cenario=plan['cenario'],
                    duracao=info['duracao'],planos=reports,video_final=final,cadencia=cadence,
                    experimental=True,liberar_final=False,reutilizadas=sum(t['reutilizada'] for t in reports),
                    revisar=[t['plano'] for t in reports if t['analise']['revisar']],
                    aviso='Rascunho neural. Confira elenco, movimento, contato e sincronismo do som.')
