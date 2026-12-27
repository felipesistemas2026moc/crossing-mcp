"""Montagem não destrutiva de movimento e aplicação de COCO18 aos dois desenhos nativos."""
from math import atan2, cos, sin, hypot
import numpy as np
import cv2 as cv
from PIL import Image, ImageDraw
from pydantic import Field

import filme as f
import fotografia as foto
from acao import deslocar, elo, sat, juntar
from arena import Arena
import corpo_acao, vesper
import cinetica


class Trecho(f.Dados):
    poses:f.Arquivo
    inicio:float=Field(default=0,ge=0,lt=120)
    fim:float|None=Field(default=None,gt=0,le=120)
    velocidade:float=Field(default=1,ge=.25,le=4)
    reverso:bool=False
    espelhar:bool=False
    trocar_atores:bool=False
    fusao:float=Field(default=0,ge=0,le=2,description='Segundos de sobreposição com o trecho anterior.')


def ler(arquivo):
    import bloqueio
    w,h,fps,frames=bloqueio._carregar(arquivo)
    if any(len(x)!=len(frames[0]) for x in frames):
        raise ValueError('Mantenha os mesmos atores em cada quadro e use [0,0,0] nos pontos ausentes.')
    return w,h,fps,np.asarray(frames,np.float64)


def gravar(dados,fps,w,h):
    import captura
    return captura._salvar(dados,fps,w,h,[])


def guia_duelo(golpes=None,fps=24,hitstop=3):
    from duelo import ator, CONTATOS
    f.Cena(fonte='@duelo',duracao=9,elenco=('hana','vesper'),golpes_duelo=golpes).arquivo()
    if not 1<=fps<=60:raise ValueError('Escolha de 1 a 60 fps.')
    cfg=f.DirecaoAcao(hitstop=hitstop)
    dados=[]
    for n in range(9*fps):
        t=foto.relogio(n/fps,golpes,cfg)
        atores=[]
        for lado in (1,-1):
            p=ator(t,lado,0,(0,1.,0.))
            cab=p['cabeca']
            nariz=deslocar(cab,.069,.013)
            pontos=[nariz,p['peito']]
            for l in ('','2'):
                pontos.extend(p[parte+l] for parte in ('ombro','cotovelo','mao'))
            for l in ('','2'):
                pontos.extend([deslocar(p['quadril'],-.034 if not l else .034,0),p['joelho'+l],p['tornozelo'+l]])
            pontos.extend(deslocar(cab,x,y) for x,y in ((.035,0),(.064,-.004),(-.025,.012),(-.004,.012)))
            atores.append([[.5+lado*x/6.4,.886+y/3.6,1.] for x,y in pontos])
        dados.append(atores)
    r=gravar(np.asarray(dados),fps,1920,1080)
    r.update(contatos=list(golpes or CONTATOS),origem='Coreografia nativa. Câmera geral sem cortes. Os pontos faciais e do quadril são aproximações.')
    return r


def interpolar(a,b,k):
    # Não desenhar um trajeto até a origem da tela quando a detecção é perdida.
    v=a*(1-k)+b*k
    ok=(a[...,2]>0)&(b[...,2]>0)
    return np.where(ok[...,None],v,np.where(np.asarray(k)<.5,a,b))


def amostrar(a,b,va,vb,k):
    """Curva cúbica sem ultrapassar os pontos de entrada, inclusive nos extremos."""
    v=interpolar(a,b,k)
    ok=(a[...,2:3]>.1)&(b[...,2:3]>.1)
    delta=b[...,:2]-a[...,:2]
    xy=a[...,:2]+delta*k*k*(3-2*k)+k*(1-k)*((1-k)*va-k*vb)
    v[...,:2]=np.where(ok,xy,v[...,:2])
    return v


def montar(trechos,fps):
    if not 1<=len(trechos)<=32 or not 1<=fps<=60:
        raise ValueError('Use até 32 trechos e de 1 a 60 fps.')
    conjunto=None
    for corte in trechos:
        w,h,taxa,frames=ler(corte.poses)
        if conjunto is None:largura,altura=w,h
        elif (w*altura!=largura*h or frames.shape[1]!=conjunto.shape[1]):
            raise ValueError('Combine apenas a mesma proporção de tela e número de atores.')
        fim=corte.fim if corte.fim is not None else len(frames)/taxa
        if fim>len(frames)/taxa+1e-6 or corte.inicio>=fim:raise ValueError('Recorte fora das poses.')
        n=round((fim-corte.inicio)*fps/corte.velocidade)
        fusao=round(corte.fusao*fps)
        if n<1 or n>1800 or fusao>=n or (fusao and (conjunto is None or fusao>=len(conjunto))):
            raise ValueError('Duração ou sobreposição de movimento inválida.')
        indices=corte.inicio*taxa+np.arange(n)*taxa*corte.velocidade/fps
        indices=np.minimum(len(frames)-1,indices)
        a=indices.astype(int)
        va=cinetica.tangentes(frames)
        b=np.minimum(a+1,len(frames)-1)
        parte=amostrar(frames[a],frames[b],va[a],va[b],(indices-a)[:,None,None,None])
        if corte.reverso:parte=parte[::-1]
        if corte.trocar_atores:parte=parte[:,::-1]
        if corte.espelhar:
            parte=parte[:,:,[0,1,5,6,7,2,3,4,11,12,13,8,9,10,15,14,17,16]].copy()
            parte[...,0]=np.where(parte[...,2]>0,1-parte[...,0],0)
        if fusao:
            k=np.arange(1,fusao+1)[:,None,None,None]/(fusao+1)
            conjunto[-fusao:]=interpolar(conjunto[-fusao:],parte[:fusao],k*k*(3-2*k))
        conjunto=parte.copy() if conjunto is None else np.concatenate((conjunto,parte[fusao:]))
        if len(conjunto)>min(1800,120*fps):raise ValueError('Limite de 1.800 quadros e 120 segundos.')
    return gravar(conjunto,fps,largura,altura)


def centro(a,b):
    if a[2]<=0:return b
    if b[2]<=0:return a
    return .5*(a+b)


def preparar(pontos):
    """Âncoras do tronco e escala aparente, sem usar caixas de mãos ou pés."""
    pescoco=pontos[1] if pontos[1,2]>.05 else centro(pontos[2],pontos[5])
    quadril=centro(pontos[8],pontos[11])
    if min(pescoco[2],quadril[2])<.05:return None
    dx,dy=pescoco[:2]-quadril[:2]
    if hypot(dx,dy)<3:return None
    return pescoco[:2],quadril[:2],hypot(dx,dy)/.262


def ajustar(pontos,escala,espelho):
    ancoras=preparar(pontos)
    if ancoras is None:return None
    peito,q,medida=ancoras
    s=min(escala*1.25,max(escala*.76,medida))
    ang=atan2(peito[0]-q[0],q[1]-peito[1])
    cab=deslocar(peito,.12*s*sin(ang)+.02*s,-.14*s*cos(ang))
    if pontos[0,2]>.15:
        alvo=deslocar(pontos[0,:2],-.069*s,-.013*s)
        if .055*s<hypot(*(np.array(alvo)-peito))<.24*s:cab=juntar(cab,alvo,.77)
    p=dict(peito=tuple(peito),quadril=tuple(q),s=s,angulo=ang,cabeca=cab,rosto=.31*sin(ang))
    for l,suf in enumerate(('','2')):
        j=(l+int(espelho))%2
        om,cot,mao=pontos[2+j*3:5+j*3]
        _,jo,pe=pontos[8+j*3:11+j*3]
        ombro=deslocar(peito,(-.033 if l==0 else .033)*s,.024*s)
        if om[2]>.15 and hypot(*(om[:2]-peito))<.17*s:ombro=juntar(ombro,om,.6)
        def resolver(base,meio,fim,raio,sinal,repouso):
            destino=fim[:2] if fim[2]>.1 else deslocar(base,s*repouso[0],s*repouso[1])
            if hypot(destino[0]-base[0],destino[1]-base[1])<s*.026:
                destino=deslocar(base,.026*s,.012*s)
            # Uma perna estendida pode chegar poucos pixels além do alcance
            # devido à captura. Compense até 4% em vez de soltar a bota.
            r=raio*s
            if raio>.2 and fim[2]>.1:
                r=max(r,min(r*1.04,hypot(*(destino-np.asarray(base)))*.501))
            a,extremo=elo(base,destino,r,sinal)
            if meio[2]<=.1:return a,extremo
            b,_=elo(base,destino,r,-sinal)
            eixo=np.subtract(b,a)
            u=np.dot(meio[:2]-a,eixo)/max(1.e-5,np.dot(eixo,eixo))
            # Perto de uma extensão frontal, use o encurtamento aparente
            # observado para passar entre as duas dobras sem virar de lado.
            mistura=cinetica.suave((u-.10)/.80)*cinetica.suave((meio[2]-.10)/.18)
            centro=juntar(a,b,float(mistura))
            proximidade=1-cinetica.suave((hypot(*(np.subtract(base,extremo)))/s-.05)/.09)
            if proximidade and .35*r<hypot(*(meio[:2]-base))<1.31*r:
                centro=juntar(centro,meio,float(proximidade))
            return centro,extremo
        p['ombro'+suf]=ombro
        p['cotovelo'+suf],p['mao'+suf]=resolver(ombro,cot,mao,.154,-1,(.11,.24))
        p['joelho'+suf],tor=resolver(q,jo,pe,.24,1,(.12-.23*l,.45))
        p['tornozelo'+suf]=tor
        ang_pe=.46*sat((q[1]+.39*s-tor[1])/(.27*s))
        p['ponta'+suf]=deslocar(tor,(.104*cos(ang_pe)-.033*sin(ang_pe))*s,
                                    (.104*sin(ang_pe)+.033*cos(ang_pe))*s)
    return p


def esqueleto(pts,w,h):
    """Guia de pose RGB sobre preto na ordem COCO18."""
    liga=((1,2),(1,5),(2,3),(3,4),(5,6),(6,7),(1,8),(8,9),(9,10),
          (1,11),(11,12),(12,13),(1,0),(0,14),(14,16),(0,15),(15,17))
    cores=cv.cvtColor(np.uint8([[[k*10,255,255] for k in range(18)]]),cv.COLOR_HSV2RGB)[0]
    tela=np.zeros((h,w,3),np.uint8)
    r=max(2,round(h*.007))
    for pessoa in pts:
        xy=np.rint(pessoa[:,:2]).astype(np.int32)
        for k,(a,b) in enumerate(liga):
            if min(pessoa[a,2],pessoa[b,2])<.05:continue
            cv.line(tela,tuple(xy[a]),tuple(xy[b]),tuple(int(v*.64) for v in cores[k]),2*r,cv.LINE_AA)
        for k,p in enumerate(xy):
            if pessoa[k,2]>.05:cv.circle(tela,tuple(p),r,tuple(map(int,cores[k])),-1,cv.LINE_AA)
    return tela


class Movimento:
    def __init__(self,w,h,c):
        self.c,self.w,self.h=c,w,h
        largura,altura,self.fps,frames=ler(c.poses)
        fator=min(w/largura,h/altura)
        frames[...,:2]*=(largura*fator,altura*fator)
        frames[...,:2]+=((w-largura*fator)*.5,(h-altura*fator)*.5)
        self.escala=[]
        self.movimentos=[]
        self.pisos=[]
        self.cortes=[]
        self.velocidades=np.zeros_like(frames[...,:2])
        for i,ator in enumerate(frames.transpose(1,0,2,3)):
            amostras=[v[2] for a in ator if (v:=preparar(a)) is not None]
            escala=min(h*1.7,float(np.median(amostras))) if amostras else 0.
            self.escala.append(escala)
            corrigido,mov,piso,cortes=cinetica.tratar(ator,escala,self.fps)
            frames[:,i]=corrigido
            self.velocidades[:,i]=cinetica.tangentes(corrigido,cortes)
            self.movimentos.append(mov)
            self.pisos.append(piso)
            self.cortes.append(cortes)
        if not any(self.escala) and not (c.direcao_acao and c.direcao_acao.passe=='esqueleto'):raise ValueError('Sem pescoço e quadril rastreáveis. Confira os dados de captura.')
        from elenco2d import carregar
        self.artes=carregar(c)
        if self.artes and not all(self.escala):
            raise ValueError('ELENCO_POSE: falta movimento rastreável de um personagem.')
        self.frames=frames
        self.arena=Arena(w,h,c.semente,f.recurso(c.fundo_duelo,f.FOTOS) if c.fundo_duelo else None)

        self.arena.integral=c.fundo_integral
        self.vida=None
        if getattr(c,'ambiente_anime',None):
            from vida_anime import Ambiente
            self.vida=Ambiente(c.ambiente_anime,w,h,c.semente)

    def quadro(self,t):
        w,h=self.w,self.h
        config=self.c.direcao_acao
        passe=config.passe if config else 'final'
        x=max(0.,min(t*self.fps,len(self.frames)-1))
        a=int(x)
        b=min(a+1,len(self.frames)-1)
        k=x-a
        pts=amostrar(self.frames[a],self.frames[b],self.velocidades[a],self.velocidades[b],k)
        for i,cortes in enumerate(self.cortes):
            if cortes[b]:pts[i]=self.frames[a,i]
        def posicao(ch):
            k=1 if 'vesper' in ch.alvo and len(pts)>1 else 0
            ref=pts[k,0 if ch.alvo.startswith('olhar') else 1]
            centro=ref[:2] if ch.alvo not in ('geral','contato') and ref[2]>.05 else (w*.5,h*.5)
            z=ch.escala*(2.25 if ch.alvo.startswith('olhar') else 1.)
            return z,w*(.5+ch.x)-z*centro[0],h*(.5+ch.y)-z*centro[1],ch.giro,ch.inclinacao
        z,dx,dy,g,inclinacao=foto.chaves(config.tomadas,t,posicao) if config and config.tomadas else (1,0,0,0,0)
        pts[...,:2]=pts[...,:2]*z+(dx,dy)
        if passe=='esqueleto':
            return foto.compor(esqueleto(pts,w,h),None,config,0,0,g,False)
        img=foto.criar_fundo(self.arena,t,((w*.5*(1-z)-dx)/(.68*h*z),h*.68*z,h*.89*z+dy,g,inclinacao),0,config)
        if self.vida and passe in ('final','fundo'):
            surface=np.array(img)
            self.vida.fundo(surface,t)
            img=Image.fromarray(surface)
        for i,ator in enumerate(pts):
            nome=('hana','vesper')[i] if self.c.elenco is None else self.c.elenco[i]
            if not self.escala[i] or passe not in ('final','atores','mascara',nome):continue
            espelho=i==1
            if espelho:
                ator=ator.copy()
                ator[:,0]=w-1-ator[:,0]
            p=ajustar(ator,self.escala[i]*z,espelho)
            if not p:continue
            if self.artes and self.artes[i].rig:
                # A projeção frontal dos membros pode encurtar durante uma rotação.
                # Usar o cotovelo observado evita a inversão da dobra da IK.
                p['s']=self.escala[i]*z
                p['projetada']=True
                for lado,suf in enumerate(('','2')):
                    a0=3*((lado+int(espelho))%2)
                    for chave,indice in [('cotovelo',3),('mao',4),('joelho',9),('tornozelo',10)]:
                        amostra=ator[indice+a0]
                        if amostra[2]>.14:p[chave+suf]=tuple(amostra[:2])
            movimento=self.movimentos[i]
            atraso=movimento[a].copy() if self.cortes[i][b] else movimento[a]*(1-k)+movimento[b]*k
            if espelho:atraso[::2]*=-1
            p['inercia']=tuple(atraso)
            if espelho:img=img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if passe=='final':
                d=ImageDraw.Draw(img,'RGBA')
                piso=self.pisos[i]
                base=piso*z+dy if piso is not None else max(p['tornozelo'][1],p['tornozelo2'][1])
                cinetica.sombra(d,p,base+.051*p['s'])
            desenho=corpo_acao if nome=='hana' else vesper
            vento=.23+.59*min(1.,hypot(*atraso[2:4]))
            if self.artes:
                self.artes[i].desenhar(img,p,t,passe)
            else:
                desenho.desenhar(img,p,t,vento,sat(self.c.intensidade*.6))
            if espelho:img=img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        rgb=np.asarray(img)
        if self.vida and passe=='final':
            rgb=rgb.copy()
            self.vida.frente(rgb,t)
        return foto.compor(rgb,np.zeros((h,w,3),np.uint8),config,0.,0.,g,False)
