"""CPU preflight for animated shots. Measures rendered pixels, not character recognition."""
from math import isfinite
from typing import Annotated

import cv2 as cv
import numpy as np
from pydantic import Field, StrictBool, validate_call, model_validator

import filme as f
from rastreio_acao import _points, _flow, _camera


Plano = Annotated[int, Field(strict=True, ge=1, le=64)]
Tempo = Annotated[float, Field(ge=0, le=60)]
UV = tuple[f.Ponto, f.Ponto]
_LIMBS = ((2,3), (3,4), (5,6), (6,7), (8,9), (9,10), (11,12), (12,13))


class MarcaAnime(f.Dados):
    segundo: Tempo = Field(description='Instante absoluto no vídeo, em segundos.')
    caixa: tuple[f.Ponto, f.Ponto, f.Ponto, f.Ponto] = Field(
        description='Caixa justa do ator [x,y,largura,altura] em UV da tela, origem superior esquerda.')
    juntas: list[UV | None] | None = Field(default=None, min_length=18, max_length=18,
        description='COCO18 em UV da tela. Use null para articulação invisível.')

    @model_validator(mode='after')
    def area(self):
        x,y,w,h = self.caixa
        if w <= 0 or h <= 0 or x+w > 1.000001 or y+h > 1.000001:
            raise ValueError('ANIME_CAIXA: a caixa deve caber na tela e ter área positiva.')
        return self


class AtorAuditado(f.Dados):
    plano: Plano
    nome: str = Field(min_length=1, max_length=48, description='Use o mesmo rótulo nos demais planos.')
    marcas: list[MarcaAnime] = Field(min_length=1, max_length=120,
        description='Em ordem. Uma marca fixa a região. Entre marcas as caixas se deslocam linearmente.')


def _metadata(cap):
    w,h,n,fps = [cap.get(prop) for prop in (
        cv.CAP_PROP_FRAME_WIDTH, cv.CAP_PROP_FRAME_HEIGHT, cv.CAP_PROP_FRAME_COUNT, cv.CAP_PROP_FPS)]
    if (not cap.isOpened() or not all(map(isfinite,(w,h,n,fps))) or
            not 32 <= min(w,h) <= 1080 or max(w,h) > 1920 or not 6 <= fps <= 60.01
            or not 2 <= n <= 1800 or n/fps > 60.001):
        raise ValueError('ANIME_LIMITE: use MP4 até Full HD, 6 a 60 fps, 60 s e 1800 quadros.')
    return int(w),int(h),int(n),fps


def _warn(alerts, code, at, tip, actor=None, block=False):
    item = dict(codigo=code, segundo=round(float(at),4), nivel='bloquear' if block else 'revisar',
                acao=tip)
    if actor is not None:
        item['ator'] = actor
    alerts.append(item)


def _fingerprint(crop):
    # Soft-binned chroma/luma histogram. Histograms cannot identify a person or prove identity.
    lab = cv.cvtColor(crop,cv.COLOR_BGR2LAB)
    hist = cv.calcHist([lab],[0,1,2],None,[6,8,8],[0,256,0,256,0,256])
    # Adjacent palette bins should not produce a costume change from compression alone.
    for axis in range(3):
        p = np.swapaxes(hist,axis,0)
        smooth = p*.68
        smooth[1:] += p[:-1]*.16
        smooth[:-1] += p[1:]*.16
        hist = np.swapaxes(smooth,0,axis)
    return np.sqrt(hist/max(float(hist.sum()),1.))


def _distance(p,q):
    return float(np.linalg.norm(p-q)/np.sqrt(2))


def _window(actor, start, stop, fps, size):
    positions = [round(mark.segundo*fps) for mark in actor.marcas]
    if (positions[0] < start or positions[-1] >= stop or
            any(x >= y for x,y in zip(positions, positions[1:]))):
        raise ValueError('ANIME_MARCAS: use tempos crescentes em quadros distintos dentro do plano.')
    boxes = np.array([m.caixa for m in actor.marcas])
    boxes[:,2:] += boxes[:,:2]
    boxes *= np.tile(size,2)
    if np.any(boxes[:,2:]-boxes[:,:2] < 9):
        raise ValueError('ANIME_ESCALA: área do ator abaixo de 9 px na grade de análise. Use plano mais próximo.')
    return np.rint(np.column_stack([np.interp(np.arange(start,stop),positions,x)
                                    for x in boxes.T])).astype(int)


def _skeleton(actor, size, alerts):
    """Independent manual projection checks. A foreshortened limb is not necessarily wrong."""
    lengths = []
    for mark in actor.marcas:
        if not mark.juntas:
            continue
        pts = [None if xy is None else np.array(xy)*size for xy in mark.juntas]
        x,y,w,h = mark.caixa
        if any(p is not None and np.any(np.abs(p/size-(x+w/2,y+h/2)) > np.array([w,h])*.65)
               for p in pts):
            _warn(alerts,'junta_fora',mark.segundo,'Verifique a caixa e as juntas que escaparam do contorno.',actor.nome)
            break
        lengths.append((mark.segundo, [None if pts[i] is None or pts[j] is None else
                         float(np.linalg.norm(pts[i]-pts[j])) for i,j in _LIMBS]))
    compared = 0
    for (_,a),(t,b) in zip(lengths,lengths[1:]):
        ratios = [(i,y/x) for i,(x,y) in enumerate(zip(a,b)) if x and x>=4 and y is not None]
        if len(ratios)<4:
            continue
        compared += 1
        scale = float(np.median([r for _,r in ratios]))
        for i,r in ratios:
            if scale<.01 or r < .48*scale or r > 1.9*scale:
                u,v = _LIMBS[i]
                _warn(alerts,'proporcao',t,
                      f'Confira a perspectiva e o comprimento entre as juntas COCO18 {u} e {v} (base 0).',actor.nome)
                return compared
    return compared


class _Actor:
    def __init__(self, actor, start, stop, fps, size, refs, alerts):
        self.name = actor.nome
        self.key = actor.nome.casefold()
        self.t0 = start/fps
        self.boxes = _window(actor,start,stop,fps,size)
        self.joints = _skeleton(actor,size,alerts)
        self.refs = refs
        self.samples = []
        self.prev = None
        self.obscured = 0

    def sample(self, frame, index, all_boxes, seconds):
        box = self.boxes[index]
        x,y,r,b = box
        if any(max(0,min(r,x2)-max(x,x1))*max(0,min(b,y2)-max(y,y1)) > (r-x)*(b-y)*.25
               for key,(x1,y1,x2,y2) in all_boxes.items() if key!=self.key):
            self.obscured += 1
            self.prev = None
            return
        patch = cv.resize(frame[y:b,x:r], (64,64), interpolation=cv.INTER_LINEAR)
        hist = _fingerprint(patch)
        ref = self.refs.setdefault(self.key,hist)
        own = _distance(ref,hist)
        other = min((_distance(self.refs[key],hist) for key in all_boxes
                     if key!=self.key and key in self.refs),default=1.)
        # Ignore the outside of the box to reduce leakage from foreground motion.
        core = patch[10:54,10:54]
        motion = None if self.prev is None else cv.norm(core,self.prev,cv.NORM_L1)/core.size
        self.samples.append((seconds,own,other,motion))
        self.prev = core

    def report(self, alerts, pause):
        rows = self.samples
        drift = [t for t,m,_,_ in rows if m>.56]
        swap = [t for t,m,d,_ in rows if m>.36 and m-d>.22]
        motion = [(t,d) for t,_,_,d in rows if d is not None]
        if self.obscured>len(rows) or len(rows)<2:
            _warn(alerts,'ator_inconclusivo',self.t0,
                  'Faltam amostras isoladas. Separe as caixas ou marque a oclusão em outro plano.',self.name)
        if len(swap)>=max(2,.25*len(rows)):
            _warn(alerts,'possivel_troca',swap[0],
                  'A cor se aproxima mais do outro ator. Confira rótulos, figurino e cruzamento.',self.name)
        elif len(drift)>=max(2,.33*len(rows)):
            _warn(alerts,'mudanca_paleta',drift[0],
                  'Compare com a primeira caixa visível. Confira iluminação, figurino e recorte.',self.name)
        median = None if not motion else round(float(np.median([d for _,d in motion])),2)
        if not pause and len(motion)>=3 and median<3:
            _warn(alerts,'ator_rigido',motion[0][0],
                  'O interior da caixa varia pouco. Reveja a pose, as mãos, o tronco e o apoio.',self.name)
        return dict(nome=self.name, amostras=len(rows), oclusoes=self.obscured,
                    variacao_interna_255=median, pares_proporcao=self.joints,
                    divergencia_paleta_max=round(max((d for _,d,_,_ in rows),default=0.),3) if rows else None)


def _activity(old, new, boxes, next_boxes):
    """Mask both endpoints, fit only background correspondences, measure valid overlap."""
    mask = np.full_like(old,255)
    other = mask.copy()
    h,w = old.shape
    y,x = h//5,w//5
    if not boxes:
        mask[y:-y,x:-x] = 0
        other[:] = mask
    for data,image in ((boxes,mask),(next_boxes,other)):
        for x0,y0,x1,y1 in data.values():
            image[max(y0-2,0):y1+2,max(x0-2,0):x1+2] = 0
    p = _points(old,mask,110,6)
    if len(p)<10:
        return None
    q,valid = _flow(old,new,p)
    valid[valid] = other[q[valid,1].astype(int), q[valid,0].astype(int)]>0
    size = np.array([w,h])
    cam = _camera(p[valid],q[valid],size)
    if cam is None:
        return None
    matrix,_ = cam
    corners = np.float32([[x,y],[x,h-y],[w-x,h-y],[w-x,y]])
    shift = np.linalg.norm(corners@matrix[:,:2].T+matrix[:,2]-corners,axis=1)
    project = cv.warpAffine(old,matrix,(w,h))
    eligible = cv.warpAffine(mask,matrix,(w,h),flags=cv.INTER_NEAREST)
    bg = cv.bitwise_and(eligible,other)
    if cv.countNonZero(bg)<.1*(w*h):
        return None
    delta = cv.absdiff(project,new)
    extent = cv.warpAffine(np.full_like(old,255),matrix,(w,h),flags=cv.INTER_NEAREST)
    changed = cv.compare(delta,16,cv.CMP_GE)
    return (float(np.median(shift)), cv.mean(changed,mask=bg)[0]/255,
            cv.mean(changed,mask=extent)[0]/255)


def _cycle(thumbs,fps):
    # Compare phase-locked runs against their own variability. Never bridge a declared cut.
    m = len(thumbs)
    if m < .85*fps:
        return None
    best = None
    for lag in range(max(3,round(.32*fps)),min(round(3*fps),m//2)+1):
        dist = np.abs(thumbs[lag:]-thumbs[:-lag]).mean(axis=1)
        run = max(lag,round(.5*fps))
        if len(dist)<run:
            continue
        cost = np.convolve(dist,np.ones(run)/run,'valid')
        for start in np.flatnonzero(cost<3.2)[::max(1,lag//5)]:
            movement = np.mean(np.abs(thumbs[start:start+lag]-thumbs[start+lag//2:start+lag//2+lag]))
            if movement>6 and cost[start]<movement*.22:
                key = (float(cost[start]),lag,int(start))
                if best is None or key<best:
                    best = key
                break
    return None if best is None else best[1:]


def _rhythm(diff,start,fps,alerts):
    changes = np.flatnonzero(diff>=2.)+1
    intervals = np.diff(np.r_[0,changes,len(diff)+1])
    k = int(np.argmax(intervals))
    at = (start+sum(intervals[:k]))/fps
    longest = float(intervals[k]/fps)
    if longest>=.42:
        _warn(alerts,'imobilidade',at,'Divida o plano, complete os desenhos ou declare a pausa intencional.',
              block=longest>=.75)
    if len(changes)>=4:
        gaps = np.diff(changes)
        threshold = max(3.5*np.median(gaps),.23*fps)
        idx = np.flatnonzero(gaps>=threshold)
        if len(idx)>=2:
            _warn(alerts,'cadencia_irregular',(start+changes[idx[0]])/fps,
                  'Verifique interrupções repetidas entre desenhos. Preserve o ritmo das exposições duplas.')
    return round(longest,3)


def _shot(cap, number, start, stop, original, size, fps, actors, refs, pause, strict, seen):
    alerts = []
    tracks = [_Actor(a,start,stop,fps,size,refs,alerts) for a in actors]
    if strict and not tracks and not pause:
        _warn(alerts,'sem_marcacao',start/fps,'Declare as caixas dos atores visíveis neste plano.',block=True)
    step = max(1,round(fps/6))
    flow,thumbs,diff = [],[],[]
    previous = anchor = None
    begin = start
    for i in range(start,stop):
        ok,full = cap.read()
        if not ok or full.shape[:2]!=original[::-1]:
            raise ValueError('ANIME_LEITURA: vídeo truncado ou dimensões variáveis.')
        frame = cv.resize(full,size,interpolation=cv.INTER_AREA)
        gray = cv.cvtColor(frame,cv.COLOR_BGR2GRAY)
        thumbs.append(cv.resize(gray,(24,14),interpolation=cv.INTER_AREA))
        if previous is not None:
            diff.append(cv.norm(gray,previous,cv.NORM_L1)/gray.size)
        previous = gray
        if (i-start)%step and i!=stop-1:
            continue
        boxes = {t.key:t.boxes[i-start] for t in tracks}
        if anchor is not None:
            flow.append((begin,_activity(anchor,gray,prior,boxes)))
        for t in tracks:
            t.sample(frame,i-start,boxes,i/fps)
        anchor,prior,begin = gray,boxes,i

    thumbs = np.asarray(thumbs,dtype=np.int16).reshape(stop-start,-1)
    diff = np.array(diff)
    longest = _rhythm(diff,start,fps,[] if pause else alerts)
    duration = (stop-start)/fps
    samples = [(i,x) for i,x in flow if x is not None]
    camera,background,residual = None,None,None
    if samples:
        camera,background,residual = np.median([x for _,x in samples],axis=0).tolist()
    if not pause:
        if stop-start<2:
            _warn(alerts,'plano_unitario',start/fps,
                  'Um quadro isolado não permite medir movimento. Confira se corresponde ao impacto previsto.')
        if len(samples)>=max(3,.5*len(flow)):
            if camera>=.85 and residual<.04:
                _warn(alerts,'so_camera',start/fps,
                      'A câmera explica quase todo o movimento. Anime corpo e ambiente separadamente.',block=True)
            elif background<.009 and residual>.05:
                _warn(alerts,'fundo_imovel',start/fps,
                      'O entorno reage pouco. Confira vento, reflexos e resposta ao impacto.')
            elif residual<.02:
                _warn(alerts,'baixa_atividade',start/fps,
                      'Pouca alteração após descontar a câmera. Reveja a atuação ou marque pausa.')
        elif strict and duration>=.6:
            _warn(alerts,'camera_inconclusiva',start/fps,
                  'Fundo insuficiente ou cortes imprecisos. Confira o plano sem efeitos.')
        loop = _cycle(thumbs,fps)
        if loop:
            lag,idx = loop
            _warn(alerts,'ciclo',(start+idx+lag)/fps,
                  f'Repetição provável com período de {lag} quadros. Varie a trajetória e a reação.',block=True)
        if duration>=.4:
            signature = thumbs[np.linspace(0,len(thumbs)-1,10).astype(int)]
            for earlier,other in seen:
                if np.abs(signature-other).mean()<3.:
                    _warn(alerts,'plano_repetido',start/fps,
                          f'Confira se a repetição do plano {earlier} é intencional.',block=True)
                    break
            seen.append((number,signature))
    reports = [t.report(alerts,pause) for t in tracks]
    if not pause and not tracks and not alerts:
        _warn(alerts,'atuacao_nao_medida',start/fps,
              'Só a composição foi medida. Marque cada ator para distinguir a atuação de luz, partículas ou movimento da câmera.')
    status = 'bloqueado' if any(a['nivel']=='bloquear' for a in alerts) else 'revisar' if alerts else 'aprovado'
    return dict(plano=number,inicio=round(start/fps,4),fim=round(stop/fps,4),
                pausa=pause,estado=status,alertas=alerts,atores=reports,
                maior_exposicao_s=longest,quadros=stop-start,
                exposicoes_quase_iguais_pct=round(100*float(np.mean(diff<2)),1) if len(diff) else None,
                pares_camera=len(samples),camera_conclusiva=len(samples)>=max(3,.5*len(flow)),
                cobertura_camera_pct=round(100*len(samples)/max(len(flow),1),1),
                camera_px=round(camera,2) if camera is not None else None,
                fundo_ativo_pct=round(100*background,2) if background is not None else None,
                atividade_sem_camera_pct=round(100*residual,2) if residual is not None else None)


@validate_call
def auditar_anime(video:f.Arquivo,
                  cortes:Annotated[list[Tempo],Field(max_length=63)] | None = None,
                  atores:Annotated[list[AtorAuditado],Field(max_length=128)] | None = None,
                  pausas:Annotated[list[Plano],Field(max_length=64)] | None = None,
                  exigir_atores:StrictBool=False) -> dict:
    """Audite um MP4 privado antes da entrega. Informe cortes em segundos, sem incluir zero
    e fim. Até dois atores por plano, planos a partir de 1. Marque caixas no início, fim e
    curvas da trajetória em segundos absolutos. pausas indica planos de repouso intencional.
    exigir_atores pede marcações em todos os planos de ação. Limite 60 s, 1800 quadros, Full HD.
    Siga liberar_final e inspecione os alertas visuais. Não faz reconhecimento de identidade."""
    path = f.recurso(video,('.mp4',))
    st = path.stat()
    if st.st_nlink!=1 or st.st_size>1024**3:
        raise ValueError('ANIME_ARQUIVO: até 1 GiB sem links.')
    with path.open('rb') as stream:
        if stream.read(12)[4:8]!=b'ftyp':
            raise ValueError('ANIME_MP4: cabeçalho inválido.')
    cap = cv.VideoCapture(str(path),cv.CAP_FFMPEG)
    try:
        w,h,n,fps = _metadata(cap)
        size = tuple(round(d*min(1.,320/max(w,h))) for d in (w,h))
        if min(size)<32:
            raise ValueError('ANIME_TELA: proporção de tela não suportada.')
        bounds = [0]+[round(t*fps) for t in cortes or []]+[n]
        if any(a>=b for a,b in zip(bounds,bounds[1:])):
            raise ValueError('ANIME_CORTES: use instantes crescentes separados, sem início e fim.')
        if any(p>=len(bounds) for p in pausas or []):
            raise ValueError('ANIME_PAUSA: plano inexistente.')
        by_shot = {}
        for actor in atores or []:
            items = by_shot.setdefault(actor.plano,[])
            if actor.plano>=len(bounds) or len(items)>=2 or any(
                    x.nome.casefold()==actor.nome.casefold() for x in items):
                raise ValueError('ANIME_ELENCO: até dois rótulos distintos por plano existente.')
            items.append(actor)
        refs,seen,plans = {},[],[]
        for j,(a,b) in enumerate(zip(bounds,bounds[1:]),1):
            plans.append(_shot(cap,j,a,b,(w,h),size,fps,by_shot.get(j,[]),refs,
                               j in (pausas or []),exigir_atores,seen))
        if cap.grab():
            raise ValueError('ANIME_DURACAO: há quadros além da duração declarada.')
    except cv.error as exc:
        raise ValueError('ANIME_LEITURA: erro ao analisar os quadros.') from exc
    finally:
        cap.release()
    counts = {s:sum(p['estado']==s for p in plans) for s in ('bloqueado','revisar','aprovado')}
    status = next(s for s in counts if counts[s])
    return dict(estado=status,liberar_final=status=='aprovado',planos=plans,resumo=counts,
                fps=round(fps,4),quadros=n,grade_px=list(size),
                planos_sem_caixas=[p['plano'] for p in plans if not p['atores']],
                camera_inconclusiva=[p['plano'] for p in plans if not p['camera_conclusiva']],
                limites='Triagem por diferenças visuais em vídeo de cadência constante. Câmera estimada '
                        'a cerca de 6 Hz por pontos do fundo ou das bordas sem caixas. Fundo e atividade '
                        'são medianas da área com mudança de luminância de pelo menos 16/255 após compensação. '
                        'Efeitos podem simular movimento. Caixas interpoladas com extremos fixos. '
                        'Paleta comparada à primeira amostra sem sobreposição importante do rótulo. '
                        'Não comprova identidade, anatomia ou contato. Juntas são fornecidas pelo cliente. '
                        'Exposições quase iguais têm diferença absoluta média abaixo de 2/255 em cinza. '
                        'Pausas dispensam alertas de movimento. Revise manualmente antes de publicar.')


@validate_call
def exportar_anime_revisado(projeto:f.Id, rascunho:f.Id,
                            atores:Annotated[list[AtorAuditado],Field(min_length=1,max_length=128)],
                            pausas:Annotated[list[Plano],Field(max_length=64)] | None=None,
                            validar_apenas:StrictBool=True, identidade_conferida:StrictBool=False)->dict:
    """Use o ID da tarefa exportar(rascunho=true) desta revisão. Numere também os cortes internos de dirigir_tecnica.
    Marque os dois atores quando houver dois em cena. Após conferir visualmente identidade,
    anatomia e contato, use identidade_conferida=true e validar_apenas=false para enfileirar."""
    import tarefas
    film,_=f.abrir(projeto)
    job=tarefas.consultar(rascunho)
    result=job.get('resultado') or {}
    seal=result.get('controle_visual',{}).get('assinatura')
    if (job.get('tipo')!='render' or job.get('estado')!='concluida' or job.get('rascunho') is not True
            or result.get('projeto')!=projeto or not seal or not result.get('fonte')):
        raise ValueError('ANIME_REVISAO: use a tarefa de rascunho concluída desta revisão.')
    starts,counts,_=film.tempos()
    from direcao_tecnica import momentos
    planos=[]
    for start,count,scene in zip(starts,counts,film.cenas):
        d=scene.plano.direcao if scene.plano else None
        internos=[0]
        if d and d.cortes:
            from math import ceil
            internos+=sorted({k for u in momentos(d)[1:] if
                0<(k:=ceil((u*scene.plano.duracao-scene.inicio)*film.fps/scene.velocidade-1e-8))<count})
        for j,k in enumerate(internos):
            planos.append((start+k,scene,j))
    if len(planos)>64 or any(a[0]>=b[0] for a,b in zip(planos,planos[1:])):
        raise ValueError('ANIME_CORTES: divida os cortes sobrepostos ou o lote acima de 64 planos.')
    if len(set(pausas or []))>=len(planos):
        raise ValueError('ANIME_PAUSA: preserve ao menos um plano de ação.')
    report=auditar_anime(result['fonte'],[t/film.fps for t,_,_ in planos[1:]],atores,pausas,True)
    if report['quadros']!=starts[-1]+counts[-1] or abs(report['fps']-film.fps)>.01:
        raise ValueError('ANIME_REVISAO: duração ou cadência divergente.')
    missing=[]
    for j,(_,scene,shot) in enumerate(planos,1):
        if j in (pausas or []):continue
        names={a.nome.casefold() for a in atores if a.plano==j}
        need=len(scene.personagens or [])
        if scene.plano and scene.plano.tipo=='anime':
            d=scene.plano.direcao
            # Face, hand and reaction inserts may show just one of the actors.
            if d and d.cortes and shot!=2:
                need=1
            else:
                need=max(need,min(2,sum(c.papel=='ator' for c in scene.plano.camadas)),
                         2 if d and d.adversario else 1)
        if len(names)<need:missing.append(j)
    ok=report['liberar_final'] and not missing and identidade_conferida
    out=dict(auditoria=report,elenco_incompleto=missing,identidade_conferida=identidade_conferida,
             liberar_final=ok,enfileirado=False)
    if ok and not validar_apenas:
        out.update(enfileirado=True,exportacao=tarefas.iniciar('render',dict(projeto=projeto,
                   assinatura_rascunho=seal,rascunho=False,corrigir=False,reutilizar=True)))
    return out
