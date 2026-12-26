"""Cobertura noturna. Perspectiva lateral em unidades da altura de uma pessoa."""
import math
import random

import cv2 as cv
import numpy as np
from PIL import Image


# Resolução das pinturas. A fachada e o piso usam projeção por vértice.
_H = 840
_A = 460
_AA = cv.LINE_AA
_FRIO = (83, 225, 255)
_QUENTE = (255, 167, 102)
_RUBI = (255, 62, 110)


def _cor(c, k):
    return tuple(min(255, round(v*k)) for v in c)


def _caixa(img, x, y, w, h, cor):
    cv.rectangle(img, (x,y), (x+w-1,y+h-1), cor, -1)


def _linha(img, a, b, cor, esp=1):
    cv.line(img, a, b, cor, esp, _AA)


def _pol(img, pontos, cor):
    cv.fillConvexPoly(img, np.int32(pontos), cor, _AA)


def _ruido(rng, w, h, sx, sy, n=6):
    v = np.zeros((h,w),np.float32)
    for i in range(n):
        s = 2**i
        base = rng.standard_normal((max(2,round(h*s/sy)), max(2,round(w*s/sx))),
                                   dtype=np.float32)
        v += cv.resize(base,(w,h),interpolation=cv.INTER_CUBIC)*(.54**i)
    return v


def _degrade(h, paleta):
    pos = np.linspace(0,1,h)
    return np.stack([np.interp(pos,[q[0] for q in paleta],[q[1][i] for q in paleta])
                     for i in range(3)],axis=-1).astype(np.uint8)[:,None,:]


def _aura(img,x,y,raio,cor):
    """Pequena fonte emissiva com núcleo e difusão."""
    r = max(2,round(raio))
    x,y = round(x),round(y)
    a,b = max(0,x-r),min(img.shape[1],x+r+1)
    c,d = max(0,y-r),min(img.shape[0],y+r+1)
    if a>=b or c>=d:
        return
    u = (np.arange(a,b,dtype=np.float32)-x)/r
    v = (np.arange(c,d,dtype=np.float32)-y)/r
    q = u*u+v[:,None]**2
    halo = (.32*np.exp(-5*q)+.75*np.exp(-110*q))
    luz = cv.convertScaleAbs(halo[...,None]*np.float32(cor))
    cv.add(img[c:d,a:b],luz,dst=img[c:d,a:b])


def _ceu(rng):
    """Céu com estratos de nuvens, bordas iluminadas e marés lunares."""
    h,w = 940,2290
    y,x = np.ogrid[:h,:w]
    y,x = y.astype(np.float32),x.astype(np.float32)
    lua = (1470,220)
    dist = np.hypot(x-lua[0],y-lua[1])
    fundo = _degrade(h,[(0,(7,10,44)),(.14,(21,24,86)),(.35,(71,62,158)),
                         (.54,(203,95,176)),(.63,(255,161,149)),(1,(56,47,109))])
    ceu = fundo + (np.exp(-dist*.0052)*.8)[...,None]*np.float32([29,94,139])
    ceu = np.clip(ceu,0,255).astype(np.uint8)
    for _ in range(900):
        a,b = int(rng.integers(w)),int(rng.integers(440))
        k = float(rng.uniform(.32,1.)**2)
        if k > .94:
            _linha(ceu,(a-3,b),(a+3,b),(134,167,230))
            _linha(ceu,(a,b-5),(a,b+5),(132,160,216))
            _aura(ceu,a,b,10,(115,175,245))
        brilho = np.float32([139,172,211])*k
        ceu[b,a] = np.minimum(255,ceu[b,a]+brilho)
    r = 66
    _aura(ceu,*lua,r*4,(67,162,255))
    cv.circle(ceu,lua,r+1,(202,253,255),-1,_AA)
    a,b = lua
    mares = _ruido(rng,2*r,2*r,19,22)
    recorte = ceu[b-r:b+r,a-r:a+r]
    local = dist[b-r:b+r,a-r:a+r]
    sombra = np.clip((mares-.05)*.83,0,1)*np.clip((r-local)/6,0,1)
    cv.subtract(recorte,(sombra[...,None]*np.float32([43,22,9])).astype(np.uint8),dst=recorte)
    # Duas escalas de vapor. O contorno iluminado segue o campo de densidade.
    campo = _ruido(rng,w,h,241,55,7)
    campo += 1.8*np.exp(-((y-426)/106)**2)-1.05-.9*np.exp(-dist/125)
    campo += .38*np.sin(x*.006+y*.016)
    corpo = np.clip((campo-.2)*2.25,0,1)
    borda = np.clip(np.roll(corpo,-4,axis=0)-corpo,0,1)
    luz = np.clip((y-145)/295,0,1)
    cor = _degrade(h,[(0,(13,21,66)),(.24,(32,39,112)),(.5,(111,68,146)),(.64,(231,139,175)),(1,(111,63,151))])
    textura = (np.clip(campo,0,3)*-5+_ruido(rng,w,h,66,15,4)*6)
    nuvem = cor+textura[...,None]
    k = (.56*corpo+.16*np.clip(campo+.39,0,1))[...,None]
    img = ceu*(1-k)+nuvem*k
    rebatida = borda*(.48+.42*luz)+np.exp(-dist/124)*corpo*.96
    img += rebatida[...,None]*np.float32([43,49,72])
    return np.clip(img,0,255).astype(np.uint8)


def _janelas(img,rng,x,y,w,h,p,base,lit):
    """Módulos de escritórios, vãos vazios e andares técnicos."""
    for j in range(y+3,y+h-p,p):
        grupo = rng.choice([_FRIO,_FRIO,(150,157,255),_QUENTE,(255,216,157)])
        intensidade = rng.uniform(.12,.77)
        if rng.random()<.11:
            _caixa(img,x,j,w,2,_cor(base,1.34))
            continue
        for i in range(x+3,x+w-p+1,p):
            ativa = rng.random()<intensidade
            cor = _cor(grupo,lit*rng.uniform(.54,1.1)) if ativa else _cor(base,rng.uniform(.75,1.39))
            _caixa(img,i,j,max(1,p-2),max(1,p*3//5),cor)
            if p>=9 and ativa:
                _caixa(img,i+p//2,j,1,p*3//5,base)
                _caixa(img,i,j+p//2,p-2,2,_cor(cor,.55))


def _torre(img,x,y,cor):
    """Torre de transmissão com duas galerias e antena luminosa."""
    for lado in (-1,1):
        _linha(img,(x+lado*47,y),(x+lado*6,y-213),cor,5)
        for i in range(9):
            dx = 43-i*4
            _linha(img,(x+lado*dx,y-24*i),(x-lado*(dx-4),y-24*i-22),cor,2)
            _linha(img,(x-dx,y-24*i),(x+dx,y-24*i),cor)
    for yy,dx in ((y-123,41),(y-211,22)):
        _pol(img,[(x-dx,yy),(x+dx,yy),(x+dx-7,yy+18),(x-dx+7,yy+18)],cor)
        _caixa(img,x-dx,yy,dx*2,2,_RUBI)
        _caixa(img,x-dx+3,yy+6,dx*2-6,3,(254,203,133))
        for i in range(-dx+5,dx-5,5):
            _caixa(img,x+i,yy+5,2,6,cor)
    _caixa(img,x-3,y-275,7,70,cor)
    for i in range(4):
        _caixa(img,x-2,y-273+i*13,5,6,_RUBI)
    _linha(img,(x,y-271),(x,y-308),cor,2)
    return (x,y-308)


def _bloom(img):
    """Espalhamento colorido só nas fontes mais brilhantes."""
    mini = cv.resize(img,None,fx=.5,fy=.5,interpolation=cv.INTER_AREA)
    luz = cv.subtract(mini,(102,96,110))
    luz = cv.GaussianBlur(luz,(0,0),2.35)
    cv.add(img,cv.resize(luz,(img.shape[1],img.shape[0])),dst=img)


class _Distrito:
    def __init__(self,rng,plano):
        self.p = (.022,.073,.161)[plano]
        self.origem = 1300
        w = 2600+round(29*self.p*_A)
        img = np.zeros((678,w,3),np.uint8)
        self.sinais = []
        base = ((116,86,165),(65,60,133),(28,36,88))[plano]
        # Horizonte da pintura na linha 374.
        x = 0
        while x < w:
            tam = rng.randint(21,49)*(1+plano)
            y = 352+rng.randrange(-47,38) - rng.randrange(15,59)*plano
            if rng.random()<.175:
                y -= rng.randint(35,100)
            if plano == 2 and rng.random()<.27:
                y += 112
            cor = _cor(base,rng.uniform(.83,1.16))
            lado = tam//5
            _caixa(img,x,y,tam,680-y,cor)
            _caixa(img,x+tam-lado,y,lado,680-y,_cor(cor,.77))
            _caixa(img,x,y,2,680-y,_cor(cor,1.21))
            _caixa(img,x+6,y-9,tam//2,11,cor)
            if rng.random()<.65:
                dy = y-rng.randint(14,58)
                _linha(img,(x+9,y),(x+9,dy),cor,2)
                _linha(img,(x+4,dy+8),(x+14,dy+8),cor,1)
                if plano and rng.random()>.31:
                    self.sinais.append((x+9,dy))
            _janelas(img,rng,x+1,y+3,tam-lado-1,min(680-y,366),4+plano*2,cor,.56+.19*plano)
            if rng.random() < .55:
                _caixa(img,x+tam-lado+4,y+9,2,rng.randint(44,183),rng.choice([_FRIO,_RUBI,(172,100,255)]))
            x += tam+rng.randint(0,14)
        if plano == 1:
            for delta in (-383,949):
                self.sinais.append(_torre(img,self.origem+delta,353,(49,38,105)))
        mask = (img[:,:,0] > 12).astype(np.uint8)
        _bloom(img)
        # Bruma lilás pegando a luz das ruas a partir das cotas mais baixas.
        nevoa = _degrade(len(img),[(0,(0,0,0)),(.37,(0,0,0)),(.64,(30,24,43)),(1,(16,36,71))])
        cv.add(img,np.broadcast_to(nevoa,img.shape),dst=img,mask=mask)
        img[mask==0] = 0
        self.img = img

    def pintar(self,dest,t,cam,a,solo,linha):
        h,w = dest.shape[:2]
        z = a*_H/(_A*h)
        escala = (h/_H)*z/(self.p+(1-self.p)*z)
        p = self.p*_A*escala/a
        x = w*.5-(self.origem+cam*self.p*_A)*escala
        y = linha+(solo-linha)*p-374*escala
        ini = max(0,int(y+30*escala))
        fim = min(h, math.ceil(y+self.img.shape[0]*escala),math.ceil(linha+(solo-linha)/(1+2*a/h)))
        if fim<=ini:
            return
        mat = np.float32([[escala,0,x],[0,escala,y-ini]])
        rec = cv.warpAffine(self.img,mat,(w,fim-ini))
        mask = cv.threshold(cv.extractChannel(rec,0),13,255,cv.THRESH_BINARY)[1]
        cv.copyTo(rec,mask,dest[ini:fim])
        for i,(xx,yy) in enumerate(self.sinais):
            px = x+xx*escala
            if 0<=px<w and y+yy*escala<=fim:
                forca = .34+.66*max(0,math.cos(t*5.3+i*1.71))**3
                _aura(dest,px,y+yy*escala,15*escala,_cor(_RUBI,forca))


def _fachada(rng,w,lado,neon):
    h = 680
    img = np.empty((h,w,3),np.uint8)
    cor = (20,24,57) if lado else (23,32,70)
    img[:] = _degrade(h,[(0,_cor(cor,1.37)),(.3,cor),(.9,(30,23,66)),(1,cor)])
    _janelas(img,rng,7,13,w-13,h-21,13,cor,.62 if lado else .95)
    for i in range(0,h,78):
        _caixa(img,0,i,w,4,(12,16,42))
        _caixa(img,0,i+4,w,2,(56,55,110))
    for i in range(4,w-2,52):
        _caixa(img,i,0,4,h,(15,19,47))
        _caixa(img,i+4,0,1,h,(63,60,117))
    _caixa(img,0,0,w,3,neon)
    _caixa(img,w-8,0,3,h,_cor(neon,.83))
    _caixa(img,3,1,1,h,_cor(neon,.47))
    # Letreiro vertical com pictogramas geométricos próprios.
    if not lado and rng.random()<.39:
        x = rng.choice((14,w-63))
        y = rng.randint(24,94)
        _caixa(img,x-2,y-3,51,132,(12,16,44))
        _caixa(img,x,y,47,125,_cor(neon,.33))
        cv.rectangle(img,(x,y),(x+46,y+125),neon,2,_AA)
        tipo = rng.randrange(3)
        for j in range(3):
            px,py = x+23,y+25+j*38
            if tipo==0:
                cv.ellipse(img,(px,py),(13,13),j*65,23,290,neon,3,_AA)
                _linha(img,(px-8,py+9),(px+9,py-9),(227,236,255),2)
            elif tipo==1:
                for k in (-1,1):
                    _linha(img,(px,py-10),(px+k*12,py),neon,4)
                    _linha(img,(px,py+9),(px+k*12,py-1),neon,3)
            else:
                _caixa(img,px-12,py-3,25,6,neon)
                _caixa(img,px-3,py-12,6,25,(222,240,255))
    _bloom(img)
    return img


def _face(tela,imagem,pontos):
    """Mapeamento projetivo apenas sobre a área visível de uma face do prédio."""
    quad = np.float32(pontos)
    h,w = tela.shape[:2]
    x,y = np.floor(quad.min(axis=0)).astype(int)
    a,b = np.ceil(quad.max(axis=0)).astype(int)
    x,y,a,b = max(0,x),max(0,y),min(w,a+1),min(h,b+1)
    if a-x<2 or b-y<2:
        return
    v,u = imagem.shape[:2]
    m = cv.getPerspectiveTransform(np.float32([(0,0),(u-1,0),(u-1,v-1),(0,v-1)]),quad-(np.float32([x,y])))
    cv.warpPerspective(imagem,m,(a-x,b-y),dst=tela[y:b,x:a],borderMode=cv.BORDER_TRANSPARENT)


class _Edificio:
    def __init__(self,rng,x,p):
        self.x = x
        self.p = p
        self.l = rng.uniform(.83,1.64)
        self.topo = rng.uniform(.31,1.28) if p>.34 else rng.uniform(.65,1.58)
        self.neon = rng.choice([_FRIO,(76,139,254),(230,77,157),(122,92,223),_QUENTE])
        self.frente = _fachada(rng,round(self.l*158),False,self.neon)
        self.lado = _fachada(rng,145,True,self.neon)

    def pintar(self,im,cam,a,solo,linha,t):
        h,w = im.shape[:2]
        # Dolly físico. Ao aproximar a câmera, a face próxima cresce antes da
        # face de trás. Cada vértice mantém a mesma posição no mundo.
        distancia = (1/self.p-1)*_H/_A
        z = a/h
        k = a/(1+z*distancia)
        k2 = a/(1+z*(distancia+1.33))
        dx = self.x-cam
        if (abs(dx)-self.l*.5)*k2>w*.5+2:
            return
        def cantos(escala):
            x = w*.5+escala*dx
            y = linha+escala*((solo-linha)/a-self.topo)
            d = self.l*.5*escala
            return (x-d,y),(x+d,y),(x+d,y+4.6*escala),(x-d,y+4.6*escala)
        q = cantos(k)
        r = cantos(k2)
        if q[0][1]>linha:
            _pol(im,[q[0],r[0],r[1],q[1]],(45,48,94))
        if dx > self.l*.5:
            _face(im,self.lado,(r[0],q[0],q[3],r[3]))
        elif dx < -self.l*.5:
            _face(im,self.lado,(q[1],r[1],r[2],q[2]))
        _face(im,self.frente,q)
        x,y = round(q[0][0]),round(q[0][1])
        l = round(self.l*k)
        # Chaminés, caixas técnicas e persianas de ventilação.
        d = max(1,round(.025*k))
        cor = (21,26,59)
        _caixa(im,x,y-d,l,d,cor)
        _caixa(im,x+3*d,y-4*d,9*d,4*d,cor)
        _caixa(im,x+3*d,y-4*d,9*d,d,(52,64,111))
        for j in range(3):
            _caixa(im,x+4*d,y-(j+1)*d,7*d,1,(79,84,118))
        px = x+l-4*d
        _linha(im,(px,y),(px,y-10*d),cor,max(1,d//2))
        _linha(im,(px-2*d,y-7*d),(px+2*d,y-7*d),cor)
        _aura(im,px,y-10*d,3*d,_cor(_RUBI,.53+.46*math.sin(t*4+self.x)))
        _aura(im,x+l,y,8*d,_cor(self.neon,.86))


def _piso(rng):
    """Textura periódica em metros, eixos +X para a direita e -Z para a frente."""
    w,h = 2400,1800
    n = _ruido(rng,w,h,86,37,6)
    n += rng.standard_normal((h,w),dtype=np.float32)*.76
    img = np.clip(np.float32([25,32,62])+n[...,None]*np.float32([3,4,6]),0,255).astype(np.uint8)
    for y in range(0,h,300):
        _caixa(img,0,y,w,5,(9,15,35))
        _caixa(img,0,y+6,w,3,(53,65,104))
        for x in range(0,w,400):
            _caixa(img,x,y,3,300,(9,15,36))
            _caixa(img,x+4,y,3,300,(52,65,99))
            for i in (16,382):
                for j in (20,279):
                    cv.circle(img,(x+i,y+j),3,(12,17,35),-1,_AA)
    for y in (156,535,1260):
        _caixa(img,0,y,w,6,(86,109,147))
        _caixa(img,0,y+11,w,2,(82,93,127))
    for x in range(0,w,200):
        _caixa(img,x,213,124,14,(117,159,190))
        _caixa(img,x+8,1195,105,16,(92,123,159))
    for x in (126,1326):
        for j in (0,67,134):
            _pol(img,[(x+j,273),(x+j+22,273),(x+j+90,355),(x+j+66,355)],(122,151,188))
            _pol(img,[(x+j+66,355),(x+j+90,355),(x+j+22,437),(x+j,437)],(122,151,188))
        for y in (29,1308):
            _caixa(img,x+320,y,280,101,(12,18,39))
            for k in range(23):
                _caixa(img,x+324+k*12,y+4,3,94,(57,72,103))
        _caixa(img,x+640,220,288,7,(104,102,133))
        _caixa(img,x+863,228,65,32,(123,89,94))
    return img


class Palco:
    """Pinturas e materiais imutáveis por cena. O tempo é absoluto em segundos."""
    def __init__(self,w,h,semente):
        self.w,self.h = int(w),int(h)
        rng = random.Random(int(semente))
        ruido = np.random.default_rng(semente)
        self.ceu = _ceu(ruido)
        self.cidade = [_Distrito(rng,i) for i in range(3)]
        self.edificios = []
        for p,passo in ((.254,2.43),(.408,3.42)):
            x = -12.
            while x<40:
                self.edificios.append(_Edificio(rng,x,p))
                x += passo*rng.uniform(.74,1.37)
        self.piso = _piso(ruido)

    def _cobertura(self,img,cam,a,solo,linha,forca):
        h,w = self.h,self.w
        # Na borda traseira Z=+2. A interseção com o plano de cada raio
        # define a coordenada de textura e o ponto de fuga das juntas.
        p = 1/(1+2*a/h)
        borda = linha+(solo-linha)*p
        ini = math.ceil(borda)
        k = p*a
        d = max(1,round(.036*k))
        if ini-2*d>=h:
            return
        if ini<h:
            altura = solo-linha
            base = ini-linha
            u = 300*cam
            v = 600+300*h/a
            mat = np.float64([[300*altura/a,u,u*base-150*w*altura/a],
                              [0,v,v*base-300*h*altura/a],[0,1,base]])
            piso = cv.warpPerspective(self.piso,mat,(w,h-ini),flags=cv.INTER_LINEAR|cv.WARP_INVERSE_MAP,
                                      borderMode=cv.BORDER_WRAP)
            espelho = img[max(0,ini-(h-ini)):ini]
            mini = cv.resize(espelho,(max(1,w//4),max(1,(h-ini)//4)),interpolation=cv.INTER_AREA)
            mini = cv.GaussianBlur(mini,(5,15),.87,sigmaY=4.2)
            reflexo = cv.resize(cv.flip(mini,0),(w,h-ini))
            cv.addWeighted(piso,.86,reflexo,.39,0,dst=img[ini:])
            if forca>0:
                y = np.arange(ini,h,dtype=np.float32)[:,None]-solo
                x = np.arange(w,dtype=np.float32)[None,:]-w*.5
                halo = forca*np.exp(-(x/(a*.85))**2-(y/(a*.23))**2)
                cv.add(img[ini:],(halo[...,None]*np.float32([0,104,114])).astype(np.uint8),dst=img[ini:])
        # Meio-fio baixo e módulos luminosos de navegação.
        _caixa(img,0,ini-2*d,w,2*d,(14,18,42))
        _caixa(img,0,ini-2*d,w,max(1,d//3),(90,112,155))
        _caixa(img,0,ini-1,w,1,(61,83,120))
        for i in range(math.floor(cam-w/(2*k))-1,math.ceil(cam+w/(2*k))+1):
            x = round(w*.5+(i-cam)*k)
            _caixa(img,x,ini-2*d,d//2+1,2*d,(6,10,23))
            if i%2:
                rgb = _FRIO if i%6!=3 else _QUENTE
                _caixa(img,x-4*d,ini-2*d,8*d,2*d,(22,32,60))
                _caixa(img,x-3*d,ini-d-d//2,6*d,max(1,d//2),rgb)
                _aura(img,x,ini-d,6*d,_cor(rgb,.62))

    def quadro(self,t,cam,altura,chao,forca):
        w,h = self.w,self.h
        a,solo = float(altura),float(chao)
        linha = .558*h+.28*(solo-.8*h)-.045*(a-.55*h)
        escala = max(h/_H,w/2160)
        x = w*.5-(1145+cam*1.15+t*1.4)*escala
        x -= max(0.,325*escala-.32*w)
        y = min(0,linha-.61*h)
        fim = min(h,math.ceil(linha+(solo-linha)/(1+2*a/h)))
        img = np.empty((h,w,3),np.uint8)
        cv.warpAffine(self.ceu,np.float32([[escala,0,x],[0,escala,y]]),(w,fim),dst=img[:fim],
                            borderMode=cv.BORDER_REPLICATE)
        # Pequeno tráfego aéreo. Os rastros passam atrás das antenas.
        for i in range(3):
            px = round(w*((.87-i*.28+.112*t*(-1)**i)%1.4-.2))
            py = round(h*(.118+i*.086)+y-.005*px)
            r = max(1,round(escala*9))
            lado = (-1)**i
            _linha(img,(px-lado*4*r,py+1),(px,py),(104,127,210))
            _linha(img,(px-lado*r,py),(px,py),(211,246,255))
            _aura(img,px,py,r*1.6,_FRIO)
        for distrito in self.cidade:
            distrito.pintar(img,t,cam,a,solo,linha)
        for edificio in self.edificios:
            edificio.pintar(img,cam,a,solo,linha,t)
        self._cobertura(img,cam,a,solo,linha,min(1.,max(0.,forca)))
        return Image.fromarray(img)
