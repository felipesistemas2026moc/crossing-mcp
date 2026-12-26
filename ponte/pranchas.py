"""Planos de animação desenhada e continuidade entre revisões."""
from typing import Literal
from math import sin
import cv2 as cv
import numpy as np
from PIL import Image,ImageOps

import filme as f


def carregar(arquivo,alpha=True):
    with Image.open(f.recurso(arquivo,f.FOTOS),formats=('JPEG','PNG','WEBP')) as img:
        if img.width*img.height>20000000 or max(img.size)>8192 or getattr(img,'n_frames',1)!=1:
            raise ValueError('Use um desenho estático de até 20 megapixels e 8192 por lado.')
        a=np.array(ImageOps.exif_transpose(img).convert('RGBA' if alpha else 'RGB'))
    if alpha and (np.count_nonzero(a[:,:,3]<20)<.012*a.shape[0]*a.shape[1]):
        raise ValueError('Para este modo, separe o personagem em PNG com transparência real e envie o cenário em fundo.')
    return a


def separar(a,nx,ny):
    """Reatribui pontas de pés e cabelos que atravessam a grade ao mesmo desenho."""
    h,w=a.shape[:2]
    if min(h/ny,w/nx)<28:raise ValueError('Células abaixo de 28 pixels.')
    n,labels,stats,centros=cv.connectedComponentsWithStats((a[:,:,3]>42).astype('uint8'),8)
    if n>40000:raise ValueError('Transparência muito fragmentada.')
    ids=(np.minimum(ny-1,(centros[:,1]*ny/h).astype(int))*nx+np.minimum(nx-1,(centros[:,0]*nx/w).astype(int)))
    ids[0]=-1
    ids[stats[:,4]<max(4,int(w*h/nx/ny*.00006))]=-1
    partes=[]
    for i in range(nx*ny):
        presentes=np.flatnonzero(ids==i)
        if not len(presentes):partes.append(None);continue
        minx,miny=stats[presentes,:2].min(axis=0)
        maxx,maxy=(stats[presentes,:2]+stats[presentes,2:4]).max(axis=0)
        if maxx-minx>w/nx*1.42 or maxy-miny>h/ny*1.38:
            raise ValueError('Há poses encostadas. Separe os desenhos com uma margem transparente.')
        area=np.s_[miny:maxy,minx:maxx]
        rec=a[area].copy()
        rec[:,:,3]*=(ids[labels[area]]==i)
        if not rec.size or min(rec.shape[:2])<6:partes.append(None);continue
        partes.append((rec,int(minx)-int(i%nx*w/nx),int(miny)-int(i//nx*h/ny)))
    return partes


def verificar_grade(im,config):
    nx,ny=config.grade
    partes=separar(im,nx,ny)
    ordem=config.ordem or list(range(1,nx*ny+1))
    if any(partes[k-1] is None for k in ordem):
        raise ValueError('Célula vazia ou poses unidas. Confira grade e ordem.')
    h,w=im.shape[:2]
    poses=[partes[k-1] for k in ordem]
    altura=float(np.percentile([p[0].shape[0] for p in poses],90))
    notas=[]
    if min(p[0].shape[0] for p in poses)<altura*.68:
        notas.append('Variação forte de altura. Confira a escala e as poses de agachamento.')
    if any((p[0].shape[0]>h/ny*1.1 or p[0].shape[1]>w/nx*1.1) for p in poses):
        notas.append('Uma pose atravessa a grade. Verifique se a silhueta está inteira.')
    mini=[cv.resize(p[0][:,:,3],(48,48),interpolation=cv.INTER_AREA) for p in poses]
    repetidos=[k+1 for k in range(1,len(mini)) if cv.absdiff(mini[k-1],mini[k]).mean()<1.2]
    if repetidos:notas.append('Confira possíveis repetições de silhueta nas posições '+str(repetidos[:10]))
    return poses,altura,notas


def sobre(rgb,a,x,y):
    h,w=rgb.shape[:2]
    xx,yy=max(0,x),max(0,y)
    parte=rgb[yy:min(h,y+a.shape[0]),xx:min(w,x+a.shape[1])]
    if not parte.size or x+a.shape[1]<=0 or y+a.shape[0]<=0:return
    rec=a[yy-y:yy-y+parte.shape[0],xx-x:xx-x+parte.shape[1]]
    m=rec[:,:,3].astype(np.float32)*(1/255.)
    cv.blendLinear(parte,np.ascontiguousarray(rec[:,:,:3]),1-m,m,dst=parte)


class Palco:
    def __init__(self,w,h,c):
        self.w,self.h,self.d=w,h,c.desenho
        d=self.d
        a=carregar(d.imagem)
        self.bg=None
        self.avisos=[]
        self.rig=None
        if d.grade==(1,1):
            from esqueleto import Marionete
            self.rig=Marionete(a,d)
            self.metodo='esqueleto articulado e restrições de contato'
            self.avisos.extend(self.rig.avisos)
        else:
            self.poses,self.hbase,self.avisos=verificar_grade(a,d)
            # Não forçar âncoras dos pés durante os quadros de voo.
            self.anchores=[]
            for rec,_,_ in self.poses:
                ht,wd=rec.shape[:2]
                cor=np.nonzero(rec[int(.38*ht):int(.53*ht),:,3]>100)[1]
                self.anchores.append(((np.median(cor)+.5-wd*.5) if cor.size else 0.)/self.hbase)
            v=np.array(self.anchores)
            vp=np.roll(v,1);vn=np.roll(v,-1)
            if not d.ciclo:vp[0]=v[0];vn[-1]=v[-1]
            self.anchores=.26*vp+.48*v+.26*vn
            self.cel=(a.shape[1]/d.grade[0],a.shape[0]/d.grade[1])
            for rec,_,_ in self.poses:
                z=h*d.altura/self.hbase
                if min(rec.shape[:2])*z<1 or np.prod(rec.shape[:2])*z*z>18000000 or max(rec.shape[:2])*z>9600:
                    raise ValueError('Confira a escala ou o recorte do personagem. A área ampliada excede os limites do desenho.')
            self.metodo='poses desenhadas e câmera em perspectiva'
        if d.fundo:
            bg=carregar(d.fundo,False)
            z=max(w*1.11/bg.shape[1],h*1.024/bg.shape[0])
            if bg.shape[1]*bg.shape[0]*z*z>18000000:
                # Cortar o excesso antes de redimensionar panoramas muito largos.
                bw,bh=round(w*1.5/z),round(h/z)
                x=max(0,(bg.shape[1]-bw)//2);y=max(0,(bg.shape[0]-bh)//2)
                bg=bg[y:y+bh,x:x+bw]
            self.bg=cv.resize(bg,None,fx=z,fy=z,interpolation=cv.INTER_AREA if z<1 else cv.INTER_CUBIC)
        else:
            self.bg=self.horizonte(c.semente)
        rng=np.random.default_rng(c.semente)
        self.particulas=rng.random((110,4))
        self.preparadas={}

    def horizonte(self,semente):
        h,w=self.h,self.w
        y=np.linspace(0,1,h)[:,None,None]
        m=np.uint8((1-y)*np.array([11,22,51])+y*np.array([199,90,84]))
        a=np.repeat(m,round(w*1.3),axis=1)
        rng=np.random.default_rng(semente)
        for camada in range(3):
            cor=[(76,60,91),(46,42,68),(24,26,48)][camada]
            x=0
            while x<a.shape[1]:
                largura=int(rng.uniform(.045,.22)*h)+1
                topo=int(h*rng.uniform(.32+camada*.14,.65+camada*.09))
                cv.rectangle(a,(x,topo),(x+largura,h),cor,-1)
                for v in range(topo+6,h,max(5,h//40)):
                    if rng.random()<.25:cv.line(a,(x+3,v),(x+largura//2,v),(192,137,118),1)
                x+=largura
        return a

    def cenario(self,t,u,piso,mov):
        w,h=self.w,self.h
        bg=self.bg
        x=round((bg.shape[1]-w)*(.5+(.46 if mov>=0 else -.46)*sin((u-.5)*2.5)*min(1,abs(mov))))
        y=round((bg.shape[0]-h)*.45+.006*h*sin(t*3.8))
        # Só a câmera atravessa o cenário. A perspectiva do piso usa vértices em três profundidades.
        img=cv.warpAffine(bg,np.float32([[1,0,-x],[0,1,-y]]),(w,h),flags=cv.INTER_NEAREST,borderMode=cv.BORDER_REPLICATE)
        if self.d.trajeto=='fixo':return img
        def proj(x,z):
            return (int(.5*w+h*x/z),int(piso-.195*h+.195*h/z))
        for z0,z1,cor in ((1.9,1.5,(33,33,50)),(1.5,1.23,(70,63,81)),(1.23,.56,(43,43,65)),(.56,.32,(19,24,42))):
            ll=w/h+2
            cv.fillConvexPoly(img,np.int32([proj(-ll,z0),proj(ll,z0),proj(ll,z1),proj(-ll,z1)]),cor)
            cv.line(img,proj(-ll,z0),proj(ll,z0),(148,108,108),max(1,h//270),cv.LINE_AA)
        for n in range(-11,12):
            xx=n*.79-(t*mov*.79)%.79
            cv.line(img,proj(xx,1.5),proj(xx,.55),(31,32,49),max(1,h//400),cv.LINE_AA)
            cv.line(img,proj(xx,.59),proj(xx+.35,.59),(226,158,104),max(1,h//125),cv.LINE_AA)
            x,y=proj(xx,1.72)
            cv.line(img,(x,y),(x,y-round(.1*h)),(26,28,45),max(2,h//80),cv.LINE_AA)
            cv.circle(img,(x,y-round(.1*h)),max(1,h//250),(255,192,123),-1,cv.LINE_AA)
        nivel=proj(0,1.72)[1]-round(.086*h)
        cv.line(img,(0,nivel),(w,nivel),(23,25,40),max(2,h//155))
        return img

    def quadro(self,t,u):
        w,h=self.w,self.h
        d=self.d
        lado=-1 if d.espelhar else 1
        mov=lado*d.vento*(2.75 if d.trajeto!='fixo' else 0.)
        x=.5
        if d.trajeto=='cruzar':x+=lado*(u-.5)*.84
        if d.trajeto in ('seguir','salto'):x+=lado*(-.07+.10*u+.013*sin(t*2.3))
        x=round(w*x)
        piso=round(h*d.chao)
        # Arco balístico com velocidade vertical nula no ápice.
        fase=(u-.5)/.30
        salto=.26*max(0.,1-fase*fase) if d.trajeto=='salto' else 0.
        y=piso-round(salto*h)
        img=self.cenario(t,u,piso,mov)
        if d.trajeto!='fixo':
            cv.ellipse(img,(x,piso), (max(1,round(h*d.altura*(.29-.43*salto))),max(1,round(h*.014))),0,0,360,(19,22,36),-1,cv.LINE_AA)
        if self.rig:
            self.rig.desenhar(img,t,x,y,h*d.altura,lado)
        else:
            ind=int(t*d.ritmo+1e-6)
            k=ind%len(self.poses) if d.ciclo else min(ind,len(self.poses)-1)
            rec,left,top=self.poses[k]
            z=h*d.altura/self.hbase
            if k not in self.preparadas:
                out=cv.resize(rec,None,fx=z,fy=z,interpolation=cv.INTER_AREA if z<1 else cv.INTER_CUBIC)
                if d.espelhar:out=cv.flip(out,1)
                if sum(a.nbytes for a in self.preparadas.values())>64*1024**2:self.preparadas.clear()
                self.preparadas[k]=out
            out=self.preparadas[k]
            ax,ay=out.shape[1]*.5,out.shape[0]
            if d.ancora=='original':
                ax=(self.cel[0]/2-left)*z
                if d.espelhar:ax=out.shape[1]-ax
                ay=(self.cel[1]-top)*z
            if d.ancora=='centro':
                ay=.82*self.hbase*z+.18*out.shape[0]
                # Recentrar o tronco, sem anular o arco de voo ou o apoio dos pés.
                ax+=lado*.85*self.anchores[k]*d.altura*h
            sobre(img,out,round(x-ax),round(y-ay))
        # Luminárias e pilares passam à frente em outra profundidade.
        if d.trajeto in ('seguir','cruzar','salto') and abs(mov)>.1:
            z=.52
            px=int(w*.5+h/z*(2.8-(t*mov+1.4)%5.6))
            if -h*.25<px<w+h*.25:
                for l,cor in ((.074,(26,24,42)),(.049,(39,37,53)),(.033,(22,23,35))):
                    cv.line(img,(px,0),(px,h),cor,max(1,int(h*l)),cv.LINE_AA)
                cv.line(img,(px-int(.031*h),0),(px-int(.031*h),h),(172,89,71),max(1,h//330))
                cv.line(img,(px,int(.46*h)),(px,int(.56*h)),(254,174,78),max(1,h//105))
        if d.atmosfera!='limpa':
            chuva=d.atmosfera=='chuva'
            for a,b,z,j in self.particulas:
                px=int(w*((a-(.05+j*.18)*t*mov)%1))
                py=int(h*((b+(.85+j if chuva else -.125*j)*t)%1))
                tamanho=round((.016 if chuva else .004)*h*(.6+z))
                cor=(141,161,186) if chuva else (244,round(145+88*z),105)
                cv.line(img,(px,py),(px+round(tamanho*mov*.55),py+(-tamanho if chuva else tamanho//3)),cor,1+int(j>.94),cv.LINE_AA)
        return img


def animar_imagem(desenho:f.Desenho,nome:str='Animação',duracao:float=4.,resolucao:f.Resolucao='hd',
                   formato:f.Formato='horizontal',fps:Literal[24,25,30,50,60]=60,renderizar:bool=False)->dict:
    """Anime PNG transparente. Corpo inteiro em A com juntas COCO18 ou DWPose e guia opcional. Para poses desenhadas use grade=[colunas,linhas], ordem a partir de 1 e ritmo em desenhos/s. Cria projeto editável."""
    import tarefas
    c=f.Cena(fonte='@desenho',desenho=desenho,duracao=duracao)
    palco=Palco(320,180,c)
    if palco.rig:
        # Conservar os pontos conferidos. Novas prévias e renderizações não repetem a inferência.
        c.desenho.juntas=palco.rig.juntas
    r=f.salvar(f.Filme(nome=nome,cenas=[c],fps=fps,resolucao=resolucao,formato=formato,fade=0))
    r.update(metodo=palco.metodo,avisos=palco.avisos)
    if palco.rig:r['juntas']=palco.rig.juntas
    if renderizar:r['exportacao']=tarefas.iniciar('render',dict(projeto=r['projeto'],reutilizar=False))
    return r


def revisar_continuidade(projeto:f.Id,corrigir:bool=False,referencia:f.Id|None=None)->dict:
    """Localize trocas de desenho, paleta e escala de um mesmo ator e falhas de cadência entre cenas. Só corrige divergências explícitas em nova revisão."""
    filme,_=f.abrir(projeto)
    return continuidade(filme,projeto,corrigir,referencia)


def continuidade(filme,projeto=None,corrigir=False,referencia=None):
    modelos={};alertas=[];ajustes=[];anterior=None
    fichas={}
    desenhos={}
    if referencia:
        anterior_filme,_=f.abrir(referencia)
        for cena in anterior_filme.cenas:
            for a in cena.personagens or []:fichas.setdefault(a.nome,a)
            if cena.plano:
                for a in cena.plano.camadas:
                    if a.papel=='ator':desenhos.setdefault(a.nome,a)
            if cena.anime:
                for ator in cena.anime.atores:modelos.setdefault(ator.nome,ator)
    for i,c in enumerate(filme.cenas,1):
        if c.plano:
            for a in c.plano.camadas:
                if a.papel!='ator':continue
                base=desenhos.setdefault(a.nome,a)
                if a.sha256!=base.sha256:
                    alertas.append(dict(cena=i,ator=a.nome,campo='arte',aviso='Nova arte ou vista. Confira a identidade.'))
                frames=[round((p.segundo+a.atraso-c.inicio)*filme.fps/c.velocidade) for p in a.poses]
                if len(frames)!=len(set(frames)):
                    alertas.append(dict(cena=i,ator=a.nome,campo='poses',aviso='Mais de uma pose no mesmo quadro de saída.'))
        for a in c.personagens or []:
            primeira=fichas.setdefault(a.nome,a)
            for campo in ('sha256','grade','escala','juntas'):
                if getattr(primeira,campo)!=getattr(a,campo):
                    alertas.append(dict(cena=i,ator=a.nome,campo=campo,aviso='Mudança de arte ou proporções. Revise o corte.'))
            if a.grade!=(1,1) and a.ritmo*c.velocidade>filme.fps and not a.poses and a.sequencia=='ciclo':
                alertas.append(dict(cena=i,ator=a.nome,campo='ritmo'))
        if c.fonte=='@anime' and c.anime:
            for a in c.anime.atores:
                m=modelos.setdefault(a.nome,a)
                for attr in ('desenho','cabelo','olhos','roupa','lenco'):
                    if getattr(a,attr)!=getattr(m,attr):
                        alertas.append(dict(cena=i,ator=a.nome,campo=attr))
                        if corrigir and attr!='desenho' and not a.desenho and not m.desenho:
                            setattr(a,attr,getattr(m,attr));ajustes.append(alertas[-1])
        if c.desenho:
            d=c.desenho
            if d.grade!=(1,1):
                _,_,avisos=verificar_grade(carregar(d.imagem),d)
                alertas.extend(dict(cena=i,aviso=v) for v in avisos)
                if d.ritmo*c.velocidade>filme.fps:
                    alertas.append(dict(cena=i,campo='ritmo'))
                    if corrigir:
                        d.ritmo=filme.fps/c.velocidade;ajustes.append(alertas[-1])
            if anterior and anterior.imagem==d.imagem and abs(anterior.altura-d.altura)>.24:
                alertas.append(dict(cena=i,campo='altura',aviso='Mudança de escala. Confira a intenção do corte.'))
            anterior=d
        else:anterior=None
    r=dict(projeto=projeto,avisos=alertas,ajustes=ajustes,atores=list(dict.fromkeys([*modelos,*fichas,*desenhos])))
    if ajustes:r.update(f.salvar(f.Filme.model_validate(filme.model_dump()),projeto))
    return r
