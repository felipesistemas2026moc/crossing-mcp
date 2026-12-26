"""Hana em movimento. Desenho vetorial articulado em milésimos da estatura."""
from __future__ import annotations

from functools import lru_cache
from math import atan2, ceil, cos, floor, hypot, pi, sin

import cv2 as cv
import numpy as np
from PIL import Image, ImageColor

from personagem import _curva, _mix


_TINTA = '#10172d'
_LUA = '#93f5ef'
_SOL = '#fff8c6'
_OURO = '#ffc666'
_COBRE = '#b25d3e'
_PELE = '#ffdfbe'
_MEIA = '#e89982'
_MAR = '#176481'
_NOITE = '#113452'
_CIRCULO = np.column_stack((np.cos(np.linspace(0, 2*pi, 40)),
                            np.sin(np.linspace(0, 2*pi, 40)))).astype('f')


@lru_cache(maxsize=512)
def _rgb(cor, longe):
    r, g, b = ImageColor.getrgb(cor)
    if longe:
        return round(.52*r+5), round(.6*g+7), round(.72*b+13)
    return r, g, b


class _Cel:
    """Sistema local: o eixo y acompanha o osso e x mede a espessura."""
    def __init__(self, img, xy, escala, ang=0, sy=1., longe=False, vento=None):
        self.img = img
        self.origem = np.array(xy, dtype='f')
        self.escala = escala
        self.longe = longe
        self.vento = vento
        c, s = cos(ang)*escala, sin(ang)*escala
        self.m = np.array(((c, s), (-s*sy, c*sy)), dtype='f')

    def p(self, cor, linha, borda=None, w=2.8):
        pts = _curva(linha) if isinstance(linha, str) else np.asarray(linha, dtype='f')
        if self.vento:
            pts = self.vento(pts)
        pontos = np.rint((pts @ self.m + self.origem)*32).astype(np.int32)
        if cor:
            cv.fillPoly(self.img, [pontos], _rgb(cor,self.longe), cv.LINE_AA, 5)
        if borda:
            cv.polylines(self.img, [pontos], bool(cor), _rgb(borda,self.longe),
                         max(1,round(w*self.escala-.36)), cv.LINE_AA, 5)

    def l(self, cor, w, linha):
        self.p(None, linha, cor, w)

    def e(self, cor, x, y, rx, ry=None, borda=None, w=2):
        self.p(cor, _CIRCULO*(rx,ry or rx)+(x,y), borda, w)


def _estrela(a,x,y,r):
    pts = np.array([[0,-1],[.23,-.23],[.93,0],[.23,.23],[0,1],[-.23,.23],
                    [-.93,0],[-.23,-.23]],dtype='f')*r+(x,y)
    a.p(_OURO,pts,_TINTA,1.9)
    a.p(_SOL,pts[[0,1,2,7,6]])
    a.e('#ffffff',x,y,r*.23)


def _perna(coxa,canela,pe):
    a=coxa
    a.p('#273a55','-55 -10 Q-23 -41 33 -16 C68 25 44 120 33 185 L34 215 Q19 250 -24 244 Q-37 239 -36 201 L-46 140 Q-67 69 -55 -10',_TINTA,3.6)
    a.p('#101d36','-55 -7 Q5 43 37 70 L4 70 31 84 Q-17 96 -22 147 L-11 196 -32 217 -48 132 Q-62 58 -55 -7')
    a.p('#496783','46 48 Q37 99 18 131 L25 165 34 162 Q49 89 46 48')
    a.l('#71b4c5',2,'39 148 Q38 180 30 197')
    a.p('#603c39','-54 80 L45 66 44 83 -51 97',_TINTA,2.8)
    a.l('#e29563',2,'-53 83 42 69')
    a.p('#172738','-45 64 L5 57 10 114 -39 120',_TINTA,3)
    a.p('#995138','-44 65 6 59 7 78 -16 87 -42 85',_TINTA,2)
    a.e(_OURO,-17,78,4)
    a.l('#15213b',3,'-35 179 -5 201 -21 178')
    a.p('#1a3550','-35 194 19 181 40 204 30 237 -13 247 -37 229',_TINTA,3)
    a.p('#446884','-24 200 13 189 32 205 4 202 -16 221')
    a.l(_OURO,3,'-31 216 6 203 34 214')
    a=canela
    a.p('#19334b','-31 0 Q-17 -11 34 -5 L30 29 Q37 34 31 56 L24 79 Q35 112 22 165 L26 204 Q10 232 -31 226 L-24 170 Q-46 96 -36 61 L-42 29 -29 25',_TINTA,3.3)
    a.p('#0c1d32','-31 5 Q-12 24 22 20 L-21 30 16 52 -25 47 -5 66 -18 101 -5 192 -28 203 -23 170 Q-41 99 -34 62 L-40 30 -27 24')
    a.p('#436782','11 27 L28 20 28 42 15 74 21 88 27 99 19 151 3 81 8 54 -14 40 18 44')
    a.p('#20475c','-40 64 Q-7 69 30 49 L33 76 10 92 -37 97',_TINTA,2.6)
    a.l(_OURO,3.7,'-39 68 Q-3 73 29 53')
    a.p('#448b97','-21 99 1 96 17 79 -1 121 5 176 -6 162')
    a.l(_LUA,2.4,'12 88 -3 107 4 168')
    a.p('#89523e','-27 168 22 174 25 189 -27 183',_TINTA,2.6)
    a.p(_OURO,'-13 170 4 171 6 187 -12 185')
    a.p('#5a3d3a','-9 173 1 174 2 182 -8 181')
    a=pe
    a.p('#18283f','-28 -14 L12 -25 34 -8 57 -7 Q91 -13 96 13 L96 24 74 31 37 30 22 24 12 29 -26 28 -33 18',_TINTA,3.4)
    a.p('#396278','-24 -10 4 -22 28 -8 16 -8 35 4 0 3 -16 9')
    a.p('#3b5a76','57 -5 Q85 -10 92 10 L69 10 52 5')
    a.l('#141724',7,'-29 19 15 19 43 23 76 23 94 18')
    a.l('#cf8b5b',3.2,'-29 12 18 13 44 18 75 18 95 13')
    a.l('#74c4cc',2.5,'69 -4 Q84 -4 88 4')
    for x in (24,35,46):
        a.l('#edc486',2.7,[(x,-9),(x-12,1)])


def _braco(a,b,m,longe):
    a.p('#4e758a' if longe else '#f3d5a4','-36 0 Q-37 -37 -7 -39 C23 -44 41 -23 39 11 L32 44 36 60 26 74 30 92 22 137 Q26 164 4 173 L-25 164 Q-36 140 -30 110 L-36 81 -31 57 Q-42 33 -36 0',_TINTA,3.5)
    a.p('#243a50' if longe else '#ab6959','-33 5 Q-25 -36 -7 -34 C-32 -10 -22 26 17 41 L-4 37 25 54 -19 46 -4 62 -9 91 13 125 -10 114 7 129 -18 124 -10 150 14 154 -15 166 -28 154 -28 114 -34 81 -29 58')
    a.p('#629da5' if longe else '#fff2ce','-12 -33 Q23 -46 36 -9 L34 30 14 -8 13 5 -16 -16')
    a.l('#fffbce' if not longe else '#84b2c3',3,'-31 -11 Q-25 -33 -5 -35')
    a.l('#844b4f' if not longe else '#1f3149',2.1,'-28 106 -17 95 10 95')
    a.p(_MAR,'-37 15 Q4 29 39 11 L35 37 1 54 -35 39',_TINTA,2.8)
    a.l(_LUA,3,'-36 17 Q6 34 37 14')
    _estrela(a,0,34,14)
    a.p('#4d3843','-32 67 L32 78 31 95 -34 84',_TINTA,2.6)
    a.l(_OURO,2.5,'-33 71 29 82')
    a.p('#182d44','-26 119 5 133 25 119 25 154 Q0 189 -29 153',_TINTA,2.5)
    a.l('#8d6049',3,'-26 123 -1 135 23 125')
    b.p('#19344f','-26 -8 Q-2 -20 25 -8 Q36 34 21 81 L16 138 -17 140 -22 97 Q-36 41 -26 -8',_TINTA,3.4)
    b.p('#081a34','-24 -5 -10 16 -1 76 12 114 1 131 -15 135 -20 93')
    b.p('#39768b','-11 7 L7 14 25 -3 25 37 9 87 4 38')
    b.l('#9af4e7',3,'17 11 8 28 13 49')
    b.l('#6793a1',2.3,'-23 -5 Q-31 8 -26 18')
    b.p('#794132','-31 20 3 31 30 22 30 36 2 47 -31 35',_TINTA,2.3)
    b.l(_OURO,3,'-30 24 3 35 28 27')
    b.p('#246079','-24 78 12 62 24 69 20 93 3 100 -23 96',_TINTA,2.4)
    b.p('#543435','-21 109 20 105 24 132 -22 136',_TINTA,2.7)
    b.l(_OURO,3.3,'-20 114 20 110')
    b.l('#cd8963',2.5,'-20 130 19 127')
    m.p('#163049','-17 -26 18 -24 27 -4 18 21 -11 27 Q-23 26 -25 12 L-24 -11',_TINTA,3.4)
    m.p('#47768c','-17 -20 14 -18 -5 1 -21 9')
    if longe:
        for i in range(4):
            x=-21+10*i
            r=(18,26,31,20)[i]
            m.p(_MEIA,[(x,11),(x+10,10),(x+10,r),(x+4,r+6),(x,r+4)],_TINTA,2)
    else:
        for i in range(4):
            x=-20+10*i
            y=13-abs(i-2)*2
            m.p(_PELE,[(x,y),(x+10,y-1),(x+9,y+12),(x+2,y+13),(x-1,y+8)],'#572b30',1.8)
        m.p(_PELE,'17 -11 Q30 -3 26 8 L10 15 Q2 14 5 6 L13 0',_TINTA,2.2)
    m.l(_OURO,3,'-19 -13 -5 -7 11 -13')


def _casaco(a,t,vento,forca,mov=None):
    # As abas abrem pelo lado de trás do cinto, separadas da faixa de seda.
    aba=28*sin(8*t-.6)+(39*mov[3] if mov is not None else 0)
    a.p(_NOITE,[(-47,128),(-90-61*vento,196),(-195-45*vento,249+aba),
                (-229-72*vento,307-80*vento+aba),(-147,290+aba),
                (-157,311+aba),(-79,288+aba*.7),(-24,215)],_TINTA,3.8)
    a.p('#317f91',[(-62,163),(-151-45*vento,238),(-220-59*vento,285-58*vento+aba),
                     (-150,264+aba),(-110,222),(-142,248+aba)])
    a.l('#f5af55',3,[(-213-70*vento,300-79*vento+aba),(-146,284+aba),(-86,263+aba*.45)])
    a.p('#111f38','-50 162 Q-66 177 -66 246 L-33 275 51 257 58 204 27 170',_TINTA,4)
    a.p('#365473','-1 199 47 193 53 241 28 230 5 233 36 222')
    a.p('#0b1930','-53 -13 L-6 -44 42 -26 48 9 Q74 58 56 85 L41 114 38 181 -51 195 -62 111 -71 53',_TINTA,3.4)
    a.p('#225576','8 7 39 -9 46 23 Q69 59 53 76 L41 78 33 95 25 73')
    a.p('#103049','18 101 52 87 41 114 37 158 23 151 38 135 16 140 33 118')
    a.l('#496a80',2.3,'16 91 48 83')
    # Colete duplo com lapela contrastante e gola alta.
    a.p('#17647a','-72 -25 Q-10 -51 31 -20 L3 11 15 65 11 111 16 156 6 217 -16 263 -90 319 -134 323 -99 241 -76 139 -88 64 Q-98 12 -72 -25',_TINTA,3.7)
    a.p('#10324b','-83 36 L-38 32 -6 65 7 81 -26 78 0 95 -20 119 2 108 -14 130 -47 157 -33 164 -62 208 -37 218 -84 271 -108 283 -94 222 -75 141')
    a.p('#288ca0','-72 -14 L-15 -30 -29 -1 7 40 -27 24 -59 68 -55 44 -82 19')
    a.p('#4399a0','-20 79 -3 96 -26 133 -12 103')
    a.l('#53bdd0',3,'-84 62 -76 124 -68 141 -80 182')
    a.p('#f7ddae','3 -29 28 -13 3 14 16 57 21 119 13 160 2 146 9 105 -9 69 -29 26 -8 27 -36 5',_TINTA,3)
    a.p('#c79473','-29 6 2 18 -4 26 10 48 -13 24 -7 27')
    a.p('#fffae1','-14 -10 8 -23 16 -10 0 4 -28 2')
    a.l(_OURO,2.8,'18 59 21 114 17 159')
    a.l('#62c6d0',3,'-4 205 -23 255 -97 308 -121 312')
    a.p('#834735','-68 -10 -40 -25 -17 24 -4 63 -44 111 -62 103 -32 58',_TINTA,3)
    a.l('#e29965',3,'-43 -18 -13 60 -52 106')
    a.p(_OURO,'-32 36 -10 29 -2 55 -24 62',_TINTA,2.2)
    a.p('#774737','-27 40 -13 35 -8 51 -21 56')
    a.e(_TINTA,-12,82,18)
    a.e(_OURO,-12,82,15)
    a.e('#165a68',-12,82,12)
    _estrela(a,-12,82,10)
    if forca>.01:
        a.e(_LUA,-12,82,forca*7)
        a.e('#ffffff',-12,82,forca*4)
    a.p('#662932','-78 143 Q-22 165 46 139 L50 177 Q-4 208 -81 181',_TINTA,3.6)
    a.p('#c43c38','-76 148 Q-21 165 45 143 L45 154 -1 169 -55 164')
    a.p('#773a32','-79 156 Q-21 176 50 148 L55 174 Q5 204 -82 181',_TINTA,3.4)
    a.l('#ce8158',3.1,'-77 161 Q-20 180 48 152')
    a.p(_OURO,'14 157 51 148 57 177 20 187',_TINTA,2.8)
    a.p('#363347','21 161 46 155 49 173 25 179')
    a.l(_OURO,3,'34 167 51 164')
    for x in (-6,-20,-34):
        a.e(_OURO,x,177,3.3)
    a.p('#6a3632','-90 155 -49 160 -54 217 -99 212',_TINTA,3.3)
    a.p('#a35940','-92 155 -45 158 -50 180 -73 188 -95 176',_TINTA,2.8)
    a.l('#fdaf68',2.8,'-91 158 -50 163')
    a.e(_OURO,-72,178,4.5)


def _faixa(img,origem,u,t,vento,forca,mov=None):
    from cinetica import tecido
    # Duas ondas em sentidos de curvatura opostos percorrem a seda.
    # A coordenada longitudinal também controla o atraso de cada ponto.
    for i in (1,0):
        d=np.linspace(0.,1.,44)
        onda=9.1*t-7.6*d+i*1.34
        y=(.45-.63*vento+i*.11)*335*d
        y+=np.sin(onda)*d**.76*(33+29*vento)+11*np.sin(2*onda)*d+24*i*d
        x=-d*(324+138*vento-63*i)-11*np.sin(5*t-3*d)*d
        x,y=tecido(x,y,d,mov,1.-.18*i)
        r=(23-8*i)*(1-.29*d)*(1+.32*np.cos(onda+.35))
        r*=np.minimum(1.,(1-d)*6)
        def trilha(f):
            return np.column_stack((x, y+r*f))
        a=_Cel(img,origem,u)
        a.p('#8f203d' if i else '#dd2639',
            np.vstack((trilha(-1),trilha(1)[::-1])),_TINTA,3.7)
        a.p('#4c1535' if i else '#921937',
            np.vstack((trilha(.37+.32*np.sin(onda)),trilha(.93)[::-1])))
        a.p('#cf3442' if i else '#ff6750',
            np.vstack((trilha(-.86),trilha(-.7+.28*(1+np.cos(onda)))[::-1])))
        a.l('#f88d52' if forca<.5 else _OURO,2.4,trilha(-.84)[8:39])
        if not i:
            a.l('#fcbb68',2.8,[trilha(-.89)[33],trilha(.91)[31]])
            a.l('#fcbb68',2.1,[trilha(-.89)[35],trilha(.91)[33]])


def _gola(a):
    a.p('#991636','-71 -49 33 -73 52 -56 59 -27 31 18 -24 2 -82 -10 -94 -35',_TINTA,3.7)
    a.p('#e4323e','-85 -37 Q-12 -68 38 -60 L53 -39 Q6 -10 -78 -19')
    a.p('#ff7555','-70 -31 Q-42 -43 10 -43 L-2 -39 35 -44 49 -38 10 -27')
    a.p('#641731','-72 -19 Q5 -1 54 -38 L29 8 27 0 0 0 11 -5')
    a.l('#eb433d',3,'-52 -8 Q21 12 46 -23')
    a.p('#cc263c','-69 -40 -93 -52 -110 -33 -100 -9 -73 -17',_TINTA,2.9)
    a.p('#ff7459','-91 -46 -105 -34 -96 -32 -81 -41')
    a.p('#971a36','-104 -23 -75 -34 -82 -17 -96 -12')


def _rosto(a,t,forca):
    # Perfil em três quartos. A pálpebra de trás é encurtada pela perspectiva.
    a.p(_PELE,'-54 7 Q-60 -68 11 -72 C71 -78 86 -42 79 -12 L77 2 Q77 7 90 15 L81 21 83 30 80 34 81 41 74 49 Q71 68 60 69 L24 65 -21 44 -42 29',_TINTA,3)
    a.p(_MEIA,'-48 -20 Q-10 -52 65 -49 L81 -15 67 -27 64 -12 44 -23 27 -15 15 -2 4 -10 -5 2 -16 7 0 39 27 57 55 67 24 63 -29 37')
    a.p('#fff1d6','44 -14 65 -11 72 4 65 18 53 17 59 7')
    a.p('#ec977b','76 8 88 15 80 20 73 18 78 16')
    a.l('#a55356',1.8,'77 18 81 19')
    a.p('#ffaf86','33 18 Q49 14 58 18 L55 21 26 24')
    a.l('#cb766a',1.8,'31 22 35 19')
    a.l('#cb766a',1.8,'38 21 42 18')
    a.p('#cf6f69','69 39 78 38 78 42 71 43')
    abertura=forca*(.72+.28*sin(t*13.3))
    a.p('#812b3d',[(53,31),(65,28),(81,29),(79,29+9*abertura),(67,29+10*abertura)],
        '#512536',1.6)
    if abertura>.16:
        a.p('#fff7e3',[(58,30),(65,29),(79,29),(78,29+5*abertura),(65,29+5*abertura)])
    a.l('#fff6d8',2.1,'53 56 Q62 59 66 55')
    # Piscar curto, suprimido durante o ataque.
    fase=(t+1.21)%3.17
    k=1-max(0,1-abs(fase-2.36)/.081)*(1-forca)
    a.l('#39203a',2.5,'69 -10 76 -21')
    # Reflexo principal da íris voltado para o golpe.
    def olho(pts):
        x,y=pts.T
        return np.column_stack((x, 6+(y-6)*k))
    a.vento=olho
    a.p('#fffff3','69 -2 78 -10 76 5 72 6',_TINTA,1.8)
    a.p('#633537','73 -4 77 -9 76 4 73 4')
    a.l('#3c192c',3,'69 -4 78 -12 84 -13')
    a.p('#fffdf1','13 -13 Q29 -13 58 -1 L61 5 C51 10 39 14 26 10 Q18 6 13 -13',_TINTA,2.3)
    a.p('#d6c5cc','16 -10 47 -3 55 0 Q29 -3 21 4')
    a.p('#552234','33 -8 Q41 -9 55 -3 Q59 12 43 12 Q30 12 33 -8')
    a.p(_mix('#cc5621','#ffc633',forca),'34 -3 52 -2 Q53 10 45 10 Q34 10 34 -3')
    a.p(_mix('#ffb92a','#ffffc1',forca),'35 0 Q41 7 53 1 C51 12 35 12 35 0')
    a.e('#351429',45,.3,4.4-forca*2,6.7)
    a.e('#fffbe0',38,-3,3.7)
    a.e('#ffffff',51,4,1.9)
    a.p('#26162c','9 -21 20 -15 Q41 -12 62 0 L61 3 Q32 -9 18 -7 L13 -3 11 -11 3 -15 14 -14')
    a.l('#793343',1.7,'29 11 Q37 15 46 12')
    a.vento=None
    a.p('#392039',[(-1,-30),(19,-32-5*forca),(56,-14),(63,-8+3*forca),
                    (51,-11),(18,-26-3*forca),(2,-26)])
    a.l('#ad6255',1.7,'37 -18 Q51 -13 56 -8')
    a.p(_PELE,'-24 2 Q-36 -12 -46 2 C-52 15 -33 33 -19 28',_TINTA,2.5)
    a.p('#d77670','-40 5 Q-34 -2 -26 10 L-31 10 -24 21 -35 15')
    a.e(_OURO,-29,27,5,borda=_TINTA)
    a.l(_OURO,2.5,'-29 31 -34 44')
    _estrela(a,-34,48,8)


def _cabelo(a,t,vento,forca,frente,mov=None):
    def sopro(pts):
        x,y=pts.T
        folga=np.clip((-x-42)/129,0,1)
        franja=np.clip((y+79)/91,0,1)*np.clip(1-abs(x-24)/75,0,1)
        onda=np.sin(t*10.3+x*.021-y*.03)
        dx=folga*(-31*vento+6*onda)+franja*(-7*vento+4*onda)
        dy=folga*(-30*vento+13*onda+6*np.sin(t*7.2+x*.08))+franja*4*onda
        if mov is not None:
            dx+=mov[0]*(16*folga+5*franja)
            dy+=mov[1]*(29*folga+6*franja)
        return np.column_stack((x+dx,y+dy))
    a.vento=sopro
    if not frente:
        a.p('#10233f','57 -58 Q78 -21 60 31 L67 59 44 51 50 71 12 51 -20 59 -9 73 Q-51 82 -93 60 L-87 74 Q-119 63 -128 47 L-167 53 -137 27 -193 23 Q-154 12 -145 -22 L-174 -15 -138 -46 Q-102 -86 -64 -91 L-90 -105 Q-37 -108 -13 -98 C20 -99 46 -88 57 -58',_TINTA,3.6)
        a.p('#125674','-43 -82 Q-109 -83 -163 -22 L-132 -34 -160 4 -120 -17 Q-139 8 -171 20 L-110 11 -135 29 -76 4')
        a.p('#276f81','-78 20 Q-123 32 -153 48 Q-114 40 -80 44 L-104 50 -67 66 -58 45')
        a.p('#0a1733','-33 48 -54 41 -67 54 -57 64 -85 49 -57 61 -47 70 -19 67')
        a.l('#48bbc5',2.4,'-165 -23 Q-100 -84 -72 -69')
        a.l('#67cfcf',2.7,'-178 20 Q-149 15 -131 0')
        a.l('#2d7191',3.2,'-92 56 Q-64 75 -31 66')
        return
    a.p('#145773','-14 -92 Q-58 -111 -105 -114 Q-64 -120 -5 -95',_TINTA,2.3)
    a.p('#21869a','-25 -90 Q-57 -111 -49 -131 Q-62 -112 -36 -88',_TINTA,2.3)
    a.p('#125572','-111 -26 Q-108 -85 -32 -97 C33 -112 87 -77 93 -34 L102 -13 85 -20 87 -6 Q67 -15 61 -39 L58 -22 Q40 -34 37 -54 Q8 -20 -2 -16 L-1 -29 Q-14 -17 -14 6 L-21 -3 Q-28 20 -15 38 L-26 32 -15 49 Q-55 22 -47 -4 L-67 22 Q-54 48 -44 54 L-77 43 -67 58 Q-108 45 -102 8 L-119 29 -115 8 Q-137 24 -164 22 L-127 -2 -139 -3 -110 -29',_TINTA,3.2)
    a.p('#2395a1','-108 -40 Q-75 -104 1 -94 Q40 -94 69 -65 L40 -76 49 -68 21 -73 30 -64 -1 -71 -40 -57 -36 -68 -80 -52 -62 -67 -89 -53')
    a.p('#113751','89 -21 72 -43 67 -57 77 -49 62 -69 Q61 -40 86 -9')
    a.p('#10233c','60 -28 Q42 -51 44 -67 L39 -57 44 -44')
    a.p('#19364e','34 -57 Q13 -28 -4 -21 L9 -44 -14 -21 -9 -43 -36 -6 -42 -19 -49 -3 -45 14 -31 32 -38 1 -31 9 -27 -17 -20 -6 -11 -21 -1 -30')
    a.p('#10304a','-85 -34 Q-88 -9 -130 7 L-113 1 -141 16 -114 9 -101 4 -112 19 -76 -7 -89 15 -65 1 -48 -23 -75 -5 -56 -37')
    a.p('#1c7691','-96 -22 -69 -41 -41 -38 -75 -17 -57 -20 -77 -7 -94 -1 -88 -15 -129 0')
    a.p('#2aa4ad','16 -74 -4 -52 9 -58 -21 -34 -10 -50 -44 -30 -22 -59')
    a.p('#55bfbd','-70 -70 Q-32 -99 12 -86 L-2 -82 -27 -81 -21 -85')
    a.p(_mix('#5cc9c2',_LUA,forca),'-12 -60 -2 -66 -9 -59 7 -62 -8 -53 -6 -58 -19 -52')
    a.p('#7bd3c5','56 -68 66 -63 71 -54 62 -59 64 -56')
    a.l(_LUA,2.5,'-99 -55 Q-69 -98 -14 -95')
    a.l('#182439',2.5,'19 -72 Q-3 -88 -33 -77')
    a.l('#182439',2.1,'-66 -39 Q-87 -21 -115 -18')
    a.l('#60c1cd',2.4,'42 -54 Q57 -30 66 -19')
    a.l('#266984',3,'-98 18 Q-86 38 -66 45')
    a.p('#195775','-68 -11 Q-75 41 -125 45 Q-93 50 -71 28 L-73 38 Q-56 22 -59 0',_TINTA,2.4)
    a.l('#51c5c5',2.1,'-72 11 Q-80 36 -111 43')
    a.p('#116384','-25 -29 Q-12 -14 -17 6 Q-16 14 -13 19 Q-25 11 -25 -6',_TINTA,2.1)
    a.l('#368d9e',2.2,'-22 -16 -20 4')
    a.l(_mix('#62c2c1',_SOL,forca),2.4,'21 -85 Q54 -83 77 -54')
    # O broche de duas estrelas é o mesmo da versão em primeiro plano.
    a.vento=None
    a.l(_TINTA,8,'-75 -18 -22 -41')
    a.l(_OURO,4.5,'-74 -18 -23 -41')
    a.l(_SOL,1.8,'-74 -20 -25 -42')
    _estrela(a,-40,-34,15)
    _estrela(a,-66,-23,9)


def desenhar(img:Image.Image,p:dict,t:float,vento:float,forca:float)->None:
    """Desenha em RGB sem alterar as posições ou precisar dos quadros anteriores."""
    s=float(p['s'])
    if s<=0:
        return
    vento=max(0.,min(1.,vento))
    forca=max(0.,min(1.,forca))
    # Apenas a região ocupada pela personagem é superamostrada. A duplicação
    # exata dos pixels mantém o cenário intacto fora das silhuetas desenhadas.
    nomes=['quadril','peito','cabeca']
    nomes.extend(n+lado for lado in ('','2') for n in
                 ('ombro','cotovelo','mao','joelho','tornozelo','ponta'))
    xs,ys=zip(*(p[n] for n in nomes))
    mov=p.get('inercia')
    x0=max(0,floor(min(min(xs)-.16*s,p['peito'][0]-.69*s,p['cabeca'][0]-.3*s)))
    x1=min(img.width,ceil(max(xs)+.21*s))
    y0=max(0,floor(min(min(ys)-.21*s,p['peito'][1]-.42*s)))
    y1=min(img.height,ceil(max(max(ys)+.12*s,p['peito'][1]+.43*s)))
    if x1<=x0 or y1<=y0:
        return
    ss=3 if s<680 else (2 if s<1450 else 1)
    a=np.asarray(img.crop((x0,y0,x1,y1)))
    tela=cv.resize(a,((x1-x0)*ss,(y1-y0)*ss),interpolation=cv.INTER_NEAREST)
    pos={n:((p[n][0]-x0)*ss,(p[n][1]-y0)*ss) for n in nomes}
    u=s*ss/1000

    def osso(i,j,tamanho,longe=False):
        x,y=pos[i]
        dx,dy=pos[j][0]-x,pos[j][1]-y
        escala=max(.25,hypot(dx,dy)/(tamanho*u))
        return _Cel(tela,pos[i],u,atan2(-dx,dy),escala,longe)

    def braco(lado):
        longe=bool(lado)
        om,cot,mao=('ombro'+lado,'cotovelo'+lado,'mao'+lado)
        dx=pos[mao][0]-pos[cot][0]
        dy=pos[mao][1]-pos[cot][1]
        _braco(osso(om,cot,150,longe),osso(cot,mao,150,longe),
               _Cel(tela,pos[mao],u,atan2(-dx,dy),longe=longe),longe)

    def perna(lado):
        longe=bool(lado)
        jo,tor,po=('joelho'+lado,'tornozelo'+lado,'ponta'+lado)
        dx=pos[po][0]-pos[tor][0]
        dy=pos[po][1]-pos[tor][1]
        rot=atan2(dy,dx)-atan2(33,104)
        bota=_Cel(tela,pos[tor],u,rot,1.6,longe)
        # O eixo vai até a ponta do pé. O bico do desenho repousa em (94,21).
        bota.m[0]*=max(.45,min(1.28,hypot(dx,dy)/(u*hypot(104,33))*104/94))
        _perna(osso('quadril',jo,220,longe),osso(jo,tor,220,longe),bota)

    tronco=osso('peito','quadril',250)
    ang=p['angulo']
    origem=pos['peito']+np.array((-83,-31)) @ tronco.m
    _faixa(tela,origem,u,t,vento,forca,mov)
    braco('2')
    perna('2')
    perna('')
    _casaco(tronco,t,vento,forca,mov)
    pescoco=osso('cabeca','peito',145)
    pescoco.p(_MEIA,'-29 14 24 22 Q17 75 42 120 L-29 125 -46 115 Q-18 78 -29 14',_TINTA,3)
    pescoco.p('#a34650','-25 46 19 49 25 82 -27 96')
    cabeca=_Cel(tela,pos['cabeca'],u,p['rosto'])
    _cabelo(cabeca,t,vento,forca,False,mov)
    _gola(_Cel(tela,pos['peito'],u,ang))
    cabeca.vento=None
    _rosto(cabeca,t,forca)
    _cabelo(cabeca,t,vento,forca,True,mov)
    braco('')
    final=cv.resize(tela,(x1-x0,y1-y0),interpolation=cv.INTER_AREA) if ss>1 else tela
    img.paste(Image.fromarray(final),(x0,y0))
