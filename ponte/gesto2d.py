"""Cinemática plana independente de câmera, desenho e ordem dos quadros."""
from itertools import combinations
from math import cos, hypot, isfinite, radians, sin, sqrt

import numpy as np


def _projetar(ponto, discos, limite_y):
    """Ponto mais próximo dentro dos alcances simultâneos e acima do piso.

    No plano o mínimo é interior, uma projeção numa borda ou uma
    interseção de duas bordas. Assim não há dependência de iterações.
    """
    def viavel(p):
        return p[1] <= limite_y + 1e-10 and all(
            hypot(*(p-c)) <= r + 1e-10 for c, r in discos)

    if viavel(ponto):
        return ponto
    candidatos = [np.array([ponto[0], limite_y])]
    for c, r in discos:
        v = ponto-c
        d = hypot(*v)
        if d:
            candidatos.append(c + v*(r/d))
        h = r*r - (limite_y-c[1])**2
        if h >= 0:
            for sinal in (-1, 1):
                candidatos.append(np.array([c[0]+sinal*sqrt(h), limite_y]))
    for (a, r), (b, s) in combinations(discos, 2):
        d = hypot(*(b-a))
        if not d or d < abs(r-s) or d > r+s:
            continue
        eixo = (b-a)/d
        x = (d*d + r*r - s*s)/(2*d)
        meio = a + eixo*x
        normal = np.array([-eixo[1], eixo[0]])*sqrt(max(0., r*r-x*x))
        candidatos.extend((meio-normal, meio+normal))
    return min(filter(viavel, candidatos), key=lambda p: hypot(*(p-ponto)), default=None)


def _cadeia(origem, alvo, comprimento, dobra):
    """Dois ossos iguais. Joelho e cotovelo dobram em sentidos opostos."""
    v = alvo-origem
    d = hypot(*v)
    eixo = v/d if d > 1e-12 else np.array([0., 1.])
    d = min(d, comprimento)
    normal = np.array([eixo[1], -eixo[0]])*dobra
    meio = origem + .5*(eixo*d + normal*sqrt(max(0., comprimento**2-d*d)))
    return meio, origem + eixo*d


def _apoio(quadril, pes, perna):
    # A pelve conserva pelo menos a altura de uma coxa para que mesmo
    # um joelho completamente dobrado não ultrapasse o chão.
    limite = -.5*perna
    q = _projetar(quadril, [(pe, perna) for pe in pes], limite)
    if q is not None:
        return q, pes
    # Passada impossível. Priorizar o pé apoiado sobre o suspenso.
    # Com dois apoios, encurtar a passada sem levantar nenhuma sola.
    if abs(pes[0][1]-pes[1][1]) > .005:
        q = _projetar(quadril, [(max(pes, key=lambda p: p[1]), perna)], limite)
    else:
        q = np.array([quadril[0], min(limite, max(quadril[1], pes[0][1]-.75*perna))])
    ajustados = []
    for x, y in pes:
        dy = min(perna, max(-perna, y-q[1]))
        dx = sqrt(max(0., perna**2-dy*dy))
        ajustados.append(q + [min(dx, max(-dx, x-q[0])), dy])
    return q, ajustados


def resolver(pose, perfil, lado, alvo=None, peso=0.):
    """Gera uma guia de duelo voltada à direita, com o piso em y=0.

    x e alvo são mundiais. As demais distâncias da pose são frações da
    estatura, com alturas positivas para cima e mãos relativas ao peito
    em y positivo para baixo. O erro mede a distância mundial ao alvo.
    """
    s, braco, perna, tronco = (float(perfil.get(k, 1.)) for k in
                                ('escala', 'braco', 'perna', 'tronco'))
    if lado not in (-1, 1) or not all(isfinite(v) and v > 0 for v in (s, braco, perna, tronco)):
        raise ValueError('Informe lado ±1 e proporções positivas e finitas.')
    braco, perna, tronco = .32*braco, .49*perna, .262*tronco
    ang = radians(pose['inclinacao'])
    origem = np.array([lado*pose['x'], 0.])
    peito = tronco*np.array([sin(ang), -cos(ang)])
    ombro = peito + [-.033, .035]
    pes = [np.array([x, -max(.05, h)]) for x, h in (pose['pe'], pose['pe2'])]
    q, pes = _apoio(np.array([0., -pose['altura']]), pes, perna)
    mao = _cadeia(ombro, peito + pose['mao'], braco, -1)[1]
    peso = min(1., max(0., peso))
    if alvo is not None:
        meta = (np.asarray(alvo)*[lado, 1]-origem)/s
        destino = meta.copy()
        destino[1] = min(0., destino[1])
        # Buscar a menor transferência de peso que permita o contato.
        # Se impossível, aproximar ao máximo conservando os dois apoios.
        base = [(pe, perna) for pe in pes] + [(q, .10)]
        centro = destino-ombro
        fim = _projetar(q, base + [(centro, braco)], -.5*perna)
        if fim is None:
            fim = _projetar(centro, base, -.5*perna)
        contato = _cadeia(ombro, destino-fim, braco, -1)[1]
        q = q + peso*(fim-q)
        mao = mao + peso*(contato-mao)

    def mundo(ponto):
        return tuple(map(float, origem + s*ponto))

    p = dict(s=s, quadril=mundo(q), peito=mundo(q+peito), piso=0.,
             cabeca=mundo(q+peito+[.126*sin(ang)+.029, -.136*cos(.7*ang)]),
             angulo=ang, rosto=radians(pose['rosto']), lamina=-.83,
             vento=float(pose.get('vento', .25)), forca=float(pose.get('forca', .2)),
             erro_contato=0.)
    for suf, pe in zip(('', '2'), pes):
        joelho, tornozelo = _cadeia(q, pe, perna, 1)
        giro = min(.62, max(0., -tornozelo[1]-.05)*2.7)
        ponta = tornozelo + [.104*cos(giro)-.033*sin(giro), .104*sin(giro)+.033*cos(giro)]
        raiz = peito + [.033, .007] if suf else ombro
        alvo_mao = peito + pose['mao2'] if suf else mao
        cotovelo, punho = _cadeia(raiz, alvo_mao, braco, -1)
        p['joelho'+suf] = mundo(joelho)
        p['tornozelo'+suf] = mundo(tornozelo)
        p['ponta'+suf] = mundo(ponta)
        p['ombro'+suf] = mundo(q+raiz)
        p['cotovelo'+suf] = mundo(q+cotovelo)
        p['mao'+suf] = mundo(q+punho)
        if not suf and alvo is not None:
            p['erro_contato'] = s*hypot(*(q+punho-meta))
    return p
