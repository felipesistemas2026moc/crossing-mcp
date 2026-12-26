"""Câmera, fotometria por plano e acabamento determinístico do Travessia."""
from functools import lru_cache
import math
import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from desktop import engine_fx as fx


def camera(c,u):
    """O esquema da ponte ordena pares de pontos, ao contrário do Studio."""
    x,y,xx,yy,z,zz,a,aa=c.camera
    mode=getattr(c,'movimento','manual')
    s=fx.ease(u,'cinema')
    k=fx.cross(.18*fx.clamp(u)+.82*s,s,.35)
    x,y=fx.cross(x,xx,k),fx.cross(y,yy,k)
    wave=math.sin(math.pi*k)
    if mode in ('aproximar','afastar'):
        z,zz=max(z,zz),min(z,zz)
        zz=min(zz,z*.81)
        if mode=='afastar':
            z,zz=zz,z
    elif mode=='lateral':
        x+=.154*(k-.5)
        z,zz=min(.84,z),min(.84,zz)
    elif mode=='orbita':
        x+=.071*math.sin(math.pi*(k-.5))
        y-=.041*wave
        z,zz=min(.81,z),min(.81,zz)
        a-=1.8
        aa+=1.8
    elif mode=='foco':
        # Uma pequena respiração da lente acompanha a mudança de plano.
        z=zz=min(z,.95)*(1-.023*wave)
    scale=math.exp(fx.cross(math.log(z),math.log(zz),k))
    return x,y,scale,fx.cross(a,aa,k)


def foto(c):
    dx,dy=getattr(c,'deslocamento',(0.,0.))
    mode=getattr(c,'movimento','manual')
    x,y,xx,yy,z,zz,a,aa=c.camera
    move=mode!='manual' or dx or dy or getattr(c,'foco',None)
    kind='livre' if move and c.efeito=='estatica' else c.efeito
    layered=bool(c.camadas or dx or dy or mode in ('orbita','foco'))
    return dict(imagem=0,duracao=c.duracao,tipo=kind,camera=(x,xx,y,yy,z,zz,a,aa),
                intensidade=c.intensidade,curva='cinema',camadas=layered,
                foco=getattr(c,'foco',None) or ((.22,.84) if mode=='foco' else None))


class Trajetoria:
    """Reprojeta os dois planos e mantém o campo anterior para o obturador."""
    def __init__(self,c):
        self.c=c
        self.ultimo=None
        self.chave=None

    def get(self,asset,s,centros,xx,yy,aspect,t,zoom):
        key=round(t,7),zoom
        if key==self.chave:
            return self.ultimo
        u=fx.clamp(t/self.c.duracao)
        x,y,z,a=camera(self.c,u)
        dx,dy=getattr(self.c,'deslocamento',(0.,0.))
        spec=dict(s,camera=(x,x,y,y,z,z,a,a))
        if dx or dy:
            spec['objetos']=[dict(dx=dx,dy=dy)]
            spec['intensidade']=max(.001,spec['intensidade'])
        layers,depth,light=fx.maps(asset,spec,centros,xx,yy,aspect,t,zoom)
        if len(layers)>1 and getattr(self.c,'movimento','manual')=='orbita':
            # O plano da frente recebe uma translação oposta ao fundo.
            h,w=asset.rgb.shape[:2]
            d=(fx.smooth(u)-.5)*min(h,w)*.059*z*self.c.intensidade
            layers[0]=(layers[0][0]-d*.37,layers[0][1])
            layers[1]=(layers[1][0]+d,layers[1][1])
        if (dx or dy) and len(layers)==1 and depth is not None:
            # Na ausência de uma silhueta confiável, deslocar pelo relevo.
            d=depth**2*min(asset.rgb.shape[:2])*fx.smooth(u)*z
            layers[0]=(layers[0][0]-d*dx,layers[0][1]-d*dy)
        result=(layers,depth,light)
        if self.chave is None or key>self.chave:
            self.chave,self.ultimo=key,result
        return result


@lru_cache(maxsize=8)
def tabela(look,ganho):
    # Curvas por canal com transição contínua entre sombras e luzes.
    x=np.arange(256,dtype=np.float32)[:,None]/255.
    settings={
        'original':(0,0,(0,0,0),(0,0,0)),
        'cinema':(.34,.006,(-.010,.014,.028),(.035,.010,-.021)),
        'documental':(.19,0,(-.004,.002,.002),(.012,.005,-.004)),
        'vintage':(.15,.041,(.015,.005,.008),(.023,-.013,-.075)),
        'noturno':(.22,0,(-.008,.010,.049),(-.13,-.059,.012)),
    }
    contrast,toe,dark,bright=settings[look]
    k=x*x*(3-2*x)
    y=x+contrast*(k-x)+toe*(1-x)
    curve=(y+(1-k)*np.float32(dark)+k*np.float32(bright))*np.float32(ganho)
    return np.clip(np.rint(255*curve),0,255).astype(np.uint8).reshape(1,256,3)


def media(im):
    # A média recortada é estável com pequenos pontos de luz e barras pretas.
    tiny=cv.resize(im,(96,54),interpolation=cv.INTER_AREA)
    return np.clip(tiny.astype(np.float32),14,231).mean(axis=(0,1))


def referencia(path):
    with Image.open(path) as src:
        if src.width*src.height>64_000_000:
            raise ValueError('A referência de cor ultrapassa 64 megapixels.')
        src.thumbnail((384,384))
        return media(np.asarray(ImageOps.exif_transpose(src).convert('RGB')))


def ganho(ref,source):
    if ref is None:
        return (1.,1.,1.)
    # Fixado para a cena, evita bombeamento de luminosidade quadro a quadro.
    ratio=(ref+12)/(source+12)
    chroma=ratio/(np.mean(ratio)+1e-5)
    exposure=(np.mean(ref)+20)/(np.mean(source)+20)
    return tuple(np.clip(chroma**.43*exposure**.23,.80,1.23).round(4).tolist())


def iluminar(im,luz,u):
    """Dispersão de luz em tela, com oclusão e reflexo conjugado à fonte."""
    if luz=='natural':
        return im
    h,w=im.shape[:2]
    ratio=min(1.,320/max(w,h))
    sw,sh=max(8,round(w*ratio)),max(8,round(h*ratio))
    small=cv.resize(im,(sw,sh),interpolation=cv.INTER_AREA).astype(np.float32)/255
    l=cv.cvtColor(small,cv.COLOR_RGB2GRAY)
    x,y=fx.grid(sw,sh)
    cor=np.float32({'dourada':[1.,.73,.36],'azul':[.42,.72,1.],
                    'contraluz':[1.,.88,.68]}[luz])
    # Fonte fora do eixo, ancorada nas áreas luminosas da metade superior.
    weights=l**4*np.exp(-((x+.27)**2+(y+.29)**2)*7)
    mass=float(weights.sum())+1e-5
    sx=-.19+.32*float((weights*x).sum())/mass+.038*(u-.5)
    sy=-.18+.32*float((weights*y).sum())/mass
    r=np.square((x-sx)*sw/min(sw,sh))+np.square((y-sy)*sh/min(sw,sh))
    source=np.exp(-r*9)
    veil=cv.GaussianBlur(l,(0,0),1.15)
    scatter=np.maximum(veil-.19,0)*(.3+.7*source)
    rays=np.zeros_like(l)
    for j in range(16):
        v=(j+.5)*.052
        mat=np.float32([[1-v,0,sw*(.5+sx)*v],[0,1-v,sh*(.5+sy)*v]])
        rays+=cv.warpAffine(scatter,mat,(sw,sh),flags=cv.WARP_INVERSE_MAP|cv.INTER_LINEAR)*(.87**j)
    # Somente a energia incidente produz halo ou reflexo na lente.
    power=float((l*source).sum()/(source.sum()+1e-5))
    ghost=np.exp(-((x+sx*.64)**2+(y+sy*.64)**2)*115)
    shine=(.042*rays+power*(.19*source+.04*ghost))*(.49+.51*veil)
    if luz=='contraluz':
        shine=shine*1.34+.16*np.maximum(veil-l,0)*source
    add=shine[...,None]*cor*(1-small*.87)
    return cv.add(im,cv.resize(np.clip(add*255,0,255).astype(np.uint8),(w,h)))


def finalizar(pixels,look,gains,tom):
    if look!='original' or gains!=(1.,1.,1.):
        pixels=cv.LUT(pixels,tabela(look,gains))
    if tom=='pb':
        return cv.cvtColor(cv.cvtColor(pixels,cv.COLOR_RGB2GRAY),cv.COLOR_GRAY2RGB)
    if tom in ('ambar','frio'):
        mat=np.diag([1.075,1.,.88] if tom=='ambar' else [.87,1,1.09]).astype(np.float32)
        pixels=cv.transform(pixels,mat)
    return pixels


def relevo(foto, instante):
    """Reusa a geometria da câmera e o recorte já calculados para este quadro."""
    asset = foto.asset(0)
    spec = foto.scenes[0]
    x,y = fx.grid(*fx.field_dims(foto.w, foto.h, foto.quality))
    planos,z,_ = foto.fields.get(asset,spec,spec['centros'],x,y,foto.w/foto.h,instante,1.)
    if z is None:
        z = fx.sample(asset.depth,*planos[0]).astype(np.float32)/255
    for xy, mascara in zip(planos[1:],asset.masks):
        alpha = fx.sample(mascara,*xy).astype(np.float32)/255
        z = z*(1-alpha)+np.maximum(.8,z)*alpha
    return z


@lru_cache(maxsize=1)
def _curva_luz():
    # Curva fixa por tomada. Evita o bombeamento de exposição de um histograma
    # recalculado a cada instante. Preto, branco e tons de pele ficam protegidos.
    x = np.linspace(0,1,256)
    y = x + .16*x*(1-x)*(1-2*x) + .018*np.sin(np.pi*x)
    return np.clip(np.rint(255*y),0,255).astype(np.uint8)


def acabamento(im, luz='natural', profundidade=None):
    """Luz de preenchimento, microcontraste local e sombras por oclusão."""
    h,w = im.shape[:2]
    r = min(1.,416/max(h,w))
    tamanho = (max(8,round(w*r)),max(8,round(h*r)))
    pequeno = cv.resize(im,tamanho,interpolation=cv.INTER_AREA)
    luma = cv.cvtColor(pequeno,cv.COLOR_RGB2GRAY).astype(np.float32)/255
    base = cv.GaussianBlur(luma,(0,0),3.5)
    larga = cv.GaussianBlur(base,(0,0),9.)
    # Levantar detalhes em regiões escuras sem transformar noite em dia.
    contraste = np.clip(.23*(luma-base)+.13*(base-larga),-.042,.042)
    exposicao = (.51-larga)*.12+contraste
    x,y = fx.grid(*tamanho)
    raio = x*x+y*y
    vinheta = np.maximum(raio-.14,0)*.18
    intensidade = 1+exposicao-vinheta
    sombra = 0.
    nevoa = 0.
    tint = np.float32({'dourada':(1.,.75,.49),'azul':(.48,.79,1.),
                      'contraluz':(1.,.86,.67),'natural':(.89,.95,1.)}[luz])
    if profundidade is not None:
        # A profundidade acompanha o enquadramento, incluindo a silhueta móvel.
        z = cv.GaussianBlur(cv.resize(profundidade,tamanho),(0,0),1.1)
        ambiente = np.maximum(0,cv.GaussianBlur(z,(0,0),5.)-z)
        mat = np.float32([[1,0,tamanho[0]*.012],[0,1,tamanho[1]*.019]])
        deslocada = cv.warpAffine(z,mat,tamanho,borderMode=cv.BORDER_REPLICATE)
        sombra = .16*ambiente+.14*np.maximum(0,cv.GaussianBlur(deslocada,(0,0),2.4)-z)
        relevo_luz = cv.Sobel(z,cv.CV_32F,1,0)+cv.Sobel(z,cv.CV_32F,0,1)
        intensidade += .048*(z-.5)+np.clip(.035*relevo_luz,-.035,.035)
        nevoa = .029*(1-z)**2
    # O véu responde à luz vizinha. Não inventa claridade em um quadro negro.
    protecao = np.clip(luma*9,0,1)*np.clip((1-luma)*7,0,1)
    ganho = 1+(intensidade-sombra-1)*protecao
    mapa = np.clip(np.rint(128*ganho),96,154).astype(np.uint8)
    saida = cv.LUT(im,_curva_luz())
    multiplicador = cv.resize(mapa,(w,h))
    cv.multiply(saida,cv.cvtColor(multiplicador,cv.COLOR_GRAY2RGB),dst=saida,scale=1/128.)
    halo = np.maximum(larga-.59,0)**2*.19+nevoa
    adicao = np.rint(255*halo[...,None]*tint*protecao[...,None]).astype(np.uint8)
    return cv.add(saida,cv.resize(adicao,(w,h)))
