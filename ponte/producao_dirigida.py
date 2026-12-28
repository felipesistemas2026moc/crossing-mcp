"""Execute a private cast/role plan on the same timeline used by the public MCP tool."""
from __future__ import annotations
import contextvars
import os
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import tempfile
from threading import Event, RLock
import wave

import cv2 as cv
import numpy as np

import autonomia as au
import filme as f
import midia
import licoes_anime
import planos2d as p2
import retomada_tomadas as cache
from roteiro2d import Plano

FPS=24

def _arquivos(p):
    return sorted({c.imagem for c in p.camadas}|{v for v in (p.fundo,p.textura) if v})

def preparar(texto,segundos,formato,semente,interno=False,coreografia='livre',*,revisoes=True):
    import diretor_auto
    data=diretor_auto.planejar(texto,segundos,formato,semente,perfil=coreografia)
    import exemplo_direcao, sequencias_revisadas
    if revisoes:
        reviewed=sequencias_revisadas.aplicar(data,f.HOME,texto,segundos,formato,coreografia,semente)
        if reviewed is data:
            exemplo_direcao.aplicar(data,f.HOME)
        data=reviewed
    planos=[Plano.model_validate(p) for p in data['planos']]
    au.exige(planos and len(planos)==len(data['direcao']),'Direção incompleta.')
    proof=Camadas(48*1024**2)
    for shot in planos:
        p2.verificar(shot,FPS,au.RATIOS[formato],cache=proof)
    del proof
    clock=0
    takes=[]
    for i,(p,d) in enumerate(zip(planos,data['direcao']),1):
        n=round(p.duracao*FPS)
        au.exige(2<=n<=FPS*7 and abs(n-p.duracao*FPS)<.001,'Duração incompatível com a cadência.')
        cuts=[round(l.segundo*FPS) for l in p.camera if l.corte]
        takes.append(dict(plano=i,cena=i,inicio=round(clock/FPS,5),segundos=round(n/FPS,5),
                          quadros=n,perfil='combate',ligacao='corte' if i>1 else 'inicio',
                          cortes_internos=cuts,desenhos=_exame_desenhos(p,n),
                          motor='anime',acao=d['acao'],ator=d.get('ator'),efeito=d.get('efeito'),
                          movimento=d.get('movimento'),impacto=d.get('quadro_impacto'),
                          fase=d.get('fase'),enquadramento=d.get('enquadramento'),individual=d['close'],
                          detalhe_ambiente=d.get('detalhe_ambiente'),
                          vistas=d.get('vistas',[]),ritmo_neural=d.get('ritmo'),
                          direcao_neural=d.get('rede'),selecao_neural=d.get('seletor_neural',False)))
        takes[-1].update(licao=d.get('licao'),decupagem=licoes_anime.cortes(takes[-1],clock))
        if d.get('interpretacao'):
            takes[-1]['interpretacao']=d['interpretacao']
        if d.get('estudo_tecnica'):
            takes[-1]['estudo_tecnica']=d['estudo_tecnica']
        if d.get('correcao'):
            takes[-1]['correcao']=d['correcao']
        if d.get('exemplo_direcao'):
            takes[-1]['exemplo_direcao']=d['exemplo_direcao']
        clock+=n
    au.exige(clock==segundos*FPS,'Cronograma de anime incompleto.')
    actions=[d['acao'] for d in data['direcao']]
    hashes={n:au._digest(f.recurso(n,f.FOTOS),lambda:False) for n in sorted({x for p in planos for x in _arquivos(p)})}
    signature=cache.chave(dict(planos=[p.model_dump(mode='json') for p in planos],fontes=hashes,
                               som=data['eventos'],elenco=data['elenco'],direcao=data['direcao']))
    for t in takes:
        for nome,s in t['desenhos'].items():
            if s['maior_exposicao_acao']>=10:
                data['avisos'].append(f"Plano {t['plano']}, {nome}: {s['maior_exposicao_acao']} quadros consecutivos com o mesmo desenho. Confira a pose independente da câmera e dos efeitos.")
    plan=dict(motor='anime',experimental=False,elenco=data['elenco'],cenario=data['cenario'],fps=FPS,quadros=clock,
              enquadramentos=sum(1+len(t['cortes_internos']) for t in takes),
              planos=actions,acoes=actions,tomadas=takes,observacao=data['resumo'],avisos=data['avisos'],
              assinatura=signature,arquivos=len(hashes))
    if interno:plan['_direcao']=(planos,data,hashes)
    return plan

def _exame_desenhos(p,n):
    """Count source cels before inbetweening. Effects and camera never count.

    This is a measure of exposure, not a pose estimator. A cel can be moving
    while held. Invisible intervals end the current run.
    """
    from articulacao2d import Estado
    out={}
    for c in p.camadas:
        if c.papel not in ('ator','plano'):continue
        previous=None
        longest=run=changes=reads=0
        exposures=[]
        distinct=set()
        for j in range(n):
            t=j/FPS
            if t<c.atraso or (c.fim is not None and t>=c.fim):continue
            st=Estado(c,t,tuple(64*k for k in c.grade),(320,180))
            if st.alfa<.08:
                previous=None
                continue
            cell=st.desenho.celula
            reads+=1
            changes+=int(previous is not None and cell!=previous)
            run=run+1 if previous==cell else 1
            if run==1:
                exposures.append(dict(inicio=j,celula=cell,quadros=0))
            exposures[-1]['quadros']+=1
            longest=max(longest,run)
            distinct.add(cell)
            previous=cell
        for e in exposures:
            a=e['inicio']
            end=a+e['quadros']-1
            key=next((k for k in c.poses if abs((c.atraso+k.segundo)*FPS-a)<.01),None)
            # Verified held key plus a continuous camera move. A rigid action
            # moving along a path does not qualify just because the camera moves.
            lens=p.camera
            sustained=bool(key and key.curva=='segurar' and e['quadros']>=3 and lens
                           and (c.papel=='plano' or not c.vento and not key.pontos and not c.pai)
                           and not any(a+.001<(k.segundo+c.atraso)*FPS<end-.001 for k in c.poses)
                           and not any(l.corte and a+.001<l.segundo*FPS<=end+.001 for l in lens)
                           and np.linalg.norm(p2.lente(lens,a/FPS)[1]-p2.lente(lens,end/FPS)[1])>.003)
            e['sustentada']=sustained
        out[c.nome]=dict(distintos=len(distinct),trocas=changes,maior_exposicao=longest,
                         maior_exposicao_acao=max((e['quadros'] for e in exposures if not e['sustentada']),default=0),
                         quadros_ativos=reads,exposicoes=exposures)
    return out

class Camadas:
    """LRU lives only within one private job. Store immutable decoded premultiplied layers."""
    def __init__(self,limite=96*1024**2):
        self.limit=limite
        self.lock=RLock()
        self.items=OrderedDict()
        self.total=self.hits=0

    def obter(self,key,loader):
        if self.limit<=0:return loader()
        with self.lock:
            if key in self.items:
                self.hits+=1
                self.items.move_to_end(key)
                return self.items[key]
            img=loader()
            if img.nbytes<=self.limit:
                while self.total+img.nbytes>self.limit:
                    self.total-=self.items.popitem(last=False)[1].nbytes
                img.setflags(write=False)
                self.total+=img.nbytes
                self.items[key]=img
            return img

def _jobs():
    try:
        if len(os.sched_getaffinity(0))<4:return 1
        livres=int(next(s for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:')).split()[1])*1024
        grupo=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::')[-1].lstrip('/')
        if (grupo/'memory.max').exists() and (grupo/'memory.max').read_text().strip()!='max':
            livres=min(livres,int((grupo/'memory.max').read_text())-int((grupo/'memory.current').read_text()))
        return 2 if livres>=2400*1024**2 else 1
    except (AttributeError,OSError,ValueError,StopIteration):return 1

def _camera(stage,t):
    if not stage.p.camera:return np.eye(2,3)
    (giro,z),xy=p2.lente(stage.p.camera,t)
    centro=xy*[stage.w,stage.h]
    mat=cv.getRotationMatrix2D(tuple(centro),float(giro),float(z))
    mat[:,2]+=[stage.w/2,stage.h/2]-centro
    return mat

def _medir(stage,n,size,impacto,cancel):
    """Project real alpha bounds through the graph and lens. No inferred invisible joints."""
    boxes={}
    geometry={}
    error=[]
    ratios=[]
    foot_errors=[]
    ground_samples=[]
    visible_feet=[]
    for j in sorted(set(range(0,n,3))|{n-1}|({impacto} if impacto is not None else set())):
        if cancel():raise InterruptedError()
        t=j/FPS
        estados,_=stage.grafo.estados(t)
        lens=_camera(stage,t)
        for c in stage.camadas:
            st=estados.get(c.c.nome)
            if c.c.papel=='plano' and st is not None:
                boxes.setdefault(c.c.nome,[]).append(dict(segundo=t,caixa=[0.,0.,1.,1.]))
                error.append(0.)
                ratios.append(1.)
                continue
            if c.c.papel!='ator' or st is None or st.alfa<.08:continue
            if 'apoio' in st.anchors and st.sombra>0:
                gap=float(st.chao-st.ponto('apoio')[1]/stage.h)
                foot=lens@np.r_[st.ponto('apoio'),1.]
                visible_feet.append(bool(0<=foot[0]<stage.w and 0<=foot[1]<stage.h))
                if j==impacto:
                    foot_errors.append(abs(gap))
                ground_samples.append(gap)
            key=(c.c.nome,st.desenho.celula)
            if key not in geometry:
                w,h=st.dim
                x,y,dx,dy=cv.boundingRect(np.uint8(c.img[st.y:st.y+h,st.x:st.x+w,3]>60))
                geometry[key]=np.array([[x,y,1],[x+dx,y,1],[x,y+dy,1],[x+dx,y+dy,1]])
            m=st.m
            pts=(geometry[key]@m.T@lens[:,:2].T+lens[:,2])/[stage.w,stage.h]
            # Ratio of principal axes detects anisotropic stretching, not pose correctness.
            scales=np.linalg.svd(lens[:,:2]@m[:,:2],compute_uv=False)
            ratios.append(scales[0]/max(1e-8,scales[1]))
            lo=pts.min(axis=0)
            hi=pts.max(axis=0)
            a,b=np.clip([lo,hi],0,1)
            area=float(np.prod(b-a)/max(.00001,np.prod(hi-lo)))
            error.append(1-area)
            if min((b-a)*size)>=9.2:
                boxes.setdefault(c.c.nome,[]).append(dict(segundo=t,caixa=[*a,*(b-a)]))
    return boxes,dict(amostras=len(error),corte_medio=round(float(np.mean(error)),3) if error else 1.,
                      estiramento_max=round(float(max(ratios)),4) if ratios else None,
                      desvio_apoio_impacto_px=round(max(foot_errors)*stage.h,2) if foot_errors else None,
                      apoios_medidos=len(ground_samples),
                      apoios_no_quadro=sum(visible_feet),
                      fracao_proxima_solo=round(float(np.mean(np.abs(ground_samples)<=.014)),3) if ground_samples else None,
                      contatos=len(stage.p.contatos),juntas='sem esqueleto COCO18')

def _proxy(p,d,n,w,h,layers,cancel):
    scale=min(1.,320/max(w,h))
    size=(round(w*scale),round(h*scale))
    fixes=[]
    for turn in range(2):
        stage=p2.Palco(p,*size,cache=layers)
        boxes,geo=_medir(stage,n,size,d.get('quadro_impacto'),cancel)
        points={0,n//4,n//2,3*n//4,n-1}
        if d.get('quadro_impacto') is not None:points.add(d['quadro_impacto'])
        whites=[]
        for j in sorted(points):
            if cancel():raise InterruptedError()
            frame=stage.quadro(j/FPS)
            whites.append(float((frame.min(axis=2)>249).mean()))
        crop=not (d.get('close') or d.get('recorte')) and geo['corte_medio']>.18 and p.camera
        flash=sum(v>.38 for v in whites)>=2 and p.efeitos
        if turn or not (crop or flash):break
        p=p.model_copy(deep=True)
        if crop:
            fixes.append('reenquadramento')
            p.camera=[k.model_copy(update=dict(zoom=1+(k.zoom-1)*.25,
                     centro=tuple(.5+(x-.5)*.25 for x in k.centro))) for k in p.camera]
        if flash:
            fixes.append('redução de brilho')
            p.efeitos=[e.model_copy(update=dict(intensidade=e.intensidade*.6)) for e in p.efeitos]
    au.exige(not flash and geo['corte_medio']<.94 and boxes,'DIRECAO_PREVIA: exposição ou elenco fora do quadro.')
    au.exige(geo['estiramento_max']<=1.1,'DIRECAO_ANATOMIA: alongamento desigual. Confira a escala das camadas.')
    au.exige((geo['desvio_apoio_impacto_px'] or 0)<=max(2,.012*size[1]),
             'DIRECAO_APOIO: a sola se afastou do piso no contato. Confira os pivôs.')
    return p,fixes,len(points)*(turn+1)

def _exposicoes(stage,n,impacto,q,cancel,rel):
    """One inbetween BEFORE a cel change. Never replace a key, collision or cut."""
    import cadencia_adaptativa as ca
    import acabamento_acao as post
    import entremeios
    from interpolacao_cel import intercalar
    keys={0,n-1}
    targets=set()
    for layer in stage.p.camadas:
        if layer.papel!='ator':continue
        for a,b in zip(layer.poses,layer.poses[1:]):
            end=round((b.segundo+layer.atraso)*FPS)
            keys.add(end)
            if b.celula!=a.celula and (b.segundo-a.segundo)*FPS>=2.95:
                targets.add(end-1)
    for k in stage.p.camera:
        if k.corte:keys.update(range(round(k.segundo*FPS)-2,round(k.segundo*FPS)+2))
    if impacto is not None:keys.update(range(impacto-3,impacto+4))
    targets-=keys
    memo={}
    def source(i):
        if i not in memo:memo[i]=stage.quadro(i/FPS)
        return memo[i]
    ponte=intercalar(stage,n,impacto,cancel,rel)
    def frame(i):
        memo.pop(i-2,None)
        novo=ponte(i)
        if novo is not None:return novo
        original=source(i)
        if i not in targets:return original
        a,b=(cv.cvtColor(source(j),cv.COLOR_RGB2BGR) for j in (i-1,i+1))
        data,mode=ca._par(a,b,False,q)
        if data is None:
            rel['protegidos']+=1
            return original
        out=None
        if mode=='rife':
            try:out=ca._rede(cancel).quadro(a,b,.5)
            except InterruptedError:raise
            except Exception as e:
                rel['aviso']='RIFE indisponível ('+type(e).__name__+'). Verificando DIS.'
        if out is None:
            mode='dis'
            out=post.sintetizar(a,b,data,.5,0,entremeios._grid(stage.w,stage.h))
        # Compare stroke strength at the scale of the drawing, not single-pixel
        # noise. A half-pixel camera movement alone attenuates Laplacian variance.
        def energy(x):
            mini=cv.resize(x,(256,144),interpolation=cv.INTER_AREA)
            gray=cv.cvtColor(mini,cv.COLOR_BGR2GRAY)
            return cv.morphologyEx(gray,cv.MORPH_GRADIENT,np.ones((3,3),np.uint8)).mean()
        d=cv.absdiff(a,b).mean()
        if d<.5 or max(cv.absdiff(a,out).mean(),cv.absdiff(b,out).mean())>d*.96 or energy(out)<.85*min(energy(a),energy(b)):
            rel['protegidos']+=1
            return original
        # Preserve the exact native camera, foliage and particles in stationary regions.
        fixed=post.fundo_estavel(a,b)
        rel[mode]+=1
        return post.ancorar(cv.cvtColor(out,cv.COLOR_BGR2RGB),original,fixed)
    return frame

def _wav(path,pcm):
    with wave.open(str(path),'wb') as wav:
        wav.setparams((2,2,48000,0,'NONE',''))
        wav.writeframes(pcm)

def _som(path,data,n,seed,cancel):
    import paisagem_sonora3d as audio
    impacts=[];cues=[]
    for e in data['eventos']:
        pos=dict(segundo=float(e['segundo']),ator=int(e['x']>.5))
        if e['tipo']=='impacto':impacts.append(dict(**pos,contato=True))
        som,amp={'impacto':('metal',.45),'ar':('vento',.47),'passo':('passo',.29),
                 'poder':('trovao',.81)}[e['tipo']]
        cues.append(dict(**pos,som=som,intensidade=amp))
    forest='floresta' in au.norm(data['cenario']) or 'forest' in au.norm(data['cenario'])
    raw=audio.sintetizar(dict(fps=FPS,quadros=[()]*n,eventos=impacts),cues,.58,seed,forest,0,n,cancel)
    au.exige(len(raw)==n*2000,'Duração de áudio incompatível.')
    _wav(path,raw.tobytes())
    return path

def _analisar(out,geometry,plan,w,h,cancel):
    from qualidade_anime import AtorAuditado,_shot
    cap=cv.VideoCapture(str(out))
    refs={};seen=[];rows=[]
    try:
        for i,(marks,geo,size) in enumerate(geometry):
            if cancel():raise InterruptedError()
            tracks=[AtorAuditado(plano=1,nome=name,marcas=series) for name,series in marks.items()]
            t=plan['tomadas'][i]
            # Sequential decoder, local clock per take (including films longer than 60 s).
            r=_shot(cap,i+1,0,t['quadros'],(w,h),size,FPS,tracks,refs,False,True,seen)
            rows.append(dict(plano=i+1,estado=r['estado'],geometria=geo,atores=r['atores'],
                             alertas=sorted(set(x['codigo'] for x in r['alertas'])),
                             camera_px=r['camera_px'],camera_conclusiva=r['camera_conclusiva'],
                             fundo_ativo_pct=r['fundo_ativo_pct'],acao_sem_camera_pct=r['atividade_sem_camera_pct'],
                             exposicoes_similares_pct=r['exposicoes_quase_iguais_pct']))
        au.exige(not cap.grab(),'A montagem ultrapassou a duração prevista.')
    finally:cap.release()
    return rows

def produzir(plan,op,w,h,progress,cancel,audio):
    from cenas_autonomas import _encode
    planos,data,hashes=plan['_direcao']
    seed=op.get('semente',42)
    seconds=op['segundos']
    redo=au._refazer(op.get('refazer'),len(planos))
    usar=op.get('reutilizar',True)
    au.exige(type(usar)==bool,'Informe reutilizar como booleano.')
    stop=Event()
    def interrupted():return stop.is_set() or cancel()
    def check():
        if interrupted():raise InterruptedError()
    workers=min(_jobs(),len(planos))
    layers=Camadas((96 if workers>1 else 48)*1024**2 if usar else 0)
    size=tuple(round(384*v/max(w,h)) for v in (w,h))
    def run():
        with tempfile.TemporaryDirectory(prefix='crossing-direcao-') as td:
            work=Path(td).resolve()
            drafts=[]
            for i,p in enumerate(planos):
                check()
                progress(.02+.18*i/len(planos),f'Conferindo luz e elenco · {i+1}/{len(planos)}')
                drafts.append(_proxy(p,data['direcao'][i],plan['tomadas'][i]['quadros'],w,h,layers,interrupted))
            def render(i):
                check()
                p,fixes,samples=drafts[i]
                t=plan['tomadas'][i]
                n=t['quadros']
                stage=p2.Palco(p,w,h,cache=layers)
                marks,geo=_medir(stage,n,size,t['impacto'],interrupted)
                if t['fase']=='apresentacao':
                    au.exige(geo['corte_medio']==0 and geo['apoios_no_quadro']==geo['amostras']
                             and geo['fracao_proxima_solo']==1 and len(marks)==2,
                             'DIRECAO_GUARDA: a câmera precisa preservar as duas silhuetas e o apoio no chão.')
                au.exige(marks and geo['estiramento_max']<=1.1,'DIRECAO_ATOR: revise o enquadramento e as proporções.')
                deps={k:hashes[k] for k in _arquivos(p)}
                q=op.get('qualidade','producao')
                key=cache.chave(dict(versao=7,qualidade=q,operacao='palco',tela=[w,h],fps=FPS,fontes=deps,
                                     plano=p.model_dump(mode='json'),codigo=versoes))
                path=work/f'take{i}.mp4'
                hit=usar and i+1 not in redo and cache.recuperar(key,path)
                if hit:
                    try:
                        old=au._review(path,interrupted)
                        hit=old['quadros']==n and old['fps']==FPS and not old['revisar']
                    except ValueError:hit=False
                    if not hit:
                        path.unlink(missing_ok=True)
                        fixes.append('reconstrução da tomada')
                rel={'origem':'cache'} if hit else dict(dis=0,rife=0,protegidos=0)
                if not hit:
                    wav=path.with_suffix('.wav')
                    _wav(wav,bytes(n*8000))
                    frame=_exposicoes(stage,n,t['impacto'],q,interrupted,rel)
                    _encode(path,wav,frame,n,FPS,(w,h),(w,h),lambda *a:None,check)
                    check()
                    review=au._review(path,interrupted)
                    au.exige(review['quadros']==n and review['fps']==FPS and not review['revisar'],
                             f'DIRECAO_MOVIMENTO: revise os desenhos da tomada {i+1}.')
                    if usar and not rel.get('aviso'):cache.guardar(key,path)
                return ((path,n/FPS,'anime'),(marks,geo,size),dict(**t,reutilizada=hit,
                        correcoes=fixes,quadros_previa=samples,cadencia=rel))
            from importlib.util import find_spec
            versoes={name:au._digest(Path(find_spec(name).origin),cancel)
                     for name in ('planos2d','articulacao2d','producao_dirigida','vida_anime','cenas_autonomas','solo_anime',
                                  'cadencia_adaptativa','acabamento_acao','entremeios','rife3d','interpolacao_cel','energia_cel')}
            import rife3d
            try:versoes['onnx']=rife3d._path()[1]
            except (ValueError,OSError):versoes['onnx']=None
            result=[None]*len(planos)
            with ThreadPoolExecutor(max_workers=workers,thread_name_prefix='crossing') as pool:
                pending={pool.submit(contextvars.copy_context().run,render,i):i for i in range(len(planos))}
                try:
                    for j,job in enumerate(as_completed(pending),1):
                        result[pending[job]]=job.result()
                        progress(.2+.61*j/len(planos),f'Tomadas concluídas · {j}/{len(planos)}')
                except BaseException:
                    stop.set()
                    for job in pending:job.cancel()
                    raise
            check()
            parts,geometry,reviews=zip(*result)
            progress(.83,'Sincronizando impactos e ambiente')
            mix=audio or _som(work/'mix.wav',data,FPS*seconds,seed,cancel)
            out=work/'final.mp4'
            au._join(parts,out,w,h,seconds,None,0,cancel,audio=mix)
            progress(.92,'Medindo atores, movimento, fundo e câmera no MP4')
            info=midia.sondar(out)
            final=au._review(out,cancel)
            au.exige(final['quadros']==FPS*seconds and final['fps']==FPS and abs(info['duracao']-seconds)<.09 and
                     (info['largura'],info['altura'])==(w,h) and info['audio'],'Falha de duração, dimensão ou áudio.')
            qa=_analisar(out,geometry,plan,w,h,cancel)
            # A static environment reported after encoding is fixed *only* where
            # the director has already authored moving air, water or vegetation.
            retry=[]
            for i,row in enumerate(qa):
                if 'fundo_imovel' not in row['alertas']:continue
                p,fixes,samples=drafts[i]
                ambiente=p.ambiente_anime
                if not ambiente or not (ambiente.folhas or ambiente.reflexo or ambiente.vegetacao_ate):continue
                update={k:min(1.,v*1.9) for k in ('vento','folhas','reflexo','luz')
                        if (v:=getattr(ambiente,k))>0}
                if not update:continue
                p=p.model_copy(update={'ambiente_anime':ambiente.model_copy(update=update)})
                drafts[i]=(p,fixes+['movimento ambiental'],samples)
                retry.append(i)
            if retry:
                progress(.94,'Revisando somente os fundos com baixa atividade')
                for i in retry:
                    result[i][0][0].unlink()
                    result[i]=render(i)
                parts,geometry,reviews=zip(*result)
                out=work/'revisto.mp4'
                au._join(parts,out,w,h,seconds,None,0,cancel,audio=mix)
                info=midia.sondar(out)
                final=au._review(out,cancel)
                au.exige(final['quadros']==FPS*seconds and final['fps']==FPS and abs(info['duracao']-seconds)<.09 and
                         (info['largura'],info['altura'])==(w,h) and info['audio'],'Falha ao remontar a tomada corrigida.')
                qa=_analisar(out,geometry,plan,w,h,cancel)
            for key,digest in hashes.items():
                au.exige(au._digest(f.recurso(key,f.FOTOS),cancel)==digest,'Mídia alterada durante a produção.')
            sha=au._digest(out,cancel)
            check()
            fonte=midia.publicar(out,f.pasta('gerados')/('crossing-'+f.uid()+'.mp4'))
            return dict(fonte=fonte,duracao=info['duracao'],motor='anime',elenco=plan['elenco'],cenario=plan['cenario'],
                        planos=list(reviews),experimental=False,video_final=final,sha256=sha,avaliacao=qa,
                        fps=final['fps'],quadros=final['quadros'],enquadramentos=plan['enquadramentos'],
                        revisar=[r['plano'] for r in qa if r['estado']!='aprovado'],
                        bloqueados=[r['plano'] for r in qa if r['estado']=='bloqueado'],
                        liberar_final=all(r['estado']=='aprovado' for r in qa),
                        reutilizadas=sum(r['reutilizada'] for r in reviews),camadas_reutilizadas=layers.hits,
                        paralelismo=workers,assinatura=plan['assinatura'],audio='faixa fornecida' if audio else 'efeitos e ambiente',
                        aviso='Rascunho se houver alertas. Caixas, paleta e geometria não comprovam rosto, anatomia nem intenção artística.')
    threads=cv.getNumThreads()
    try:
        cv.setNumThreads(1)
        return run()
    finally:cv.setNumThreads(threads)
