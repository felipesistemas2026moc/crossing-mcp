"""Anfiteatro do eclipse. Objetos em unidades de altura humana. Eixo Z ao fundo."""
from math import ceil, cos, hypot, pi, sin, tau
from pathlib import Path
import random

import cv2 as cv
import numpy as np
from PIL import Image

from telhado import _aura, _cor, _degrade, _linha, _pol, _ruido


OURO = (255, 201, 100)
AREIA = (255, 237, 187)
PEDRA = (41, 54, 81)
PASSO = 224
FUNDO = 2.05


def _tinta(a,b,k):
    return tuple(round(x+(y-x)*k) for x,y in zip(a,b))


def _eclipse(rng):
    """Panorama alternativo inteiramente procedural para a execução sem arquivos."""
    w,h = 1600,900
    x,y = np.meshgrid(np.arange(w,dtype=np.float32),np.arange(h,dtype=np.float32))
    x = (x-w*.5)/h
    y = y/h-.205
    raio = np.hypot(x,y)
    ang = np.arctan2(y,x)
    nuvem = _ruido(rng,w,h,215,56,7)
    ceu = _degrade(h,[(0,(15,37,77)),(.22,(61,117,163)),(.48,(186,215,215)),
                       (.62,(255,218,157)),(1,(74,105,139))])
    f = np.clip((nuvem-.56)*.92,0,1)*(.38+.2*y)
    campo = ceu*(1-f[...,None])+np.float32([225,238,248])*f[...,None]
    brilho = np.exp(-raio*4.2)*1.19+np.exp(-np.abs(raio-.085)*52)*.97
    raio_luz = .08*np.sin(26*ang)+.035*np.sin(63*ang)+.041*np.sin(102*ang)
    brilho *= 1+raio_luz+.06*nuvem
    campo += np.float32([238,144,44])*brilho[...,None]
    interior = np.clip((.083-raio)*1300,0,1)[...,None]
    lua = np.float32([12,24,57])+np.float32([33,29,12])*(raio[...,None]*11)**4
    img = np.clip(campo*(1-interior)+lua*interior,0,255).astype(np.uint8)
    cv.circle(img,(w//2,round(h*.205)),round(h*.085),AREIA,4,cv.LINE_AA)
    _aura(img,w//2-38,h*.205+67,108,OURO)
    for i,cor in enumerate([(145,171,194),(101,137,174),(57,93,137),(37,62,103)]):
        perfil = _ruido(rng,w,1,113,1,6)[0]*38
        topo = 394+90*i+perfil-126*np.abs(x[0])
        topo += 49*np.cos(x[0]*4.5)
        pontos = np.column_stack((np.arange(w),topo)).astype(np.int32)
        cv.fillPoly(img,[np.vstack((pontos,[[w,h],[0,h]])).astype(np.int32)],cor,cv.LINE_AA)
        cv.polylines(img,[pontos],False,_tinta(cor,AREIA,.37),2,cv.LINE_AA)
    return img


def _textura(rng,ruido):
    """Basalto em placas irregulares com juntas chanfradas e intársia de latão."""
    r = PASSO
    w,h = 16*r,6*r
    cx,cy = w//2,round(FUNDO*r)
    n = _ruido(ruido,w,h,178,98)
    veio = _ruido(ruido,w,h,49,41,5)
    n += .62*veio+.51*ruido.standard_normal((h,w),dtype=np.float32)
    v = np.clip((n+3)*38,0,255).astype(np.uint8)
    img = _degrade(256,[(0,(30,43,68)),(.45,(76,90,113)),(1,(128,146,164))])[v,0]
    jun = np.zeros((h,w),np.uint8)
    juntas = []
    for j in range(-1,9):
        fileira = []
        for i in range(-1,15):
            fileira.append((i*287+72*(j%2)+rng.randrange(-29,29),j*190+rng.randrange(-18,19)))
        juntas.append(fileira)
    for linha,prox in zip(juntas,juntas[1:]):
        for i in range(len(linha)-1):
            quad = np.int32([linha[i],linha[i+1],prox[i+1],prox[i]])
            cv.fillConvexPoly(jun,quad,rng.randint(22,46))
            cv.polylines(jun,[quad],True,6,7,cv.LINE_AA)
            p,q = linha[i],linha[i+1]
            _linha(jun,(p[0],p[1]+4),(q[0],q[1]+4),71,3)
    img = cv.addWeighted(img,.77,cv.cvtColor(jun,cv.COLOR_GRAY2RGB),.77,0)
    # Rosácea central com dois anéis graduados e quatro pontos cardeais.
    def pos(ang,dist):
        return round(cx+dist*r*cos(ang)),round(cy+dist*r*sin(ang))
    metal = np.zeros((h,w),np.uint8)
    for y in [22,66,cy-264,cy+264,cy+307]:
        _linha(metal,(0,y),(w,y),215,5 if y in (66,cy+264) else 2)
    for x in range(0,w,72):
        for y in (44,cy+285):
            _pol(metal,[(x-23,y),(x,y-9),(x+23,y),(x,y+9)],195)
    for dist,esp in [(.27,5),(.35,2),(1.22,4),(1.32,14),(1.54,3),(1.59,5),(2.77,7),(2.81,2)]:
        cv.circle(metal,(cx,cy),round(dist*r),226,esp,cv.LINE_AA)
    for i in range(32):
        ang = i*tau/32
        d = .39 if i%4==0 else .75 if i%2==0 else 1.03
        _pol(metal,[pos(ang,d),pos(ang-.064,1.1),pos(ang,1.19),pos(ang+.064,1.1)],211)
        _pol(metal,[pos(ang,d),pos(ang,1.19),pos(ang+.064,1.1)],157)
        for j in range(3):
            a = ang+j*tau/96
            _linha(metal,pos(a,1.38),pos(a,1.49 if j==0 else 1.43),245,4)
        _linha(metal,pos(ang,1.61),pos(ang,2.76),145,2)
        if i%2==0:
            _pol(metal,[pos(ang,1.66),pos(ang-.037,1.96),
                        pos(ang,2.39),pos(ang+.037,1.96)],207)
            _pol(metal,[pos(ang,1.78),pos(ang-.013,1.97),
                        pos(ang,2.21),pos(ang+.013,1.97)],18)
    borda = cv.dilate(metal,np.ones((5,5),np.uint8))>0
    img[borda] = (31,37,54)
    m = metal>0
    ouro = metal[m].astype(np.float32)*(.92+.077*n[m])
    img[m] = np.clip(ouro[:,None]*np.float32([1.13,.847,.48]),0,255).astype(np.uint8)
    # Fraturas ramificadas atravessam juntas e incrustações.
    def fissura(x,y,ang,largura,passos):
        for _ in range(passos):
            a = ang+rng.uniform(-.74,.74)
            d = rng.randrange(7,29)
            px,py = round(x+d*cos(a)),round(y+d*sin(a))
            _linha(img,(x,y+largura),(px,py+largura),(134,132,125),1)
            _linha(img,(x,y),(px,py),(24,33,49),largura)
            if largura>1 and rng.random()<.17:
                fissura(px,py,a+rng.choice([1,-1]),largura-1,6)
            x,y = px,py
    for _ in range(49):
        fissura(rng.randrange(w),rng.randrange(h),rng.random()*tau,rng.randint(1,4),rng.randrange(8,26))
    return img


class _Visor:
    def __init__(self,w,h,cam,altura,chao,material):
        self.w,self.h = w,h
        self.cam,self.a,self.solo = cam,altura,chao
        self.hor = h*.493+.282*(chao-.79*h)-.025*(altura-h*.56)
        self.material = material

    def escala(self,z):
        return self.a/(1+z*self.a/self.h)

    def ponto(self,x,y,z):
        k = self.escala(z)
        return (round(self.w*.5+(x-self.cam)*k),
                round(self.hor+((self.solo-self.hor)/self.a-y)*k))

    def relevo(self,img,px,py,rx,ry,escala):
        """Preserva o fundo e aplica a granulação apenas no objeto projetado."""
        x,y = max(0,int(px-rx)),max(0,int(py-ry))
        a,b = min(self.w,ceil(px+rx)),min(self.h,ceil(py+ry))
        if a<=x or b<=y:
            return lambda:None
        rec = img[y:b,x:a]
        fundo = rec.copy()
        def aplicar():
            mat = np.float32([[escala,0,px-x-256*escala],[0,escala,py-y-256*escala]])
            grao = cv.warpAffine(self.material,mat,(a-x,b-y),borderMode=cv.BORDER_REFLECT)
            mudanca = cv.cvtColor(cv.absdiff(fundo,rec),cv.COLOR_RGB2GRAY)
            tom = cv.multiply(rec,cv.cvtColor(grao,cv.COLOR_GRAY2RGB),scale=1/128)
            cv.copyTo(tom,mudanca,rec)
        return aplicar


def _anel(x,y,z,r,n,ang=0):
    return [(x+r*cos(i*tau/n+ang),y,z+r*sin(i*tau/n+ang)) for i in range(n)]


def _faixa(img,v,baixo,alto,cor,brilho=0.,tampa=False):
    """Cilindro poligonal com corte irregular e luz rasante voltada ao eclipse."""
    n = len(baixo)
    a,b = [[v.ponto(*p) for p in anel] for anel in (baixo,alto)]
    for i in range(n):
        j = (i+1)%n
        if a[j][0] <= a[i][0] and b[j][0] <= b[i][0]:
            continue
        dx = alto[j][0]-alto[i][0]
        dz = alto[j][2]-alto[i][2]
        dir_luz = -1 if alto[i][0]>0 else 1
        k = dz*dir_luz/max(.0001,hypot(dx,dz))
        base = _cor(cor,.84+.22*k)
        ton = _tinta(base,AREIA,min(1.,max(0.,k-.42)*brilho))
        _pol(img,[a[i],a[j],b[j],b[i]],ton)
        if brilho>.48:
            _linha(img,a[i],b[i],_cor(ton,.78))
    if tampa:
        cv.fillPoly(img,[np.int32(b)],_tinta(cor,AREIA,.43),cv.LINE_AA)
        cv.polylines(img,[np.int32(b)],True,_tinta(cor,AREIA,.81),1,cv.LINE_AA)


def _pilar(img,v,x,y,z,r,h,modelo,t,longe=False):
    """Tambores de pedra, cintas de bronze, fratura da coroa e sulcos."""
    k = r*v.escala(z)
    px,py = v.ponto(x,y,z)
    if px < -2*k or px > v.w+2*k or py<0 or py-h*k/r>v.h:
        return
    if not longe:
        aplicar = v.relevo(img,px,py,2.5*k,h*k/r+4*k,k/64)
    n = 8
    pedra = (72,88,117) if longe else (44,57,83)
    cima = (122,144,165) if longe else (79,92,112)
    anel = lambda dy,f: _anel(x,y+dy,z,r*f,n,pi/8)
    base = anel(0.,1.64)
    for dy,f,cor in ((.35,1.64,pedra),(.42,1.52,OURO),(.62,1.29,cima),(.81,1.28,pedra),
                     (.89,1.25,OURO),(1.,1.,cima)):
        topo = anel(dy*r,f)
        _faixa(img,v,base,topo,cor,.74)
        base = topo
    topo = [(xx,yy+r*(.52*sin(i*1.33+modelo)+.29*cos(i*3.3)),zz)
            for i,(xx,yy,zz) in enumerate(anel(h,1))]
    _faixa(img,v,base,topo,pedra,.78,True)
    if h>3.5*r:
        for nivel in (1.28,min(3.12,h/r-1.15)):
            _faixa(img,v,anel(nivel*r,1.04),anel((nivel+.092)*r,1.04),OURO,.6)
        if not longe:
            for l in range(3):
                dx = .34*sin(l*4.4+modelo)
                dy = 1.48*r+(h-1.9*r)*(.32+.24*l)
                pts = [v.ponto(x+r*(dx+.16*sin(j*2.46+l*1.26)+.04*(j-2)),
                               y+dy-r*j*.14,z-.86*r) for j in range(6)]
                cv.polylines(img,[np.int32(pts)],False,(27,36,56),max(1,int(k*.038)),cv.LINE_AA)
            for i in (4,5,6,7):
                xx,_,zz = base[i]
                _linha(img,v.ponto(xx,y+1.42*r,zz),v.ponto(xx,topo[i][1]-.19*r,zz),cima)
            p = v.ponto(x,y+2.13*r,z-r)
            dx = max(1,round(k*.29))
            dy = round(k*.59)
            _pol(img,[(p[0],p[1]-dy),(p[0]+dx,p[1]),(p[0],p[1]+dy),(p[0]-dx,p[1])],OURO)
            _aura(img,*p,k*1.47,_cor(OURO,.68+.24*sin(t*3+modelo)))
    # Fragmentos da coluna rachada acompanham a levitação do conjunto.
    if h>r*5 and not longe:
        dy = h+r*(2.12+.43*sin(1.34*t+modelo))
        _faixa(img,v,anel(dy,.87),anel(dy+.44*r,.96),cima,.65,True)
        _faixa(img,v,anel(dy+.04*r,.9),anel(dy+.13*r,.92),OURO,.47)
    if not longe:
        aplicar()


class _Ilha:
    def __init__(self,rng,x,y,z,r):
        self.x,self.y,self.z,self.r = x,y,z,r
        self.fase = rng.random()*tau
        self.perfil = [rng.uniform(.72,1.22) for _ in range(13)]
        self.cores = [rng.uniform(.76,1.26) for _ in range(13)]

    def pintar(self,img,v,t):
        x = self.x+.14*sin(.78*t+self.fase)
        y = self.y+.23*cos(1.25*t+self.fase)
        z,r = self.z,self.r
        px,py = v.ponto(x,y,z)
        d = v.escala(z)*r
        if px < -2*d or px>v.w+2*d:
            return
        aplicar = v.relevo(img,px,py,1.6*d,2*d,d/116)
        tom = _tinta((29,48,77),(131,169,197),min(.82,z*.051))
        ang = self.fase+t*.094
        def pontos(k,dy):
            return [(x+(xx-x)*q,yy+dy*r*(q-.41),z+(zz-z)*q)
                    for q,(xx,yy,zz) in zip(self.perfil,_anel(x,y,z,k*r,13,ang))]
        coroa = pontos(1.,0)
        meio = pontos(.73,-.65)
        bico = pontos(.3,-1.54)
        a,b,c = [[v.ponto(*p) for p in anel] for anel in (coroa,meio,bico)]
        for i in sorted(range(13),key=lambda i:-coroa[i][2]):
            j = (i+1)%13
            cor = _cor(tom,self.cores[i])
            _pol(img,[a[i],b[i],b[j],a[j]],cor)
            _pol(img,[b[i],c[i],c[j],b[j]],_cor(cor,.81))
            _pol(img,[a[i],a[j],b[i]],_tinta(cor,(133,166,191),.24))
            _linha(img,a[i],a[j],_tinta(cor,AREIA,.46))
        if py>v.hor:
            _pol(img,a,_tinta(tom,AREIA,.36))
        for i in range(3 if r>.53 else 1):
            _pilar(img,v,x+(i-1)*.44*r,y,z,.065*r,r*(.51+.28*sin(i+self.fase)),i,t,True)
        aplicar()
        if r>.53:
            # Fios d'água com vazão e deriva diferentes, dissipando-se na névoa.
            for j in range(3):
                sx,sy = v.ponto(x+r*(.29-.046*j),y,z-r*.94)
                comprimento = max(2,d*(1.51+.41*j+.23*cos(t+j)))
                anterior = (sx,sy)
                for i in range(1,16):
                    u = i/15
                    dx = d*u*u*(.17+.065*sin(4*u-2.3*t+j))
                    pt = round(sx+dx),round(sy+comprimento*u)
                    brilho = .65+.21*sin(i*1.6-t*14+j)
                    cor = _tinta(tom,AREIA,max(.06,(1-u)*brilho))
                    _linha(img,anterior,pt,cor,1)
                    anterior = pt
        for i in range(5):
            a = ang+i*2.63
            px,py = v.ponto(x+1.26*r*sin(a),y-r*(.46+.24*i+.17*cos(a+t)),z+.51*r*cos(a))
            s = max(1,round(d*.044*self.perfil[i]))
            _pol(img,[(px-s,py),(px,py-s),(px+s,py),(px,py+2*s)],tom)


def _nevoa(img,v,vento,t):
    """Bancos de vapor independentes entre as ilhas e o plano da luta."""
    a = max(0,round(v.hor-.19*v.h))
    b = min(v.h,round(v.hor+.3*v.h))
    if b<=a:
        return
    h,w = max(2,(b-a)//5),max(2,v.w//5)
    x = np.arange(w,dtype=np.float32)[None,:]
    y = np.arange(h,dtype=np.float32)[:,None]
    xx = (x-w*.5)*(250/h)+v.cam*30
    yy = y/h
    u = xx+12*t+np.sin(yy*8+t*.4)*5
    z = np.broadcast_to(yy*207+2*t,u.shape)
    camada = cv.remap(vento,u+229,z,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT)
    segunda = cv.remap(vento,u*.44-16*t+345,z*1.61,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT)
    op = np.clip(.15+.097*camada+.083*segunda,0,.39)*np.sin(yy*pi)**2
    mask = cv.resize((op*255).astype(np.uint8),(v.w,b-a))
    alfa = cv.cvtColor(mask,cv.COLOR_GRAY2RGB)
    rec = img[a:b]
    cv.multiply(rec,255-alfa,scale=1/255,dst=rec)
    cv.add(rec,cv.multiply(alfa,(.73,.83,1.)),dst=rec)


def _arena(img,v,piso,t,forca):
    """Interseção dos raios com o chão. Na linha dos pés o fator é 1."""
    ini = ceil(v.hor+(v.solo-v.hor)/(1+FUNDO*v.a/v.h))
    if ini>=v.h:
        return
    u = (8+v.cam)*PASSO
    z = PASSO*v.h/v.a
    d = ini-v.hor
    altura = v.solo-v.hor
    x = PASSO*altura/v.a
    y = FUNDO*PASSO+z
    mat = np.float64([[x,u,u*d-v.w*.5*x],[0,y,y*d-z*altura],[0,1,d]])
    h,w = v.h-ini,v.w
    cv.warpPerspective(piso,mat,(w,h),dst=img[ini:],flags=cv.INTER_LINEAR|cv.WARP_INVERSE_MAP,
                       borderMode=cv.BORDER_WRAP)
    # Reflexo especular dourado perto do eixo do eclipse e luz dos ataques.
    a,b = max(1,w//4),max(1,h//4)
    xx = ((np.arange(a,dtype=np.float32)+.5)/a-.5)[None,:]
    yy = ((np.arange(b,dtype=np.float32)+.5)*h/b+ini)[:,None]
    dist = (yy-ini)/v.h
    borda = np.exp(-dist*9)
    facho = np.exp(-((xx/(.085+dist*.67))**2))*(.59*borda+.18)
    amb = np.clip(.95-1.05*dist-.46*xx**2,.46,1.)
    luz = np.float32([119,79,41])*facho[...,None]+np.float32([38,39,45])*borda[...,None]
    if forca>0:
        impacto = np.exp(-((yy-v.solo)/(.19*v.a))**2-(xx*v.w/(.96*v.a))**2)
        luz += np.float32([96,56,25])*(impacto*forca)[...,None]
    mask = cv.resize((amb*255).astype(np.uint8),(w,h))
    cv.multiply(img[ini:],cv.cvtColor(mask,cv.COLOR_GRAY2RGB),dst=img[ini:],scale=1/255)
    cv.add(img[ini:],cv.resize(np.minimum(luz,255).astype(np.uint8),(w,h)),dst=img[ini:])
    _linha(img,(0,ini),(w,ini),(243,197,123))
    if ini+2<v.h:
        _linha(img,(0,ini+2),(w,ini+2),(52,45,66))


def _cinzas(img,v,particulas,t,forca):
    """Pequenas brasas ascendem em correntes com velocidades distintas."""
    for x,y,z,fase,vel in particulas:
        altura = (y+t*vel)%3.75
        dx = .27*sin(.97*t+fase)+.09*sin(3*t+fase)+.08*t
        px,py = v.ponto(x+dx,altura-.23,z)
        if not (0<=px<v.w and 0<=py<v.h):
            continue
        k = (.68+.31*sin(4*t+fase))*min(1,altura*3,(3.75-altura)*3)
        k *= .77+.29*forca
        raio = max(1,round(v.escala(z)*.0045))
        b = _tinta((140,68,42),AREIA,k)
        _linha(img,(px-raio,py+raio),(px+raio,py-raio),b,raio)
        if k>.41:
            _aura(img,px,py,raio*7,_cor(OURO,k*.63))


class Arena:
    """Panorama fixo em profundidade infinita e cenário de geometria projetada."""
    def __init__(self,w,h,semente,fundo=None):
        self.w,self.h = int(w),int(h)
        rng = random.Random(int(semente))
        ruido = np.random.default_rng(semente)
        if fundo is None:
            textura = _eclipse(np.random.default_rng(semente))
        else:
            with Image.open(Path(fundo)) as fonte:
                textura = np.asarray(fonte.convert('RGB'))
        # Projeção do panorama como textura de fundo. Mantém a proporção do
        # disco solar e o eixo de simetria independentemente da resolução.
        fh,fw = textura.shape[:2]
        escala = max(w/fw,h/fh)
        mat = np.float32([[escala,0,(w-fw*escala)*.5],[0,escala,0]])
        self.panorama = cv.warpAffine(textura,mat,(w,h),borderMode=cv.BORDER_REPLICATE)
        self.piso = _textura(rng,ruido)
        self.vento = _ruido(ruido,768,384,128,46,6)
        pedra = _ruido(ruido,512,512,42,13)+.74*_ruido(ruido,512,512,8,8,4)
        self.material = np.clip(128+11*pedra,89,169).astype(np.uint8)
        self.ilhas = [_Ilha(rng,*p) for p in (
            (8.4,3.3,15.8,.88),(-7.8,2.83,14.1,.68),(-4.21,1.75,9.39,.31),
            (6.41,2.01,8.13,.62),(-5.85,1.15,6.91,.81),(3.45,1.12,6.36,.24))]
        self.pilares = [(-6.68,1.41,.21,1.87),(-4.33,1.32,.14,.89),(-3.59,1.53,.18,1.63),
                        (-2.69,1.47,.114,.56),(2.94,1.49,.135,.83),(3.85,1.46,.174,1.91),
                        (5.91,1.38,.135,.71),(6.72,1.46,.197,1.52)]
        self.particulas = [(rng.uniform(-7,7),rng.uniform(0,3.75),rng.uniform(-.35,4.),
                            rng.uniform(0,tau),rng.uniform(.14,.49)) for _ in range(202)]
        self.escombros = [(rng.choice([-1,1])*rng.uniform(1.89,7),rng.uniform(1.48,1.99),
                           rng.uniform(.026,.141),rng.random()*tau) for _ in range(64)]

    def quadro(self,t,cam,altura,chao,forca,inclinacao=0.):
        v = _Visor(self.w,self.h,float(cam),float(altura),float(chao),self.material)
        v.hor+=inclinacao*self.h
        f = max(0.,min(1.,float(forca)))
        # Movimento angular bem menor que a paralaxe do primeiro plano.
        zoom=1.053+.052*altura/self.h
        xx=self.w*((1-zoom)*.5-.009*cam)
        yy=self.h*((1-zoom)*.5+.021*(chao/self.h-.8))
        mat=np.float32([[zoom,0,xx],[0,zoom,yy]])
        img=cv.warpAffine(self.panorama,mat,(self.w,self.h),borderMode=cv.BORDER_REFLECT_101)
        for ilha in self.ilhas:
            ilha.pintar(img,v,t)
        _nevoa(img,v,self.vento,t)
        _arena(img,v,self.piso,t,f)
        for x,z,r,fase in self.escombros:
            p = v.ponto(x,0,z)
            s = r*v.escala(z)
            if -s<p[0]<self.w+s and p[1]<self.h+2*s:
                cv.ellipse(img,p,(round(1.21*s),round(.28*s)),0,0,360,(43,47,66),-1,cv.LINE_AA)
                _faixa(img,v,_anel(x,0,z,r,5,fase),_anel(x,r*.69,z,r*.77,5,fase),PEDRA,.32,True)
        luz = np.full((self.h//3,self.w//3),255,np.uint8)
        for x,z,r,h in self.pilares:
            px,py = v.ponto(x,0,z)
            d = r*v.escala(z)
            if py<self.h+d:
                # Sombra do rodapé e sombra longa para o lado oposto ao sol.
                sombra = [v.ponto(x-r*1.7,0,z),v.ponto(x+r*1.7,0,z),
                          v.ponto(x+r*1.36+x*.24,0,max(-.63,z-h*1.15)),
                          v.ponto(x-r*1.36+x*.24,0,max(-.63,z-h*1.15))]
                _pol(luz,np.int32(sombra)//3,134)
                cv.ellipse(luz,(px//3,py//3),(round(d*.72),round(d*.23)),0,0,360,96,-1,cv.LINE_AA)
        penumbra = cv.resize(cv.GaussianBlur(luz,(5,5),1.15),(self.w,self.h))
        cv.multiply(img,cv.cvtColor(penumbra,cv.COLOR_GRAY2RGB),dst=img,scale=1/255)
        for i,(x,z,r,h) in enumerate(self.pilares):
            _pilar(img,v,x,0,z,r,h,i,t)
        _cinzas(img,v,self.particulas,t,f)
        return Image.fromarray(img)
