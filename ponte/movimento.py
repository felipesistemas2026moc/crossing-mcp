"""Movimento de clipes. Fluxo esparso em dois intervalos e correção conservadora."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import hashlib
import json
import math

import cv2 as cv
import numpy as np

from midia import Clipe


def _assinatura(c, plano):
    st = c.video().stat()
    dados = [c.model_dump(mode='json'), plano.fps, plano.formato, st.st_size, st.st_mtime_ns]
    return hashlib.sha256(json.dumps(dados, sort_keys=True).encode()).hexdigest()[:24]


@dataclass
class _Passo:
    dx: float = 0.
    dy: float = 0.
    confiavel: bool = False
    residuo: float = 0.
    parado: bool = False
    corte: bool = False


def _passo(a, b):
    """Estima o movimento dominante e mede a parte que não acompanha a câmera."""
    h, w = a.shape
    dif = cv.absdiff(a, b)
    media = float(cv.mean(dif)[0])
    if media < .22 and cv.countNonZero(cv.threshold(dif, 3, 255, cv.THRESH_BINARY)[1]) < .005*w*h:
        return _Passo(confiavel=True, parado=True)
    p = cv.goodFeaturesToTrack(a, 105, .012, min(w,h)*.05, blockSize=5)
    if p is None or len(p) < 10:
        return _Passo(corte=media > 46)
    conf = dict(winSize=(17,17), maxLevel=2, criteria=(cv.TERM_CRITERIA_COUNT | cv.TERM_CRITERIA_EPS, 14, .025))
    q, ok, _ = cv.calcOpticalFlowPyrLK(a, b, p, None, **conf)
    volta, valido, _ = cv.calcOpticalFlowPyrLK(b, a, q, None, **conf)
    teste = (ok[:,0] > 0) & (valido[:,0] > 0) & (np.linalg.norm((p-volta)[:,0], axis=1) < 1.35)
    src, dst = p[teste,0], q[teste,0]
    if len(src) < max(9, len(p)*.31):
        return _Passo(corte=media > 33)
    matriz, dentro = cv.estimateAffinePartial2D(src, dst, method=cv.RANSAC,
                                            ransacReprojThreshold=1.35, maxIters=120, confidence=.97)
    if matriz is None or not np.isfinite(matriz).all():
        return _Passo(corte=media > 33)
    erros = np.linalg.norm(src@matriz[:,:2].T + matriz[:,2]-dst, axis=1)
    residuo = float(np.percentile(erros, 78))*100/min(w,h)
    fixos = src[dentro[:,0] != 0]
    cobertura = np.ptp(fixos, axis=0)/np.array([w,h]) if len(fixos) else (0,0)
    centro = np.array([w/2, h/2])
    dx, dy = (matriz[:,:2]@centro + matriz[:,2]-centro) / [w,h]
    taxa = len(fixos)/len(src)
    seguro = (len(fixos) >= 10 and taxa >= .68 and min(cobertura) > .42
              and max(abs(dx),abs(dy)) < .105 and abs(matriz[0,1]) < .064
              and abs(matriz[0,0]-1) < .05)
    return _Passo(float(dx), float(dy), bool(seguro), residuo, corte=media > 45 and taxa < .36)


def _medir(c, w, h, fps, inicio, quantos, cancel, progress):
    passo = max(2, round(fps*.125))
    pilha = deque(maxlen=passo)
    perto, longe = [], []
    leitor = Clipe(c,w,h,fps,inicio+quantos,inicio)
    try:
        for j in range(quantos):
            if cancel():
                raise InterruptedError('Análise de movimento cancelada.')
            cinza = cv.cvtColor(leitor.ler(inicio+j), cv.COLOR_RGB2GRAY)
            if pilha:
                perto.append(_passo(pilha[-1], cinza))
            if len(pilha) == passo and j % passo == 0:
                longe.append(_passo(pilha[0], cinza))
            pilha.append(cinza)
            if not j % 24 or j == quantos-1:
                progress((j+1)/quantos)
    finally:
        leitor.fechar()
    return perto, longe


def _avaliar(perto, longe, fps):
    """Reconstrução de trajetória normalizada. Uma panorâmica uniforme fica intacta."""
    confiaveis = np.array([p.confiavel for p in perto], bool)
    quantidade = len(perto)+1
    deslocamento = np.zeros((quantidade,2), np.float64)
    passos = np.asarray([(p.dx, p.dy) if p.confiavel else (0.,0.) for p in perto], float).reshape(-1,2)
    minimo = max(7, round(fps*.3))
    # Isolar trechos sem dados confiáveis. Nunca interpolar por cima de um corte.
    bordas = [-1, *np.flatnonzero(~confiaveis), len(perto)]
    reversoes = 0
    for a,b in zip(bordas,bordas[1:]):
        v = passos[a+1:b]
        if len(v) < minimo:
            continue
        trilho = np.vstack([np.zeros(2), np.cumsum(v, axis=0)])
        # Remover o avanço linear antes da filtragem impede arrancadas nas pontas.
        deriva = np.linspace(trilho[0], trilho[-1], len(trilho))
        suave = cv.GaussianBlur(trilho-deriva, (1,0), max(1.3,fps*.112)) + deriva
        deslocamento[a+1:b+1] = suave-trilho
        mudanca = np.sum(v[:-1]*v[1:], axis=1)
        reversoes += int(np.count_nonzero(mudanca < -1.5e-6))
    movimento = np.linalg.norm(deslocamento, axis=1)
    tremor = float(np.percentile(movimento, 78))*100
    pico = float(np.max(np.abs(deslocamento)))
    confianca = float(confiaveis.mean()) if len(confiaveis) else 0.
    repetidos = maior = 0
    for p in perto:
        repetidos = repetidos+1 if p.parado else 0
        maior = max(maior, repetidos)
    cortes = sum(p.corte for p in perto)
    # O resíduo também pode decorrer de objetos independentes, água ou paralaxe.
    def residual(dados):
        return float(np.percentile([p.residuo for p in dados], 80)) if dados else 0.
    curto, longo = residual(perto), residual(longe)
    deformacao = curto > .59 and longo > .92
    irregular = tremor > .155 and reversoes >= max(2, len(perto)*.055)
    corrigivel = irregular and confianca >= .80 and not cortes and not deformacao and pico <= .027
    dados = dict(tremor_pct=round(tremor, 4), reversoes=reversoes, confianca=round(confianca,3),
                 residuo_curto_pct=round(curto,4), residuo_longo_pct=round(longo,4),
                 travamento_s=round(maior/fps,3), cortes=cortes, tremor=bool(irregular),
                 deformacao=bool(deformacao), estabilizavel=bool(corrigivel))
    return dados, deslocamento


def _dimensoes(w, h):
    return (256,256) if w == h else ((320,180) if w > h else (180,320))


def _janelas(total, fps):
    tamanho = max(36, round(fps*1.6))
    if total <= tamanho*3:
        return [(0,total)]
    return [(0,tamanho), ((total-tamanho)//2,tamanho), (total-tamanho,tamanho)]


def analisar(plano, cancel=lambda:False, progress=lambda p,s:None):
    """Amostras contíguas do começo, meio e fim de cada trecho de vídeo."""
    rel = dict(avisos=[], cenas=[], metodo='Fluxo Lucas–Kanade bidirecional e ajuste robusto de câmera')
    fps = plano.fps
    w,h = _dimensoes(*plano.dimensoes())
    _, contagem, _ = plano.tempos()
    for i,c in enumerate(plano.cenas):
        if cancel():
            raise InterruptedError('Análise de movimento cancelada.')
        nome = f'Cena {i+1}'
        r = dict(cena=i+1, estabilizavel=False, amostras=0, janelas=[], alertas=[])
        rel['cenas'].append(r)
        if not c.video():
            r['tipo'] = 'foto' if c.arquivo() else 'nativa'
            r['motivo'] = 'A inspeção de captura se aplica aos clipes de vídeo.'
            continue
        r.update(tipo='video', assinatura=_assinatura(c, plano),
                 cadencias_quadros=[1,max(2,round(fps*.125))], estabilizar=bool(c.estabilizar))
        janelas = _janelas(contagem[i], fps)
        for j,(inicio,n) in enumerate(janelas):
            def avancar(v):
                progress((i+(j+v)/len(janelas))/len(plano.cenas), f'Medindo movimento da cena {i+1}')
            perto, longe = _medir(c, w,h,fps,inicio,n,cancel,avancar)
            dados, _ = _avaliar(perto,longe,fps)
            r['janelas'].append(dict(inicio=round(inicio/fps,4), quadros=n, **dados))
            r['amostras'] += n
        medidas = r['janelas']
        r['tremor_pct'] = max(m['tremor_pct'] for m in medidas)
        r['travamento_s'] = max(m['travamento_s'] for m in medidas)
        r['deformacao'] = any(m['deformacao'] for m in medidas)
        r['tremor'] = any(m['tremor'] for m in medidas)
        r['estabilizavel'] = (any(m['estabilizavel'] for m in medidas) and c.ajuste == 'preencher'
                              and not any(m['cortes'] or m['deformacao'] for m in medidas))
        if r['tremor']:
            r['alertas'].append('Tremor de câmera provável. Confira se o movimento é intencional.')
        if r['travamento_s'] >= .38:
            r['alertas'].append(f'Quadros quase repetidos por {r["travamento_s"]:.2f} s. Confira pausas ou travamento.')
        if r['deformacao']:
            r['alertas'].append('Movimentos locais divergentes. Confira deformação, paralaxe ou objetos em movimento.')
        if c.estabilizar:
            r['motivo'] = 'Medição da fonte, antes da estabilização solicitada.'
        rel['avisos'].extend(f'{nome}. {txt}' for txt in r['alertas'])
    progress(1., 'Análise temporal concluída')
    return rel


def corrigir(plano, relatorio):
    novo = plano.model_copy(deep=True)
    for resultado in relatorio.get('cenas', []):
        i = resultado.get('cena', 0)-1
        if not 0 <= i < len(novo.cenas) or not resultado.get('estabilizavel'):
            continue
        c = novo.cenas[i]
        if c.video() and c.ajuste == 'preencher' and resultado.get('assinatura') == _assinatura(c, plano):
            c.estabilizar = True
    return novo


def trajetoria(c, w, h, fps, total, cancel):
    if c.ajuste != 'preencher':
        return None
    perto, longe = _medir(c, *_dimensoes(w,h), fps, 0, total, cancel, lambda v:None)
    dados, vetor = _avaliar(perto, longe, fps)
    if not dados['estabilizavel']:
        return None
    # Margem constante durante a tomada. Evita bordas expostas e zoom pulsante.
    escala = 1/(1-2*(float(np.max(np.abs(vetor)))+.002))
    return vetor, escala


def aplicar(im, trajeto, n):
    if trajeto is None:
        return im
    h,w = im.shape[:2]
    vetor, escala = trajeto
    dx, dy = vetor[n]
    mat = cv.getRotationMatrix2D(((w-1)*.5,(h-1)*.5), 0, escala)
    mat[:,2] += (dx*w*escala,dy*h*escala)
    return cv.warpAffine(im,mat,(w,h),flags=cv.INTER_CUBIC,borderMode=cv.BORDER_REFLECT_101)
