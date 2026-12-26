"""Lume, personagem vetorial original. A fala movimenta apenas este desenho."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from functools import lru_cache
import math
import re
import subprocess
import unicodedata

import cv2 as cv
import numpy as np

import filme
import midia


@dataclass(frozen=True)
class Boca:
    abertura: float = 0.
    largura: float = 1.
    dentes: float = 0.
    energia: float = 0.
    visema: str = 'repouso'
    emocao: str = 'natural'
    intensidade: float = 0.
    elenco: dict | None = field(default=None, compare=False, repr=False)

    def para(self,nome):
        """A voz única mantém o seletor falar. Em diálogo, somente a pista do ator."""
        return self if self.elenco is None else self.elenco.get(nome.strip().casefold(),Boca())


# Abertura, largura, dentes visíveis e duração relativa no português falado.
FORMAS = {
    'a': (1., 1.01, .45, 1.5), 'e': (.61, 1.09, .66, 1.25),
    'i': (.34, 1.17, .85, 1.2), 'o': (.86, .65, .17, 1.4),
    'u': (.51, .48, .09, 1.15), 'pbm': (0., .94, 0., .76),
    'fv': (.18, .95, .98, .85), 'ch': (.34, .78, .86, .85),
    's': (.21, 1.03, .95, .74), 'l': (.44, .97, .62, .73),
    'fala': (.72, 1., .47, .6)}


def visemas(texto):
    """Aproximação ortográfica. Não tenta inferir a identidade de quem fala."""
    s = unicodedata.normalize('NFD', texto.casefold().replace('ç', 's'))
    s = re.sub(r'([qg])u(?=[ei])', r'\1', re.sub('[^a-z]', '', s))
    tokens = re.findall('ch|lh|nh|rr|ss|[a-z]', s)
    formas = []
    for i, letra in enumerate(tokens):
        if letra == 'h':
            continue
        if letra in ('a', 'e', 'i', 'o', 'u'):
            tipo = letra
        elif letra in ('p', 'b', 'm'):
            tipo = 'pbm'
        elif letra in ('f', 'v'):
            tipo = 'fv'
        elif letra in ('ch', 'j', 'x'):
            tipo = 'ch'
        elif letra in ('s', 'z', 'ss') or (letra == 'c' and i+1 < len(tokens) and tokens[i+1] in ('i','e')):
            tipo = 's'
        elif letra in ('l', 'lh', 'n', 'nh', 'd', 't'):
            tipo = 'l'
        else:
            tipo = 'fala'
        if not formas or formas[-1] != tipo:
            formas.append(tipo)
    return formas


def _envoltoria(path, duracao, cancel):
    # PCM mono, janelas de 10 ms. Só os níveis e a energia dos agudos são retidos.
    cmd = midia.BASE + midia.entrada(path) + ['-map', '0:a:0', '-vn', '-t', f'{duracao:.7f}',
          '-ac', '1', '-ar', '16000', '-af', 'highpass=f=70', '-f', 's16le', 'pipe:1']
    energias, timbres = [], []
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, creationflags=midia.FLAGS) as proc:
        try:
            while True:
                if cancel():
                    raise InterruptedError('Leitura da narração cancelada.')
                buf = proc.stdout.read(320*200)
                if not buf:
                    break
                x = np.frombuffer(buf, '<i2').astype(np.float32)/32768
                x = np.pad(x, (0, -len(x) % 160)).reshape(-1, 160)
                rms = np.sqrt(np.mean(x*x, axis=1))
                alta = np.sqrt(np.mean(np.diff(x, axis=1)**2, axis=1))
                energias.append(rms)
                timbres.append(np.clip(alta/(rms+.001), 0, 1))
            if proc.wait(timeout=8) or not energias:
                raise ValueError('Narração sem áudio legível para o apresentador.')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    rms = np.concatenate(energias)
    topo = max(.008, float(np.percentile(rms, 94)))
    base = max(.0018, min(topo*.12, float(np.percentile(rms, 12))*1.5))
    energia = np.clip((rms-base)/(topo-base), 0., 1.)**.59
    curva = np.convolve(np.pad(energia, (4, 4)), [.03,.06,.12,.18,.22,.18,.12,.06,.03], 'valid')
    timbre = np.convolve(np.pad(np.concatenate(timbres), (1, 1)), [.25,.5,.25], 'valid')
    return curva, timbre


class Fala:
    def __init__(self, plano, palavras, cancel=lambda: False):
        self.inicio = plano.inicio_voz
        self.energia = self.agudos = ()
        self.inicios, self.eventos = [], []
        self.dialogo = None
        if not plano.voz or plano.volume_voz <= 0:
            return
        if getattr(plano,'dialogo',None):
            from dialogo import ler
            self.dialogo = ler(plano)
            if self.dialogo is not None:
                return
        path = filme.recurso(plano.voz, filme.AUDIOS)
        duracao = plano.resumo()['duracao']-self.inicio
        self.energia, self.agudos = _envoltoria(path, duracao, cancel)
        self._preparar(palavras,duracao)

    @classmethod
    def de_curvas(cls,energia,agudos,palavras):
        """Usa a gravação individual anterior à mistura, inclusive em falas simultâneas."""
        self = cls.__new__(cls)
        self.inicio,self.dialogo = 0.,None
        self.inicios,self.eventos = [],[]
        self.energia,self.agudos = energia,agudos
        self._preparar(palavras,len(energia)/100)
        return self

    def _preparar(self,palavras,duracao):
        # Ombros, mãos e sobrancelhas respondem à frase, sem saltar a cada fonema.
        janela = np.hanning(37)
        self.gestos = np.convolve(np.pad(self.energia,(18,18)), janela/janela.sum(), 'valid')
        # A linha do tempo já deslocou os horários do SRT pelo início da voz.
        for palavra in palavras:
            a, b = palavra['inicio'], palavra['fim']
            if a > self.inicio+duracao or len(self.eventos) >= 54000:
                break
            if b < self.inicio:
                continue
            partes = visemas(palavra['texto'])
            maximo = max(2, math.ceil((b-a)*30))
            if len(partes) > maximo:
                partes = [partes[i] for i in np.linspace(0,len(partes)-1,maximo,dtype=int)]
            peso = sum(FORMAS[v][3] for v in partes)
            for v in partes:
                fim = a+(b-palavra['inicio'])*FORMAS[v][3]/peso
                self.eventos.append((a, fim, v))
                a = fim
        self.eventos.sort()
        self.inicios = [v[0] for v in self.eventos]

    def boca(self, t):
        if self.dialogo is not None:
            return self.dialogo.boca(t-self.inicio)
        n = int(math.floor(100*(t-self.inicio)))
        if n < 0 or n >= len(self.energia):
            return Boca()
        gesto = float(self.gestos[n])
        if self.energia[n] < .038:
            return Boca(energia=gesto)
        e, agudo = float(self.energia[n]), float(self.agudos[n])
        i = bisect_right(self.inicios, t)-1
        if i < 0 or t >= self.eventos[i][1]:
            return Boca(e*(.97-.62*agudo), .91+.19*agudo, .34+.46*agudo, gesto, 'fala')
        a, b, v = self.eventos[i]
        abrir, largura, dentes = FORMAS[v][:3]
        # Coarticulação curta nos limites, sem perder a oclusão de /p/, /b/ e /m/.
        if v != 'pbm':
            for j, d in ((i-1, t-a), (i+1, b-t)):
                if 0 <= j < len(self.eventos) and d < .028:
                    x, y, viz = self.eventos[j]
                    if min(abs(x-b), abs(y-a)) > .04:
                        continue
                    k = .48*(1-d/.028)
                    outro = FORMAS[viz]
                    abrir += k*(outro[0]-abrir)
                    largura += k*(outro[1]-largura)
                    dentes += k*(outro[2]-dentes)
        return Boca(abrir*(.2+.8*e), largura, dentes, gesto, v)


def _aura(im, centro, raio, cor, ganho):
    h, w = im.shape[:2]
    x, y = centro
    r = max(2, round(raio))
    a, b = max(0, x-r), max(0, y-r)
    alvo = im[b:max(0, y+r), a:max(0, x+r)]
    if not alvo.size:
        return
    yy, xx = np.ogrid[b:b+alvo.shape[0], a:a+alvo.shape[1]]
    k = np.maximum(0, 1-((xx-x)**2+(yy-y)**2).astype(np.float32)/(r*r))**3
    cv.add(alvo, (k[...,None]*(np.float32(cor)*ganho)).astype(np.uint8), dst=alvo)


@lru_cache(maxsize=2)
def _ceu(w, h, semente):
    rng = np.random.default_rng(semente)
    altura = np.linspace(0, 1, h)
    cores = [(15,24,69), (44,54,121), (139,100,172), (247,150,128), (255,193,133)]
    faixas = np.stack([np.interp(altura, [0,.3,.57,.77,1], col) for col in zip(*cores)], axis=1)
    tela = np.repeat(faixas[:,None,:].astype(np.uint8), w, axis=1)
    lado = min(w, h)
    lua = round(w*.82), round(h*.18)
    _aura(tela, lua, .21*lado, (192,174,255), .16)
    r = max(5, round(lado*.047))
    copia = tela.copy()
    cv.circle(tela, lua, r, (255,241,191), -1, cv.LINE_AA)
    recorte = np.zeros((h,w), np.uint8)
    cv.circle(recorte, (lua[0]+round(.44*r), lua[1]-round(.24*r)), r, 255, -1, cv.LINE_AA)
    cv.copyTo(copia, recorte, tela)
    for _ in range(105):
        x, y = int(rng.random()*w), int(rng.random()*.63*h)
        tam = rng.uniform(.0008, .0028)*lado
        if math.hypot(x-lua[0], y-lua[1]) > r:
            cv.circle(tela,(x,y),max(1, round(tam)),(184,190,245),-1,cv.LINE_AA)
    x = np.arange(w, dtype=np.float32)/w
    for j, cor in enumerate(((100,78,139), (65,61,119), (35,56,96), (20,49,73), (13,38,57))):
        base = .69+j*.066
        topo = h*(base-.08*np.cos(x*6.28+j*1.2)+.021*np.sin(x*14+j)-.19*(2*x-1)**4)
        pts = np.column_stack([np.arange(w), topo]).astype(np.int32)
        cv.fillPoly(tela, [np.vstack([pts, [w,h],[0,h]]).astype(np.int32)],cor,cv.LINE_AA)
        if j > 0:
            for xpos in rng.integers(0,w,round(56*w/lado)):
                pos = round(float(topo[xpos]))
                alt = max(3, round(lado*rng.uniform(.02,.11)*(1+1.1*abs(2*xpos/w-1))))
                for d in (.0,.24,.44):
                    largura = alt*(.1+.14*d)
                    tri = [(xpos,pos-alt*(1-d)),(xpos-largura,pos-alt*(.48-d)),
                           (xpos+largura,pos-alt*(.48-d))]
                    cv.fillConvexPoly(tela, np.int32(tri), cor, cv.LINE_AA)
    return cv.GaussianBlur(tela, (0,0), max(.6, lado*.0017))


class _Pincel:
    """Desenha volumes na posição atual das articulações do personagem."""
    def __init__(self, im, x, y, escala, inclinacao=0.):
        self.im, self.x, self.y, self.k = im, x, y, escala
        self.co, self.si = math.cos(inclinacao), math.sin(inclinacao)
        self.angulo = math.degrees(inclinacao)

    def p(self, x, y):
        return (round(self.x+self.k*(x*self.co-y*self.si)),
                round(self.y+self.k*(x*self.si+y*self.co)))

    def oval(self, x, y, rx, ry, cor, giro=0):
        cv.ellipse(self.im, self.p(x,y), (max(1,round(self.k*rx)), max(1,round(self.k*ry))),
                   giro+self.angulo, 0, 360, cor, -1, cv.LINE_AA)

    def volume(self, x, y, rx, ry, sombra, luz, borda=0):
        if borda:
            self.oval(x, y, rx+borda, ry+borda, (47,33,63))
        cx, cy = self.p(x, y)
        a, b = max(2,round(rx*self.k)), max(2,round(ry*self.k))
        x0, y0 = max(0,cx-a-2), max(0,cy-b-2)
        roi = self.im[y0:cy+b+3, x0:cx+a+3]
        if not roi.size:
            return
        yy, xx = np.ogrid[y0:y0+roi.shape[0], x0:x0+roi.shape[1]]
        X, Y = np.float32(xx-cx)/a, np.float32(yy-cy)/b
        z = 1-X*X-Y*Y
        k = np.sqrt(np.maximum(0,z))
        lambert = np.clip(.25+.78*k-.18*X-.27*Y+.14*np.exp(-np.abs(z)*19), 0, 1)
        tint = np.float32(sombra)+lambert[...,None]*(np.float32(luz)-np.float32(sombra))
        peso = np.clip(z*(min(a,b)*.44)+.5, 0, 1)
        roi[:] = (roi*(1-peso[...,None])+tint*peso[...,None]).astype(np.uint8)

    def curva(self, a, b, c, cor, esp):
        k = np.linspace(0,1,22)[:,None]
        xy = (1-k)**2*np.array(a)+2*k*(1-k)*np.array(b)+k**2*np.array(c)
        pts = np.int32([self.p(x,y) for x,y in xy])
        cv.polylines(self.im, [pts], False, cor, max(1,round(self.k*esp)), cv.LINE_AA)

    def poligono(self, pts, cor):
        cv.fillPoly(self.im, [np.int32([self.p(*p) for p in pts])], cor, cv.LINE_AA)


def _olho(p, lado, t, piscar, fala, boca):
    x, y = lado*100, -12
    emocao = boca.emocao
    intensidade = boca.intensidade
    tensao = {'raiva':1.,'firmeza':.72,'medo':-.67,'tristeza':-.94}.get(emocao,0.)*intensidade
    alto = 73*(1-piscar)*(1+intensidade*{'surpresa':.15,'medo':.12,'tristeza':-.16,'raiva':-.17,'carinho':-.1}.get(emocao,0.))
    if alto < 12:
        p.curva((x-45,y+5),(x,y+26),(x+45,y+5),(70,37,60),10)
    else:
        p.oval(x, y-3, 58, alto+6, (106,56,49))
        p.oval(x, y, 57, alto, (255,252,224))
        olho = x-5*lado + 7*math.sin(1.4*t+.3)*math.cos(.62*t)
        p.oval(olho, y+2, 42, alto*.87, (49,34,57))
        p.oval(olho, y+alto*.13, 35, alto*.7, (39,108,116))
        p.oval(olho, y, 30, alto*.65, (28,22,50))
        p.oval(olho-14, y-alto*.41, 13, alto*.2, (255,255,249))
        p.oval(olho+13, y+alto*.29, 6, alto*.09, (158,240,236))
    sobrancelha = -112-fala*12+4*math.sin(t*3+lado)-intensidade*(22 if emocao in ('surpresa','medo') else 0)
    declive = lado*(5+19*tensao)
    p.curva((x-36,sobrancelha+declive),(x,sobrancelha-22),
            (x+36,sobrancelha-declive),(113,60,50),11)


def _boca(p, boca):
    largura = 61*boca.largura
    alto = 6+42*boca.abertura
    y = 86+alto*.31
    sentimento = boca.intensidade*{'tristeza':-25,'raiva':-19,'medo':-20,'firmeza':-13,'carinho':7,'alegria':10}.get(boca.emocao,0)
    if boca.abertura < .065:
        p.curva((-50,80),(0,111+2*sentimento),(50,80),(82,36,55),9)
        return
    # O lábio superior e a mandíbula têm curvas independentes.
    xx = np.linspace(-1., 1., 41)
    r = np.sqrt(np.maximum(0., 1-xx*xx))
    sorriso = (9+sentimento)*(1-boca.abertura*.72)*r
    superior = y+sorriso-alto*.69*r
    inferior = y+sorriso+alto*1.30*r
    def faixa(a, b, cor):
        pts = list(zip(xx*largura,a))+list(zip(xx[::-1]*largura,b[::-1]))
        p.poligono(pts, cor)
    faixa(superior-3, inferior+4, (130,50,59))
    faixa(superior, inferior, (71,26,53))
    faixa(inferior-alto*.69*r**2, inferior, (239,91,112))
    if boca.dentes > .18:
        faixa(superior, superior+min(15,alto*.75)*boca.dentes*r, (255,246,211))


def quadro(c, t, u, w, h, boca):
    """Recompõe céu, asas, tronco e articulações em cada instante absoluto."""
    aa = min(2., max(1., 760/min(w,h)))
    W, H = round(w*aa), round(h*aa)
    res = min(1., 1920/max(W,H))
    ceu = _ceu(round(W*res), round(H*res), c.semente)
    im = ceu.copy() if res == 1 else cv.resize(ceu, (W,H), interpolation=cv.INTER_CUBIC)
    lado = min(W,H)
    for j in range(31):
        x = round(W*(.5+.49*math.sin(j*37.3+t*.11)))
        y = round(H*(.66+.30*math.sin(j*17+t*.29)))
        luz = .52+.45*math.sin(t*2.6+j)
        _aura(im, (x,y), lado*(.016+.026*luz), (255,173,74), luz*.55)
        cv.circle(im, (x,y), max(1,round(lado*.004*luz)), (255,238,148), -1, cv.LINE_AA)
    lateral = (c.titulo or c.detalhe) and W > H*1.2
    centro = (.714 if c.posicao == 'esquerda' else .286) if lateral and c.posicao != 'centro' else .5
    boca = boca.para('Lume')
    gesto = boca.energia
    k = min(H, W*1.025)/1000
    if c.movimento in ('aproximar','afastar'):
        k *= .91+.095*(u if c.movimento == 'aproximar' else 1-u)
    x = W*centro + k*11*math.sin(1.27*t)
    y = H*(.425 if W >= H else .46) + k*(10*math.sin(2*t)+3*math.sin(4*t))
    p = _Pincel(im,x,y,k)
    for d in (-1,1):
        giro = -d*(31+13*math.sin(t*13))
        p.oval(214*d,258,74,168,(90,158,191),giro)
        p.oval(216*d,250,64,151,(151,220,221),giro)
        p.oval(232*d,231,35,91,(191,247,233),giro)
        p.curva((131*d,346),(200*d,252),(260*d,175),(88,163,185),6)
        p.oval(78*d,470+6*math.sin(t*2.5+d),60,44,(31,34,68),-d*12)
        p.oval(79*d,461+6*math.sin(t*2.5+d),52,30,(50,84,100),-d*12)
    p.volume(0,336,159,148,(18,36,64),(33,165,153),8)
    p.oval(0,377,94,78,(18,77,93))
    p.oval(0,365,89,75,(44,133,131))
    p.curva((0,316),(0,387),(0,431),(19,88,104),8)
    for d in (-1,1):
        an = .55+(.43+.46*math.sin(t*2+d))*gesto
        mx, my = d*(194+71*math.sin(an)), 253+74*math.cos(an*2)+d*37
        if d == 1:
            my -= 125*max(0, math.sin(t*2.1))**3
        for esp, cor in ((72,(24,37,69)),(59,(26,121,124))):
            p.curva((d*116,286),(d*206,357),(mx,my),cor,esp)
        p.volume(mx,my,42,46,(203,84,42),(255,217,90),5)
        p.oval(mx-d*32,my-9,17,18,(255,193,87))
    # Cachecol e bússola.
    p.poligono([(-68,223),(-202,240),(-284,215+22*math.sin(4*t)),(-252,268),
                (-277,292),(-174,303),(-61,278)],(192,53,72))
    p.curva((-100,223),(-187,270),(-248,242+12*math.sin(4*t)),(255,130,87),14)
    p.oval(0,225,170,64,(127,39,61))
    p.oval(0,216,170,58,(235,72,68))
    p.curva((-130,239),(-33,269),(115,246),(255,135,91),10)
    p.volume(0,263,44,44,(162,72,42),(255,210,87),5)
    p.oval(0,263,32,32,(31,58,79))
    p.poligono([(0,232),(8,255),(29,263),(7,271),(0,293),(-7,271),(-29,263),(-7,255)],(255,231,149))
    # Cabeça, antenas e olhar têm ritmos diferentes do movimento do tronco.
    p = _Pincel(im, x+k*7*math.sin(2.4*t), y-k*5*gesto, k, .053*math.sin(2.15*t)+.024*gesto)
    for d in (-1,1):
        a = d*(171+15*math.sin(3*t+d))
        b = -302+10*math.cos(3*t+d)
        p.curva((71*d,-161),(80*d,-282),(a,b),(42,31,66),20)
        p.curva((72*d,-162),(81*d,-282),(a,b),(133,87,67),8)
        _aura(im,p.p(a,b),k*(103+9*math.cos(t*4+d)),(252,167,74),.72)
        p.volume(a,b,31,31,(233,96,44),(255,236,118),4)
        p.oval(a-8,b-8,11,11,(255,255,210))
    p.volume(0,0,255,218+7*boca.abertura,(204,80,38),(255,204,75),8)
    p.volume(0,35,226,166+5*boca.abertura,(244,137,61),(255,234,147))
    p.oval(-64,-159,60,13,(255,235,135),-14)
    p.oval(-140,-125,14,8,(255,241,163),-23)
    pulso = (t+.2*math.sin(t*1.2))%3.32
    piscar = math.exp(-((pulso-2.5)/.074)**2)
    for d in (-1,1):
        p.oval(d*168,65,42,22,(251,137,79),d*7)
        for j in range(3):
            p.oval(d*(147+j*19),63+(j%2)*7,4,4,(208,95,54))
        _olho(p,d,t,piscar,gesto,boca)
    _boca(p,boca)
    return im if (w,h) == (W,H) else cv.resize(im,(w,h),interpolation=cv.INTER_AREA)
