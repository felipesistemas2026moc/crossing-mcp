"""Da captura COCO18 do Crossing a uma partitura sem imagens nem identidade.

Uma tomada contínua, câmera fixa, piso plano e ao menos um apoio visível por
ator. O ângulo da cabeça é uma medida 2D, sem estimativa do olhar. A ordem
dos atores vem do rastreador. O segundo usa o espelho de coreografia.ajustar.
"""
from heapq import heappop, heappush
from numbers import Real

import numpy as np


_PONTOS = {0: 'nariz', 1: 'pescoço ou ombros', 4: 'punho direito', 7: 'punho esquerdo',
           8: 'quadril direito', 11: 'quadril esquerdo', 10: 'tornozelo direito', 13: 'tornozelo esquerdo'}
_CONFIANCA = .20
_MAX_CHAVES = 600


def _medir(p, numero, fps, altura):
    # Mesmo centro usado pelo leitor DWPose quando não há pescoço próprio.
    visivel = p[..., 2] >= _CONFIANCA
    usar = ~visivel[:, 1] & visivel[:, 2] & visivel[:, 5]
    p[usar, 1, :2] = (p[usar, 2, :2] + p[usar, 5, :2]) / 2
    visivel[usar, 1] = True
    faltas = []
    for j, nome in _PONTOS.items():
        ausente = ~visivel[:, j]
        if not ausente.any():
            continue
        grupos = np.flatnonzero(np.diff(np.r_[False, ausente, False])).reshape(-1, 2)
        for a, b in grupos:
            if a == 0 or b == len(p) or b-a > fps * .125 or ausente.mean() > .10:
                raise ValueError(f'Ator {numero}, {nome}, quadro {a}: detecção insuficiente. '
                                 'Recorte a tomada ou corrija a captura.')
            faltas.append((j, a, b))

    ancoras = visivel[:, [1, 8, 11]].all(axis=1)
    quadril = (p[:, 8, :2] + p[:, 11, :2]) / 2
    tronco = np.linalg.norm(p[ancoras, 1, :2] - quadril[ancoras], axis=1)
    if tronco.min() < 3:
        raise ValueError(f'Ator {numero}: tronco sem escala mensurável.')
    escala = float(np.median(tronco)) / .262
    for j, a, b in faltas:
        ini, fim = p[a-1, j, :2], p[b, j, :2]
        if np.linalg.norm(fim-ini) > .29 * escala:
            raise ValueError(f'Ator {numero}, {_PONTOS[j]}, quadro {a}: salto durante a oclusão.')
        p[a:b, j, :2] = np.linspace(ini, fim, b-a+2)[1:-1]

    quadril = (p[:, 8, :2] + p[:, 11, :2]) / 2
    if np.any(np.linalg.norm(np.diff(quadril, axis=0), axis=1) > .4 * altura):
        raise ValueError(f'Ator {numero}: possível corte ou troca de identidade. Separe as tomadas.')
    # Uma única escala temporal conserva o deslocamento do corpo e o salto.
    # A perna estendida ajuda quando o tronco encurta na projeção.
    pernas = p[:, [10, 13], :2] - quadril[:, None, :]
    escala = max(escala, float(np.percentile(np.linalg.norm(pernas, axis=2), 95)) / .49)
    tornozelos = np.maximum(p[:, 10, 1], p[:, 13, 1])
    piso = float(np.percentile(tornozelos, 95)) + .05 * escala
    return quadril, escala, piso


def _indices(dados, fps):
    """Prioriza os maiores desvios da interpolação no tempo, inclusive picos breves."""
    n = len(dados)
    if n < _MAX_CHAVES:
        return range(n)
    # Os ângulos em graus entram no erro como deslocamentos em alturas do ator.
    v = dados.copy()
    v[:, 2:4] = np.radians(v[:, 2:4]) * [.262, .13]
    fila = []

    def incluir(a, b):
        if b-a < 2:
            return
        u = np.arange(1, b-a)[:, None] / (b-a)
        erro = np.abs(v[a+1:b] - (v[a] + u * (v[b]-v[a]))).max(axis=1)
        i = int(erro.argmax())
        if erro[i] > 1e-8:
            heappush(fila, (-erro[i], a, a+1+i, b))

    # Limitar cada arco a 150 ms e guardar a tangente antes da última pausa.
    # Uma única rampa longa seguida de pausa desaceleraria durante todo o plano
    # com a interpolação cúbica de tempo_gesto, mesmo com erro linear zero.
    escolhidos = [*range(0, n-2, int(.15 * fps)), n-2, n-1]
    for a, b in zip(escolhidos, escolhidos[1:]):
        incluir(a, b)
    while fila and len(escolhidos) < _MAX_CHAVES-1:
        _, a, i, b = heappop(fila)
        escolhidos.append(i)
        incluir(a, i)
        incluir(i, b)
    return sorted(escolhidos)


def _trilha(p, indice, largura, fps, medida, escala_cena):
    quadril, escala, piso = medida
    sentido = 1 - 2 * indice
    peito = p[:, 1, :2]

    def angulo(v):
        if np.any(np.linalg.norm(v, axis=1) < 1e-6):
            raise ValueError(f'Ator {indice+1}: não há direção mensurável do tronco ou rosto.')
        return np.degrees(np.arctan2(sentido * v[:, 0], -v[:, 1]))

    x = (quadril[:, 0] - largura / 2) / escala_cena
    altura = (piso - quadril[:, 1]) / escala
    if np.any(np.abs(x) > 24) or np.any((altura < -1) | (altura > 10)):
        raise ValueError(f'Ator {indice+1}: posição fora do alcance da partitura.')
    maos, pes = [], []
    for lado in (0, 1):
        par = 3 * (lado ^ indice)
        # Guardar os alvos. gesto2d.resolver ajusta a pelve e o alcance de
        # acordo com o perfil escolhido sem levantar os pés já apoiados.
        mao = (p[:, 4+par, :2] - peito) * [sentido, 1] / escala
        maos.append(mao)
        tornozelo = p[:, 10+par, :2]
        # O quadril e o pé usam a mesma escala horizontal do palco. Mesmo
        # com dois atores de tamanhos diferentes, um apoio fixo não desliza.
        dx = sentido * (tornozelo[:, 0] - quadril[:, 0]) / escala_cena
        y = np.maximum(.05, (piso - tornozelo[:, 1]) / escala)
        pes.append(np.column_stack((dx, y)))
    # In profile the nose projects ahead of the neck even when looking level.
    # Prefer the near ear-to-eye axis if the entire take supports that estimate.
    rosto = angulo(p[:, 0, :2]-peito)
    lados = p[:, 14:16, :2] - p[:, 16:18, :2]
    dx = lados[:, :, 0] * sentido
    confiavel = (np.minimum(p[:, 14:16, 2], p[:, 16:18, 2]) >= _CONFIANCA)
    perfil = confiavel & (dx > .035*escala) & (dx < .17*escala) & (
        np.abs(lados[:, :, 1]) < dx)
    if perfil.any(axis=1).all() and np.median((p[:, 0, 0]-peito[:, 0])*sentido) > .04*escala:
        perto = np.where(perfil, dx, 0).argmax(axis=1)
        i = np.arange(len(p))
        rosto = np.degrees(np.arctan2(lados[i, perto, 1], dx[i, perto]))
    dados = np.column_stack((x, altura, angulo(peito-quadril), rosto,
                             *maos, *pes))
    if np.any(np.abs(dados[:, 4:]) > 4):
        raise ValueError(f'Ator {indice+1}: confira a posição das mãos e dos pés.')
    trilha = []
    # A última exposição ocupa [ (N-1)/fps, N/fps ]. Não alterar os tempos anteriores.
    for i in [*_indices(dados, fps), len(dados)]:
        linha = dados[min(i, len(dados)-1)].tolist()
        trilha.append(dict(t=i/fps, x=linha[0], altura=linha[1], inclinacao=linha[2], rosto=linha[3],
                           mao=linha[4:6], mao2=linha[6:8], pe=linha[8:10], pe2=linha[10:12]))
    return trilha


def converter(largura, altura, fps, frames):
    """Converte a saída de coreografia.ler sem alterar os pontos da fonte."""
    if (not all(type(n) is int and 16 <= n <= 8192 for n in (largura, altura))
            or not .2 <= largura/altura <= 5 or not isinstance(fps, Real)
            or isinstance(fps, bool) or not 1 <= fps <= 120):
        raise ValueError('Dimensões ou frequência de quadros inválidas.')
    fps = float(fps)
    if (not isinstance(frames, np.ndarray) or frames.ndim != 4 or frames.shape[1] not in (1, 2)
            or frames.shape[2:] != (18, 3) or frames.dtype.kind not in 'fiu'):
        raise ValueError('Use quadros COCO18 de um ou dois atores com [x, y, confiança].')
    duracao = len(frames) / fps
    if not .5 <= duracao <= 30:
        raise ValueError('Recorte a captura para uma duração de 0,5 a 30 segundos.')
    if not np.isfinite(frames).all() or (frames < 0).any() or (frames > 1).any():
        raise ValueError('Coordenadas e confiança precisam estar entre 0 e 1.')
    pontos = frames.transpose(1, 0, 2, 3).astype(np.float64, copy=True)
    pontos[..., :2] *= [largura, altura]
    medidas = [_medir(p, j+1, fps, altura) for j, p in enumerate(pontos)]
    escala = float(np.mean([m[1] for m in medidas]))
    piso = float(np.mean([m[2] for m in medidas]))
    y = (piso - altura/2) / escala
    zoom = 1.5 * escala / max(altura, largura * 9/16)
    if not .1 <= zoom <= 5 or not -5 <= y <= 12:
        raise ValueError('Escala incompatível com a câmera. Confira o enquadramento dos atores.')
    camera = [dict(t=t, x=0., y=y, zoom=zoom, corte=False) for t in (0., duracao)]
    atores = [_trilha(p, j, largura, fps, medidas[j], escala) for j, p in enumerate(pontos)]
    return dict(duracao=duracao, atores=atores, camera=camera, eventos=[])
