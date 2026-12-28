"""Interpolate targets in world space, then solve. No pose raster is blended."""
from bisect import bisect_right
from math import hypot

import numpy as np
from gesto2d import resolver


class Curva:
    """Shape-preserving cubic Hermite, with one-sided tangents at cuts."""
    def __init__(self, tempos, valores, cortes=()):
        self.t = tempos
        self.val = np.asarray(valores, dtype=np.float64)
        self.cortes = set(cortes)
        self.m = np.zeros_like(self.val)
        h = np.diff(tempos)[:, None]
        d = np.diff(self.val, axis=0)/h
        for i in range(len(tempos)):
            inicio = not i or i in self.cortes
            fim = i == len(tempos)-1 or i+1 in self.cortes
            if inicio and fim:
                continue
            if inicio or fim:
                self.m[i] = d[i if inicio else i-1]
                continue
            a, b = d[i-1], d[i]
            w1, w2 = 2*h[i]+h[i-1], h[i]+2*h[i-1]
            np.divide((w1+w2)*a*b, w1*b+w2*a, out=self.m[i], where=a*b > 0)

    def ler(self, t):
        i = max(0, bisect_right(self.t, t)-1)
        if i+1 == len(self.t) or i+1 in self.cortes:
            return self.val[i].copy()
        h = self.t[i+1]-self.t[i]
        u = max(0., (t-self.t[i])/h)
        k = u*u*(3-2*u)
        return ((1-k)*self.val[i]+k*self.val[i+1] +
                h*u*(1-u)*((1-u)*self.m[i]-u*self.m[i+1]))


class Movimento:
    def __init__(self, encenacao, artes=()):
        self.partitura = encenacao.partitura
        self.artes = artes
        self.perfis = [p.model_dump() for p in encenacao.perfis]
        self.curvas = []
        for i, poses in enumerate(self.partitura.atores):
            lado = 1-2*i
            # A planted ankle must stay in world space even while the pelvis accelerates.
            def chaves(p):
                return [p.x, p.altura, p.inclinacao, p.rosto, *p.mao, *p.mao2,
                        p.x+lado*p.pe[0], p.pe[1], p.x+lado*p.pe2[0], p.pe2[1]]
            self.curvas.append(Curva([p.t for p in poses], [chaves(p) for p in poses]))
        camera = self.partitura.camera
        self.camera = Curva([c.t for c in camera], [[c.x, c.y, c.zoom] for c in camera],
                            [i for i, c in enumerate(camera) if c.corte])
        self.contatos = {}
        for e in self.partitura.eventos:
            if e.tipo == 'choque':
                ps = self._guias(e.t)
                self.contatos[e.t] = ((ps[0]['quadril'][0]-ps[1]['quadril'][0])*.5,
                                      (ps[0]['peito'][1]+ps[1]['peito'][1])*.5)

    def _guias(self, t, alvo=None, peso=0.):
        guias = []
        for i, curva in enumerate(self.curvas):
            a = curva.ler(t)
            lado = 1-2*i
            k = lado/self.perfis[i]['escala']
            pose = dict(x=a[0], altura=a[1], inclinacao=a[2], rosto=a[3],
                        mao=a[4:6], mao2=a[6:8], pe=((a[8]-a[0])*k, a[9]),
                        pe2=((a[10]-a[0])*k, a[11]))
            p = resolver(pose, self.perfis[i], lado, alvo, peso)
            if self.artes:
                # Resolve the actual imported skeleton before positioning any VFX.
                arte = self.artes[i]
                q, _, punho = arte.adaptar(p)
                p['punho'] = punho
                for j, suf in enumerate(('', '2')):
                    idx = 13 if (j == 0) == arte.d.espelhar else 10
                    pos = (q[idx]-arte.rig.p[18])*p['s']*arte.d.escala/arte.rig.alt
                    p['apoio'+suf] = (p['quadril'][0]+(-1 if arte.d.espelhar else 1)*pos[0],
                                      p['quadril'][1]+pos[1])
            else:
                p.update(punho=p['mao'], apoio=p['tornozelo'], apoio2=p['tornozelo2'])
            guias.append(p)
        return guias

    def guias(self, t):
        for instante, alvo in self.contatos.items():
            k = max(0., 1-abs(t-instante)/.11)
            if k:
                return self._guias(t, alvo, k*k*(3-2*k))
        return self._guias(t)

    def conferir(self):
        contatos = []
        for evento in self.partitura.eventos:
            if evento.tipo == 'poeira':
                p = self.guias(evento.t)[evento.ator]
                if max(p['apoio'][1], p['apoio2'][1]) < -.115*p['s']:
                    raise ValueError(f'GESTO_APOIO: poeira sem apoio em {evento.t:.3f} s. Marque o pouso.')
        for t in sorted(self.contatos):
            a, b = (p['punho'] for p in self.guias(t))
            erro = hypot(a[0]+b[0], a[1]-b[1])
            if erro > .025:
                raise ValueError(f'GESTO_ALCANCE: em {t:.3f} s restam {erro:.3f} alturas entre os punhos. '
                                 'Aproxime os atores ou ajuste os apoios antes do golpe.')
            contatos.append(dict(t=t, distancia=round(erro, 6)))
        return contatos
