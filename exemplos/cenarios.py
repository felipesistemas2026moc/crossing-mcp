"""Arte procedural das demonstrações. Execute com o diretório de destino como argumento."""
from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path
import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageColor


W,H=1920,1080
Y,X=np.ogrid[:H,:W]
X,Y=X.astype('f'),Y.astype('f')
FONTES=Path(__file__).resolve().parents[1]/'fontes'
LANCZOS=Image.Resampling.LANCZOS


def rgb(c):
    return np.asarray(ImageColor.getrgb(c) if isinstance(c,str) else c,dtype='f')


def mesclar(a,b,k):
    a,b=rgb(a),rgb(b)
    return a+(b-a)*np.clip(np.asarray(k,dtype='f'),0,1)[...,None]


def imagem(dados):
    return Image.fromarray(np.clip(dados,0,255).astype('uint8'))


def faixa(x,m,s):
    return np.exp(-((x-m)/s)**2)


def mancha(x,y,w,h):
    return faixa(X,x,w)*faixa(Y,y,h)


def ruido(rng,n,m,camadas=5,dec=.56):
    base=np.zeros((H,W),dtype='f')
    for i in range(camadas):
        amostra=rng.standard_normal((m<<i,n<<i),dtype=np.float32)
        base+=np.asarray(Image.fromarray(amostra).resize((W,H),Image.Resampling.BICUBIC))*dec**i
    return base


def acabamento(img,rng,grao):
    tela=np.asarray(img.convert('RGB'),dtype='f')
    tela+=rng.standard_normal((H,W,1),dtype=np.float32)*grao
    return imagem(tela)


def letras(d,texto,y,tamanho,espaco,cor):
    font=ImageFont.truetype(str(FONTES/'Inter-Regular.ttf'),tamanho)
    comprimentos=[font.getlength(c) for c in texto]
    x=(1260-sum(comprimentos)-espaco*(len(texto)-1))/2
    for c,largura in zip(texto,comprimentos):
        d.text((x,y),c,font=font,fill=cor,anchor='ls',stroke_width=1)
        x+=largura+espaco


@lru_cache(maxsize=1)
def rotulo():
    fundo=Image.new('RGB',(1260,1800),'#fff4d8')
    d=ImageDraw.Draw(fundo)
    mar='#075052'
    coral='#ec5941'
    # Emblema de sol e mar e caracteres impressos antes da projeção cilíndrica.
    for i in range(17):
        a=math.pi*i/16
        d.line([(630+r*math.cos(a),366-r*math.sin(a)) for r in (81,105 if i%2 else 123)],
               fill=coral,width=8)
    d.pieslice((568,304,692,428),180,360,fill=coral)
    for j in range(3):
        d.line([(x,389+17*j+6*math.sin((x-630)/19)) for x in range(529,732)],fill=mar,width=6)
    face=ImageFont.truetype(str(FONTES/'Anton-Regular.ttf'),504)
    d.text((630,475),'ORLA',font=face,fill=mar,anchor='mt',stroke_width=1)
    letras(d,'ÁGUA COM GÁS',1005,58,11,mar)
    letras(d,'NATURAL',1087,32,13,mar)
    d.ellipse((429,1153,831,1555),fill=coral)
    for i,cor in enumerate(['#ffac79','#ffc874','#ffedc7','#69caba','#15928e',mar]):
        topo=[(x,1248+i*51+77*math.sin(x/263+i*.78)+x*.04) for x in range(1260)]
        d.polygon(topo+[(1260,1800),(0,1800)],fill=cor)
    letras(d,'350 mL',1641,54,3,'#ffefce')
    return np.asarray(fundo)


@lru_cache(maxsize=1)
def tampa():
    # Anel dobrado, rebaixo, abertura e lingueta de alumínio vistos de cima.
    b,a=np.ogrid[-1:1:1000j,-1:1:1000j]
    r=np.hypot(a,b)
    brilho=168+34*np.sin(5*a+2*b)+29*np.sin(4*np.arctan2(b,a))
    brilho+=31*faixa(a,-.4,.19)+4*np.cos(320*r)
    for pos,largura,nivel in [(.98,.012,92),(.96,.008,-71),(.94,.015,-78),(.9,.02,84),
                              (.86,.015,-99),(.79,.018,52),(.76,.01,-40)]:
        brilho+=nivel*faixa(r,pos,largura)
    topo=imagem(brilho[...,None]*rgb((1.01,1.015,.99))).convert('RGBA')
    d=ImageDraw.Draw(topo)
    d.rounded_rectangle((275,485,725,823),150,outline='#777970',width=12)
    d.rounded_rectangle((289,498,711,812),145,outline='#eeeada',width=7)
    d.rounded_rectangle((351,188,657,623),135,fill='#64655f')
    d.rounded_rectangle((345,164,650,602),137,fill='#ebe9df',outline='#fefdf5',width=12)
    d.rounded_rectangle((399,201,598,404),87,fill='#949792',outline='#686962',width=10)
    d.ellipse((450,439,550,539),fill='#abaea9',outline='#fdfcf8',width=9)
    topo=topo.rotate(-19,resample=Image.Resampling.BICUBIC)
    topo.putalpha(Image.fromarray((r<=1).astype('uint8')*255))
    return topo


@lru_cache(maxsize=128)
def gota(t,bolha):
    p=t*2+5
    y,x=np.ogrid[-1.25:1.25:complex(p),-1.25:1.25:complex(p)]
    r=np.hypot(x,y)
    brilho=faixa(x,-.4,.23)*faixa(y,-.57,.17)
    reflexo=faixa(r,.79,.105)*faixa(y,.61,.35)
    borda=faixa(r,.94,.056)
    sombra=faixa(np.hypot(x-.05,y-.12),.96,.15)
    v=brilho*1.7+.85*reflexo+.64*borda*(.5-.45*y)
    escuro=.27*sombra+.22*faixa(r,.68,.39)*faixa(y,-.29,.43)
    if bolha:
        v+=.78*faixa(x,.64,.12)*faixa(y,.15,.27)+.25*faixa(r,.95,.09)
        escuro*=.5
    alpha=np.clip(v+escuro,0,1)
    c=mesclar('#244346','#fffef2',v/(v+escuro+1e-7))
    return Image.fromarray(np.dstack((c,255*alpha)).astype('uint8'))


def lata(raio,pitch,giro,azimute,semente):
    rng=np.random.default_rng(semente)
    sorte=random.Random(semente)
    # Superfície de revolução, câmera ortográfica com ângulo de elevação.
    r=320
    w,h=2*r+10,6*r
    y,x=np.ogrid[:h,:w]
    x=((x-w/2)/r).astype('f')
    y=((y-h/2)/r).astype('f')
    c=math.sqrt(1-pitch**2)
    z=np.sqrt(np.clip(1-x*x,0,1))
    perfil=[-2.25,-2.17,-2.14,-2.11,-2.01,-1.92,-1.81,1.88,1.98,2.08,2.13,2.15,2.24]
    raios=[.875,.875,.823,.824,.877,.962,1,1,.986,.91,.834,.813,.81]
    for _ in range(4):
        eixo=(y-pitch*z)/c
        rho=np.interp(eixo,perfil,raios).astype('f')
        z=np.sqrt(np.clip(rho*rho-x*x,0,1))
    alfa=np.arcsin(np.clip(x/rho,-1,1))
    u=((alfa+azimute)/np.pi+.5)*1259
    v=(eixo/4.5+.5)*1799
    tinta=rotulo()[np.clip(v,0,1799).astype(int),np.clip(u,0,1259).astype(int)].astype('f')
    luz=.47+.57*(z/rho)**.65-.09*x
    luz*=1-.16*faixa(eixo,-2.095,.039)+.08*faixa(eixo,-1.94,.076)-.21*faixa(eixo,2.085,.076)
    ref=.24*faixa(alfa,-.72,.22)+.32*faixa(alfa,-1.11,.085)+.1*faixa(alfa,.64,.23)
    ref+=.33*faixa(alfa,1.27,.06)+.34*faixa(alfa,-1.35,.05)
    corpo=mesclar(tinta*luz[...,None],'#fffef8',ref)
    prata=134+66*np.cos(alfa*4.6)+35*np.sin(alfa*10)+30*np.sin(37*alfa)
    prata+=79*faixa(eixo,-2.224,.013)-62*faixa(eixo,-2.177,.009)+69*faixa(eixo,2.176,.016)
    metal=prata[...,None]*rgb((1.04,1.025,.98))
    corpo=np.where(((eixo< -2.161)|(eixo>2.145))[...,None],metal,corpo)
    corpo+=rng.standard_normal((h,w,1),dtype=np.float32)*2.5
    img=imagem(corpo).convert('RGBA')
    # A umidade acompanha a curvatura do metal. Gotas maiores ficam nas laterais.
    for _ in range(2100):
        a=sorte.uniform(-1.49,1.49)
        t=sorte.uniform(-1.95,2.04)
        pequeno=abs(a+azimute)<1.08 and -1.17<t<.59
        tamanho=min(18,int(1+sorte.expovariate(.68 if pequeno else .31)))
        xx=int(w/2+r*math.sin(a))
        yy=int(h/2+r*(t*c+pitch*math.cos(a)))
        g=gota(tamanho,False)
        img.alpha_composite(g,(xx-g.width//2,yy-g.height//2))
    mascara=(abs(x)<=rho)&(eixo>=-2.25)&(eixo<=2.24)
    img.putalpha(Image.fromarray(mascara.astype('uint8')*255))
    topo=tampa().resize((round(r*1.75),round(1.75*r*pitch)),LANCZOS)
    img.alpha_composite(topo,((w-topo.width)//2,round(h/2-2.25*r*c-topo.height/2)))
    img=img.resize((round(w*raio/r),round(h*raio/r)),LANCZOS)
    return img.rotate(-giro,resample=Image.Resampling.BICUBIC,expand=True)


def orla(i):
    rng=np.random.default_rng(101+i)
    sorte=random.Random(113+i)
    paletas=[('#ffbd8e','#ed6858','#ffd9ae'),('#a6eddb','#16988e','#dcffed'),
             ('#ffdaaf','#ef6a49','#fff1cc')]
    claro,escuro,sol=paletas[i]
    plano=mesclar(claro,escuro,.32+.52*X/W+.23*Y/H-.1*np.sin(X/300))
    plano=mesclar(plano,sol,.68*mancha(900,320,880,620))
    onda=ruido(rng,8,5,4)
    # Faixas de luz solar e reflexos de água sobre o fundo do estúdio.
    f=X+.81*Y
    plano=mesclar(plano,'#fffae6',.28*faixa(f,730,170)+.12*faixa(f,1020,59)+
                  .15*faixa(onda,.36,.13)*faixa(Y,899,294))
    if i==0:
        plano=mesclar(plano,'#fa8269',np.clip((Y-795)/28,0,1)*.7)
        elipse=np.hypot((X-1190)/552,(Y-939)/95)
        face=mesclar('#d46958','#ffe0be',faixa(X,893,531))
        plano=np.where(((elipse<=1)|((Y>939)&(abs(X-1190)<552)))[...,None],face,plano)
        plano=mesclar(plano,mesclar('#ffe6cc','#ffb58e',(X-700)/1150),np.clip((1-elipse)*350,0,1))
        plano*=1-.28*mancha(1255,938,301,48)[...,None]-.49*mancha(1178,930,143,20)[...,None]
        objetos=[(1155,521,181,.19,0,-.035)]
    elif i==1:
        plano=mesclar(plano,'#eaffee',.24*faixa(np.hypot(X-1120,Y-710),572,13))
        objetos=[(1050,855,344,.32,24,.13)]
    else:
        radio=np.hypot(X-1010,Y-470)
        plano=mesclar(plano,mesclar('#fff3c9','#ffd494',Y/H),.85*np.clip((481-radio)*.5,0,1))
        plano=mesclar(plano,'#f5694d',np.clip((Y-891)/18,0,1)*.67)
        plano*=1-.33*mancha(996,969,468,49)[...,None]
        objetos=[(996,501,180,.11,-13,-.09)]
    img=imagem(plano).convert('RGBA')
    for k in range(2):
        if k:
            for x,y,r,p,g,a in objetos:
                produto=lata(r,p,g,a,801+i)
                img.alpha_composite(produto,(x-produto.width//2,y-produto.height//2))
        for j in range(64 if not k else 19):
            x=sorte.randint(210,1880)
            y=sorte.randint(14,1000)
            if abs(x-objetos[0][0])<295 and k:
                continue
            t=int(3+min(67,sorte.expovariate(.056 if k else .104)))
            esfera=gota(t,True)
            if j%6==0:
                margem=Image.new('RGBA',(esfera.width+32,esfera.height+32))
                margem.alpha_composite(esfera,(16,16))
                esfera=margem.filter(ImageFilter.GaussianBlur(2 if not k else 4))
                x-=16
                y-=16
            img.alpha_composite(esfera,(x-t,y-t))
    return acabamento(img,rng,1.35)


def relevo(rng,n,a):
    v=np.zeros(W,dtype='f')
    for j in range(8):
        b=n*2**j
        v+=np.interp(X[0],np.linspace(0,W,b),rng.standard_normal(b))*a*(.58**j)
    return v


def pinheiro(d,x,y,h,cor,s):
    # Tronco inclinado e galhos assimétricos, mais longos na base.
    incl=s.uniform(-.043,.043)*h
    topo=y-h
    if h<22:
        d.polygon([(x+incl,topo),(x-h*.13,y),(x+h*.13,y)],fill=cor)
        return
    d.polygon([(x+incl,topo),(x-h*.012,y),(x+h*.012,y)],fill=cor)
    a=s.uniform(.107,.184)
    comprimento=s.uniform(.69,.96)
    andares=min(91,round(h/7)+6)
    for dir in (-1,1):
        for j in range(andares):
            parte=(j+s.random())/andares*comprimento
            dy=topo+h*parte
            dx=x+(1-parte)*incl
            r=h*a*(.025+1.04*parte**.71)*s.uniform(.59,1.2)
            if h>200 and s.random()<.09:
                continue
            fim=dy+r*s.uniform(.15,.51)
            if h>252:
                # Ramos pendentes, folhagem que afina em direção às pontas.
                d.line((dx,dy,dx+dir*r,fim),fill=cor,width=max(1,int(r*.023)))
                for k in range(1,17):
                    p=k/17
                    xx=dx+dir*p*r
                    yy=dy+(fim-dy)*p
                    l=r*(1.24-p)*s.uniform(.18,.47)
                    d.polygon([(xx-dir*l*.14,yy-l*.19),(xx+dir*l*.3,yy+l*.17),
                               (xx+dir*l*.47,yy+l*.73),(xx,yy+l*.39),
                               (xx-dir*l*.18,yy+l*.93)],fill=cor)
                    d.line((xx,yy,xx+dir*l*.43,yy-l*.4),fill=cor,width=max(1,int(r*.029)))
                continue
            pontos=[(dx,dy-h*.018)]
            for k in range(1,7):
                p=k/6
                pontos.append((dx+dir*p*r,dy+(fim-dy)*p-r*s.uniform(.04,.26)))
                pontos.append((dx+dir*(p-.06)*r,dy+(fim-dy)*p))
            for k in reversed(range(1,7)):
                p=k/6
                pontos.append((dx+dir*p*r,dy+(fim-dy)*p+r*s.uniform(.02,.17)))
            pontos.append((dx,dy+r*.18+h*.033))
            d.polygon(pontos,fill=cor)


def bosque(img,linha,h,cor,sol,s):
    d=ImageDraw.Draw(img)
    x=-h*.2
    while x<W+h*.2:
        tam=h*s.uniform(.35,1.32)
        tom=rgb(cor)*s.uniform(.86,1.15)
        calor=math.exp(-((x-sol)/503)**2)
        tom+=rgb((86,43,11))*calor
        pinheiro(d,x,linha[min(W-1,max(0,int(x)))]+.14*tam,tam,tuple(tom.astype(int)),s)
        x+=max(1.05,tam*s.uniform(.04,.15))


def ceu(i,xs,ys,r,rng,nuvem):
    alto=['#213b5a','#224f68','#416578'][i]
    ceu=mesclar(alto,['#b0a5a0','#c2c8bc','#ffbc75'][i],(Y+70)/(ys+95))
    ceu=mesclar(ceu,'#f6a570',(Y-ys*.65)/244)
    ceu=mesclar(ceu,'#ffc288',mancha(xs,ys,851,247))
    nuvens=ruido(rng,5,26,5)+.43*nuvem
    iluminacao=faixa(Y,ys-44,140)
    # Uma borda iluminada realça o lado das nuvens voltado para o sol.
    borda=np.clip(nuvens-np.roll(nuvens,9,axis=0),0,1)
    cor=mesclar('#293b56','#ff9670',iluminacao*.95+.15*nuvem)
    cor=mesclar(cor,'#ffdb9e',.56*borda)
    ceu=mesclar(ceu,cor,np.clip((-nuvens-.05)*1.13,0,.73))
    d=np.hypot(X-xs,Y-ys)
    ceu=mesclar(ceu,'#ffb75b',.45*faixa(d,0,420))
    ceu=mesclar(ceu,'#ffe499',.76*faixa(d,0,r*2.16))
    ceu=mesclar(ceu,'#fff9d0',np.clip((r-d+1)/2,0,1))
    return ceu


def montanha(tela,perfil,sombra,face,neve,xs,bruma,rng):
    # Cumes quebrados, estrias das rochas e faces voltadas para a alvorada.
    linha=perfil[None,:]
    prof=Y-linha
    textura=ruido(rng,61,8,5)
    deslocamento=prof*(.43+bruma*.15)*np.sign(xs-X)+textura*8
    coluna=np.clip(X+deslocamento,0,W-1).astype(int)
    inclinacao=(np.roll(perfil,-21)-np.roll(perfil,21))/42
    sol=np.clip(.18+.4*textura+.59*inclinacao[coluna]*np.sign(xs-X)-prof*.003,0,1)
    pedra=mesclar(sombra,face,sol)
    if neve:
        neve=np.clip((neve-Y+39*textura+24*bruma)/45,0,1)*np.clip(1.15-prof/210,0,1)
        pedra=mesclar(pedra,mesclar('#8495aa','#ffdbab',sol),neve)
    pedra=mesclar(pedra,'#ffbc7d',.55*faixa(X,xs,438))
    return np.where((prof>=0)[...,None],pedra,tela)


def vale(i,rng,sorte,xs,ys,hor,r,nuvem):
    tela=ceu(i,xs,ys,r,rng,nuvem)
    picos=[
        [380,274,352,246,335,424,390,458,453,407,331,388,278,356,263],
        [301,176,287,319,294,364,416,375,431,252,284,175,247,281,176],
        [240,303,256,218,331,406,373,450,467,449,376,349,301,247,172],
    ][i]
    fundo=np.interp(X[0],np.linspace(0,W,len(picos)),picos).astype('f')+relevo(rng,47,12)
    tela=montanha(tela,fundo,'#756c87','#daa186',356,xs,nuvem,rng)
    segundo=fundo+81+relevo(rng,10,27)
    tela=montanha(tela,segundo,'#334760','#a46b66',0,xs,nuvem,rng)
    tela=mesclar(tela,'#ffc18a',faixa(Y,hor-202,103)*.38)
    ar=ruido(rng,7,31,4)
    for j,cor in enumerate(('#665e73','#4a5668','#334d5c','#254653','#183b44')):
        centro=xs+math.sin(j*4.2+i)*192
        encosta=np.abs((X[0]-centro)/W)**1.25
        base=hor-138+j*36-encosta*((406+99*i) if j%2==0 else 288)
        curva=(base+relevo(rng,8,21)+(j%2-.5)*(X[0]-W/2)*.21).astype('f')
        curva=np.minimum(curva,hor-10)
        tint=mesclar(cor,'#ef985d',faixa(X,xs,370)*(.66-.06*j))
        solido=np.where((Y>=curva)[...,None],tint,tela)
        desenho=imagem(solido)
        bosque(desenho,curva,9+5*j+j*j*2,cor,xs,sorte)
        densidade=np.clip(.49+.31*ar+.11*nuvem,0,1)
        faixa_nevoa=faixa(Y,hor-128+38*j+19*nuvem,49+3*j)
        cor_ar=mesclar('#afc0bc','#ffbf86',faixa(X,xs,577))
        tela=mesclar(np.asarray(desenho),cor_ar,faixa_nevoa*(.23+.59*densidade))
    # Pássaros ao longe, na direção da luz.
    desenho=imagem(tela)
    d=ImageDraw.Draw(desenho)
    for n in range(7):
        x=xs-328+sorte.uniform(-110,140)
        y=ys-50+sorte.uniform(-41,37)+.31*(x-xs+310)
        a=sorte.uniform(4,14)
        d.line([(x-a,y-a*.41),(x-a*.3,y-a*.3),(x,y),(x+a*.28,y-a*.48),(x+a,y-a*.72)],
               fill='#554150',width=max(1,int(a*.18)),joint='curve')
    return np.asarray(desenho,dtype='f')


def agua(tela,i,xs,ys,hor,nuvem,rng,sorte):
    t=np.maximum(0,(Y-hor)/(H-hor))
    linhas=ruido(rng,29,302,3,.38)
    reflexo=np.clip(2*hor-Y+linhas*(6+17*t),0,H-1).astype(int)
    ondulacao=np.clip(X+linhas*6,0,W-1).astype(int)
    agua=tela[reflexo,ondulacao]
    agua=mesclar(agua,'#49949a',.32+.38*t)
    agua=mesclar(agua,'#f4ab70',.75*faixa(X,xs,360+180*t))
    energia=faixa(X+linhas*55,xs,58+150*t)
    agua=mesclar(agua,'#ffecab',np.clip((linhas+.18)*energia,0,1))
    agua*=1+(.073*linhas)[...,None]
    # As duas margens convergem no vale e se abrem em primeiro plano.
    if i==0:
        meio=xs-185*t+106*np.sin(6*t)
        raio=109+660*t**1.37
    elif i==1:
        meio=xs+182*t+303*np.sin(t*8.3)
        raio=49+340*t**1.35
    else:
        meio=xs-130*t+78*np.sin(7*t)
        raio=101+938*t**1.21
    distancia=abs(X-meio)-raio+nuvem*17+linhas*4
    folhagem=ruido(rng,93,91,4)
    margem=mesclar('#182c36','#658775',.21+.21*nuvem+.14*folhagem+.17*(1-t))
    margem=mesclar(margem,'#e39957',faixa(distancia,11,21)*.44)
    rio=mesclar(agua,margem,(distancia+4)/6)
    resultado=imagem(np.where((Y>=hor)[...,None],rio,tela))
    d=ImageDraw.Draw(resultado)
    # A floresta se abre sobre as duas margens. Árvores distantes são mais
    # claras por conta do vapor suspenso no vale.
    y=hor
    while y<H+90:
        j=min(y,H-1)
        escala=.072+float(t[j,0])**1.6
        altura=escala*(154 if i==1 else 191)
        x=-21.
        while x<W+30:
            x+=max(1.9,altura*sorte.uniform(.056,.21))
            if abs(x-meio[j,0])<raio[j,0]+40:
                continue
            tam=altura*sorte.uniform(.29,1.22)
            tom=rgb('#112830')*sorte.uniform(.76,1.29)
            tom+=rgb((24,24,16))*(1-escala)
            tom+=rgb((55,29,13))*math.exp(-((x-xs)/600)**2)*(.8-.53*escala)
            pinheiro(d,x,y+tam*.14,tam,tuple(tom.astype(int)),sorte)
        y+=max(5,round(altura*.35))
    for y in range(hor,H+2,2):
        j=min(y,H-1)
        for lado in (-1,1):
            x=meio[j,0]+(raio[j,0]+sorte.uniform(3,130))*lado
            escala=(.12+float(t[j,0])**1.28)
            tam=sorte.uniform(75,265)*escala*(.58 if i==1 else .99)
            if x<-tam or x>W+tam:
                continue
            tom=rgb('#112e36')*sorte.uniform(.8,1.46)
            tom+=rgb((79,59,38))*math.exp(-((x-xs)/512)**2)*(1-.5*escala)
            pinheiro(d,x,y,tam,tuple(tom.astype(int)),sorte)
    return np.asarray(resultado,dtype='f')


def mata(i):
    rng=np.random.default_rng(1392+49*i)
    sorte=random.Random(309+i)
    xs,ys,hor,r=[(1090,323,702,58),(765,268,576,44),(1210,348,680,84)][i]
    nuvem=ruido(rng,10,9)
    tela=vale(i,rng,sorte,xs,ys,hor,r,nuvem)
    tela=agua(tela,i,xs,ys,hor,nuvem,rng,sorte)
    tela=mesclar(tela,'#ffc07e',.33*mancha(xs,hor,598,102))
    tela=mesclar(tela,'#d7d8be',.28*faixa(Y,hor+23*nuvem,36))
    # Feixes de luz recortados pela névoa e pela copa da floresta.
    phi=np.arctan2(Y-ys,X-xs)
    raios=.35*np.sin(16*phi)+.21*np.sin(34*phi)+.11*np.sin(147*phi)
    distancia=np.hypot(X-xs,Y-ys)
    feixes=np.clip(raios+.3,0,1)*faixa(distancia,447,439)*np.clip((Y-ys)/267,0,1)
    tela=mesclar(tela,'#ffcd79',feixes*(.16 if i<2 else .37))
    tela=mesclar(tela,'#ffb666',.25*faixa(distancia,153,213))
    img=imagem(tela)
    d=ImageDraw.Draw(img)
    for lado in (-1,1):
        for j in range(20):
            margem=sorte.uniform(-62,[320,405,374][i])
            x=margem if lado<0 else W-margem
            h=sorte.uniform(193,603)*(1-margem/691)
            h*=([1.21,.8,1.87][i] if lado<0 else [.92,1.29,1.54][i])
            cor=sorte.choice(['#102933','#0e222e','#10232c','#101f2b'])
            pinheiro(d,x,H+59,h,cor,sorte)
    if i==2:
        for x,y,h in [(72,1143,1360),(338,1180,1086),(1836,1133,1320)]:
            pinheiro(d,x,y,h,'#091f29',sorte)
    tela=np.asarray(img,dtype='f')
    tela*=1-(.23*((X-W/2)/(W/2))**2+.23*(Y/H)**4)[...,None]
    return acabamento(imagem(tela),rng,1.9)


def gerar(destino):
    destino=Path(destino)
    destino.mkdir(exist_ok=True,parents=True)
    for desenho in (orla,mata):
        for i in range(3):
            path=destino/f'{desenho.__name__}{i+1}.jpg'
            desenho(i).save(path,quality=96,subsampling=0,optimize=True)
            print(path.name,flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('destino',type=Path)
    gerar(cli.parse_args().destino)
