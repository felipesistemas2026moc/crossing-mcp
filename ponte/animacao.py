"""Animação por camadas. As poses seguem a cadência de desenho, a câmera e as transformações usam o relógio do filme."""
import math
import numpy as np
import cv2
from PIL import Image,ImageOps
import filme as f

def interpolar(ator,t):
    dados=ator.model_dump(exclude_none=True,exclude={'chaves'})
    chaves=ator.chaves
    if not chaves:return dados,(.5,.59,1.2,0,1)
    a=b=chaves[0]
    for ponto in chaves:
        if ponto.segundo>t:
            b=ponto
            break
        a=b=ponto
        for k in ('expressao','pose','falar'):
            v=getattr(ponto,k)
            if v is not None:dados[k]=v
    u=0 if a.segundo==b.segundo else max(0,min(1,(t-a.segundo)/(b.segundo-a.segundo)))
    if a.curva=='suave':u=u*u*(3-2*u)
    if a.curva=='degrau':u=0
    # O olhar chega ao alvo um instante antes do corpo. Preserve chaves em degrau.
    anterior=ator.olhar
    for ponto in chaves:
        if ponto.segundo>t:break
        if ponto.olhar is not None:anterior=ponto.olhar
    dados['olhar']=anterior
    if a is not b and b.olhar is not None and a.curva!='degrau':
        janela=min(.16,b.segundo-a.segundo)
        r=max(0,min(1,1+(t-b.segundo)/janela))
        dados['olhar']=anterior+(b.olhar-anterior)*r*r*(3-2*r)
    return dados,tuple((1-u)*getattr(a,k)+u*getattr(b,k) for k in ('x','y','escala','giro','opacidade'))

def montar(tela,imagem,pos,espelhar):
    x,y,z,ang,op=pos
    if op<=0:return
    w,h=tela.size
    razao=h*z/imagem.height
    rad=ang*math.pi/180
    cos=razao*math.cos(rad)
    sen=razao*math.sin(rad)
    dx=abs(cos)*imagem.width/2+abs(sen)*imagem.height/2
    dy=abs(sen)*imagem.width/2+abs(cos)*imagem.height/2
    i,j=max(0,int(x*w-dx)),max(0,int(y*h-dy))
    dw,dh=min(w,math.ceil(x*w+dx))-i,min(h,math.ceil(y*h+dy))-j
    if dw<=0 or dh<=0:return
    m=cv2.getRotationMatrix2D((imagem.width/2,imagem.height/2),-ang,razao)
    m[0,2]+=x*w-i-imagem.width/2
    m[1,2]+=y*h-j-imagem.height/2
    if espelhar:
        m[:,2]+=m[:,0]*(imagem.width-1)
        m[:,0]*=-1
    if dw*dh<=2100000 and razao<1.45:
        m*=2
        m[:,2]+=.5
        a=cv2.warpAffine(np.asarray(imagem),m,(2*dw,2*dh),flags=cv2.INTER_LINEAR)
        a=cv2.resize(a,(dw,dh),interpolation=cv2.INTER_AREA)
    else:a=cv2.warpAffine(np.asarray(imagem),m,(dw,dh),flags=cv2.INTER_LINEAR)
    if op<1:a[:,:,3]=np.rint(a[:,:,3]*op).astype('uint8')
    camada=Image.fromarray(a)
    tela.paste(camada,(i,j),camada)

class Composicao:
    def __init__(self,c,w,h):
        self.ficha=c.anime or f.Anime()
        self.semente=c.semente
        self.w,self.h=w,h
        self.cache={}
        self.sprites={}
        total=0
        for arquivo,n in [(self.ficha.fundo,1)]+[(a.desenho,a.quadros) for a in self.ficha.atores]:
            if not arquivo:continue
            with Image.open(f.recurso(arquivo,f.FOTOS),formats=['PNG','JPEG','WEBP']) as im:
                total+=im.width*im.height
                if total>36000000:raise ValueError('Limite de 36 MP combinados nas camadas de animação.')
                imagem=ImageOps.exif_transpose(im).convert('RGBA')
            if imagem.width%n:raise ValueError('A largura da folha precisa ser divisível pelo número de quadros.')
            self.sprites[arquivo]=imagem
        if self.ficha.fundo:
            self.fundo=ImageOps.fit(self.sprites[self.ficha.fundo].convert('RGB'),(math.ceil(w*1.1),math.ceil(h*1.1)),method=Image.Resampling.LANCZOS)
        else:
            from cenario_anime import Cenario
            self.fundo=Cenario(self.ficha.cenario,c.semente,w,h)

    def quadro(self,t,u,boca):
        x0,y0,x1,y1=self.ficha.camera
        k=u*u*(3-2*u)
        x,y=x0+(x1-x0)*k,y0+(y1-y0)*k
        if self.ficha.fundo:
            i=round((self.fundo.width-self.w)*(1+x)/2)
            j=round((self.fundo.height-self.h)*(1+y)/2)
            fundo=self.fundo.crop((i,j,i+self.w,j+self.h))
        else:fundo=self.fundo.quadro(t,x,y).convert('RGB')
        tempo=math.floor(t*self.ficha.cadencia)/self.ficha.cadencia
        estados=[interpolar(ator,t) for ator in self.ficha.atores]
        locutores=[(pos[0],boca.para(d['nome']).energia) for d,pos in estados
                   if boca.elenco and pos[-1]>0 and d['falar'] and boca.para(d['nome']).energia>.035]
        for i,(ator,(dados,pos)) in enumerate(zip(self.ficha.atores,estados)):
            if pos[-1]<=0:continue
            if ator.desenho:
                img=self.sprites[ator.desenho]
                if ator.quadros>1:
                    j=int(t*ator.cadencia)%ator.quadros
                    w=img.width//ator.quadros
                    img=img.crop((j*w,0,(j+1)*w,img.height))
            else:
                from personagem import desenhar
                dados['semente']=self.semente+i
                voz=boca.para(ator.nome) if dados['falar'] else None
                if locutores and (not voz or voz.energia<.035) and not ator.olhar and not any(k.olhar is not None for k in ator.chaves):
                    # Dirija o olhar de quem escuta apenas na ausência de direção explícita.
                    alvo,forca=max(locutores,key=lambda p:p[1])
                    dados['olhar']=round(max(-.7,min(.7,(alvo-pos[0])*1.6))*
                                        min(1,forca*2)*(-1 if ator.espelhar else 1),2)
                ab=round(voz.abertura*16)/16 if voz else 0.
                dados['_articulacao']=art=(voz.visema,round(voz.largura,2),round(voz.dentes,2),
                   round(voz.energia,2),voz.emocao,round(voz.intensidade,2)) if voz else None
                if voz and voz.intensidade>.24:
                    dados['expressao']={'alegria':'alegre','carinho':'alegre','tristeza':'triste',
                        'surpresa':'surpresa','medo':'surpresa','raiva':'determinada',
                        'firmeza':'determinada'}.get(voz.emocao,dados['expressao'])
                key=(tempo,ab,art,dados['pose'],dados['expressao'],dados['olhar'])
                if i not in self.cache or self.cache[i][0]!=key:
                    img=Image.new('RGBA',(1080,1440))
                    dados['_chaves']=ator.model_dump(exclude_none=True)['chaves']
                    dados['_pose_base']=ator.pose
                    desenhar(img,dados,tempo,ab)
                    self.cache[i]=(key,img)
                img=self.cache[i][1]
            montar(fundo,img,pos,ator.espelhar)
        if not self.ficha.fundo:self.fundo.primeiro_plano(fundo,t,x,y)
        return np.asarray(fundo).copy()
