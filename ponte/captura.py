"""Captura corporal 2D local. OpenPose COCO18 é a ordem canônica em todos os quadros."""
from __future__ import annotations

import itertools
import json
import math
import os
from pathlib import Path
import subprocess
import threading

import cv2
import numpy as np

import filme as f


_MODELOS = ('yolox_l.onnx','dw-ll_ucoco_384.onnx')
_BODY25 = (0,1,2,3,4,5,6,7,9,10,11,12,13,14,15,16,17,18)
_COCO17 = (0,0,6,8,10,5,7,9,12,14,16,11,13,15,2,1,4,3)
_MAX_JSON = 16*1024**2
_MAX_QUADROS = 1800
_TRAVA = threading.Lock()


def _arquivos():
    raiz = Path(os.getenv('TRAVESSIA_MODELS') or f.BASE/'modelos').resolve()/'dwpose'
    return [raiz/nome for nome in _MODELOS]


def _valido(arq):
    return (arq.is_file() and arq.resolve()==arq and 0<arq.stat().st_size<=512*1024**2)


def diagnostico() -> dict:
    """Verificação de presença, sem iniciar sessões pesadas ou buscar pesos."""
    modelos = {p.name:_valido(p) for p in _arquivos()}
    try:
        import onnxruntime as ort
        runtime = 'CPUExecutionProvider' in ort.get_available_providers()
    except (ImportError,OSError,RuntimeError):
        runtime = False
    return dict(disponivel=runtime and all(modelos.values()),modelos=modelos,runtime=runtime,
                importar_openpose=True,pasta='modelos/dwpose',atores_max=2,quadros_max=_MAX_QUADROS,
                observacao='A presença não confirma a compatibilidade. A extração valida as entradas e saídas ONNX.')


def _numero(v,lo,hi,nome):
    if type(v) not in (float,int) or not lo<=v<=hi:
        raise ValueError(f'{nome} deve ficar entre {lo} e {hi}.')
    return v


def _inteiro(v,lo,hi,nome):
    if type(v) is not int:
        raise ValueError(f'{nome} deve ser inteiro.')
    return _numero(v,lo,hi,nome)


def _pontos(dados,canonico=False):
    if not isinstance(dados,list) or len(dados) not in ((18,) if canonico else (54,75)):
        raise ValueError('Esperados 18 pontos normalizados ou 54/75 números em pose_keypoints_2d.')
    if canonico:
        if any(not isinstance(p,list) or len(p)!=3 for p in dados):
            raise ValueError('Cada ponto exige x, y e confiança.')
        dados = list(itertools.chain.from_iterable(dados))
    for i,n in enumerate(dados):
        _numero(n,0,1 if canonico or i%3==2 else 32768,'Coordenada ou confiança')
    pts = np.array(dados,dtype=np.float64).reshape(-1,3)
    pts[pts[:,2]==0] = 0.
    return pts if len(pts)==18 else pts[list(_BODY25)]


def _pessoa(obj):
    if not isinstance(obj,dict):
        raise ValueError('Pessoa OpenPose inválida.')
    identidade = obj.get('person_id')
    if isinstance(identidade,list):
        identidade = identidade[0] if len(identidade)==1 else None
    if type(identidade) is not int or identidade<0:
        identidade = None
    return _pontos(obj.get('pose_keypoints_2d')),identidade


def _centro(p):
    # A oscilação das mãos não deve deslocar a identidade do tronco.
    torso = p[[1,2,5,8,11]]
    bons = torso[torso[:,2]>=.15]
    if not len(bons):
        bons = p[p[:,2]>0]
    return np.average(bons[:,:2],weights=bons[:,2],axis=0)


class _Trilha:
    def __init__(self):
        self.centro = None
        self.pontos = None
        self.id = None
        self.tempo = -1
        self.vel = np.zeros(2)

    def custo(self,p,ident,t,fps):
        if self.centro is None:
            return .19
        if self.id is not None and ident is not None:
            return -1. if self.id==ident else math.inf
        dt = t-self.tempo
        centro = _centro(p)
        previsto = self.centro+self.vel*min(dt,max(2,round(.35*fps)))
        desloc = np.linalg.norm(centro-previsto)
        if desloc>min(.44,.25+.035*dt+1/fps):
            return math.inf
        comuns = (p[:,2]>.2)&(self.pontos[:,2]>.2)
        if not comuns.any():
            return desloc+.025
        diff = p[comuns,:2]-centro-(self.pontos[comuns,:2]-self.centro)
        return desloc+.58*np.median(np.linalg.norm(diff,axis=1))

    def seguir(self,p,ident,t,fps):
        centro = _centro(p)
        if self.centro is not None:
            dt = t-self.tempo
            nova = (centro-self.centro)/dt
            self.vel = .76*nova+.24*self.vel if dt<=max(2,.4*fps) else np.zeros(2)
        self.centro,self.pontos,self.tempo = centro,p,t
        if ident is not None:
            self.id = ident


def _rastrear(leituras,n,fps,selecionar=None):
    """Associação conjunta das duas pessoas. Mantém uma vaga vazia durante a oclusão."""
    trilhas = [_Trilha() for _ in range(n)]
    dados = np.zeros((len(leituras),n,18,3),dtype=np.float64)
    ambiguos = 0
    for t,lista in enumerate(leituras):
        det = [(p,k) for p,k in lista if np.any(p[:,2]>0)]
        if not det:
            continue
        det.sort(key=lambda a:_centro(a[0])[0])
        if len(det)>1 and det[0][1]==det[1][1]:
            det = [(p,None) for p,_ in det]
        candidatos = []
        for escolha in itertools.product(range(-1,len(det)),repeat=n):
            usados = [j for j in escolha if j>=0]
            if len(set(usados))!=len(usados):
                continue
            custo = .37*(len(det)-len(usados))
            for tr,i in zip(trilhas,escolha):
                if i>=0:
                    custo += tr.custo(*det[i],t,fps)
            candidatos.append((custo,escolha))
        # Duas trilhas ainda vazias começam da esquerda para a direita.
        candidatos.sort(key=lambda r:(r[0],tuple(3 if j<0 else j for j in r[1])))
        custo,melhor = candidatos[0]
        if n==2 and all(tr.centro is not None for tr in trilhas):
            alternativas = [es for c,es in candidatos[1:] if c-custo<.008]
            if alternativas:
                ambiguos += 1
                melhor = tuple(j if all(es[i]==j for es in alternativas) else -1
                               for i,j in enumerate(melhor))
        for i,j in enumerate(melhor):
            if j>=0:
                trilhas[i].seguir(*det[j],t,fps)
                dados[t,i] = det[j][0]
                if selecionar is not None:selecionar(t,i,det[j][0])
    # Filtro temporal simétrico apenas onde há três leituras consecutivas.
    # Limita a correção a 0,65% por eixo. Não cria pontos invisíveis nem desloca o tempo.
    if len(dados)>=3:
        antes,meio,depois = dados[:-2],dados[1:-1],dados[2:]
        visivel = np.minimum(np.minimum(antes[...,2],depois[...,2]),meio[...,2])>0
        correcao = (.5*(antes[...,:2]+depois[...,:2])-meio[...,:2])*(.5-.22*meio[...,2:3])
        meio[...,:2] += np.where(visivel[...,None],np.clip(correcao,-.0065,.0065),0.)
    return dados,ambiguos


def _salvar(dados,fps,w,h,avisos):
    if not (16<=w<=8192 and 16<=h<=8192 and .2<=w/h<=5):
        raise ValueError('Use dimensões de 16 a 8192 pixels por lado e proporção de 1:5 a 5:1.')
    if len(dados)/fps>120:
        raise ValueError('Use uma sequência de até 120 segundos.')
    dados = np.round(dados,6)
    if not np.isfinite(dados).all() or np.any(dados<0) or np.any(dados>1):
        raise ValueError('Coordenadas e confiança devem estar entre zero e um.')
    dados[dados[...,2]==0] = 0.
    confianca = dados[...,2]
    visivel = confianca>0
    if not visivel.any():
        raise ValueError('Nenhum ponto corporal utilizável. Revise o enquadramento e as detecções.')
    cobertura = [round(float(v.mean()),4) for v in visivel.transpose(1,0,2)]
    if min(cobertura)<.6:
        avisos.append('Menos de 60% dos pontos visíveis em pelo menos um ator. Confira oclusões e saídas de quadro.')
    doc = dict(versao=1,fps=float(fps),largura=w,altura=h,quadros=dados.tolist())
    arq = f.pasta('gerados')/('captura-'+f.uid()+'.json')
    conteudo = json.dumps(doc,separators=(',',':'),allow_nan=False).encode()
    with arq.open('xb') as saida:
        try:
            saida.write(conteudo)
            saida.flush()
        except OSError:
            saida.close()
            arq.unlink(missing_ok=True)
            raise
    return dict(fonte='gerados/'+arq.name,fps=float(fps),largura=w,altura=h,
                quadros=len(dados),atores=dados.shape[1],duracao=round(len(dados)/fps,6),
                confianca_media=round(float(confianca[visivel].mean()),4),cobertura=cobertura,avisos=avisos)


def _objeto(itens):
    d = dict(itens)
    if len(d)!=len(itens):
        raise ValueError('Campo JSON repetido.')
    return d


def importar(arquivo:str) -> dict:
    """Converte um quadro, sequência OpenPose ou captura v1. Não abre arquivos citados no JSON."""
    caminho = f.recurso(arquivo,('.json',))
    with caminho.open('rb') as src:
        bruto = src.read(_MAX_JSON+1)
    if len(bruto)>_MAX_JSON or bruto.count(b'[')+bruto.count(b'{')>150000 or bruto.count(b',')>1500000:
        raise ValueError('JSON acima de 16 MiB ou estrutura excessivamente grande.')
    try:
        doc = json.loads(bruto.decode('utf-8-sig'),object_pairs_hook=_objeto)
    except (RecursionError,ValueError) as exc:
        raise ValueError('JSON UTF-8 inválido.') from exc
    if isinstance(doc,list):
        doc = dict(frames=doc)
    if not isinstance(doc,dict):
        raise ValueError('Esperado objeto ou lista OpenPose.')
    avisos = []
    canonico = 'versao' in doc
    frames = doc.get('quadros',doc.get('frames',[doc]))
    if not isinstance(frames,list) or not 1<=len(frames)<=_MAX_QUADROS:
        raise ValueError('Envie de 1 a 1800 quadros.')
    fps = _numero(doc.get('fps',24),1,120 if canonico else 60,'fps')
    if 'fps' not in doc:
        avisos.append('Taxa ausente. Foram usados 24 fps.')
    if canonico:
        _inteiro(doc['versao'],1,1,'versao')
        w = _inteiro(doc.get('largura'),1,32768,'largura')
        h = _inteiro(doc.get('altura'),1,32768,'altura')
        if not isinstance(frames[0],list) or len(frames[0]) not in (1,2):
            raise ValueError('Cada quadro requer um ou dois atores.')
        n = len(frames[0])
        dados = np.zeros((len(frames),n,18,3),dtype=np.float64)
        for i,quadro in enumerate(frames):
            if not isinstance(quadro,list) or len(quadro)!=n:
                raise ValueError('A quantidade de atores deve ser constante.')
            for j,p in enumerate(quadro):
                dados[i,j] = _pontos(p,True)
        return _salvar(dados,fps,w,h,avisos)
    leituras = []
    maximo = np.zeros(2)
    for frame in frames:
        pessoas = frame.get('people') if isinstance(frame,dict) else None
        if not isinstance(pessoas,list) or len(pessoas)>2:
            raise ValueError('Cada quadro OpenPose requer people com até duas pessoas.')
        lista = [_pessoa(p) for p in pessoas]
        for pontos,_ in lista:
            maximo = np.maximum(maximo,pontos[:,:2].max(axis=0))
        leituras.append(lista)
    normal = doc.get('normalizado',bool(maximo.max()<=1))
    if type(normal) is not bool:
        raise ValueError('normalizado precisa ser booleano.')
    def dimensao(i,chaves):
        for origem in (doc,frames[0]):
            for k in chaves:
                if k in origem:
                    return _inteiro(origem[k],1,32768,k)
        avisos.append(f'{chaves[0]} ausente. Dimensão estimada. Informe as dimensões reais para manter o enquadramento.')
        return 1080 if normal else max(16,math.ceil(maximo[i]),math.ceil(maximo[1-i]/5))
    w = dimensao(0,('largura','width','canvas_width','image_width'))
    h = dimensao(1,('altura','height','canvas_height','image_height'))
    if normal and maximo.max()>1 or not normal and (maximo[0]>w or maximo[1]>h):
        raise ValueError('Coordenadas fora das dimensões indicadas.')
    if not normal:
        for lista in leituras:
            for pontos,_ in lista:
                pontos[:,:2] /= (w,h)
    n = _inteiro(doc.get('atores',max(1,max(map(len,leituras)))),1,2,'atores')
    dados,ambiguos = _rastrear(leituras,n,fps)
    if ambiguos:
        avisos.append(f'Identidade ambígua em {ambiguos} quadros. Pontos incertos omitidos.')
    return _salvar(dados,fps,w,h,avisos)


def _sessao(ort,modelo,opcoes,padrao):
    # Carrega apenas ONNX autocontido de origem confiável, instalado pelo responsável.
    sessao = ort.InferenceSession(modelo.read_bytes(),sess_options=opcoes,providers=['CPUExecutionProvider'])
    if len(sessao.get_inputs())!=1:
        raise ValueError('O modelo precisa de uma única entrada NCHW.')
    campo = sessao.get_inputs()[0]
    forma = campo.shape
    if len(forma)!=4 or campo.type!='tensor(float)' or forma[1]!=3 or (isinstance(forma[0],int) and forma[0]!=1):
        raise ValueError('Entrada ONNX incompatível. Esperado [1,3,H,W] em float32.')
    h,w = (n if isinstance(n,int) else alt for n,alt in zip(forma[2:],padrao))
    if not (64<=w<=1280 and 64<=h<=1280 and w%32==h%32==0):
        raise ValueError('Dimensões ONNX incompatíveis.')
    return sessao,campo.name,w,h


def _inferir(modelo,img):
    sessao,nome,_,_ = modelo
    dados = np.ascontiguousarray(img.transpose(2,0,1)[None],dtype=np.float32)
    return sessao.run(None,{nome:dados})


class _DWPose:
    def __init__(self):
        info = diagnostico()
        if not info['disponivel']:
            raise ValueError('Instale onnxruntime e coloque yolox_l.onnx e dw-ll_ucoco_384.onnx em modelos/dwpose. Alternativa sem pesos: importar OpenPose.')
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = min(4,os.cpu_count() or 1)
        opts.inter_op_num_threads = 1
        opts.log_severity_level = 3
        d,p = _arquivos()
        self.det = _sessao(ort,d,opts,(640,640))
        self.pose = _sessao(ort,p,opts,(384,288))

    def caixas(self,rgb):
        _,_,w,h = self.det
        ih,iw = rgb.shape[:2]
        fator = min(w/iw,h/ih)
        a,b = max(1,int(iw*fator)),max(1,int(ih*fator))
        img = np.full((h,w,3),114,np.uint8)
        img[:b,:a] = cv2.resize(rgb,(a,b))[:,:,::-1]
        saida = _inferir(self.det,img)[0]
        if saida.ndim!=3 or saida.shape[0]!=1 or saida.shape[-1]<6:
            raise ValueError('Esperada saída bruta YOLOX [1,N,5+classes].')
        candidatos = saida[0]
        selecionados = []
        pesos = []
        offset = 0
        for passo in (8,16,32):
            linhas,colunas = h//passo,w//passo
            trecho = candidatos[offset:offset+linhas*colunas]
            offset += linhas*colunas
            scores = trecho[:,4]*trecho[:,5]
            idx = np.flatnonzero((scores>.3)&np.isfinite(trecho[:,:6]).all(axis=1))
            if not len(idx):
                continue
            idx = idx[scores[idx].argsort()[::-1][:120]]
            grade = np.stack((idx%colunas,idx//colunas),axis=1)
            centros = (grade+trecho[idx,:2])*passo/fator
            dimensoes = np.exp(np.clip(trecho[idx,2:4],-12,12))*passo/fator
            inicio = np.clip(centros-dimensoes*.5,0,[iw,ih])
            fim = np.clip(centros+dimensoes*.5,0,[iw,ih])
            for pos,tam,score in zip(inicio,fim-inicio,scores[idx]):
                if min(tam)>=8:
                    selecionados.append([*pos.tolist(),*tam.tolist()])
                    pesos.append(float(score))
        if len(candidatos)!=offset:
            raise ValueError('Grade YOLOX incompatível com as escalas 8, 16 e 32.')
        if not selecionados:
            return []
        ids = cv2.dnn.NMSBoxes(selecionados,pesos,.3,.45)
        return [selecionados[i] for i in np.asarray(ids).ravel()[:2]]

    def corpo(self,rgb,caixa,completo=False):
        _,_,w,h = self.pose
        x,y,l,a = caixa
        escala = min(w/l,h/a)/1.25
        ox,oy = x+l/2-w/(2*escala),y+a/2-h/(2*escala)
        m = np.float32([[escala,0,-ox*escala],[0,escala,-oy*escala]])
        recorte = cv2.warpAffine(rgb,m,(w,h)).astype(np.float32)
        recorte -= np.float32([123.675,116.28,103.53])
        recorte /= np.float32([58.395,57.12,57.375])
        saidas = _inferir(self.pose,recorte)
        if len(saidas)!=2:
            raise ValueError('O estimador precisa retornar dois tensores SimCC.')
        sx,sy = saidas
        if sx.shape[-1]==h*2 and sy.shape[-1]==w*2:
            sx,sy = sy,sx
        if (sx.ndim!=3 or sx.shape[0]!=1 or sx.shape[1] not in (17,133) or
                sy.shape!=(*sx.shape[:2],h*2) or sx.shape[2]!=w*2):
            raise ValueError('DWPose incompatível. Use SimCC de 17 ou 133 pontos com escala 2.')
        sx,sy = sx[0],sy[0]
        prob = np.minimum(sx.max(axis=1),sy.max(axis=1))
        x = (sx.argmax(axis=1)/(2*escala)+ox)/rgb.shape[1]
        y = (sy.argmax(axis=1)/(2*escala)+oy)/rgb.shape[0]
        pts = np.stack((x,y,prob.clip(0,1)),axis=1)
        pts[(prob<.3)|~np.isfinite(prob)|(x<0)|(y<0)|(x>1)|(y>1)] = 0.
        coco = pts[list(_COCO17)]
        coco[1] = 0.
        if min(pts[5,2],pts[6,2])>0:
            coco[1,:2] = (pts[5,:2]+pts[6,:2])*.5
            coco[1,2] = min(pts[5,2],pts[6,2])
        return (coco,pts) if completo else coco


def _video(caminho,fps,inicio,duracao,limite,cancel):
    """O decodificador só lê o descritor aberto. A saída PPM delimita um quadro por vez."""
    import imageio_ffmpeg
    # FFmpeg herda a posição do descritor do SO. Evite leitura antecipada do
    # BufferedReader, que pode manter o descritor além do cabeçalho após seek.
    with caminho.open('rb',buffering=0) as src:
        if src.read(12)[4:8]!=b'ftyp':
            raise ValueError('Envie MP4 ou MOV com cabeçalho ftyp.')
        src.seek(0)
        cmd = [imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-loglevel','error','-xerror',
               '-max_alloc','134217728','-max_pixels','8847360','-protocol_whitelist','fd',
               '-f','mov','-enable_drefs','0','-use_absolute_path','0','-threads','2',
               '-ss',str(inicio),'-t',str(duracao),'-i','fd:','-map','0:v:0','-an','-sn','-dn',
               '-vf',f'fps={fps}:start_time=0','-frames:v',str(limite),
               '-pix_fmt','rgb24','-threads','1','-c:v','ppm','-f','image2pipe','pipe:1']
        with subprocess.Popen(cmd,stdin=src,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
            total = 0
            try:
                for _ in range(limite):
                    if cancel():
                        raise InterruptedError()
                    primeira = proc.stdout.readline(8)
                    if not primeira:
                        break
                    medidas = proc.stdout.readline(32).split()
                    if primeira!=b'P6\n' or len(medidas)!=2 or proc.stdout.readline(8)!=b'255\n':
                        raise ValueError('Falha na leitura do vídeo local.')
                    w,h = map(int,medidas)
                    total += w*h
                    if min(w,h)<16 or max(w,h)>4096 or w*h>8847360 or total>5_400_000_000:
                        raise ValueError('Vídeo fora do limite. Reduza a resolução, duração ou taxa da captura.')
                    buf = proc.stdout.read(w*h*3)
                    if len(buf)!=w*h*3:
                        raise ValueError('Quadro incompleto no vídeo.')
                    yield np.frombuffer(buf,dtype=np.uint8).reshape(h,w,3)
                if proc.wait(timeout=10):
                    raise ValueError('O FFmpeg não conseguiu decodificar o vídeo local.')
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()


def _completar_regiao(modelo,rgb,caixa,p,cancel):
    """Reobserve missing limbs only if both crops agree on the visible torso."""
    x,y,w,h=caixa
    for dx,largura in ((.1,w),(-.1,w),(-.1,1.2*w)):
        if (p[:14,2]>0).all():
            break
        if cancel():
            raise InterruptedError()
        novo=modelo.corpo(rgb,(x+dx*w,y,largura,h))
        juntas=np.array([1,2,5,8,11])
        comuns=juntas[(p[juntas,2]>0)&(novo[juntas,2]>0)]
        if len(comuns)<3:
            continue
        erro=np.linalg.norm((p[comuns,:2]-novo[comuns,:2])*rgb.shape[1::-1],axis=1)
        if np.median(erro)>.08*h:
            continue
        falta=(p[:,2]==0)&(novo[:,2]>0)
        p[falta]=novo[falta]


def validar_regiao(regiao,atores):
    if regiao is None:
        return
    if atores!=1 or not isinstance(regiao,(tuple,list)) or len(regiao)!=4:
        raise ValueError('Use região [x,y,largura,altura] apenas para um ator.')
    x,y,w,h=(_numero(n,0,1,'Coordenada da região') for n in regiao)
    if min(w,h)<.03 or x+w>1.0000001 or y+h>1.0000001:
        raise ValueError('Região fora do quadro ou menor que 3% da imagem.')


def extrair(video:str,atores:int=1,fps:int=24,inicio:float=0.,duracao:float=5.,
            cancel=lambda:False,progress=lambda v,m:None,regiao=None) -> dict:
    """Amostra até dois corpos em um trecho do vídeo e salva os pontos em gerados/."""
    _inteiro(atores,1,2,'atores')
    validar_regiao(regiao,atores)
    _inteiro(fps,1,60,'fps')
    _numero(inicio,0,86400,'inicio')
    _numero(duracao,.1,30,'duracao')
    n = max(1,round(fps*duracao))
    caminho = f.recurso(video,('.mp4','.mov'))
    if caminho.stat().st_size>1024**3:
        raise ValueError('Use vídeo de até 1 GiB.')
    if cancel():
        raise InterruptedError()
    if not _TRAVA.acquire(blocking=False):
        raise ValueError('Outra captura está em execução.')
    try:
        progress(.01,'Carregando modelos locais de captura')
        modelo = _DWPose()
        leituras = []
        avisos = []
        frames = _video(caminho,fps,inicio,duracao,n,cancel)
        try:
            for k,rgb in enumerate(frames):
                if k==0:
                    h,w = rgb.shape[:2]
                if rgb.shape[:2]!=(h,w):
                    raise ValueError('O vídeo mudou de tamanho durante a leitura.')
                candidatos = []
                caixas = modelo.caixas(rgb) if regiao is None else [
                    (regiao[0]*w, regiao[1]*h, regiao[2]*w, regiao[3]*h)]
                for caixa in caixas:
                    if cancel():
                        raise InterruptedError()
                    p = modelo.corpo(rgb,caixa)
                    if regiao is not None:
                        _completar_regiao(modelo,rgb,caixa,p,cancel)
                    if np.count_nonzero(p[:,2])>=3:
                        candidatos.append((p,None))
                leituras.append(candidatos)
                progress(.02+.94*(k+1)/n,f'Capturando quadro {k+1} de até {n}')
        finally:
            frames.close()
        if cancel():
            raise InterruptedError()
        if not leituras:
            raise ValueError('O trecho não contém quadros legíveis.')
        if regiao is not None:
            avisos.append('DWPose em região fixa informada. Confira se o mesmo ator permanece no recorte.')
        if len(leituras)<n:
            avisos.append('O trecho terminou antes da duração solicitada.')
        progress(.97,'Associando atores e suavizando trajetórias')
        dados,ambiguos = _rastrear(leituras,atores,fps)
        if ambiguos:
            avisos.append(f'Identidade ambígua em {ambiguos} quadros. Pontos incertos omitidos.')
        if cancel():
            raise InterruptedError()
        return _salvar(dados,fps,w,h,avisos)
    finally:
        _TRAVA.release()
