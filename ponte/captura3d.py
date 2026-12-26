"""Captura calibrada e diagnóstico geométrico para animação, em metros e segundos."""
from __future__ import annotations

from itertools import combinations
import json
import math
import re

import numpy as np

import filme as f


LADOS = ('l','r')
MEMBROS = ('shoulder','elbow','wrist','hip','knee','ankle','toe')
JUNTAS = ('pelvis','chest','neck','head','nose')+tuple(j+'_'+s for s in LADOS for j in MEMBROS)
_COCO = ('nose','neck','shoulder_r','elbow_r','wrist_r','shoulder_l','elbow_l','wrist_l',
         'hip_r','knee_r','ankle_r','hip_l','knee_l','ankle_l','eye_r','eye_l','ear_r','ear_l')
_OSSOS = tuple((s+'_'+lado,t+'_'+lado) for lado in LADOS
               for s,t in (('shoulder','elbow'),('elbow','wrist'),('hip','knee'),('knee','ankle')))
_MAX_JSON = 16*1024**2


def _numero(x,lo,hi):
    return isinstance(x,(int,float,np.integer,np.floating)) and not isinstance(x,bool) and lo<=x<=hi


def _objeto(itens):
    doc = dict(itens)
    if len(doc)!=len(itens):
        raise ValueError('Chave repetida no esqueleto.')
    return doc


def _constante(valor):
    raise ValueError('Use apenas valores finitos.')


def validar(dados:dict) -> dict:
    """Guarda as juntas auxiliares do rig, conferindo os nomes e os três eixos."""
    if not isinstance(dados,dict) or not _numero(dados.get('fps'),1,120):
        raise ValueError('Informe fps de 1 a 120.')
    fps = float(dados['fps'])
    frames = dados.get('quadros')
    if not isinstance(frames,(list,tuple)) or not 1<=len(frames)<=3600 or len(frames)/fps>120:
        raise ValueError('Use 1 a 3600 quadros em até 120 segundos.')
    if not isinstance(frames[0],(list,tuple)) or len(frames[0]) not in (1,2):
        raise ValueError('Esperado um ou dois atores por quadro.')
    n = len(frames[0])
    saida = []
    for i,quadro in enumerate(frames):
        if not isinstance(quadro,(list,tuple)) or len(quadro)!=n:
            raise ValueError('Mantenha a quantidade e a ordem dos atores.')
        grupo = []
        for j,ator in enumerate(quadro):
            if not isinstance(ator,dict) or not set(JUNTAS)<=ator.keys() or len(ator)>96:
                raise ValueError(f'Confira as articulações do ator {j} no quadro {i}.')
            novo = {}
            for nome,p in ator.items():
                if (not isinstance(nome,str) or not re.fullmatch(r'[A-Za-z][A-Za-z_0-9.-]{0,63}',nome)
                        or not isinstance(p,(list,tuple,np.ndarray)) or len(p)!=3
                        or any(not _numero(v,-1000,1000) for v in p)):
                    raise ValueError(f'Articulação inválida no ator {j}, quadro {i}. Use [x,y,z] em metros.')
                novo[nome] = list(map(float,p))
            grupo.append(novo)
        saida.append(grupo)
    eventos = dados.get('eventos',[])
    if not isinstance(eventos,list) or len(eventos)>256:
        raise ValueError('Use até 256 eventos.')
    for evento in eventos:
        if (not isinstance(evento,dict) or type(evento.get('ator')) is not int or not 0<=evento['ator']<n
                or not _numero(evento.get('segundo'),0,len(frames)/fps)):
            raise ValueError('Eventos exigem segundo no filme e ator numerado a partir de zero.')
    try:
        if len(json.dumps(eventos,allow_nan=False))>256*1024:
            raise ValueError
    except (TypeError,ValueError,RecursionError,OverflowError) as exc:
        raise ValueError('Eventos inválidos ou acima de 256 KiB.') from exc
    return dict(fps=fps,quadros=saida,eventos=sorted(eventos,key=lambda e:e['segundo']))


def importar(arquivo:str) -> dict:
    caminho = f.recurso(arquivo,('.json',))
    with caminho.open('rb') as stream:
        bruto = stream.read(_MAX_JSON+1)
    if (len(bruto)>_MAX_JSON or bruto.count(b'[')+bruto.count(b'{')>350000 or
            bruto.count(b',')>1100000):
        raise ValueError('Esqueleto acima de 16 MiB ou estrutura excessiva.')
    try:
        doc = json.loads(bruto.decode('utf-8-sig'),object_pairs_hook=_objeto,parse_constant=_constante)
    except (ValueError,RecursionError) as exc:
        raise ValueError('JSON de captura inválido.') from exc
    return validar(doc)


def _matrizes(projecoes,n):
    try:
        p = np.asarray(projecoes)
    except (ValueError,TypeError) as exc:
        raise ValueError('Use uma matriz 3 × 4 por câmera.') from exc
    if p.shape!=(n,3,4) or p.dtype.kind not in 'iuf' or not np.isfinite(p).all():
        raise ValueError('Para cada fonte, informe uma projeção 3 × 4 numérica e finita.')
    p = p.astype(np.float64)
    norma = np.max(np.abs(p),axis=(1,2))
    if np.any(norma==0):
        raise ValueError('Projeção degenerada.')
    p /= norma[:,None,None]
    if np.any(np.linalg.matrix_rank(p)<3):
        raise ValueError('Projeção sem três linhas independentes.')
    # Perspectiva ou ortográfica. A mesma câmera multiplicada por -1 continua idêntica.
    centros = np.linalg.svd(p,full_matrices=True)[2][:,-1,:]
    if np.linalg.matrix_rank(centros,tol=1e-8)<2:
        raise ValueError('As câmeras precisam ter centros de projeção diferentes.')
    return p


def _resolver(a,pesos):
    """Mínimos quadrados ponderados nas equações (P0 - u P2) X = 0, idem v."""
    norma = np.linalg.norm(a[:,:,:,:3],axis=-1,keepdims=True)
    an = a/np.maximum(norma,1e-14)*np.sqrt(pesos)[:,:,None,None]
    m = an.reshape(len(a),-1,4)
    h = m.transpose(0,2,1)@m
    valores,vetores = np.linalg.eigh(h[:,:3,:3])
    valido = valores[:,0]>1e-6*np.maximum(1.,valores[:,2])
    rhs = -h[:,:3,3:4]
    aux = (vetores.transpose(0,2,1)@rhs)/np.maximum(1e-12,valores[:,:,None])
    return (vetores@aux)[:,:,0],valido


def _projetar(x,p,uv):
    q = np.einsum('vij,nj->nvi',p[:,:,:3],x)+p[None,:,:,3]
    z = q[:,:,2]
    bom = np.abs(z)>1e-11
    z = np.where(bom,z,1.)
    erro = np.linalg.norm(q[:,:,:2]/z[:,:,None]-uv,axis=-1)
    return np.where(bom,erro,np.inf),z


def _lote(obs,p,limite,conf_min):
    """Consenso multivista por pares. A confiança desempata soluções de igual suporte."""
    uv,conf = obs[:,:,:2],obs[:,:,2]
    ativo = (conf>=conf_min)&(conf>0)
    a = p[None,:,:2,:]-uv[:,:,:,None]*p[None,:,2:3,:]
    n,nv = conf.shape
    melhor = np.full(n,-np.inf)
    consenso = np.zeros_like(ativo)
    for i,j in combinations(range(nv),2):
        idx = np.flatnonzero(ativo[:,i]&ativo[:,j])
        if not len(idx):
            continue
        par = [i,j]
        x,ok = _resolver(a[idx][:,par],conf[idx][:,par])
        erros,_ = _projetar(x,p,uv[idx])
        dentro = (erros<=limite)&ativo[idx]
        total = dentro.sum(axis=1)
        residual = np.minimum(erros/limite,1.)
        qualidade = total+np.sum(dentro*(.6*conf[idx]+.4*(1-residual)),axis=1)/nv
        usar = ok&(total>=2)&(qualidade>melhor[idx])
        melhores = idx[usar]
        consenso[melhores] = dentro[usar]
        melhor[melhores] = qualidade[usar]
    x,ok = _resolver(a,conf*consenso)
    erros,z = _projetar(x,p,uv)
    dentro = consenso&(erros<=limite)
    ok &= (dentro.sum(axis=1)>=2)&np.all(np.abs(x)<1000,axis=1)
    # Sensibilidade em metros para uma perturbação de um pixel. Um resíduo baixo
    # sozinho não garante profundidade observável em vistas quase paralelas.
    jac = a[:,:,:,:3]/z[:,:,None,None]
    jac *= np.sqrt(conf*dentro)[:,:,None,None]
    jac = jac.reshape(n,-1,3)
    menor = np.linalg.svd(jac,compute_uv=False)[:,-1]
    incerteza = 1/np.maximum(menor,1e-12)
    ok &= incerteza<=.4
    x[~ok] = np.nan
    incerteza[~ok] = np.nan
    dentro &= ok[:,None]
    return x,np.where(dentro,erros,np.nan),incerteza,ativo&~dentro


def _norma(v):
    return np.linalg.norm(v,axis=-1)


def _unitario(v,alternativa):
    n = _norma(v)[...,None]
    return np.where(n>1e-6,v/np.maximum(n,1e-8),alternativa)


def _completar(serie,lacuna,ator,nome):
    validos = np.isfinite(serie[:,0])
    faltam = np.flatnonzero(~validos)
    if not len(faltam):
        return 0
    indices = np.flatnonzero(validos)
    for trecho in np.split(faltam,np.flatnonzero(np.diff(faltam)>1)+1):
        if len(trecho)>lacuna or not len(indices):
            raise ValueError(f'Ator {ator}, {nome}, quadro {int(trecho[0])}: faltam {len(trecho)} leituras 3D. Confira sincronização, oclusão, câmeras e confiança.')
    for j in range(3):
        serie[faltam,j] = np.interp(faltam,indices,serie[indices,j])
    return len(faltam)


def _corpo(pontos,lacuna,ator):
    """Reconstrói o rig. Os comprimentos de referência são individuais."""
    p = {nome:pontos[:,i].copy() for i,nome in enumerate(_COCO)}
    preenchidos = 0
    # Ombros e quadris primeiro. Um pulso não deve arrastar um ombro bem observado.
    for nome in _COCO[2:14]:
        preenchidos += _completar(p[nome],lacuna,ator,nome)
    p['pelvis'] = (p['hip_r']+p['hip_l'])*.5
    ombros = (p['shoulder_r']+p['shoulder_l'])*.5
    ausente = ~np.isfinite(p['neck'][:,0])
    p['neck'][ausente] = ombros[ausente]
    p['chest'] = .71*p['neck']+.29*p['pelvis']
    eixo = _unitario(p['neck']-p['pelvis'],[0.,1.,0.])
    largura = p['shoulder_l']-p['shoulder_r']+p['hip_l']-p['hip_r']
    frente = _unitario(np.cross(largura,eixo),[0.,0.,1.])
    ajustados = 0
    maxima = 0.
    for a,b in _OSSOS:
        delta = p[b]-p[a]
        comprimentos = _norma(delta)
        alvo = float(np.median(comprimentos))
        if alvo<.015 or alvo>2. or np.any(comprimentos<1e-5):
            raise ValueError(f'Escala ou segmento inválido em {a} e {b} do ator {ator}. Confira metros e correspondências.')
        # Uma medida incompatível com o próprio ator é uma oclusão provável.
        ruins = (comprimentos<.53*alvo)|(comprimentos>1.55*alvo)
        if ruins.any():
            p[b][ruins] = np.nan
            preenchidos += _completar(p[b],lacuna,ator,b)
            delta = p[b]-p[a]
            comprimentos = _norma(delta)
        correcoes = np.clip(comprimentos,.94*alvo,1.06*alvo)-comprimentos
        maxima = max(maxima,float(np.abs(correcoes).max()))
        ajustados += int(np.count_nonzero(correcoes))
        p[b] += correcoes[:,None]*_unitario(delta,[0.,-1.,0.])
    # COCO18 não fornece o centro da cabeça nem a ponta dos pés.
    escala = np.clip(np.median(_norma(p['neck']-p['pelvis']))/.52,.35,1.75)
    orelhas = (p['ear_l']+p['ear_r'])*.5
    olhos = (p['eye_l']+p['eye_r'])*.5
    cabeca = np.where(np.isfinite(orelhas),orelhas,olhos-.075*escala*frente)
    nariz = p['nose']
    cabeca = np.where(np.isfinite(cabeca),cabeca,nariz-.095*escala*frente+eixo*.018*escala)
    p['head'] = np.where(np.isfinite(cabeca),cabeca,p['neck']+.185*escala*eixo)
    sem_nariz = ~np.isfinite(nariz[:,0])
    p['nose'] = np.where(np.isfinite(nariz),nariz,p['head']+.095*escala*frente-eixo*.018*escala)
    horizontal = _unitario(frente*[1,0,1],[0.,0.,1.])
    for lado in LADOS:
        ponta = p['ankle_'+lado]+escala*(.17*horizontal-[0.,.08,0.])
        ponta[:,1] = np.maximum(0.,ponta[:,1])
        p['toe_'+lado] = ponta
    rel = dict(ator=ator,pontos_preenchidos=preenchidos,pescocos_estimados=int(ausente.sum()),
               narizes_estimados=int(sem_nariz.sum()),segmentos_ajustados=ajustados,
               ajuste_max_m=round(maxima,5))
    return np.stack([p[k] for k in JUNTAS],axis=1),rel


def _p95(a):
    a = np.asarray(a)
    a = a[np.isfinite(a)]
    return round(float(np.percentile(a,95)),5) if a.size else None


def triangular(poses:list[str],projecoes:list[list[list[float]]],erro_max_px:float=6.,
               lacuna:int=3,confianca_min:float=.3,cancel=lambda:False,progress=lambda v,m:None)->dict:
    """Associa pelo índice do ator. Exige fontes sincronizadas e projeções em pixels."""
    import coreografia
    if not 2<=len(poses)<=8 or len(set(poses))!=len(poses):
        raise ValueError('Informe 2 a 8 capturas distintas, na ordem das câmeras.')
    if (not _numero(erro_max_px,.1,100) or not _numero(confianca_min,0,1)
            or type(lacuna) is not int or not 0<=lacuna<=12):
        raise ValueError('Erro de 0,1 a 100 px, confiança de 0 a 1 e lacuna de 0 a 12 quadros.')
    p = _matrizes(projecoes,len(poses))
    fontes = []
    for arquivo in poses:
        if cancel():
            raise InterruptedError()
        w,h,taxa,pontos = coreografia.ler(arquivo)
        if fontes and (abs(fps-taxa)>1e-6 or pontos.shape!=fontes[0].shape):
            raise ValueError('Sincronize fps, quantidade de quadros e ordem dos atores antes de triangular.')
        fps = taxa
        pontos[:,:,:,:2] *= (w,h)
        fontes.append(pontos)
    n,atores = fontes[0].shape[:2]
    obs = np.stack(fontes,axis=-2).reshape(-1,len(poses),3)
    lotes = []
    for i in range(0,len(obs),1024):
        if cancel():
            raise InterruptedError()
        progress(.05+.85*i/len(obs),'Triangulando articulações por consenso entre câmeras')
        lotes.append(_lote(obs[i:i+1024],p,erro_max_px,confianca_min))
    xyz,erros,incertezas,rejeitadas = [np.concatenate(x) for x in zip(*lotes)]
    xyz = xyz.reshape(n,atores,18,3)
    erros = erros.reshape(n,atores,18,-1)
    incertezas = incertezas.reshape(n,atores,18)
    relatorios,corpos = [],[]
    progress(.92,'Verificando segmentos e pontos ocultos')
    for i in range(atores):
        if cancel():
            raise InterruptedError()
        corpo,rel = _corpo(xyz[:,i],lacuna,i)
        rel.update(cobertura=round(float(np.isfinite(xyz[:,i,:,0]).mean()),5),
                   reprojecao_p95_px=_p95(erros[:,i]),sensibilidade_p95_m_por_px=_p95(incertezas[:,i]))
        corpos.append(corpo)
        relatorios.append(rel)
    frames = np.round(np.stack(corpos,axis=1),6).tolist()
    avisos = ['Centro da cabeça, peito, pelve e pontas dos pés são estimados. O COCO18 não mede a orientação dos pés.',
              'Reprojeção antes das correções. A sensibilidade linear a 1 pixel não inclui erro de calibração ou sincronismo.']
    if any(r['pontos_preenchidos'] for r in relatorios):
        avisos.append('Lacunas curtas interpoladas. Nas bordas foi mantida a observação mais próxima.')
    if any(r['sensibilidade_p95_m_por_px']>.08 for r in relatorios):
        avisos.append('Baixa precisão de profundidade. Aumente a separação angular das câmeras.')
    captura = dict(cameras=len(poses),atores=relatorios,reprojecao_p95_px=_p95(erros),
                   observacoes_rejeitadas=int(rejeitadas.sum()),avisos=avisos)
    return dict(fps=float(fps),quadros=[[dict(zip(JUNTAS,ator)) for ator in q] for q in frames],
                eventos=[],captura=captura)


def _pessoa(quadros,ator):
    return {nome:np.asarray([frame[ator][nome] for frame in quadros],np.float64) for nome in JUNTAS}


def _escala(p):
    pernas = [_norma(p['hip_'+s]-p['knee_'+s])+_norma(p['knee_'+s]-p['ankle_'+s])
              for s in LADOS]
    return float(np.clip(np.median(pernas)/.88,.3,2.))


def _duracao_max(mask,fps):
    pontas = np.flatnonzero(np.diff(np.r_[0,mask,0]))
    return round(float(np.max(pontas[1::2]-pontas[::2],initial=0))/fps,4)


def _apoio(p,escala,fps):
    pes,contatos,centros = {},[],[]
    for s in LADOS:
        pe,tornozelo = p['toe_'+s],p['ankle_'+s]
        altura = np.minimum(pe[:,1],tornozelo[:,1]-.075*escala)
        vertical = np.gradient(altura)*fps if len(pe)>1 else np.zeros(len(pe))
        apoio = (altura<=.052*escala)&(np.abs(vertical)<.62*escala)
        contatos.append(apoio)
        centros.append(((pe+tornozelo)*.5)[:,[0,2]])
        # Desconta pivôs em que o calcanhar ou a ponta permanece imóvel.
        dist = np.minimum(*[_norma(np.diff(v[:,[0,2]],axis=0)) for v in (pe,tornozelo)])
        duplo = apoio[1:]&apoio[:-1]
        desliza = duplo&(dist*fps>.10*escala)
        pes[s] = dict(quadros_apoio=int(apoio.sum()),apoio_pct=round(100*float(apoio.mean()),2),
                     deslizamento_m=round(float(dist[desliza].sum()),5),
                     quadros_deslizamento=int(desliza.sum()),
                     maior_deslizamento_s=_duracao_max(desliza,fps),
                     velocidade_apoio_p95_m_s=_p95(dist[duplo]*fps),
                     penetracao_max_m=round(max(0.,-float(min(pe[:,1].min(),tornozelo[:,1].min()))),5))
    esquerdo,direito = contatos
    nenhum = ~esquerdo&~direito
    a,b = centros
    base = b-a
    centro = p['pelvis'][:,[0,2]]
    t = ((centro-a)*base).sum(axis=1)/np.maximum((base*base).sum(axis=1),1e-9)
    t = np.where(~esquerdo,1.,np.where(~direito,0.,np.clip(t,0.,1.)))
    afastamento = _norma(centro-(a+base*t[:,None]))
    return dict(pes=pes,sem_apoio_s=round(float(nenhum.sum())/fps,4),
                maior_voo_s=_duracao_max(nenhum,fps),quadros_apoio_duplo=int((esquerdo&direito).sum()),
                distancia_pelve_ao_apoio_p95_m=_p95(afastamento[~nenhum]))


def _ossos(p):
    medidas,invalidos = {},[]
    for a,b in _OSSOS:
        comp = _norma(p[a]-p[b])
        alvo = float(np.median(comp))
        medidas[a+'-'+b] = dict(comprimento_mediano_m=round(alvo,5),
               variacao_p95_pct=_p95(100*np.abs(comp-alvo)/alvo) if alvo>1e-5 else None)
        if alvo<.015 or alvo>2 or np.any(comp<1e-5):
            invalidos.append(a+'-'+b)
    flexao = {}
    for lado in LADOS:
        coxa = p['hip_'+lado]-p['knee_'+lado]
        perna = p['ankle_'+lado]-p['knee_'+lado]
        modulo = _norma(coxa)*_norma(perna)
        bons = modulo>1e-9
        if bons.any():
            cos = (coxa*perna).sum(axis=1)[bons]/modulo[bons]
            graus = np.degrees(np.arccos(np.clip(-cos,-1,1)))
            flexao[lado] = [round(float(x),2) for x in np.percentile(graus,[5,95])]
        else:
            flexao[lado] = None
    return dict(segmentos=medidas,segmentos_invalidos=invalidos,flexao_joelho_p05_p95_graus=flexao)


def _local(p):
    # Remove translação e giro horizontal antes de comparar duas poses do mesmo ator.
    eixo = (p['hip_l']-p['hip_r'])*[1,0,1]
    lado = _unitario(eixo,[1,0,0])
    frente = np.cross(lado,[0.,1.,0.])
    juntas = [m+'_'+s for m in ('elbow','wrist','knee','ankle','shoulder') for s in LADOS]
    d = np.stack([p[j]-p['pelvis'] for j in juntas+['head','chest']],axis=1)
    return np.stack([(d*lado[:,None]).sum(axis=2),d[:,:,1],(d*frente[:,None]).sum(axis=2)],axis=2)


def _postura(p,fps,escala,eventos):
    locais = _local(p)
    n = len(locais)
    estavel = np.ones(n,bool)
    indices = []
    for e in eventos:
        if e.get('tipo') in ('corte','camera','transicao'):
            continue
        instante = e.get('impacto')
        if not _numero(instante,0,n/fps):
            instante = e['segundo']
        i = min(n-1,round(instante*fps))
        margem = max(1,round(.085*fps))
        estavel[max(0,i-margem):i+margem+1] = False
        indices.append(i)
    repouso = np.median(locais,axis=0)
    amplitude = np.sqrt(np.mean(_norma(locais-repouso)**2,axis=1))
    conjunto = np.stack([p[j] for j in JUNTAS],axis=1)
    delta = _norma(np.diff(conjunto,axis=0))
    # Afastamento da interpolação linear entre vizinhos. Pode indicar também
    # uma aceleração intencional. Impactos marcados ficam fora da estatística.
    residuo = .5*_norma(np.diff(conjunto,n=2,axis=0))[estavel[1:-1]]
    parados = delta.max(axis=1)<.00025
    movimentos = []
    for i in indices:
        viz = np.clip([i-round(.08*fps),i,i+round(.08*fps)],0,n-1)
        movimentos.append(locais[viz])
    repetidos = []
    for j,amostra in enumerate(movimentos):
        if j==0:
            continue
        diferencas = np.sqrt(np.mean((np.asarray(movimentos[:j])-amostra)**2,axis=(1,2,3))*3)
        k = int(np.argmin(diferencas))
        if diferencas[k]<.045*escala:
            repetidos.append(dict(segundo=round(indices[j]/fps,4),anterior_s=round(indices[k]/fps,4),
                                  distancia_rms_m=round(float(diferencas[k]),5)))
    return dict(variacao_pose_p95_m=_p95(amplitude),oscilacao_fora_impactos_p95_mm=_p95(1000*residuo),
                amplitude_vertical_pelve_m=round(float(np.ptp(p['pelvis'][:,1])),5),
                velocidade_articular_p95_m_s=_p95(delta*fps),
                quadros_repetidos=int(parados.sum()),maior_pausa_s=_duracao_max(parados,fps),
                impactos_analisados=len(indices),impactos_semelhantes=len(repetidos),
                exemplos_impactos_semelhantes=repetidos[:8])


def _colisao(p,outro,escala,escala2,fps):
    if outro is None:
        return dict(quadros_sobreposicao_tronco=0,distancia_min_troncos_m=None,maior_sobreposicao_s=0.)
    # Volumes de referência ao longo do tronco. Mãos e pés são separados dos
    # troncos para que um toque de punho não conte como corpos atravessados.
    def tronco(d):
        return np.stack([d['pelvis']+k*(d['chest']-d['pelvis']) for k in (0.,.25,.5,.75,1.)],axis=1)
    a,b = tronco(p),tronco(outro)
    dist = _norma(a[:,:,None]-b[:,None]).min(axis=(1,2))
    cruzados = dist<.125*(escala+escala2)
    alvos = np.concatenate((b,outro['head'][:,None]),axis=1)
    extremidades = np.stack([p[m+'_'+s] for m in ('wrist','ankle') for s in LADOS],axis=1)
    alcances = _norma(extremidades[:,:,None]-alvos[:,None]).min(axis=(1,2))
    return dict(quadros_sobreposicao_tronco=int(cruzados.sum()),distancia_min_troncos_m=round(float(dist.min()),5),
                maior_sobreposicao_s=_duracao_max(cruzados,fps),
                menor_distancia_extremidade_ao_outro_m=round(float(alcances.min()),5))


def avaliar(dados:dict) -> dict:
    """Métricas de animação. Os indicadores não avaliam lesões, equilíbrio clínico ou técnica esportiva."""
    doc = validar(dados)
    fps,frames,eventos = doc['fps'],doc['quadros'],doc['eventos']
    pessoas = [_pessoa(frames,i) for i in range(len(frames[0]))]
    escalas = [_escala(p) for p in pessoas]
    atores,avisos = [],[]
    for i,(p,escala) in enumerate(zip(pessoas,escalas)):
        outro = pessoas[1-i] if len(pessoas)==2 else None
        apoio = _apoio(p,escala,fps)
        ossos = _ossos(p)
        postura = _postura(p,fps,escala,[e for e in eventos if e['ator']==i])
        colisao = _colisao(p,outro,escala,escalas[-1-i],fps)
        alertas = []
        if ossos['segmentos_invalidos']:
            alertas.append('Confira juntas coincidentes e a escala em metros.')
        if any((x['variacao_p95_pct'] or 0)>8 for x in ossos['segmentos'].values()):
            alertas.append('Comprimentos instáveis. Revise as oclusões e a calibração.')
        if max(x['maior_deslizamento_s'] for x in apoio['pes'].values())>.18:
            alertas.append('Revise os contatos dos pés. Fixe o apoio se o deslizamento for involuntário.')
        if any(x['penetracao_max_m']>.025*escala for x in apoio['pes'].values()):
            alertas.append('Há pés abaixo do chão. Confira a origem do eixo Y.')
        if colisao['maior_sobreposicao_s']>.08:
            alertas.append('Revise a sobreposição dos troncos em mais de um ângulo.')
        if postura['impactos_semelhantes']:
            alertas.append('Compare antecipação e recuperação nas poses de impacto semelhantes.')
        atores.append(dict(ator=i,**apoio,**ossos,**postura,**colisao,avisos=alertas))
    if isinstance(dados.get('captura'),dict):
        avisos.append('As pontas dos pés da triangulação são estimadas. Revise o apoio na referência.')
    return dict(fps=fps,quadros=len(frames),duracao=round(len(frames)/fps,5),atores=atores,avisos=avisos,
                leitura='Indicadores geométricos de animação. Apoio e colisão são aproximações, sem medição de forças. '
                        'A oscilação depende do fps e inclui acelerações reais. Poses repetidas podem ser deliberadas.')
