"""Diagnóstico amostral de movimento. Compara quadros consecutivos em ordem de apresentação."""
import math

import cv2
import numpy as np

import filme as f


def _cadencia(ms, fps):
    dt = np.diff(ms)
    ok = bool(np.isfinite(dt).all() and (dt > 0).all())
    if not ok:
        dt = np.full(len(ms)-1, 1000/fps)
    med = float(np.median(dt))
    desvios = np.abs(dt-med)
    falhas = np.flatnonzero(desvios > max(1., .2*med))
    return dt, dict(
        origem='tempos_opencv' if ok else 'fps_nominal',
        fps_medio=round(1000/float(dt.mean()), 3),
        intervalo_mediano_ms=round(med, 3),
        desvio_p95_ms=round(float(np.percentile(desvios,95)), 3) if ok else None,
        intervalos_irregulares=len(falhas) if ok else None,
        exemplos=[dict(quadro=int(i)+2, intervalo_ms=round(float(dt[i]),3)) for i in falhas[:10]])


def _movimento(a,b):
    """Deslocamento de pontos de contraste, em pixels da imagem de análise."""
    anterior = cv2.cvtColor(a,cv2.COLOR_BGR2GRAY)
    atual = cv2.cvtColor(b,cv2.COLOR_BGR2GRAY)
    # Um fade modifica o brilho até em pontos imóveis. Compense a exposição
    # para estimar movimento, sem alterar a comparação original de pixels.
    ma,mb=float(anterior.mean()),float(atual.mean())
    # Sem detalhes mensuráveis perto do preto, distâncias ópticas não são
    # confiáveis. A diferença de pixels ainda participa da detecção de cortes.
    if min(ma,mb)<3:return None
    if abs(ma-mb)>.08*max(ma,mb):
        anterior=cv2.convertScaleAbs(anterior,alpha=min(12,98/ma))
        atual=cv2.convertScaleAbs(atual,alpha=min(12,98/mb))
    pts = cv2.goodFeaturesToTrack(anterior,80,.015,6,blockSize=5)
    if pts is None:
        return None
    prox,estado,erro = cv2.calcOpticalFlowPyrLK(
        anterior,atual,pts,None,winSize=(17,17),maxLevel=3,
        criteria=(cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS,12,.03))
    validos = ((estado==1)&(erro<24)).ravel()
    dist = np.linalg.norm((prox-pts).reshape(-1,2)[validos],axis=1)
    if len(dist)<min(3,len(pts)) or not np.isfinite(dist).all():
        return None
    # Inclui ações localizadas em uma cena com fundo predominantemente parado.
    return float(np.mean(np.sort(dist)[-max(2,len(dist)//8):]))


def _sequencias(repetidos, tempos):
    trechos = []
    inicio = None
    for i,parado in enumerate(repetidos+[False]):
        if parado and inicio is None:
            inicio = i
        if not parado and inicio is not None:
            duracao = tempos[i]-tempos[inicio]
            trechos.append(dict(inicio_s=round(float(tempos[inicio]),4),
                                fim_s=round(float(tempos[i]),4),
                                duracao_s=round(float(duracao),4),
                                repetidos=i-inicio, quadro_inicial=inicio+1, quadro_final=i+1))
            inicio = None
    return sorted(trechos,key=lambda item:item['duracao_s'],reverse=True)


def _saltos(mov, mudanca, dt, tempos):
    # Normaliza o deslocamento pelo intervalo medido para não confundir VFR com salto.
    velocidade = np.asarray([0 if v is None else v for v in mov])*1000/dt
    encontrados = []
    for i,(v,d) in enumerate(zip(velocidade,mudanca)):
        if d<1.2 and v<70:
            continue
        a,b = max(0,i-5),min(len(mov),i+6)
        vizinhos = [j for j in range(a,b) if i!=j]
        if len(vizinhos)<3:
            continue
        normal = float(np.median(velocidade[vizinhos]))
        base = float(np.median([mudanca[j] for j in vizinhos]))
        corte = d>max(25.,base*3.5)
        salto = (v>max(70.,normal*3.5) and mov[i]>=2.5) or d>max(1.2,base*4.5)
        if corte or salto:
            encontrados.append(dict(quadro=i+2,segundo=round(float(tempos[i+1]),4),
                                    tipo='possivel_corte' if corte else 'salto',
                                    deslocamento_px=round(mov[i],2) if mov[i] is not None else None,
                                    diferenca_media=round(d,2)))
    return encontrados


def analisar(video:str, fps_alvo:int=60, limite:int=1800) -> dict:
    """Inspeciona até 30 s iniciais do MP4, sem pular quadros ou alterar a mídia."""
    if type(fps_alvo) is not int or not 1<=fps_alvo<=120:
        raise ValueError('Escolha fps_alvo inteiro de 1 a 120.')
    if type(limite) is not int or not 2<=limite<=1800:
        raise ValueError('Escolha limite inteiro de 2 a 1800 quadros.')
    caminho = f.recurso(video,('.mp4',))
    if caminho.stat().st_size>1024**3:
        raise ValueError('Use um trecho MP4 de até 1 GiB.')
    with caminho.open('rb') as entrada:
        if entrada.read(12)[4:8]!=b'ftyp':
            raise ValueError('Use MP4 com cabeçalho ftyp.')
    cap = cv2.VideoCapture(str(caminho),cv2.CAP_FFMPEG)
    tempos_ms, repetidos, mov, mudanca = [],[],[],[]
    exatos = 0
    anterior = mini = ancora = None
    try:
        w,h = (int(cap.get(k)) for k in (cv2.CAP_PROP_FRAME_WIDTH,cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not cap.isOpened() or not 1<=fps<=240 or min(w,h)<16 or max(w,h)>4096 or w*h>4096*2160:
            raise ValueError('MP4 ilegível ou fora dos limites de até 4096 × 2160 (ou vertical) e 240 fps.')
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        teto = min(limite,math.ceil(30*fps),5_400_000_000//(w*h))
        k = min(1.,288/max(w,h))
        tamanho = (max(8,round(w*k)),max(8,round(h*k)))
        for _ in range(teto):
            ok,quadro = cap.read()
            if not ok:
                break
            if quadro.shape[:2]!=(h,w):
                raise ValueError('As dimensões do vídeo mudaram durante a leitura.')
            tempo = cap.get(cv2.CAP_PROP_POS_MSEC)
            if tempos_ms and math.isfinite(tempo) and tempo-tempos_ms[0]>=30000:
                break
            tempos_ms.append(tempo)
            atual = cv2.resize(quadro,tamanho,interpolation=cv2.INTER_AREA)
            if mini is not None:
                igual = cv2.norm(anterior,quadro,cv2.NORM_INF)==0
                exatos += int(igual)
                delta = cv2.absdiff(atual,mini)
                mae = float(delta.mean())
                quase = mae<=.34 and cv2.norm(atual,ancora,cv2.NORM_L1)/atual.size<=.55
                fluxo = None
                if quase and not igual and np.count_nonzero(delta>8)>atual.size*.00045:
                    # Um quadro-chave do codec pode trocar o ruído dos contornos
                    # de uma imagem parada. Exija que os pontos continuem no lugar.
                    fluxo = _movimento(mini,atual)
                    quase = fluxo is not None and fluxo<.18
                parado = bool(igual or quase)
                repetidos.append(parado)
                mudanca.append(mae)
                if not parado and fluxo is None:
                    fluxo = _movimento(mini,atual)
                mov.append(0. if parado else fluxo)
                if not parado:
                    ancora = atual
            else:
                ancora = atual
            anterior,mini = quadro,atual
    finally:
        cap.release()
    n = len(tempos_ms)
    if n<2:
        raise ValueError('O MP4 precisa de pelo menos dois quadros legíveis.')
    dt,cadencia = _cadencia(tempos_ms,fps)
    tempos = np.r_[0,np.cumsum(dt)]/1000
    trechos = _sequencias(repetidos,tempos)
    pausas = [t for t in trechos if t['duracao_s']>=.2 and t['repetidos']>=2]
    eventos = _saltos(mov,mudanca,dt,tempos)
    saltos = [e for e in eventos if e['tipo']=='salto']
    cortes = [e for e in eventos if e['tipo']=='possivel_corte']
    quantidade = sum(repetidos)
    dicas = []
    if cadencia['fps_medio']<.99*fps_alvo:
        dicas.append(f'Para atingir {fps_alvo} fps, calcule poses e câmera nessa frequência e exporte novamente. Evite duplicar quadros.')
    if quantidade/(n-1)>.08:
        dicas.append('Confira a cadência das poses e a taxa da fonte. Aumente a frequência de atualização nas ações rápidas.')
    if pausas:
        dicas.append(f"Confira a pausa em {pausas[0]['inicio_s']} s. Se involuntária, revise as chaves antes e depois dela.")
    if saltos:
        dicas.append(f"Revise o movimento em {saltos[0]['segundo']} s e suavize a curva entre poses se houver um tranco.")
    if cortes:
        dicas.append('Compare os possíveis cortes com a montagem. Mudanças de plano intencionais são esperadas.')
    if cadencia['intervalos_irregulares']:
        dicas.append('Verifique os tempos de apresentação e a conversão para uma taxa de quadros constante.')
    if cadencia['origem']=='fps_nominal':
        dicas.append('Tempos indisponíveis ou não crescentes. Não foi possível medir irregularidade temporal.')
    if total>n and n<teto and tempos[-1]<29.9:
        dicas.append('Leitura encerrada antes do total anunciado. Confira se o arquivo está completo.')
    return dict(video=video, fps=round(fps,3), fps_alvo=fps_alvo, quadros_analisados=n,
                quadros_declarados=total if total>0 else None, parcial=n<total if total>0 else n==teto,
                intervalo_analisado_s=round(float(tempos[-1]),4),
                duracao_estimada_s=round(float(tempos[-1]+np.median(dt)/1000),4), cadencia=cadencia,
                repetidos_exatos=exatos, repetidos_visuais=quantidade,
                percentual_repetido=round(100*quantidade/(n-1),2),
                maior_sequencia=trechos[0] if trechos else None,
                congelamentos=len(pausas), exemplos_congelamentos=pausas[:10],
                saltos=len(saltos), exemplos_saltos=saltos[:10],
                possiveis_cortes=len(cortes), exemplos_cortes=cortes[:10],
                tamanho_analise=list(tamanho), recomendacoes=dicas,
                leitura='Quadros a partir de 1. Tempos relativos ao primeiro quadro. Repetidos visuais incluem os exatos. '
                        'Congelamento indica pelo menos duas repetições por 0,2 s ou mais. Deslocamentos são estimativas em pixels reduzidos. '
                        'Pausas, cortes e mudanças de velocidade podem ser intencionais. Não avalia qualidade artística.')
