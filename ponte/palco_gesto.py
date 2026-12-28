"""Render an articulated motion score without depending on previous frames."""
from math import cos, sin, tau, hypot, exp

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw

import cinetica
import corpo_acao
import elenco2d
import filme as f
import fotografia
import vesper
from arena import Arena
from tempo_gesto import Movimento


def _ponto(xy):
    return tuple(round(float(a)) for a in xy)


def _projetar(p, escala, centro, piso):
    q = {k: (centro+x*escala, piso+y*escala) for k, v in p.items()
         if isinstance(v, tuple) for x, y in [v]}
    return {**p, **q, 's': escala*p['s'], 'piso': piso}


class Palco:
    def __init__(self, w, h, cena):
        self.c, self.w, self.h = cena, w, h
        self.artes = elenco2d.carregar(cena) if cena.personagens else []
        self.m = Movimento(cena.gesto, self.artes)
        self.m.conferir()
        self.arena = Arena(w, h, cena.semente, f.recurso(cena.fundo_duelo, f.FOTOS) if cena.fundo_duelo else None)
        self.ruido = np.random.default_rng(cena.semente).random((56, 4))
        self.origens = {}
        for j, e in enumerate(self.m.partitura.eventos):
            p = self.m.guias(e.t)[e.ator]
            x, y = p['punho']
            if e.tipo == 'poeira':
                x, y = max((p['apoio'], p['apoio2']), key=lambda v:v[1])
                y = 0.
            self.origens[j] = ((1-2*e.ator)*x, y)

    def _efeitos(self, imagem, t, atores, s, cx, piso, ativos):
        luz = np.zeros_like(imagem)
        for j, e, u in ativos:
            cor = (42, 179, 255) if not e.ator else (255, 77, 126)
            lado = 1-2*e.ator
            x, y = self.origens[j]
            if e.tipo == 'carga':
                x, y = atores[e.ator]['punho']
                x *= lado
            if e.tipo == 'disparo':
                x += lado*u*2.1
                y -= u*.24
            centro = np.array((cx+s*x, piso+s*y))
            def linha(a, b, rgb, largura=.004):
                cv.line(luz, _ponto(a), _ponto(b), rgb, max(1, round(s*largura)), cv.LINE_AA)
            if e.tipo in ('disparo', 'carga'):
                # The core grows from the solved wrist. Leave gaps between arcs for the fingers.
                r = (.028+.066*min(1., u*1.6) if e.tipo == 'carga' else .082)*s
                if e.tipo == 'disparo':
                    for k in range(7):
                        v = .21+.28*sin(k*3+t*19)**2
                        linha(centro, centro+s*np.array((-lado*min(v, 2.1*u), .013*(k-3))), cor)
                for k in range(6):
                    a = t*(7.+k%3)+tau*k/6
                    pts = []
                    for b in np.linspace(0, 2.7, 14):
                        rr = r*(.7+.26*sin(2*b+a)+.09*cos(8*b-3*a))
                        pts.append(_ponto(centro+rr*np.array([cos(b+a), sin(b+a)])))
                    cv.polylines(luz, [np.int32(pts)], False, cor, max(1, round(.005*s)), cv.LINE_AA)
                cv.circle(luz, _ponto(centro), max(1, round(.24*r)), (250, 253, 255), -1, cv.LINE_AA)
            elif e.tipo == 'choque':
                if u < .22:
                    cv.circle(luz, _ponto(centro), max(1, round(.042*s*(1-u))), (255, 244, 210), -1, cv.LINE_AA)
                for a, b, c, d in self.ruido:
                    v = np.array([cos(a*tau), sin(a*tau)])
                    curva = centro+[0, s*.28*u*u]
                    ponta = curva+v*s*((.22+b*.54)*(2*u-u*u)+.04)
                    tom = tuple(round(ch*(1-u)**.8) for ch in (255, 143+105*c, 75+80*d))
                    linha(ponta, ponta-v*s*(.012+c*.15)*(1-u), tom, .002+d*.004)
            else:
                for a, b, c, d in self.ruido[:26]:
                    ponto = centro+s*np.array([(a-.5)*(.09+u*.54), -b*(.12+c*.1)*sin(u*2.8)])
                    tom = tuple(round(ch*(1-u)) for ch in (110, 88, 77))
                    cv.circle(luz, _ponto(ponto), max(1, round(s*.021*d*(1+u))), tom, -1, cv.LINE_AA)
        # Blur only the light pass, at reduced resolution.
        mini = cv.resize(luz, (self.w//4, self.h//4), interpolation=cv.INTER_AREA)
        brilho = cv.GaussianBlur(mini, (0, 0), min(12, max(1., .006*s)))
        tela = cv.addWeighted(imagem, 1, cv.resize(brilho, (self.w, self.h)), 1.05*self.c.intensidade, 0)
        return cv.addWeighted(tela, 1, luz, self.c.intensidade, 0)

    def quadro(self, t):
        ativos = [(j, e, (t-e.t)/e.duracao) for j, e in enumerate(self.m.partitura.eventos)
                  if e.t <= t < e.t+e.duracao]
        choque = max((exp(-12*u) for _, e, u in ativos if e.tipo == 'choque'), default=0.)
        x, y, zoom = self.m.camera.ler(t)
        s = self.h*zoom/1.5
        cx = self.w*.5-s*x
        piso = self.h*.5+s*y
        if self.c.fundo_duelo:
            # Use the supplied location throughout the shot, without native scenery over it.
            z = 1.07+.13*zoom
            mat = np.float32([[z, 0, self.w*(1-z)*.5-x*.16*s],
                              [0, z, self.h*(1-z)*.5+(y-.5)*.16*s]])
            img = Image.fromarray(cv.warpAffine(self.arena.panorama, mat, (self.w, self.h),
                                                 borderMode=cv.BORDER_REFLECT_101))
        else:
            # Keep foreground geometry in front of the near plane during close-ups.
            fundo = min(s, self.h*1.10)
            img = self.arena.quadro(t, x, fundo, self.h*.5+fundo*y, choque)
            if fundo < s:
                k = s/fundo
                mat = np.float32([[k, 0, (1-k)*self.w*.5], [0, k, (1-k)*self.h*.5]])
                img = Image.fromarray(cv.warpAffine(np.asarray(img), mat, (self.w, self.h)))
        atores = self.m.guias(t)
        antes = self.m.guias(max(0, t-.045))
        for i, p in enumerate(atores):
            centro = self.w-1-cx if i else cx
            q = _projetar(p, s, centro, piso)
            antigo = _projetar(antes[i], s, centro, piso)
            if i:
                img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            sombra = dict(q, tornozelo=q['apoio'], tornozelo2=q['apoio2'])
            cinetica.sombra(ImageDraw.Draw(img, 'RGBA'), sombra, piso)
            tom = (37, 172, 255) if i == 0 else (255, 80, 153)
            fotografia.arrastar(img, dict(q, mao=q['punho']), dict(antigo, mao=antigo['punho']), tom, .52)
            if self.artes:
                self.artes[i].desenhar(img, q, t, 'final')
            else:
                artista = corpo_acao if self.c.gesto.internos[i] == 'hana' else vesper
                velocidade = hypot(*(np.subtract(p['peito'], antes[i]['peito'])))
                artista.desenhar(img, q, t, min(1., .23+velocidade*6), .3+.62*choque)
            if i:
                img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        rgb = np.asarray(img)
        return self._efeitos(rgb, t, atores, s, cx, piso, ativos) if ativos else rgb
