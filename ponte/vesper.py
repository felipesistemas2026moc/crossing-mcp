"""Vesper, duelista do eclipse. Ilustração vetorial articulada para o Crossing."""
from __future__ import annotations

from math import atan2, ceil, cos, floor, hypot, sin

import cv2 as cv
import numpy as np
from PIL import Image

from corpo_acao import _Cel
from personagem import _mix


_TINTA='#150f2a'
_BREU='#241c3b'
_UVA='#47205e'
_IRIS='#723898'
_LILAS='#bf90ef'
_SOL='#ffeaba'
_OURO='#edb453'
_BRONZE='#9a552a'
_PELE='#d89870'
_SOMBRA='#9a4c49'
_LUZ='#ffe5bc'
_GELO='#7cffff'


def _lua(a,x,y,r,cor):
    """Disco eclipsado com dois entalhes e cristal central."""
    a.e(_BREU,x,y,r*1.11,borda=_TINTA,w=3)
    a.e(_OURO,x,y,r)
    a.e(_IRIS,x+r*.33,y-r*.27,r*.82)
    a.e(_BREU,x+r*.33,y-r*.27,r*.64)
    a.p(cor,[(x+r*.25,y-r*.84),(x+r*.58,y-r*.22),
             (x+r*.25,y+r*.28),(x-.07*r,y-.22*r)])
    a.p(_SOL,[(x-r*.92,y-.24*r),(x-.64*r,y+.15*r),(x-.9*r,y+.38*r)])


def _perna(a,b,c):
    # Calça justa. As pregas dobram antes da placa lateral da coxa.
    a.p('#352844','-56 -6 Q-27 -46 42 -18 Q68 19 51 105 L43 130 43 151 32 192 31 224 10 245 -31 234 -34 204 -47 169 -37 147 -54 111 Q-71 17 -56 -6',_TINTA,3.7)
    a.p('#1a1631','-56 3 Q-47 41 31 55 L-17 62 17 75 -23 78 -3 143 -17 154 14 171 -10 169 -4 211 -30 210 -43 168 -36 149 -51 112')
    a.p('#645480','41 13 Q62 44 47 95 L32 144 33 121 9 139 25 87 20 67 39 62 3 43 33 45')
    a.l('#bc93e5',2.4,'47 31 Q57 72 38 124')
    a.p(_UVA,'-62 51 -9 71 15 104 -19 154 -52 135 -37 118 -56 108',_TINTA,3)
    a.p(_IRIS,'-54 60 -12 74 4 103 -16 95 -37 114')
    a.l(_OURO,4.2,'-56 71 -5 93 -36 124')
    a.l(_BRONZE,2.9,'-48 132 -20 147 -4 127')
    a.p('#16102a','-40 176 35 164 33 181 -36 192',_TINTA,2.2)
    a.l(_BRONZE,3,'-37 180 34 168')
    a.p(_BREU,'-34 202 13 184 45 198 39 226 11 250 -30 237',_TINTA,3.1)
    a.p('#715493','-31 205 14 189 39 199 13 209 2 204')
    a.p(_OURO,'-19 207 13 196 35 203 7 204 12 228')
    a.l('#b283d2',2.4,'-26 229 2 242')
    b.p('#28213d','-31 -6 Q11 -18 31 -4 L36 42 Q42 72 23 140 L21 163 28 188 25 221 Q-2 240 -28 222 L-22 170 -30 118 Q-45 74 -31 -6',_TINTA,3.5)
    b.p('#17162d','-26 0 -10 8 -11 76 5 165 -18 175 -33 80')
    b.p('#68477e','-10 26 Q21 32 31 12 L33 62 20 130 16 91 7 114')
    b.p('#57306d','-35 21 -1 36 34 8 35 51 9 85 -7 76 -28 93 -43 67',_TINTA,3)
    b.p('#9864b0','-32 27 -2 40 29 16 22 39 -3 50')
    b.p(_OURO,'-36 35 -2 51 35 26 15 58 12 50 2 58 8 86 -11 56')
    b.p(_SOL,'-24 43 -2 51 25 35 -3 55')
    b.l('#b18ad8',2.7,'19 71 11 111 19 147')
    b.l(_OURO,3.5,'-33 89 -17 134 -23 160')
    b.p('#130f29','-25 157 21 146 28 169 -19 185',_TINTA,2.6)
    b.l(_BRONZE,3.6,'-25 163 21 151')
    b.p(_OURO,'-12 158 0 153 6 168 -7 175',_TINTA,2)
    b.p('#624878','-23 191 4 183 26 196 2 190 10 198')
    c.p('#221b39','-34 -16 -10 -26 17 -20 39 3 84 4 111 14 109 24 Q79 36 35 27 L14 23 8 31 -32 31 -37 18',_TINTA,3.5)
    c.p('#544068','-30 -14 -7 -22 20 -10 12 -6 43 11 8 7 -27 12')
    c.p('#9476a7','21 -8 42 5 76 6 36 14 0 -2')
    c.p(_IRIS,'-35 -12 -51 -33 -14 -21 -3 -32 17 -11 -19 7',_TINTA,2.7)
    c.p(_OURO,'-44 -26 -17 -16 -2 -27 11 -15 -5 -22 -19 -6')
    c.p(_BRONZE,'70 8 Q93 13 111 7 L108 23 79 27 52 24',_TINTA,2.4)
    c.p(_OURO,'68 8 Q88 12 111 7 L96 16 56 22')
    c.l(_SOL,2.5,'68 9 91 11 110 8')
    c.l('#855080',3,'-35 22 -4 21 5 17 50 23')


def _braco(a,b,m,cor,longe):
    a.p('#2e2247','-36 -23 Q-1 -49 33 -23 L43 25 36 59 38 71 29 89 34 117 29 156 0 175 -26 160 -27 121 -36 84 -41 74 -38 39',_TINTA,3.5)
    a.p('#191531','-34 31 6 51 -16 72 21 87 -17 89 -8 129 21 133 -9 144 -26 139 -24 123 -34 84')
    a.p('#73527d','24 59 31 81 9 101 29 96 29 113 12 108 -4 88')
    a.p(_UVA,'-47 -7 Q-40 -56 7 -48 Q43 -44 46 -5 L48 38 31 55 1 65 -35 51 -54 25',_TINTA,3.6)
    a.p('#965abb','-41 -19 Q-16 -60 22 -37 L38 -7 16 -22 -9 -18 -36 6')
    a.p('#472661','-49 4 0 -31 46 1 46 28 16 46 -12 55 -46 25')
    a.p('#693485','-45 4 2 -26 36 0 15 -3 -19 15 -26 8 -45 17')
    a.p(_BRONZE,'-60 -15 -37 -9 0 -33 37 -13 54 -22 45 12 1 -10 -53 17',_TINTA,2.4)
    a.p(_OURO,'-57 -12 -35 -6 1 -28 36 -9 49 -16 39 0 4 -18 -44 6')
    a.l(_SOL,3.3,'-45 -3 -34 -1 0 -22 23 -12')
    a.l(_OURO,4,'-45 36 -15 55 22 48 44 30')
    _lua(a,-2,14,24,cor)
    a.p('#543569','-33 56 4 67 40 52 38 73 7 90 -38 74',_TINTA,2.7)
    a.l('#da9b45',3.5,'-32 65 6 76 35 63')
    a.p('#392d55','-32 127 0 112 33 131 34 155 0 176 -33 159',_TINTA,2.9)
    a.p('#9271a7','-28 130 -3 117 24 128 0 124 -25 142')
    b.p('#2e203c','-30 -6 Q-5 -16 31 -4 L32 38 17 132 -17 144 -22 108 -35 47',_TINTA,3.5)
    b.p('#534070','-28 17 8 5 26 17 15 68 -6 53')
    b.p('#65267c','-38 -21 -12 7 28 0 33 35 12 94 -13 79 -31 76 -42 36',_TINTA,3.5)
    b.p('#9855ad','-34 -12 -9 10 20 6 -12 23 -28 11 -23 52 -35 39')
    b.p('#2b153b','-33 30 -15 38 4 28 28 23 12 89 -4 73 9 37 -7 48')
    b.p(_OURO,'-37 -14 -14 12 29 2 -3 17 -11 47 -20 20')
    b.p(_SOL,'-34 -8 -13 12 16 6 -15 16')
    b.l(_OURO,4.5,'-34 55 -9 67 10 54 23 50')
    b.l(_LILAS,2.7,'-24 66 7 83 21 72')
    b.p(_BRONZE,'-24 92 1 105 22 95 20 126 -22 128',_TINTA,2.4)
    b.p(_OURO,'-22 98 1 107 21 99 17 113 -14 118')
    b.l(_SOL,2.5,'-19 103 0 109 18 104')
    b.p(_TINTA,'-24 120 21 115 22 129 -20 134')
    m.p('#23172d','-19 -26 17 -27 27 -6 24 15 11 26 -15 28 -30 9 -28 -8',_TINTA,3)
    m.p('#65446b','-16 -19 20 -13 9 -3 -23 7')
    m.l(_OURO,3,'-21 -11 0 -6 12 -11')
    for i in range(4):
        x=-24+11*i
        y=(20,25,24,19)[i]+4*longe
        m.p('#574364',[(x,7),(x+11,6),(x+10,y),(x+3,y+3),(x-1,y-3)],_TINTA,2)
        m.l(_OURO,2.5,[(x,8),(x+8,8)])
    m.p('#52395a','15 -16 Q31 -12 28 3 L15 13 Q1 13 6 4 L13 -1',_TINTA,2.3)
    m.l(_OURO,2.4,'21 0 12 8')


def _manto(a,t,vento,ang,cor,mov=None):
    from cinetica import tecido
    # A extensão do manto responde à inclinação do corpo. Cada aba acumula
    # um atraso próprio até a ponta e se abre mais na corrida.
    impulso=min(1.,vento*.91+abs(ang)*.25)
    u=np.linspace(0,1,52)
    for i in (1,0):
        fase=7.2*t-6.1*u-i*1.76
        x=-u*(178+264*impulso+30*i)+20*np.sin(fase)*u
        y=u*(358-276*impulso+53*i)+u**.83*(40*np.sin(fase)+15*np.sin(1.7*fase))
        y+=64*u*(1-u)*(1-2*impulso)
        x,y=tecido(x,y,u,mov,.73+.14*i)
        raio=(45+47*u-30*i*u)*(1+.23*np.cos(fase+1))
        raio*=np.minimum(1.,(1-u)*5)
        def orla(k):
            return np.column_stack((x+(.88-.76*impulso)*raio*k,
                                    y+(.52+.43*impulso)*raio*k))
        def faixa(c,inicio,fim,ponta=52):
            a.p(c,np.vstack((orla(inicio)[:ponta],orla(fim)[:ponta][::-1])))
        a.p('#491b47' if i else '#572171',
            np.vstack((orla(-1),orla(1)[::-1])),_TINTA,3.7)
        faixa('#792548' if i else '#261536',.05+.35*np.sin(fase),.97)
        faixa('#aa4260' if i else '#8140a0',-.97,-.62+.23*np.cos(fase+.5))
        faixa('#b36975' if i else '#a567c8',-.91,-.84+.11*np.cos(fase-.5),42)
        faixa('#36142e' if i else '#2e1745',-.47+.13*np.sin(fase),-.34+.16*np.sin(fase),36)
        a.l(_BRONZE if i else _OURO,4,orla(.88)[4:51])
        a.l('#eb875c' if i else _SOL,2.6,orla(-.84)[3:49])
        if not i:
            a.p(_OURO,[orla(-.93)[36],orla(.44)[41],orla(.82)[24],
                       orla(.82)[43],orla(0)[51],orla(-.6)[43]])
            a.p(_UVA,[orla(-.65)[40],orla(.4)[43],orla(.6)[40],orla(0)[49]])
            a.p(cor,[orla(-.79)[32],orla(-.19)[36],orla(-.02)[35],orla(-.28)[32]])


def _tronco(a,t,vento,cor,mov=None):
    a.p(_BREU,'-66 145 35 134 Q69 204 56 247 L24 273 -34 275 -71 240',_TINTA,4)
    a.p('#1d142f','-55 215 -3 193 26 231 24 263 -45 247')
    a.p('#523a64','52 181 54 238 36 221 5 227 21 208')
    a.p('#493259','-63 -27 Q-6 -62 42 -29 L65 2 Q90 41 58 88 L50 126 57 178 -57 192 -78 119 -91 48 Q-101 5 -63 -27',_TINTA,4.2)
    a.p('#241633','-77 24 -14 1 34 27 62 82 25 93 49 105 37 128 47 162 -26 170 -73 99')
    a.p('#8b6294','39 -25 Q78 7 72 47 L58 28 50 42 36 7')
    a.p('#623878','14 90 58 81 46 95 9 112')
    a.p('#754493','11 118 49 105 48 124 8 138')
    a.l('#9e73b1',2.7,'28 90 60 78')
    a.l(_OURO,2.8,'15 139 47 122')
    a.p(_IRIS,'-76 -20 Q-47 -46 1 -38 L-6 17 16 54 19 134 -2 201 -3 264 -63 323 -46 278 -116 317 -87 220 -78 178 -65 151 -89 87 -99 42',_TINTA,3.7)
    a.p(_UVA,'-68 -2 -24 25 8 64 -10 122 -4 156 -32 183 -29 248 -80 264 -105 301 -84 225 -79 180 -63 143 -83 88')
    a.p(_BREU,'-70 62 -34 90 -17 94 -34 100 5 132 -27 120 -16 151 -49 144')
    a.p('#9859b9','-75 -13 -20 -35 -40 -8 -14 39 -38 28 -90 11')
    a.l(_OURO,4,'-94 38 -83 92 -69 110')
    a.l('#dda3ff',2.8,'-63 134 -75 179 -89 218')
    a.l(_OURO,4,'-96 292 -37 248 -45 293 -9 256 -10 214')
    a.p(_TINTA,'-38 -10 -10 -32 27 -13 21 8 31 64 3 152 -8 111 2 66 -20 45')
    a.p(_OURO,'-26 5 16 20 22 69 5 109 -4 89 5 64')
    a.p(_SOL,'-20 15 9 32 14 59')
    a.l(_OURO,3.6,'-36 97 Q-9 139 48 57')
    a.l(_BRONZE,2.8,'-40 103 Q-5 154 49 67')
    _lua(a,28,43,16,cor)
    # Cinto com fecho em forma de eclipse.
    a.p('#61264d','-76 132 Q6 157 52 121 L61 172 Q5 213 -79 179',_TINTA,3.5)
    a.p('#b32a57','-76 138 Q-9 158 52 127 L14 155 -27 163 -67 149')
    a.p(_BREU,'-79 151 Q3 179 55 140 L58 170 Q-5 207 -83 176',_TINTA,3)
    a.l(_OURO,4,'-76 158 Q5 179 52 148')
    a.l(_BRONZE,4,'-80 172 Q-7 197 56 163')
    _lua(a,24,170,21,cor)
    for x in (-28,-46,-64):
        a.e(_OURO,x,171-(x+30)**2*.004,3.4)
    ponta=-86-73*vento+13*sin(t*6.3)
    y=267-45*vento+18*sin(t*7.8)+(20*mov[3] if mov is not None else 0)
    a.p('#a52553',[(-65,164),(-72,202),(ponta+18,y),(ponta+8,y-21),
                    (ponta-11,y-8),(-101,195),(-88,164)],_TINTA,2.6)
    a.p('#e45469',[(-76,176),(-87,191),(ponta-2,y-14),(-98,195)])
    a.l(_OURO,2.6,[(ponta-8,y-17),(ponta+13,y-23)])


def _gola(a):
    a.p(_BREU,'-83 -59 Q-60 -81 30 -86 L46 -72 54 -41 14 -16 -66 -32',_TINTA,3.5)
    a.p('#624070','-58 -68 25 -81 42 -74 47 -56 16 -53 38 -64 6 -61')
    a.l(_OURO,3.4,'-62 -68 27 -82 43 -72')
    a.l(_BRONZE,2.8,'-62 -55 26 -71 48 -63')
    a.p('#401b53','-114 -91 -66 -64 1 -41 52 -54 54 -22 30 10 -19 19 -80 -12 -89 -52',_TINTA,3.7)
    a.p('#291535','-96 -75 -65 -58 2 -39 46 -46 19 -20 -50 -46')
    a.p('#813ba9','-93 -64 3 -27 27 -3 -7 -3 -29 -11 -19 9 -77 -23')
    a.p('#643280','-88 -40 -126 -52 -85 6 -40 15 -53 -21',_TINTA,2.8)
    a.l(_OURO,4.8,'-103 -80 -67 -34 -4 -15 24 5 51 -30')
    a.l(_SOL,2.1,'-94 -69 -61 -35 -12 -18')
    a.p(_BRONZE,'-121 -47 -73 -26 -39 9 -79 -10')
    a.p(_OURO,'-116 -44 -74 -22 -66 -9')


def _rosto(a,t,forca,cor):
    a.p(_PELE,'-50 3 -45 -51 Q-17 -84 31 -69 Q78 -59 75 -23 L72 -7 70 1 88 19 76 23 78 30 75 34 76 42 68 54 67 66 46 69 11 55 -21 30 -43 26',_TINTA,3.3)
    a.p(_SOMBRA,'-44 -29 -18 -60 54 -54 71 -24 45 -34 22 -25 8 -14 -6 16 14 43 45 64 10 53 -18 32 -39 23')
    a.p('#efb585','26 -28 49 -39 69 -25 67 3 80 17 66 18 54 24 36 18 22 24 22 1 13 -6')
    a.p('#a15245','66 9 76 17 84 19 74 22 64 20')
    a.l(_LUZ,2.4,'68 3 80 15')
    a.p('#bd775e','17 27 44 17 24 28 24 35')
    a.l('#7c383f',2.3,'27 20 35 34')
    a.l('#f6c596',2.1,'30 20 37 33')
    a.p('#7a3b42','47 42 75 38 68 43')
    boca=forca**1.6*(.86+.14*sin(t*18))
    a.p('#491c36',[(40,29),(49,32),(70,31),(77,30),(74,32+7*boca),(53,33+5*boca)])
    if boca>.17:
        a.p('#fff5de',[(51,32),(75,31),(72,31+5*boca),(54,33+3*boca)])
    a.l('#6d313d',2.5,'42 35 40 29 51 32')
    a.l(_LUZ,2,'48 64 63 62 67 55')
    a.p('#513349',[(4,-26),(15,-31-5*forca),(59,-10+3*forca),
                    (47,-11+3*forca),(17,-24),(3,-20)])
    a.l('#793944',2.1,'64 -9 72 -18')
    # A linha dos cílios se fecha sobre a íris. Não existe salto entre quadros.
    k=1-max(0.,1-abs((t+.4)%3.44-2.01)/.084)*(1-forca)
    def fechar(pts):
        x,y=pts.T
        return np.column_stack((x,4+(y-4)*k))
    a.vento=fechar
    a.p('#ecd4cb','65 -1 72 -9 70 4 66 5',_TINTA,2.1)
    a.l(cor,2.5,'68 0 69 3')
    a.p('#fffefa','11 -10 32 -8 57 1 59 5 40 11 24 9',_TINTA,2.1)
    a.p('#c4bdcd','17 -7 46 -4 22 0')
    a.p('#094274','33 -6 Q44 -7 52 -1 Q55 9 43 10 Q31 11 33 -6')
    a.p(cor,'35 -4 50 0 Q51 7 44 8 Q36 9 35 -4')
    a.p('#baffff','35 0 Q42 4 51 1 Q44 13 35 0')
    a.e('#212745',44,1,3.3-forca,6)
    a.e('#fffdf3',38,-3,3.6)
    a.e('#ffffff',49,4,1.8)
    a.p('#291935','6 -15 23 -14 54 -3 59 3 29 -5 19 -5 24 4 11 -9 -1 -10')
    a.vento=None
    a.l('#914647',1.8,'19 9 29 14 45 12')
    a.p(_PELE,'-24 6 Q-51 -19 -50 0 Q-46 30 -24 29 L-15 22',_TINTA,2.8)
    a.p(_SOMBRA,'-43 0 Q-38 -3 -24 14 L-31 13 -26 24 -38 14')
    a.e(_OURO,-30,25,5,borda=_TINTA)
    a.l(_OURO,2.5,'-30 30 -32 36')
    a.p(_OURO,'-32 34 -24 43 -34 60 -40 43',_TINTA,2.1)
    a.p(cor,'-32 38 -28 44 -33 52 -36 44')


def _cabelo(a,t,vento,forca,mov=None):
    def sopro(pts):
        x,y=pts.T
        k=np.clip((-x-43)/114,0,1)
        franja=np.clip((x-17)/63,0,1)*np.clip((y+78)/90,0,1)
        topo=np.clip((-y-59)/71,0,1)
        onda=np.sin(10.4*t+x*.026-y*.036)
        dx=k*(-18*vento+4*onda)+franja*(4*onda-4*vento)-topo*16*vento
        dy=k*(10*onda-12*vento)+topo*(6*onda-9*forca)+franja*4*onda
        if mov is not None:
            dx+=mov[0]*(13*k+7*topo+4*franja)
            dy+=mov[1]*(20*k+6*topo+5*franja)
        return np.column_stack((x+dx,y+dy))
    a.vento=sopro
    # Nuca curta e risca prateada sobre uma massa de cabelo escura.
    a.p('#5c547c','-27 7 -38 1 -64 14 -56 5 -89 21 -79 5 -110 8 -86 -9 -104 -26 -35 -59 19 -51 -8 -14 -12 18',_TINTA,3)
    a.p('#322b51','-85 -8 -48 -20 -16 -17 -14 8 -33 -8 -48 -6 -37 -13')
    a.l('#cfcaeb',3,'-91 -1 -42 -24 -20 -28')
    a.l('#9480b6',2.5,'-78 6 -56 -4')
    # Crista assimétrica e franja longa de lâmina dupla.
    a.p('#c4cce3','-65 -18 -109 -12 -90 -28 -149 -23 -130 -40 -168 -60 Q-127 -51 -99 -76 L-143 -98 Q-112 -93 -83 -98 L-101 -126 Q-59 -103 -7 -110 L-27 -133 Q20 -122 36 -94 L43 -121 Q65 -103 67 -81 Q95 -75 103 -33 L85 -47 Q99 -18 85 7 L76 -21 Q61 -38 61 -57 L51 -38 47 -57 19 -33 28 -50 -8 -26 0 -41 -21 -19 -20 -4 -34 -16',_TINTA,3.4)
    a.p('#8084aa','73 -79 Q94 -67 98 -40 L81 -55 84 -39 73 -51 77 -41 87 -19 86 -3 80 -23 63 -51')
    a.p('#877da6','-138 -47 -84 -59 -105 -45 -42 -52 -76 -30 -45 -34 -29 -45 -28 -29 -11 -54 23 -66 10 -48 -3 -31 -3 -44 -26 -19 -25 -9 -32 -19 -69 -20 -100 -14 -84 -31 -138 -27 -123 -40')
    a.p('#e6edfb','-138 -62 -112 -64 -91 -81 -84 -71 -51 -87 -84 -91 -70 -97 -91 -114 -58 -103 -41 -94 2 -102 -11 -120 21 -99 30 -86 -12 -86 -53 -73 -30 -77 -56 -65')
    a.p('#f7ffff','-61 -97 Q-27 -88 -2 -100 L-8 -89 16 -90 -16 -83 -27 -87')
    a.p('#ffffff','43 -109 Q63 -84 57 -67 L50 -87 45 -68 25 -62 40 -82')
    a.p('#fcffff','-71 -63 -48 -70 -59 -61 -36 -66 -86 -51')
    a.p('#68698c','-107 -90 -86 -77 -63 -78 -83 -84')
    a.p('#716890','48 -76 25 -58 11 -41 38 -61 36 -55 47 -65')
    a.p('#6b668b','34 -87 10 -105 12 -96 0 -103 5 -94')
    a.p('#9da4c7','-64 -23 -97 -34 -72 -34 -23 -49 -42 -33')
    a.l('#737995',2.8,'-91 -63 Q-49 -85 -24 -83')
    a.l('#58597a',2.3,'68 -79 Q66 -57 83 -49')
    a.l('#fffcee',3.4,'-128 -96 -77 -99 -91 -117')
    a.l('#ffefc8',3,'-116 -47 -157 -56')
    a.p('#cedbf8','35 -80 Q-9 -65 -18 -8 L-22 -17 Q-22 1 -6 15 Q-14 1 5 -24 L4 -14 Q18 -62 35 -80',_TINTA,2.6)
    a.p('#7f88b3','-16 -8 7 -48 -8 -9 -9 7')
    a.p('#ffffff','20 -64 15 -44 -2 -30 6 -48')
    a.p('#efeaff','63 -82 Q76 -106 88 -106 Q70 -92 67 -66',_TINTA,2.2)
    a.vento=None


def desenhar(img:Image.Image,p:dict,t:float,vento:float,forca:float)->None:
    """Renderiza o duelista orientado à direita. A cena controla o espelhamento."""
    s=float(p['s'])
    if s<=0:
        return
    vento=min(1.,max(0.,vento))
    forca=min(1.,max(0.,forca))
    cor=_mix('#4cbeef',_GELO,forca)
    mov=p.get('inercia')
    nomes=['quadril','peito','cabeca']
    nomes.extend(n+lado for lado in ('','2') for n in
                 ('ombro','cotovelo','mao','joelho','tornozelo','ponta'))
    xs,ys=zip(*(p[n] for n in nomes))
    x0=max(0,floor(min(min(xs)-.25*s,p['peito'][0]-.62*s)))
    x1=min(img.width,ceil(max(xs)+.22*s))
    y0=max(0,floor(min(ys)-.23*s))
    y1=min(img.height,ceil(max(max(ys)+.13*s,p['peito'][1]+.61*s)))
    if x1<=x0 or y1<=y0:
        return
    ss=3 if s<680 else (2 if s<1450 else 1)
    recorte=np.asarray(img.crop((x0,y0,x1,y1)))
    tela=cv.resize(recorte,((x1-x0)*ss,(y1-y0)*ss),interpolation=cv.INTER_NEAREST)
    pos={n:((p[n][0]-x0)*ss,(p[n][1]-y0)*ss) for n in nomes}
    u=s*ss/1000
    def osso(i,j,tamanho,longe=False):
        dx,dy=pos[j][0]-pos[i][0],pos[j][1]-pos[i][1]
        escala=max(.25,hypot(dx,dy)/(tamanho*u))
        return _Cel(tela,pos[i],u,atan2(-dx,dy),escala,longe)

    def braco(lado):
        longe=bool(lado)
        om,cot,mao=('ombro'+lado,'cotovelo'+lado,'mao'+lado)
        dx=pos[mao][0]-pos[cot][0]
        dy=pos[mao][1]-pos[cot][1]
        punho=_Cel(tela,pos[mao],u,atan2(-dx,dy),longe=longe)
        _braco(osso(om,cot,150,longe),osso(cot,mao,150,longe),punho,cor,longe)

    def perna(lado):
        longe=bool(lado)
        jo,tor,po=('joelho'+lado,'tornozelo'+lado,'ponta'+lado)
        dx=pos[po][0]-pos[tor][0]
        dy=pos[po][1]-pos[tor][1]
        bota=_Cel(tela,pos[tor],u,atan2(dy,dx)-atan2(33,104),1.58,longe)
        bota.m[0]*=max(.45,min(1.25,hypot(dx,dy)/(u*hypot(104,33))))
        _perna(osso('quadril',jo,220,longe),osso(jo,tor,220,longe),bota)

    tronco=osso('peito','quadril',250)
    origem=pos['peito']+np.array((-54,47))@tronco.m
    _manto(_Cel(tela,origem,u),t,vento,p['angulo'],cor,mov)
    braco('2')
    perna('2')
    perna('')
    _tronco(tronco,t,vento,cor,mov)
    pescoco=osso('cabeca','peito',145)
    pescoco.p(_SOMBRA,'-39 5 21 24 Q21 94 44 111 L25 142 -56 107 Q-19 62 -39 5',_TINTA,3)
    pescoco.p('#702e43','-29 27 20 47 24 79 -38 91')
    pescoco.p(_PELE,'-12 57 12 81 14 96 -1 85')
    _gola(_Cel(tela,pos['peito'],u,p['angulo']))
    cabeca=_Cel(tela,pos['cabeca'],u,p['rosto'])
    _rosto(cabeca,t,forca,cor)
    _cabelo(cabeca,t,vento,forca,mov)
    braco('')
    final=cv.resize(tela,(x1-x0,y1-y0),interpolation=cv.INTER_AREA) if ss>1 else tela
    img.paste(Image.fromarray(final),(x0,y0))
