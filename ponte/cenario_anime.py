"""Fundos originais pintados em planos. Coordenadas de câmera normalizadas, tempo em segundos."""
import math
import random

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def _cor(a, b, f):
    f = min(1., max(0., f))
    return tuple(round(v+(w-v)*f) for v, w in zip(a,b))


def _degrade(v, pontos):
    # Uma tabela pequena evita expandir o plano inteiro em float64 por canal.
    pos = [p[0] for p in pontos]
    x = np.linspace(pos[0],pos[-1],1024)
    lut = np.array([np.interp(x,pos,[p[1][c] for p in pontos]) for c in range(3)],np.uint8).T
    return lut[np.clip((v-pos[0])*(1023/(pos[-1]-pos[0])),0,1023).astype(np.int32)]


def _ruido(rng,w,h,escala,aspecto=1.,oitavas=5):
    campo = np.zeros((h,w),np.float32)
    for i in range(oitavas):
        passo = max(1.,escala/2**i)
        grade = rng.standard_normal((max(2,round(h/passo)),max(2,round(w/(passo*aspecto)))),dtype=np.float32)
        campo += np.asarray(Image.fromarray(grade).resize((w,h),Image.Resampling.BICUBIC)) * (.57**i)
    return campo


def _pontos(x,y):
    return list(zip(x.tolist(), y.tolist()))


class _Pincel:
    def __init__(self,img):
        self.img = img
        self.d = ImageDraw.Draw(img)

    def elipse(self,x,y,rx,ry,c):
        self.d.ellipse((x-rx,y-ry,x+rx,y+ry),fill=c)

    def linha(self,p,c,l=1):
        self.d.line(p,fill=c,width=max(1,round(l)),joint='curve')

    def caixa(self,x,y,w,h,c):
        self.d.rectangle((x,y,x+max(0,w),y+max(0,h)),fill=c)

    def pol(self,p,c):
        self.d.polygon(p,fill=c)


class Cenario:
    """Pré-renderiza a paisagem uma vez. O quadro devolvido é independente dos planos."""
    def __init__(self, nome: str, semente: int, w: int, h: int):
        if nome not in ('cidade','noite','campo'):
            raise ValueError('Use cidade, noite ou campo.')
        if min(w,h)<1 or max(w,h)>8192 or w*h>16777216:
            raise ValueError('Dimensões do cenário fora do limite.')
        self.nome, self.saida = nome,(int(w),int(h))
        self._noite, self._campo = nome=='noite',nome=='campo'
        self.seed = int(semente)
        self.r = random.Random(self.seed)
        self.rng = np.random.default_rng(int(semente) % 2**64)
        # Desenho em resolução maior para suavizar os fios, pétalas e galhos.
        k = min(2.1,2000/max(w,h),max(1.,min(1480/max(w,h),980/min(w,h))))
        self.W,self.H = max(80,round(w*k)),max(80,round(h*k))
        self.w,self.h = w,h = min(int(w),self.W),min(int(h),self.H)
        self.mx,self.my = math.ceil(self.W*.110),math.ceil(self.H*.065)
        self.larg,self.alt = self.W+2*self.mx,self.H+2*self.my
        self.u = min(self.H,1.13*self.W)
        self.s = self.u/800
        self.tela = (w+2*math.ceil(.110*w),h+2*math.ceil(.065*h))
        self.sol = (self.X(.707),self.Y(.313 if self._noite else .16 if self._campo else .448))
        self.faiscas = []
        self.planos = []
        self._ceu()
        self.r = random.Random(self.seed+501)
        self.rng = np.random.default_rng((self.seed+502) % 2**64)
        for frente in (False,True):
            self._nuvens(frente)
        self._serras()
        if self._campo:
            self._prado()
        else:
            self._cidade()
        self._moldura()
        raio = max(2,round(.148*min(self.h,self.w*1.13)))
        yy,xx = np.ogrid[-raio:raio+1,-raio:raio+1]
        self.halo = Image.fromarray(np.round(224*np.clip(1.-np.hypot(xx,yy)/raio,0,1)**2).astype(np.uint8))
        r = random.Random(self.seed+174)
        self.motas = [(r.random(),r.random(),r.uniform(.42,1.3),
                       r.random()*math.tau,r.uniform(.6,1.4)) for _ in range(61)]
        self.escala = min(self.h,self.w*1.13)/800
        self.brilhos = {}
        if not self._campo:
            self._trem()

    def X(self,v):
        return self.mx+v*self.W

    def Y(self,v):
        return self.my+v*self.H

    def _plano(self):
        return _Pincel(Image.new('RGBA',(self.larg,self.alt)))

    def _guardar(self,img,distancia,vento=0.):
        # Recorta apenas bordas transparentes estáticas para poupar memória.
        if img.size!=self.tela:
            img = img.resize(self.tela,Image.Resampling.LANCZOS)
        caixa = img.getbbox()
        if caixa:
            x,y,_,_ = caixa
            plano = np.asarray(img.crop(caixa).convert('RGBa'))
            # O deslocamento subpixel atua em alfa pré-multiplicado, sem franjas escuras.
            self.planos.append((plano,x-(self.tela[0]-self.w)//2,
                                y-(self.tela[1]-self.h)//2,distancia,vento))

    def _ceu(self):
        w,h = self.larg,self.alt
        sy,sx = np.ogrid[:h,:w]
        y,x = sy.astype(np.float32),sx.astype(np.float32)
        fx,fy = self.sol
        d = np.hypot(x-fx,y-fy)/self.u
        y0 = (y-self.my)/self.H
        cores = ([(0,(7,14,47)),(.23,(20,42,96)),(.43,(54,78,144)),(.58,(142,117,164)),(.7,(244,155,141))]
                 if self._noite else
                 [(0,(28,96,179)),(.18,(38,148,220)),(.39,(114,201,244)),(.58,(221,246,245)),(.72,(255,242,203))]
                 if self._campo else
                 [(-.04,(29,57,115)),(.13,(64,112,165)),(.277,(175,151,181)),(.372,(254,165,128)),
                  (.46,(255,200,125)),(.56,(255,230,158)),(.66,(255,185,148))])
        vapor = _ruido(self.rng,w,h,self.u*.1,1.9,5)
        sky = _degrade(y0+vapor*.008,cores).astype(np.float32)
        if self._noite:
            via = np.exp(-(((x-self.X(.12))+.52*(y-self.Y(.38)))/(.129*self.u))**2)
            sky += (via*(1.35+np.abs(vapor))**1.35)[:,:,None]*np.array((4.,5.,11.),np.float32)
            sky += (np.exp(-d*7) * 97 + np.exp(-d*21)*130)[:,:,None]*np.array([.72,.92,1.23],np.float32)
        else:
            a = np.arctan2(x-fx,fy-y)
            raios = (.5+.25*np.sin(a*29)+.1*np.cos(a*63)+.15*np.sin(a*12))**2
            for canal,v in enumerate((1.,.8,.35) if not self._campo else (.98,1.,.75)):
                sky[:,:,canal] += v*(np.exp(-d*4.2)*(68+raios*17)+np.exp(-d*18)*187)
        sky += self.rng.normal(0,1.1,(h,w)).astype(np.float32)[:,:,None]
        img = Image.fromarray(np.clip(sky,0,255).astype(np.uint8))
        pincel = _Pincel(img)
        r = self.r
        if self._noite:
            for _ in range(int(w*h/580)):
                px,py = r.randrange(w),r.randrange(int(h*.6))
                v = r.random()**3 * max(0,1-py/h)
                c = _cor(img.getpixel((px,py)),(227,239,255),v*.86+.11)
                a = (.24+v*1.3)*self.s
                pincel.elipse(px,py,a,a,c)
                if v>.862:
                    pincel.linha([(px-2*a,py),(px+2*a,py)],c)
                    pincel.linha([(px,py-3*a),(px,py+3*a)],c)
                    self.faiscas.append(((px-self.mx)/self.W,(py-self.my)/self.H,.04,v*60))
            rad = .055*self.u
            yy,xx = np.where(d<=.055)
            textura = _ruido(self.rng,w,h,rad*.31,1.,5)[yy,xx]
            cinza = np.clip((textura-.48)*23,0,54)
            cinza += (xx-fx)/rad*7
            lua = np.asarray(img).copy()
            lua[yy,xx] = np.clip(np.array([248,252,250])-cinza[:,None],0,255)
            img = Image.fromarray(lua)
        else:
            rad = self.u*(.021 if self._campo else .035)
            pincel.elipse(fx,fy,rad,rad,(255,255,238))
            # Rastro de condensação que se dissipa à distância.
            a = self.X(.29 if self._campo else .47)
            dx = self.W*(.24 if self._campo else .29)
            pincel = ImageDraw.Draw(img,'RGBA')
            for i in range(64):
                x1,y1 = a+dx*i/64,self.Y(.185-.145*i/64)
                pincel.line((x1,y1,x1+dx/64,y1-self.H*.145/64),(255,247,221,round(i*2.4)),max(1,round(1.4*self.s)))
        self.fundo = img.resize(self.tela,Image.Resampling.LANCZOS)

    def _nuvens(self,frente):
        w,h = self.larg,round(self.alt*.67)
        u = self.u
        rng = self.r
        # Os volumes elípticos se sobrepõem. A turbulência dá contorno às bordas iluminadas.
        massa = np.full((h,w),-1.,np.float32)
        def volume(x,y,rx,ry):
            x1,x2 = max(0,int(x-rx*1.45)),min(w,math.ceil(x+rx*1.45))
            y1,y2 = max(0,int(y-ry*1.45)),min(h,math.ceil(y+ry*1.45))
            if x1>=x2 or y1>=y2:
                return
            a = np.arange(x1,x2,dtype=np.float32)-x
            b = np.arange(y1,y2,dtype=np.float32)[:,None]-y
            q = 1.-(a/rx)**2-((b*(1.+.7*(b>0)))/ry)**2
            area = massa[y1:y2,x1:x2]
            np.maximum(area,q,out=area)
        if frente:
            grupos = [(-.05,.29,.25,.13),(.19,.36,.16,.074),(.365,.405,.12,.045),
                      (.94,.33,.19,.12),(.812,.37,.11,.047),(.08,.495,.3,.044)]
            if self._campo:
                grupos += [(.045,.245,.126,.136),(.976,.249,.16,.156)]
        else:
            grupos = [(.02,.123,.21,.047),(.296,.205,.154,.023),(.47,.29,.12,.025),
                      (.972,.035,.23,.052),(.83,.159,.1,.018),(.89,.481,.16,.023),(.44,.476,.14,.021)]
        for cx,cy,tam,altura in grupos:
            x0,y0 = self.X(cx),self.Y(cy+rng.uniform(-.022,.022))
            a,b = self.W*tam,altura*self.H
            for _ in range(38):
                dx = rng.uniform(-1,1)
                q = (.15+.85*(1-dx*dx))
                rx = a*rng.uniform(.07,.29)*q**.5
                ry = min(b*rng.uniform(.22,.84)*q,rx*1.13)
                px = x0+dx*a
                py = y0-b*rng.random()*.5*q-(cy-.5)*dx*34*self.s
                volume(px,py,rx,ry)
            volume(x0,y0,a*.94,b*.29)
        textura = _ruido(self.rng,w,h,u*(.058 if frente else .033),1.35 if frente else 3.3,6)
        dens = massa+np.clip(textura*.24,-.72,.67)
        alpha = np.clip((dens+.05)*6,0,1)
        # A borda que aponta para o sol recebe mais luz que o centro da nuvem.
        luz = .19*textura+.29
        yy,xx = np.ogrid[:h,:w]
        for passo,peso in ((.008,.5),(.037,.32),(.071,.25)):
            dx = max(1,round(u*passo))
            lado = np.where(xx<self.sol[0],np.roll(dens,-dx,axis=1),np.roll(dens,dx,axis=1))
            topo = np.roll(dens,dx if self._campo or self._noite else -dx,axis=0)
            luz += peso*np.maximum(0,dens-.54*lado-.46*topo)
        luz += .46*np.clip(1.-dens*3,0,1)
        luz = luz*.7+.3*np.floor(luz*6)/6
        if self._campo:
            paleta = [(0,(91,161,210)),(.42,(158,207,234)),(.78,(215,241,248)),(1.1,(255,255,249))]
        elif self._noite:
            paleta = [(0,(27,35,80)),(.5,(51,66,118)),(.86,(74,102,171)),(1.26,(148,188,234))]
        else:
            paleta = [(0,(93,84,141)),(.34,(142,108,156)),(.63,(210,121,132)),
                      (.86,(252,154,103)),(1.16,(255,213,137)),(1.38,(255,244,180))]
        cor = _degrade(luz,paleta).astype(np.float32)
        if not self._campo:
            raio = np.hypot((xx-self.sol[0]).astype(np.float32),(yy-self.sol[1]).astype(np.float32))
            halo = np.exp(-raio/(self.u*.23))
            cor += halo[:,:,None]*np.array((69,95,136) if self._noite else (133,105,45),np.float32)
        opacidade = (243 if frente else 161) if not self._noite else (176 if frente else 105)
        rgba = Image.fromarray(np.clip(cor,0,255).astype(np.uint8))
        rgba.putalpha(Image.fromarray((alpha*opacidade).astype(np.uint8)))
        self._guardar(rgba,.16 if frente else .075,.074 if frente else .047)

    def _ondular(self,base,amplitude,passo):
        x = np.arange(self.larg,dtype=np.float32)
        res = base+np.zeros_like(x)
        for i in range(7):
            n = max(3,round(passo*(2**i)))
            res += amplitude*(.56**i)*np.interp(x,np.linspace(0,self.larg,n),self.rng.uniform(-1,1,n))
        return res

    def _serras(self):
        p = self._plano()
        w,h,s = self.larg,self.H,self.s
        x = np.arange(w)
        campo,noite = self._campo,self._noite
        if campo:
            # Nervuras de rocha e glaciar acompanham a inclinação das cristas.
            picos = [(0,.451),(.11,.41),(.184,.45),(.295,.322),(.372,.415),(.447,.388),
                     (.549,.499),(.65,.414),(.72,.445),(.805,.33),(.888,.426),(1,.384)]
            alta = np.interp(x,[self.X(a) for a,_ in picos],[self.Y(b) for _,b in picos])
            perfil = self._ondular(alta,.023*h,29)
            y0,y1 = int(min(perfil))-2,int(self.Y(.69))
            altura = y1-y0
            yy = np.arange(y0,y1,dtype=np.float32)[:,None]
            onda = _ruido(self.rng,w,altura,53*s,.5,5)
            z = yy-perfil
            fase = np.clip(x[None,:]+z*.25*np.sin(x[None,:]/(s*42))+onda*s*4,0,w-1).astype(np.int32)
            sombreado = np.gradient(np.convolve(perfil,np.ones(5)/5,'same'))[fase] + .63*onda
            cor = _degrade(sombreado,[(-1.45,(57,98,155)),(-.28,(77,130,183)),(.5,(99,148,194)),
                                       (1.1,(142,179,200)),(2.2,(185,198,206))])
            gelo = _degrade(sombreado,[(-1,(134,180,219)),(.27,(199,230,250)),(.45,(244,251,255)),(1,(255,255,250))])
            neve = (yy+z*.38+onda*8*s-12*s*sombreado)<self.Y(.428)
            rocha = np.where(neve[:,:,None],gelo,cor).astype(np.float32)
            neblina = np.clip((yy-self.Y(.4))/(h*.21),0,.9)[:,:,None]
            rocha += (np.array((189,229,237),np.float32)-rocha)*neblina
            topo = Image.fromarray(np.clip(rocha,0,255).astype(np.uint8))
            topo.putalpha(Image.fromarray((z>=0).astype(np.uint8)*255))
            p.img.paste(topo,(0,y0))
            tons = ((110,168,184),(79,145,159),(51,119,120))
        else:
            tons = ((72,73,135),(54,64,119),(39,49,96)) if noite else ((211,140,155),(166,115,152),(116,101,142))
        for i,cor in enumerate(tons):
            base = self.Y((.512 if campo else .534)+.034*i)
            if not campo:
                base -= self.H*.062*np.abs((x-self.sol[0])/w)
            linha = self._ondular(base,h*.041,7+i)
            if campo:
                linha -= (np.cos((x-self.X(.91))/self.W*math.tau)*h*.025)
            p.pol([(0,self.alt),*_pontos(x,linha),(w,self.alt)],cor)
            if campo:
                for px in range(0,w,max(1,round(2*s))):
                    py = linha[px]
                    a = self.r.uniform(1,9)*s
                    p.pol([(px-2*s,py+2),(px,py-a),(px+2*s,py+2)],cor)
        self._guardar(p.img,.19)

    def _torre(self,p):
        s = self.s
        x,y = self.X(.247),self.Y(.626)
        a = self.H*.402
        c = (98,62,99) if not self._noite else (86,68,132)
        luz = (255,164,89) if not self._noite else (255,101,64)
        brilho = (255,225,180)
        def ponto(t,b):
            return (x+b*(3+48*(1-t)**4)*s,y-a*t)
        for i in range(24):
            t0,t1 = i/30,(i+1)/30
            for b in (-1,1):
                p.linha([ponto(t0,b),ponto(t1,b)],c,3.1*s)
                p.linha([ponto(t0,b),ponto(t1,-b)],c,1.4*s)
                p.linha([ponto(t0,b),ponto(t1,b)],luz,1.15*s)
            p.linha([ponto(t0,-1),ponto(t0,1)],brilho if i%4==3 else c,1.25*s)
        for t,b,alto in ((.435,21,12),(.727,10,9)):
            py = y-a*t
            p.caixa(x-b*s,py,b*2*s,alto*s,c)
            for i in range(-b+1,b,3):
                p.caixa(x+i*s,py+2*s,1.5*s,(alto-6)*s,brilho)
            p.caixa(x-(b+2)*s,py,(2*b+4)*s,s,luz)
            p.linha([(x-b*s,py),(x-(b-3)*s,py-2*s),(x+(b-3)*s,py-2*s),(x+b*s,py)],c)
        p.linha([(x,y-.8*a),(x,y-a)],c,3*s)
        for i in range(7):
            p.linha([(x,y-a*(.8+.026*i)),(x,y-a*(.826+.026*i))],brilho if i%2 else luz,(3-i*.28)*s)
        p.elipse(x,y-a,1.8*s,1.8*s,(255,75,69))
        p.caixa(x-51*s,y,102*s,self.alt-y,c)
        for j in range(6):
            p.caixa(x-49*s,y+(16+8*j)*s,98*s,3*s,_cor(c,luz,.14))
            for i in range(-6,7):
                if (i+j*3)%5<2:
                    p.caixa(x+(i*7-2)*s,y+(16+8*j)*s,4*s,3*s,_cor(c,brilho,.46))
        p.caixa(x-55*s,y-2*s,110*s,12*s,c)
        p.caixa(x-55*s,y-2*s,110*s,1.5*s,luz)
        for k in range(-12,13):
            p.caixa(x+k*4*s,y+2*s,1.9*s,4*s,brilho if k%3 else luz)

    def _predios(self,p,camada):
        r,s = self.r,self.s
        geometria = random.Random(self.seed+camada*311)
        noite = self._noite
        base = self.Y([.626,.706,.798,.93,1.07][camada])
        escala = [.36,.57,.88,1.35,2.15][camada]*s
        tintas = ([(76,86,144),(50,65,126),(37,47,91),(25,33,70),(14,23,52)] if noite else
                  [(186,124,144),(146,106,139),(100,86,130),(66,61,100),(39,42,73)])
        x = -6*s
        while x<self.larg:
            alto = geometria.uniform(59,144)*escala
            if camada<=1 and geometria.random()<.18:
                alto += geometria.uniform(42,100)*escala
            larg = geometria.uniform(23,63)*escala
            if camada==4:
                alto *= .68
                larg *= 1.23
            incl = geometria.uniform(0,8)*escala
            lado = larg*geometria.uniform(.16,.36)
            y = base-alto
            if abs(x-self.X(.247)) < .069*self.W and camada==1:
                y += 45*escala
            if camada>=2:
                y += max(0,.075*self.H*(1-abs(x-self.X(.51))/self.W*3))
            tinta = _cor(tintas[camada],(98,148,192) if noite else (219,151,146),r.random()*.28)
            fundo = _cor(tinta,(7,16,55) if noite else (24,29,67),.32)
            direita = x<self.sol[0]
            canto = x+larg-lado if direita else x+lado
            a,b = (x,canto) if direita else (canto,x+larg)
            claro = _cor(tinta,(119,163,237) if noite else (255,166,98),r.uniform(.08,.34))
            teto = _cor(claro,(160,213,255) if noite else (255,212,146),.39)
            p.caixa(x,y,larg,self.alt-y,tinta)
            p.caixa(canto if direita else x,y,lado,self.alt-y,claro if r.random()<.65 else fundo)
            p.linha([(x,y+1),(x+larg,y+1)],teto,escala*1.1)
            p.linha([(canto,y),(canto,self.alt)],fundo,escala*.58)
            if r.random()<.67:
                px = x+.23*larg
                p.caixa(px,y-6*escala,.32*larg,6*escala,tinta)
                p.caixa(px,y-6*escala,.32*larg,1*escala,claro)
                if r.random()<.4:
                    p.linha([(px+2*escala,y-6*escala),(px+2*escala,y-17*escala)],fundo,s*.66)
                    p.caixa(px-4*escala,y-14*escala,12*escala,escala,fundo)
            balcon = r.random()<.43
            tam = max(3.,r.uniform(7.,10.)*escala)
            n = max(2,int((b-a)/tam))
            esp = (b-a)/(n+.45)
            for piso in range(min(34,int((self.alt-y)/tam))):
                sy = y+(piso+.64)*tam
                if balcon:
                    p.caixa(a,sy+tam*.43,b-a,escala*2.2,fundo)
                    p.caixa(a-escala,sy+tam*.45,b-a+2*escala,escala,claro)
                grupo = r.random()<.065
                for j in range(n):
                    px = a+.52*esp+j*esp
                    ativo = (grupo or r.random()<(.49 if noite else .098)) and camada>0
                    if ativo:
                        cor = r.choice(((255,192,112),(255,229,167),(255,162,96),(144,219,255),(191,231,244)))
                        cor = _cor(tinta,cor,r.uniform(.48,1.))
                    else:
                        cor = r.choice((fundo,_cor(fundo,tinta,.35),_cor(fundo,claro,.51)))
                    p.caixa(px,sy,esp*.55,tam*.385,cor if camada else _cor(tinta,cor,.28))
                    if camada>2:
                        p.caixa(px,sy,esp*.55,.72*escala,fundo)
                        if balcon:
                            p.caixa(px+esp*.18,sy,escala*.55,tam*.42,fundo)
                if camada>2 and r.random()<.15:
                    p.caixa(canto-3*escala,sy,4*escala,2.2*escala,teto)
            if camada>=3:
                if r.random()<.55:
                    for j in range(3):
                        px = x+(j*.155+.47)*larg
                        p.caixa(px,y-incl,4*escala,incl,fundo)
                        p.caixa(px,y-incl,4*escala,escala,teto)
                if r.random()<.45:
                    py = y-15*escala
                    p.linha([(canto,py-7*escala),(canto,y)],fundo,escala)
                    for m in range(2):
                        p.caixa(canto-5*escala,py-4*escala*m,10*escala,escala*.35,claro)
            x += max(1,larg-.45*escala)

    def _cidade(self):
        for i,camadas in enumerate(((0,1),(2,),(3,4))):
            p = self._plano()
            for j in camadas:
                self._predios(p,j)
                if j==0:
                    self._torre(p)
            if self._noite:
                brilho = Image.new('RGBA',p.img.size)
                luz = _Pincel(brilho)
                for _ in range(310):
                    x = self.r.randrange(self.larg)
                    y = round(self.Y(self.r.uniform(.54+.123*i,.82+.1*i)))
                    if y>=self.alt or not p.img.getpixel((x,y))[3]:
                        continue
                    a = self.s*self.r.uniform(.6,2.)*(i+1)
                    c = self.r.choice(((255,183,116),(253,225,176),(147,194,255)))
                    p.elipse(x,y,a*.6,a*.33,c)
                    luz.elipse(x,y,a*2,a*1.7,c+(132,))
                    if len(self.faiscas)<90 and a>2.9*self.s:
                        self.faiscas.append(((x-self.mx)/self.W,(y-self.my)/self.H,.26+i*.12,x*.01))
                p.img.alpha_composite(brilho.filter(ImageFilter.GaussianBlur((3+i)*self.s)))
            else:
                # Névoa dourada sobre os edifícios distantes.
                yy,xx = np.ogrid[:self.alt,:self.larg]
                dist = np.hypot((xx-self.sol[0]).astype(np.float32),(yy-self.sol[1]).astype(np.float32))
                halo = Image.fromarray((230*np.exp(-dist/(self.u*.275))).astype(np.uint8))
                p.img.paste((255,186,104,255),(0,0,self.larg,self.alt),
                            Image.fromarray((np.asarray(halo)*(np.asarray(p.img.getchannel('A'))>0)).astype(np.uint8)))
            self._guardar(p.img,.26+i*.12)


    def _fios(self,p):
        s,r = self.s,self.r
        x,y = self.X(.903),self.Y(.136)
        cor = (15,18,42) if self._noite else (37,33,64)
        reflexo = (54,67,112) if self._noite else (193,104,108)
        # Barramento e isoladores, com os cabos em catenárias de flechas diferentes.
        for j in range(2):
            py = y+(j*51+16)*s
            p.caixa(x-48*s,py,95*s,6*s,cor)
            for a in (-1,1):
                p.linha([(x+34*s*a,py+5*s),(x,py+29*s)],cor,3*s)
            for i in (-2,-1,1,2):
                px = x+20*s*i
                p.caixa(px-1.8*s,py-14*s,3.6*s,15*s,cor)
                for k in range(3):
                    p.caixa(px-3.3*s,py-(5+k*3)*s,6.6*s,1.9*s,cor)
                if j==1 and i==-1:
                    continue
                p1 = py-14*s
                flecha = r.uniform(.042,.098)*self.H
                base = self.Y(-.125+(i+2)*.021+j*.091)
                n = 75
                curva = [(px*z/n,base+(p1-base)*z/n+4*flecha*(z/n)*(1-z/n)) for z in range(n+1)]
                p.linha(curva,cor,s*r.uniform(.9,1.6))
                p.linha([(px,p1),(self.larg,p1-(.015+.02*i)*self.H)],cor,1.3*s)
        p.pol([(x-6*s,y-9*s),(x+7*s,y-9*s),(x+14*s,self.alt),(x-5*s,self.alt)],cor)
        p.linha([(x-6*s,y),(x-5*s,self.alt)],reflexo,1.2*s)
        for a in (-1,1):
            px = x+a*16*s
            py = y+(110+14*a)*s
            p.caixa(px-8*s,py,16*s,35*s,cor)
            p.caixa(px-9*s,py,18*s,1.7*s,reflexo)
            for i in range(3):
                p.linha([(px+i*2*s,py),(px+(10+i*3)*s*a,py-17*s),(x,y+55*s)],cor,s)
            for v in (10,28):
                p.caixa(x-25*s,py+v*s,51*s,3*s,cor)
        for v in range(5):
            p.caixa(x-6*s,y+(170+59*v)*s,18*s,2.5*s,cor)
        if self._noite:
            p.elipse(x+2*s,y-9*s,1.9*s,1.9*s,(255,84,87))

    def _moldura(self):
        if self._campo:
            return
        self.r = random.Random(self.seed+661)
        p = self._plano()
        self._fios(p)
        s = self.s
        tinta = (16,24,49) if self._noite else (41,34,64)
        brilho = (78,97,156) if self._noite else (223,129,109)
        base = self.Y(.863)
        # Guarda-corpo do mirante.
        for i in range(-2,round(self.larg/(24*s))+2):
            x = i*24*s
            p.caixa(x,base,3*s,self.alt-base,tinta)
            p.caixa(x,base,s,self.alt-base,_cor(tinta,brilho,.28))
        for i in range(-1,round(self.larg/(165*s))+1):
            x = i*165*s
            p.caixa(x,base-3*s,9*s,self.alt-base,tinta)
            p.caixa(x,base-3*s,2*s,self.alt-base,_cor(tinta,brilho,.46))
            p.caixa(x-s,base-4*s,11*s,1.4*s,brilho)
        for y in (base,base+33*s,base+95*s):
            p.caixa(0,y,self.larg,7*s,tinta)
            p.caixa(0,y,self.larg,1.4*s,brilho)
        self._guardar(p.img,.79)
        p = self._plano()
        self._cerejeira(p)
        for a,b in ((0, self.alt//2),(self.alt//2, self.alt)):
            parte = self._plano()
            parte.img.paste(p.img.crop((0,a,self.larg,b)),(0,a))
            self._guardar(parte.img,.985,-1.)

    def _cerejeira(self,p):
        """Ramos na lateral do mirante. Aberturas entre os cachos deixam o céu à vista."""
        r,s = self.r,self.s
        noite = self._noite
        tronco = (12,15,38) if noite else (46,30,56)
        folhas = ((17,22,48),(33,35,76),(60,62,109),(115,125,175)) if noite else (
                  (43,34,66),(90,45,77),(162,70,102),(255,165,159))
        flores = ((125,117,177),(188,169,212),(225,207,242)) if noite else (
                  (255,142,146),(255,192,170),(255,233,199))
        def tufo(cx,cy,z,rosa):
            for _ in range(52):
                dx,dy = r.gauss(0,10*z),r.gauss(0,6*z)
                a,b = cx+dx,cy+dy
                rad = r.uniform(1.1,4.6)*z
                ang = r.uniform(-1.45,1.45)
                u,v = math.cos(ang)*rad,math.sin(ang)*rad
                tom = min(3,int(r.random()*2.4+max(0,dx-dy)*.047/z))
                p.pol([(a-u,b-v),(a-v*.62,b+u*.62),(a+u*1.7,b+v*1.7),
                       (a+v*.62,b-u*.62)],folhas[tom])
            for _ in range(rosa):
                a = cx+r.gauss(0,11*z)
                b = cy+r.gauss(0,6*z)
                rad = r.uniform(.8,2.2)*z
                for j in range(5):
                    x,y = a+math.sin(j*1.257)*rad,b+math.cos(j*1.257)*rad
                    p.elipse(x,y,rad*.77,rad*.7,r.choice(flores))
                p.elipse(a,b,rad*.47,rad*.47,folhas[2])
        def galho(x,y,angulo,comprimento,nivel):
            pts = [(x,y)]
            for j in range(3):
                angulo += r.uniform(-.18,.18)
                x += comprimento*.33*math.cos(angulo)
                y += comprimento*.33*math.sin(angulo)
                pts.append((x,y))
            p.linha(pts,tronco,max(.8,nivel*nivel*.63)*s)
            if nivel>1:
                for j in (-1,1):
                    px,py = pts[2 if j==-1 else 3]
                    galho(px,py,angulo+j*r.uniform(.18,.65),comprimento*r.uniform(.48,.77),nivel-1)
            else:
                tufo(x,y,s*r.uniform(.7,1.44),r.randrange(5,14))
                if r.random()<.7:
                    tufo(*pts[1],s*r.uniform(.85,1.4),r.randrange(2,7))
        for a,b,t in ((-.032,.147,-.49),(-.01,.055,-.03),(.053,-.047,.56)):
            p.linha([(0,self.Y(b-t*.09)),(self.X(a),self.Y(b))],tronco,11*s)
            galho(self.X(a),self.Y(b),t,.145*self.u,4)
        for lado in (-1,1):
            for _ in range(26):
                u = r.uniform(-.067,.165)
                x = self.X(u if lado<0 else 1-u)
                y = self.Y(.83+u*1.04+r.uniform(-.04,.19))
                p.linha([(x+lado*25*s,self.alt),(x,y)],tronco,4*s)
                tufo(x,y,s*r.uniform(1.1,2.4),r.choice((0,0,3,6)))

    def _trem(self):
        """Viaduto e trem suburbano. Os vagões correm entre o bairro e o mirante."""
        s = self.escala
        w,h = max(64,round(173*s)),max(12,round(32*s))
        img = Image.new('RGBA',(4*w*2,h*2))
        p = _Pincel(img)
        r = random.Random(self.seed+132)
        base = (63,76,125) if self._noite else (218,154,132)
        sombra = (13,23,50) if self._noite else (74,52,87)
        luz = (255,243,163) if self._noite else (255,218,143)
        for i in range(4):
            x = 2*w*i
            p.caixa(x,h*.66,w*2,h,sombra)
            p.d.rounded_rectangle((x,h*.23,x+2*w-3,1.79*h),radius=h*.32,fill=base,outline=sombra)
            p.caixa(x+h*.2,h*.27,2*w-h*.54,h*.068,luz)
            p.caixa(x+h*.11,h*1.33,2*w-h*.31,h*.2,(211,66,68))
            for j in range(13):
                a = x+w*(.052+j*.147)
                porta = j in (1,6,11)
                if porta:
                    p.caixa(a-1,.43*h,w*.117,1.26*h,sombra)
                p.caixa(a,h*.56,w*.103,.555*h,sombra)
                p.caixa(a+1,h*.58,w*.092,.47*h,_cor(base,luz,r.uniform(.48,1.)))
                if porta:
                    p.caixa(a+w*.043,h*.5,1,1.15*h,sombra)
                elif r.random()<.72:
                    p.elipse(a+w*.048,h*.95,w*.025,h*.115,sombra)
            for j in (.27,.96,1.43):
                p.caixa(x+w*j,h*.1,w*.24,h*.155,sombra)
        self.trem = img.resize((4*w,h),Image.Resampling.LANCZOS)
        self.ponte = Image.new('RGBA',(self.tela[0],max(3,round(100*s))))
        p = _Pincel(self.ponte)
        p.caixa(0,0,self.tela[0],9*s,sombra)
        p.caixa(0,0,self.tela[0],1.4*s,base)
        for i in range(0,self.tela[0],max(12,round(123*s))):
            p.pol([(i,8*s),(i+29*s,8*s),(i+22*s,17*s),(i+22*s,100*s),
                   (i+8*s,100*s),(i+8*s,17*s)],sombra)

    def _passagem(self,img,t,mx,my):
        s = self.escala
        x = round((self.w-self.tela[0])/2-mx*.615)
        y = round(self.h*.816-my*.615)
        img.paste(self.ponte,(x,y),self.ponte)
        largura = self.trem.width
        # A transição de um ciclo para o seguinte ocorre fora do enquadramento.
        a = (t*.129+.325)%1
        px = round((self.w*1.22+largura)*a-.11*self.w-largura-mx*.615)
        img.paste(self.trem,(px,y-self.trem.height),self.trem)
        self._luz(img,px+largura-2*s,y-10*s,24*s,(255,210,127),.94)
        self._luz(img,px+3*s,y-10*s,15*s,(255,54,49),.78)

    def _luz(self,img,x,y,r,cor,forca):
        """Máscara radial reutilizada. Intensidade contínua, sem sortear nada por quadro."""
        r = max(2,round(r))
        x,y = round(x),round(y)
        if x < -r or y < -r or x > img.width+r or y > img.height+r:
            return
        if r not in self.brilhos:
            yy,xx = np.ogrid[-r:r+1,-r:r+1]
            self.brilhos[r] = Image.fromarray(np.round(255*np.clip(1-np.hypot(xx,yy)/r,0,1)**3).astype('uint8'))
        m = self.brilhos[r].point(lambda v:v*forca)
        img.paste(cor,(x-r,y-r,x+r+1,y+r+1),m)

    def _vento(self,plano,px,py,t,v):
        # Campo suave em grade esparsa. Cada rajada viaja da esquerda para a direita,
        # com deslocamento maior no alto das hastes e nas pontas dos ramos.
        h,w = plano.shape[:2]
        y,x = np.mgrid[0:h:17j,0:w:41j].astype(np.float32)
        x = (px+x)/self.w
        y = (py+y)/self.h
        if v>0:
            a = t*.72-x*7+y*4
            dx = (.006*np.sin(a)+.004*np.sin(a*1.65-y*9))*self.w
            dy = (.005*np.cos(a*.8)+.003*np.sin(t*.47+x*13+y*8))*self.h
        else:
            a = t*2.65-x*9+y*2
            b = t*4.23-x*18+y*7
            peso = np.clip(np.where(y>.5,(1.045-y)*5.3,(x+.115)*3.25),0,1)
            dx = peso*(12*np.sin(a)+5*np.sin(b)+3.4*np.cos(t*1.76-x*23))*self.escala
            dy = peso*(3.2*np.cos(a)+2*np.sin(b))*self.escala
        mapa = cv2.resize(np.stack((dx,dy),axis=-1),(w,h),interpolation=cv2.INTER_CUBIC)
        mapa[:,:,0] += np.arange(w,dtype=np.float32)
        mapa[:,:,1] += np.arange(h,dtype=np.float32)[:,None]
        return mapa

    def _sobrepor(self,img,item,t,mx,my):
        plano,px,py,d,v = item
        x = px-mx*d+(self.w*v*math.sin(.29*t+.13) if v>0 else 0.)
        y = py-my*d
        i,j = round(x),round(y)
        h,w = plano.shape[:2]
        if v:
            mapa = self._vento(plano,px,py,t,v)
            mapa[:,:,0] += i-x
            mapa[:,:,1] += j-y
            a = cv2.remap(plano,mapa,None,cv2.INTER_LINEAR)
        elif abs(i-x)+abs(j-y)>.025:
            a = cv2.warpAffine(plano,np.float32([[1,0,x-i],[0,1,y-j]]),(w,h),flags=cv2.INTER_LINEAR)
        else:
            a = plano
        parte = Image.frombuffer('RGBa',(w,h),a,'raw','RGBa',0,1)
        img.paste(parte,(i,j),parte)

    def _voo(self,img,t,mx,my):
        """Andorinhas em formação e, à noite, uma chuva de meteoros esparsa."""
        w,h,s = self.w,self.h,self.escala
        p = ImageDraw.Draw(img,'RGBA')
        if self._noite:
            for i in range(3):
                u = ((t*.255+.287*i+.061)%1)*4.35
                if u>=1:
                    continue
                x = w*(.44+.25*i-.37*u)-mx*.068
                y = h*(.012+.27*u+.048*(i%2))-my*.068
                f = math.sin(math.pi*u)
                for j in range(20):
                    dx,dy = .0039*w,.00284*h
                    p.line((x+j*dx,y-j*dy,x+(j+1)*dx,y-(j+1)*dy),
                           fill=(189,217,255,round(225*f*(1-j/20)**1.7)),width=max(1,round(1.85*s)))
                self._luz(img,x,y,13*s,(202,232,255),f)
            return
        for i in range(8):
            a = i*2.685
            d = (t*.087+.29)%1
            x = w*(1.57*d-.28-.041*i+.026*math.cos(a))-mx*.24
            y = h*(.313+.053*math.sin(a)+.053*math.cos(t*.58-a*.07)+.012*math.cos(t*1.76+i))-my*.24
            tamanho = (6.6+2.18*math.sin(a))*s
            batida = math.cos(a+t*(9.2+.23*i))
            l = tamanho*(.81+.21*math.sin(a+t*1.34))
            # Silhueta em duas asas, com intervalos de planeio.
            ang = .29+(.44+.33*math.sin(.98*t+a))*batida
            asa = tamanho*ang
            tom = (37,61,93,191) if self._campo else (65,44,77,209)
            p.polygon([(x-l,y-asa),(x-l*.56,y-asa*.51-1.7*s),(x,y-.64*s),
                       (x+l*.48,y-asa*.77-1.06*s),(x+l,y-asa*1.26),
                       (x+l*.35,y-asa*.33+.81*s),(x,y+1.16*s),(x-l*.4,y-asa*.28)],fill=tom)

    @staticmethod
    def _camera(t,x,y):
        # A deriva é suave e limitada mesmo no extremo mecânico de cada eixo.
        return (.089*max(-1.,min(1.,x))+.009*math.sin(t*.83),
                .048*max(-1.,min(1.,y))+.005*math.sin(t*1.11))

    def _particulas(self,img,t,mx,my,perto):
        w,h = img.size
        s = min(h,w*1.13)/800
        p = ImageDraw.Draw(img,'RGBA')
        for u,v,k,ang,drift in (self.motas[:14] if perto else self.motas[14:]):
            passo = t*drift*(.167 if perto else .086)
            ciclo = (u+passo)%1.64
            fase = ang+t*(1.64+drift)-ciclo*4.6
            cx = (ciclo-.32+.029*math.sin(fase))*w-mx*k
            cy = (v*1.09-.076+.087*math.sin(ang+ciclo*4.1)+.026*math.sin(fase*1.59))*h-my*k
            if not -.05*w<cx<1.05*w or not -.06*h<cy<1.06*h:
                continue
            a = (10.6 if perto else 4.3)*s*k
            a = max(.85,a)
            giro = ang+t*(2.21+drift*1.3)
            if self._noite:
                f = .52+.43*math.cos(giro)
                self._luz(img,cx,cy,(24 if perto else 8)*s,(145,220,255),.75*f)
                rad = max(.55,a*.22)
                p.ellipse((cx-rad,cy-rad,cx+rad,cy+rad),fill=(212,248,255,round(226*f)))
                continue
            vx,vy = a*math.cos(fase),a*math.sin(fase)
            largura = .11+.56*abs(math.sin(giro))
            ux,uy = -vy*largura,vx*largura
            alpha = round((.78+.22*math.cos(giro))*(192 if perto else 221))
            if self._campo:
                cor = (239,244,132) if ang<2.6 else (255,253,223)
                base = (146,189,73) if ang<2.6 else (255,207,101)
            else:
                cor,base = (255,224,208),(249,121,152)
            p.polygon([(cx-vx,cy-vy),(cx+ux,cy+uy),(cx+vx,cy+vy),
                       (cx-ux*.7+vx*.39,cy-uy*.7+vy*.39),(cx-ux,cy-uy)],fill=base+(alpha,))
            p.polygon([(cx-vx,cy-vy),(cx+ux,cy+uy),(cx+vx*.8,cy+vy*.8),
                       (cx+vx*.14,cy+vy*.14)],fill=cor+(alpha,))

    def primeiro_plano(self,img:Image.Image,t:float,x:float,y:float) -> None:
        """Passe opcional sobre o RGB já com os atores, nas mesmas coordenadas da câmera."""
        if img.mode!='RGB' or img.size!=self.saida:
            raise ValueError('O primeiro plano requer um quadro RGB nas dimensões da cena.')
        if not all(math.isfinite(v) for v in (t,x,y)):
            raise ValueError('Tempo e câmera precisam ser finitos.')
        u,v = self._camera(t,x,y)
        self._particulas(img,t,u*img.width,v*img.height,True)
        if not self._noite:
            # Reflexos na lente acompanham o deslocamento relativo do disco solar.
            for i,z in enumerate((.71,1.16,1.48,1.71)):
                cx = (.707-.207*z-u*(.04+z*.4))*img.width
                sy = .16 if self._campo else .448
                cy = (sy+(.5-sy)*z-v*(.04+z*.4))*img.height
                r = min(img.size)*(.079,.036,.022,.102)[i]
                self._luz(img,cx,cy,r,(255,231,171) if i%2 else (167,247,242),
                          .068+.054*math.sin(t*1.37+.23*i))

    def quadro(self,t:float,x:float,y:float) -> Image.Image:
        if not all(math.isfinite(v) for v in (t,x,y)):
            raise ValueError('Tempo e câmera precisam ser finitos.')
        u,v = self._camera(t,x,y)
        mx,my = self.w*u,self.h*v
        x0 = (self.tela[0]-self.w)//2+round(mx*.04)
        y0 = (self.tela[1]-self.h)//2+round(my*.04)
        img = self.fundo.crop((x0,y0,x0+self.w,y0+self.h))
        for item in self.planos:
            d = item[3]
            if d==.19:
                self._voo(img,t,mx,my)
            if d==.79:
                self._passagem(img,t,mx,my)
            self._sobrepor(img,item,t,mx,my)
        s = self.escala
        brilho = .19+.079*math.sin(t*1.68)+.037*math.sin(t*2.53)
        halo = self.halo.point(lambda z:z*brilho)
        a = halo.width//2
        cx = round((self.sol[0]-self.mx)*self.w/self.W-mx*.04)-a
        cy = round((self.sol[1]-self.my)*self.h/self.H-my*.04)-a
        img.paste((196,222,255) if self._noite else (255,244,202),
                  (cx,cy,cx+halo.width,cy+halo.height),halo)
        if not self._campo:
            self._luz(img,self.w*.247-mx*.26,self.h*.224-my*.26,18*s,(255,81,44),
                      .14+.78*max(0.,math.sin(3.4*t))**4)
        self._particulas(img,t,mx,my,False)
        p = ImageDraw.Draw(img,'RGBA')
        for px,py,dist,fase in self.faiscas:
            cx,cy = px*self.w-mx*dist,py*self.h-my*dist
            r = max(.65,s*(1.2+.66*math.cos(fase+t*2)))
            p.ellipse((cx-r,cy-r,cx+r,cy+r),fill=(224,243,255,round(109+85*math.sin(fase+t*2))))
        return img if img.size == self.saida else img.resize(self.saida,Image.Resampling.BICUBIC)

    def _pinheiro(self,p,x,y,t,c):
        r = self.r
        p.linha([(x,y-t),(x,y)],c,max(self.s,t*.045))
        for i in range(11):
            topo = y-t+t*i*.074
            largura = t*(.058+i*.014)
            for lado in (-1,1):
                a = largura*lado*r.uniform(.65,1.15)
                tom = _cor(c,(174,195,102),r.uniform(.07,.34) if lado>0 else 0)
                p.pol([(x,topo),(x+a*.48,topo+t*.11),(x+a,topo+t*.174),
                       (x+a*.59,topo+t*.148),(x+a*.72,topo+t*.193),(x,topo+t*.155)],tom)

    def _cabana(self,p,x,y,s):
        p.caixa(x-34*s,y-18*s,56*s,18*s,(119,73,64))
        p.caixa(x-1*s,y-17*s,26*s,17*s,(253,222,157))
        p.pol([(x-4*s,y-17*s),(x+12*s,y-35*s),(x+28*s,y-17*s)],(255,239,188))
        p.caixa(x-24*s,y-38*s,5*s,15*s,(134,88,71))
        p.pol([(x-40*s,y-17*s),(x-26*s,y-35*s),(x+12*s,y-35*s),(x-3*s,y-17*s)],(171,66,47))
        p.linha([(x-27*s,y-35*s),(x+12*s,y-35*s),(x+28*s,y-17*s)],(251,147,86),2.5*s)
        for i in (-29,-20,-11,3,16):
            p.caixa(x+i*s,y-13*s,4.5*s,7*s,(52,61,66))
            p.caixa(x+(i+1)*s,y-12*s,2.5*s,3.5*s,(189,224,225))
        p.caixa(x+9*s,y-11*s,5*s,11*s,(93,63,63))
        p.elipse(x+12*s,y-22*s,2.2*s,2.2*s,(101,63,59))
        for j in range(7):
            p.linha([(x+(-35+5*j)*s,y-18*s),(x+(-22+5*j)*s,y-34*s)],(207,86,53),.58*s)

    def _prado(self):
        s,r = self.s,self.r
        h,w = self.H,self.larg
        xs = np.arange(w)
        u = (xs-self.mx)/self.W
        for i in range(2):
            p = self._plano()
            altura = self.Y(.59+i*.05)+(.021+.016*i)*h*np.sin(5*u+2.5*i)
            altura = self._ondular(altura,h*.006,13)
            cor = ((105,164,91),(78,142,81))[i]
            p.pol([(0,self.alt),*_pontos(xs,altura),(w,self.alt)],cor)
            if i==1:
                a = int(altura.min())-2
                b = int(self.Y(.82))
                mancha = _ruido(self.rng,w,b-a,20*s,5,4)
                dy = np.arange(a,b,dtype=np.float32)[:,None]-altura
                matiz = .14*mancha+.45+.13*np.sin(dy/(s*12)+u*6)
                tom = _degrade(matiz,[(-.2,(47,113,92)),(.25,(76,137,78)),
                                     (.50,(102,159,64)),(.65,(147,184,61)),(1,(203,205,81))])
                grama = Image.fromarray(tom)
                grama.putalpha(Image.fromarray((dy>=0).astype(np.uint8)*255))
                p.img.paste(grama,(0,a),grama)
            for _ in range(345):
                x = r.randrange(w)
                t = r.uniform(7,25)*s*(1+.7*i)*(.7+.72*abs(2*u[x]-1))
                if i==1 and .48<u[x]<.74:
                    continue
                tom = _cor((38,93,94),(108,164,91),r.random()*.68)
                self._pinheiro(p,x,altura[x]+2*s,t,tom)
            if i==1:
                for v,tamanho in ((.69,.51),(.605,.75)):
                    x = int(self.X(v))
                    y = altura[x]+2*s
                    self._pinheiro(p,x+25*s,y,40*s,(44,107,74))
                    self._cabana(p,x,y,tamanho*s)
                for j in range(110):
                    x = r.randrange(w)
                    y = altura[x]+r.uniform(3,31)*s
                    p.elipse(x,y,r.uniform(6,29)*s,r.uniform(.4,2)*s,
                             r.choice(((113,170,74),(125,177,69),(146,187,84))))
            self._guardar(p.img,.32+i*.11)
        # Faixas de capim e trilha em perspectiva.
        p = self._plano()
        altura = self.Y(.686)-.045*h*np.cos(u*5+.55)
        altura = self._ondular(altura,h*.008,9)
        y0 = max(0,int(altura.min())-1)
        n = self.alt-y0
        yy = np.arange(y0,self.alt,dtype=np.float32)[:,None]
        v = (yy-self.my)/self.H
        ondas = _ruido(self.rng,w,n,self.u*.045,3.,6)
        nevoa = np.clip((v-.594)*2.25,0,1)
        faixas = v+ondas*(.016+.025*nevoa)+.022*np.cos(10*u)
        capim = _degrade(faixas,[(.55,(89,152,80)),(.64,(168,195,78)),(.745,(192,211,74)),
                                 (.807,(131,189,58)),(.91,(89,157,57)),(1.03,(35,99,69))])
        centro = .535+.059*np.sin((v-.733)*23)+.037*np.cos((v-.74)*40)-.194*nevoa**3
        raio = .019+.122*nevoa**2
        caminho = np.abs(u[None,:]-centro)/raio
        margem = (caminho+ondas*.077<1)&(v>.693)
        terra = _degrade(v+ondas*.041,[(.68,(235,213,137)),(.82,(255,221,142)),
                                        (1.,(199,137,82)),(1.11,(154,104,68))])
        frente = Image.fromarray(np.where(margem[:,:,None],terra,capim))
        frente.putalpha(Image.fromarray((yy>=altura).astype(np.uint8)*255))
        p.img.paste(frente,(0,y0))
        for _ in range(9400):
            x = r.randrange(w)
            y = r.randrange(y0,self.alt)
            if y<altura[x]:
                continue
            f = float(nevoa[y-y0,0])
            if margem[y-y0,x]:
                if r.random()<.12:
                    p.elipse(x,y,(1+f*6)*s,(.8+f)*s,(228,183,112))
                continue
            a = r.uniform(1,6)*(f+.15)*s
            v = r.random()
            if v<.43:
                c = r.choice(((93,150,45),(99,170,53),(174,196,57),(146,191,53)))
            else:
                c = r.choice(((191,208,72),(248,224,105),(182,215,63),(224,230,75)))
            p.linha([(x,y),(x+a*.45,y-a)],c,s*(f+.35))
        for grupo in range(34):
            d = r.uniform(.73,.93)
            px,py = self.X(r.random()),self.Y(d)
            cor = r.choice(((251,244,182),(255,254,239),(157,162,255),(255,203,41)))
            for i in range(66):
                x = int(r.gauss(px,41*s))
                y = int(r.gauss(py,6*s))
                if 0<=x<w and altura[x]<y<self.alt and not margem[y-y0,x]:
                    a = r.uniform(.35,1.3)*s
                    p.elipse(x,y,a*1.5,a,cor)
        self._guardar(p.img,.64)
        p = self._plano()
        for lado in (-1,1):
            for i in range(2480):
                x = self.X(.5+lado*r.uniform(.21,.605))
                f = abs(x-self.X(.5))/self.W
                y = self.Y(1.09-f*.38+r.uniform(-.011,.121))
                dx = r.uniform(-12,33)*s
                dy = r.uniform(8,78)*s*f*2
                c = _cor((19,83,56),(132,177,46),r.random()**1.25)
                p.pol([(x-3*s,y),(x+dx*.37,y-dy*.67),(x+dx,y-dy),
                       (x+dx*.44+1.1*s,y-dy*.56),(x+2*s,y)],c)
            for i in range(102):
                x = self.X(.5+lado*r.uniform(.258,.612))
                f = abs(x-self.X(.5))/self.W
                y = self.Y(1.1-f*.38+r.uniform(-.03,.086))
                dx = r.uniform(-18,30)*s
                dy = r.uniform(15,95)*s*f*2
                p.linha([(x,y),(x+dx*.5,y-dy*.69),(x+dx,y-dy)],(74,120,41),1.75*s)
                a = r.uniform(1.7,7.2)*s*f*2.1
                cx,cy = x+dx,y-dy
                cor = r.choice(((255,235,207),(239,249,254),(255,184,87),(237,155,180),
                                (255,255,238),(161,167,248),(236,215,244)))
                phi = r.random()*math.pi
                for j in range(6):
                    xx = cx+math.cos(phi+j*math.pi/3)*a
                    yy = cy+math.sin(phi+j*math.pi/3)*a*.76
                    p.elipse(xx,yy,a*.59,a*.54,cor)
                p.elipse(cx,cy,a*.5,a*.45,(249,176,40))
        self._guardar(p.img,.985,-1.)
