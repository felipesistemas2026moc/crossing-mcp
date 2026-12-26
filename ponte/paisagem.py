"""Vale do lago. Terreno em coordenadas métricas, câmera em perspectiva e água."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import math

import cv2 as cv
import numpy as np


LARGURA, LINHAS = 1792, 1440
LADO, ORIGEM, FUNDO = .92, 32., 1710.
SOL_X, SOL_Y = .132, .126
PASSO = math.log(1+FUNDO/ORIGEM)/(LINHAS-1)


def _byte(x):
    return np.clip(x,0,255).astype(np.uint8)


def _sat(x):
    return np.clip(x,0,1)


def _suave(x):
    k = _sat(x)
    return k*k*(3-2*k)


def _mistura(a,b,k):
    return np.float32(a)+(np.float32(b)-np.float32(a))*k[...,None]


@dataclass(frozen=True)
class Clima:
    zenite: tuple
    horizonte: tuple
    bruma: tuple
    sol: tuple
    agua: tuple
    forca: float


CLIMAS = {
    'natural': Clima((21,82,151),(255,200,154),(133,163,202),(255,190,115),(15,65,86),1.),
    'dourada': Clima((69,93,146),(255,171,106),(175,158,173),(255,154,73),(22,70,80),1.08),
    'azul': Clima((25,53,113),(202,174,205),(109,137,182),(255,184,153),(10,49,82),.73),
    'contraluz': Clima((62,101,150),(255,217,155),(154,161,178),(255,190,103),(19,60,78),1.21),
}


def _ruido(rng):
    campo = rng.standard_normal((768,768),dtype=np.float32)
    campo = cv.GaussianBlur(campo,(0,0),.81)
    campo /= campo.std()
    def amostrar(x,z,escala):
        return cv.remap(campo, x/escala, z/escala, cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
    return amostrar


def _altura(rng, x, z):
    """Fundo alpino, vales de erosão e duas margens assimétricas."""
    ruido = _ruido(rng)
    forma = ruido(x+22,z+8,31)
    medio = ruido(x,z,7)
    fino = ruido(x,z,1.4)
    centro = .102*z + 9*np.sin(.041*z+.2) - 7*np.cos(.066*z)
    largura = 21 + .105*z + 7.6*np.sin(z*.057+.7) + 2.4*np.cos(z*.16)
    margem = np.abs(x-centro) - largura + 5.3*forma + 1.6*medio + .44*fino
    # A linha de água não é plana em planta. Pequenas enseadas e penínsulas
    # se destacam por paralaxe nas proximidades da câmera.
    margem += 12*np.exp(-((z-78)/20)**2)*_suave(-x/18)
    margem += 23*np.exp(-((z-154)/29)**2)*_suave(x/35)
    colina = np.minimum(margem,0)*.5 + np.maximum(margem,0)*(.30+.072*forma)
    colina += (.95*medio+.26*fino+.15*ruido(x,z,.55))*_suave((margem+2)/10)
    colina *= 1-.78*_suave((z-215)/390)
    colina += 12*_suave((z-260)/270)

    # Ruído de cristas deformado no domínio horizontal. Cada pico tem posição
    # e talude próprios. A erosão de baixa frequência mantém os maciços unidos.
    rx = x+12*ruido(x-172,z,45)+1.65*forma
    rz = z+13*ruido(x,z+56,50)
    rocha = np.full(x.shape,-60,np.float32)
    picos = [(-.72,395,.30,.65),(-.466,495,.205,.68),(-.35,560,.247,.82),
             (-.26,672,.193,.97),(-.132,727,.225,.72),(-.053,767,.173,1.05),
             (.018,1120,.145,.85),(.13,1290,.080,.84),(.25,920,.136,.65),
             (.334,694,.191,.79),(.449,537,.265,.88),(.64,486,.22,.83)]
    for angulo,dist,altura,talude in picos:
        dx = rx-dist*angulo
        dz = rz-dist
        perfil = cv.magnitude(dx+.29*dz, dz*.81)
        np.maximum(rocha,dist*altura-talude*perfil,out=rocha)
    detalhe = np.zeros_like(x)
    for escala,amplitude in ((29,14.),(13,8.),(6,4.6),(3,2.3),(1.5,1.04),(.77,.47),(.38,.24)):
        estrato = ruido(rx*.83+rz*.21, rz*.66-rx*.19, escala)
        detalhe += (.63-np.abs(estrato))*amplitude
    rocha += detalhe+6*forma
    # Passagem de luz sobre o colo da montanha e transição para o sopé.
    rocha = np.minimum(rocha,z*(.077+.94*np.abs(x/(z+1)-SOL_X))+.12*detalhe)
    return np.maximum(colina,rocha), detalhe


def _sombra(alt, z):
    """Altura do horizonte na direção solar, em passos exponenciais de uma célula."""
    horizonte = alt-z*SOL_Y
    for k in range(11):
        salto = 1 << k
        # Um raio que se afasta do observador converge para a direção do sol.
        fator = math.exp(-salto*PASSO)
        coluna_sol = (SOL_X+LADO)*(LARGURA-1)/(2*LADO)
        anterior = horizonte[:-salto]
        seguinte = horizonte[salto:]
        mat = np.float32([[fator,0,coluna_sol*(1-fator)],[0,1,0]])
        raio = cv.warpAffine(seguinte,mat,(LARGURA,LINHAS-salto),
                             flags=cv.INTER_LINEAR|cv.WARP_INVERSE_MAP,borderMode=cv.BORDER_REPLICATE)
        np.maximum(anterior, raio, out=anterior)
    return _sat(1-(horizonte-(alt-z*SOL_Y))/(.46+.008*z))


def _material(altura, detalhe, z, s, rng, clima):
    # Gradientes corrigidos pela escala variável da malha perspectiva.
    dz = (z+ORIGEM)*PASSO
    dx = (z+ORIGEM)*(2*LADO/(LARGURA-1))
    nx = cv.Sobel(altura,cv.CV_32F,1,0,scale=-.125)/dx
    nz = cv.Sobel(altura,cv.CV_32F,0,1,scale=-.125)/dz - nx*s
    cima = 1/np.sqrt(1+nx*nx+nz*nz)
    lambert = _sat((nx*SOL_X+nz+SOL_Y)*cima)
    sombra = _sombra(altura,z)
    luz = np.sqrt(lambert)*sombra*clima.forca
    oclusao = _sat((cv.GaussianBlur(altura,(0,0),3.3)-altura)/(dz*1.8))
    granulo = rng.standard_normal(altura.shape,dtype=np.float32)
    inclinacao = _suave((.91-cima)*3.5)
    neve = _suave((altura-87 + 41*(cima-.74) + detalhe*.51 + granulo*3.)/18)
    rocha = _sat(inclinacao + _suave((altura-41)/45) + 1-_suave(altura/1.3))
    variacao = 1+granulo*.082 + .13*np.tanh(detalhe*.09)
    # Luz difusa azulada do céu, albedo local e incidência direta no relevo.
    albedo = _mistura((41,68,48),(94,83,75),rocha)
    albedo = _mistura(albedo,(227,231,234),neve)
    reflexo = np.float32((.38,.50,.65))*(.88+.24*cima)[...,None]
    # Reflexo quente do céu a oeste nas cristas laterais e na neve.
    suavizado = cv.GaussianBlur(nx*cima,(0,0),3.4)
    quina = _sat(np.sign(SOL_X-s)*suavizado+.08)*(.19+.46*neve)*_sat(1.1+.36*nz*cima)
    reflexo += (luz+quina)[...,None]*(np.float32(clima.sol)/204)
    rgb = albedo*reflexo*((1-.28*oclusao)*variacao)[...,None]
    rgb += np.float32([3.,7.,12.])
    # Extinção com a distância e camada rasa de névoa sobre o lago.
    bruma = 1-np.exp(-z*.00110*_sat(1.13-altura*.0029)-.51*np.exp(-np.maximum(0,altura)*.12)*_suave(z/240))
    perto_sol = np.exp(-((s-SOL_X)**2)*9)*_suave(z/385)
    ar = _mistura(clima.bruma,clima.horizonte,.62*perto_sol+.14)
    rgb = _mistura(rgb,ar,bruma)
    return _byte(rgb),sombra,cima


def _firmamento(rng,clima):
    w,h = 2048,960
    y,x = np.mgrid[:h,:w].astype(np.float32)
    x = (x/(w-1)-.5)*2
    y = (h-1-y)/(h-1)
    alto = np.exp(-y*4.65)
    cor = _mistura(clima.zenite,clima.horizonte,alto)
    sol = np.sqrt((x-SOL_X)**2+(y-SOL_Y)**2)
    # Projeção de um estrato plano de cirros. As frequências se comprimem
    # naturalmente à medida que os raios se aproximam do horizonte.
    ruido = _ruido(rng)
    u,v = (x+.38)/(y+.092), 1/(y+.092)
    nuvem = np.zeros_like(y)
    for escala, ganho in ((.36,.6),(.14,.35),(.066,.18),(.025,.11),(.008,.052)):
        nuvem += ganho*ruido(u*.59,v+.15*u,escala)
    nuvem = _suave((nuvem-.055)*.98)*_suave(y*7)*.68
    borda = _sat(cv.GaussianBlur(nuvem,(0,0),3.4)-nuvem)
    nuvens = _mistura((254,205,170),(172,193,218),_sat(y*1.8))
    cor = _mistura(cor,nuvens,nuvem)
    cor += borda[...,None]*np.float32([98,70,57])
    halo = np.exp(-sol*4.7)*.245+np.exp(-sol*16)*.23+np.exp(-sol*48)*.35
    cor += halo[...,None]*np.float32(clima.sol)*clima.forca
    cor = np.minimum(cor,np.float32([255,240,197])+_sat(sol[...,None]*10)*60)
    cor = _mistura(cor,(255.,255.,244.),1-_suave((sol-.0103)/.0019))
    return _byte(cor)


@dataclass
class Mundo:
    z: np.ndarray
    altura: np.ndarray
    cores: np.ndarray
    ceu: np.ndarray
    vento: np.ndarray
    arvores: np.ndarray


@lru_cache(maxsize=2)
def mundo(semente,luz):
    rng = np.random.default_rng(semente)
    clima = CLIMAS[luz]
    z = ORIGEM*np.expm1(np.arange(LINHAS,dtype=np.float32)[:,None]*PASSO)
    s = np.linspace(-LADO,LADO,LARGURA,dtype=np.float32)[None,:]
    x = s*(z+ORIGEM)
    Z = np.broadcast_to(z, x.shape)
    altura,detalhe = _altura(rng,x,Z)
    cores,sombra,cima = _material(altura,detalhe,z,s,rng,clima)
    # Amostragem de troncos no terreno em metros. A posição não depende da câmera.
    linha,col = np.where((altura > .38)&(altura < 48)&(cima > .72)&(z < 430))
    indices = rng.choice(len(linha),min(5500,len(linha)),replace=False)
    a,b = linha[indices],col[indices]
    arvores = np.column_stack([x[a,b],z[a,0],altura[a,b],rng.uniform(2.3,6.9,len(a)),
                              sombra[a,b],rng.random(len(a))]).astype(np.float32)
    contato = np.zeros_like(altura,np.uint8)
    for row,coluna,arv in zip(a,b,arvores):
        dx = 2*LADO*(arv[1]+ORIGEM)/(LARGURA-1)
        raio = max(1,round(.13*arv[3]/dx))
        ponto = (int(coluna),int(row))
        if arv[4] > .08:
            cv.line(contato,ponto,(int(coluna)-raio,int(row)-raio*6),
                    int(30+arv[4]*48),raio,cv.LINE_AA)
        cv.ellipse(contato,ponto,(raio,max(1,raio//2)),0,0,360,74,-1,cv.LINE_AA)
    contato = cv.GaussianBlur(contato,(0,0),1.26)
    cores = cv.multiply(cores,cv.cvtColor(255-contato,cv.COLOR_GRAY2RGB),scale=1/255.)
    del Z, x, detalhe, sombra, cima
    vento = rng.standard_normal((512,512),dtype=np.float32)
    vento = cv.GaussianBlur(vento,(0,0),.84)
    return Mundo(z[:,0],altura,cores,_firmamento(rng,clima),vento,arvores)


def camera(c, t, w, h):
    k = min(1.,max(0., t/c.duracao))
    u = .72*k + .28*k*k*(3-2*k)
    if c.movimento == 'afastar':
        u = 1-u
    x0,y0,x1,y1,z0,z1,_,_ = c.camera
    avanco = 44*u*min(1.4,c.intensidade)
    x = -4+6*math.sin(u*math.pi*.8)*c.intensidade
    if c.movimento in ('lateral','orbita'):
        x += 10*(u-.5)
        avanco *= .49
    olho = 14.5-5*u*min(1.,c.intensidade)
    f = max(.79*w,.79*h)*(1+.21*(1-(z0+(z1-z0)*u)))
    yaw = .047+.032*math.sin(1.6*u)+.11*(x0+(x1-x0)*u-.5)
    linha = h*(.53-.025*u+.12*(y0+(y1-y0)*u-.5))
    return x, olho, avanco, f, yaw, linha


def _reflexao(ang,dist,f,olho,angulos):
    """Só o relevo além da interseção de cada raio com a água pode ser refletido.

    Cada par de linhas consecutivas projeta um intervalo de pixels. Recortar
    esses intervalos na cota zero evita estrias verticais atrás de penínsulas.
    """
    h,w = len(angulos),ang.shape[1]
    salto = max(0,int(np.searchsorted(dist,-olho/angulos[-1]))-1)
    ang = ang[salto:]
    dist = dist[salto:]
    inicio = np.maximum(ang[:-1],-olho/dist[1:,None])
    a = np.clip(np.ceil((inicio-angulos[0])*f),0,h).astype(np.int32)
    b = np.clip(np.ceil((ang[1:]-angulos[0])*f),0,h).astype(np.int32)
    linha,col = (eixo.astype(np.int32) for eixo in np.nonzero(b>a))
    n = b[linha,col]-a[linha,col]
    y0 = a[linha,col]
    del a,b,inicio
    fim = np.cumsum(n,dtype=np.int32)
    out = np.full(h*w,len(dist),np.int32)
    if len(fim):
        pos = np.repeat(y0*w+col,n)+(np.arange(fim[-1],dtype=np.int32)-np.repeat(fim-n,n))*w
        np.minimum.at(out,pos,np.repeat(linha+1,n))
    return out.reshape(h,w)+salto


def _projetar(alt, dist, base, f, olho, angulos):
    """Rasterização por colunas, com ordem de profundidade e interseção subpixel."""
    # Os ângulos de tela são decrescentes. A primeira crista alcançada oculta
    # todos os trechos mais distantes abaixo da mesma linha de visão.
    ang = (alt-olho)/dist[:,None]
    if olho < 0:
        indices = _reflexao(ang,dist,f,olho,angulos)
    else:
        envoltoria = np.maximum.accumulate(np.ascontiguousarray(ang.T),axis=1)
        indices = np.asarray([np.searchsorted(col,angulos) for col in envoltoria],np.int32).T
        del envoltoria
    valido = indices < len(dist)
    np.minimum(indices,len(dist)-1,out=indices)
    colunas = np.arange(alt.shape[1])
    anterior = np.maximum(0,indices-1)
    topo = ang[indices,colunas]
    pe = ang[anterior,colunas]
    frac = _sat((topo-angulos[:,None])/np.maximum(topo-pe,1e-7))
    z = dist[indices]*(1-frac)+dist[anterior]*frac
    linhas = base[indices]*(1-frac)+base[anterior]*frac
    return valido,z,linhas


def _ondas(m,x,z,d,t):
    def vento(u,v):
        return cv.remap(m.vento,u,v,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
    misto = vento(1.8*x+.38*z+t*.9,z*12.8+t*2.2)
    onda = vento(5.7*x-t*1.7,26*z+t*3.6)
    mascara = _sat(145/np.maximum(d,1))
    onda *= _sat(75/np.maximum(d,1))
    return (misto+.63*onda)*mascara, onda*mascara


@lru_cache(maxsize=1)
def _coniferas():
    rng = np.random.default_rng(152)
    tipos = []
    for _ in range(36):
        lados = []
        for lado in (-1,1):
            pts = [(0.,0.)]
            for k in range(1,15):
                y = k*.061
                raio = (.025+y*.187)*rng.uniform(.63,1.18)*lado
                for dx,dy in ((.30,-.046),(.94,-.017),(.71,-.018),(1,.016),
                              (.68,.006),(.75,.024),(.23,.002)):
                    pts.append((raio*dx,y+dy+rng.uniform(-.014,.014)))
            pts.extend([(.009*lado,.88),(.007*lado,1.)])
            lados.append(pts)
        tipos.append(lados[0]+lados[1][::-1])
    return np.float32(tipos)


def _bosque(m,saida,prof,espelho,dr,ox,oy,oz,f,yaw,linha,inicio,agua,d_lago,centro):
    """Coníferas em posições tridimensionais com teste de profundidade e reflexo."""
    h,w = prof.shape
    x,z,y,altura,sol,sorte = m.arvores.T
    d = z-oz
    escala = f/np.maximum(d,.5)
    px = centro+(x-ox)*escala-f*yaw
    topo = linha+(oy-y-altura)*escala
    tam = altura*escala
    topo_visivel = prof[np.clip(topo.astype(np.int32),0,h-1),np.clip(px.astype(np.int32),0,w-1)]
    ids = np.flatnonzero((d>2)&(px>-.26*tam)&(px<w+.26*tam)&(topo<h)&(topo+tam>0)&(tam>=2)
                         &(d<topo_visivel+altura))
    ids = ids[np.argsort(-d[ids])]
    if not len(ids):
        return
    dx = px[ids,None]
    th = tam[ids,None]
    dy = topo[ids,None]
    modelos = _coniferas()[ids%36]
    ramos = np.empty_like(modelos)
    ramos[...,0] = dx+modelos[...,0]*th
    ramos[...,1] = dy+modelos[...,1]*th
    copas = np.rint(ramos).astype(np.int32)
    peso = _sat((.9-modelos[...,1])*16)
    ramos[...,0] -= peso*(.026*th*np.sign(centro+(SOL_X-yaw)*f-dx)+.19*modelos[...,0]*th)
    ramos[...,1] += .022*th*peso
    escuro = np.rint(ramos).astype(np.int32)
    ref = np.rint(2*linha-inicio-dy+2*oy*escala[ids,None]-modelos[...,1]*th)
    refletidas = copas.copy()
    refletidas[...,1] = ref.astype(np.int32)
    # A copa recebe iluminação lateral. A mesma árvore deve projetar a
    # silhueta invertida sob a margem, sem aparecer sobre o terreno vizinho.
    luz = (sorte[ids]-.48)*12+sol[ids]*16
    base = np.float32([11,27,30])+luz[:,None]*np.float32([.82,1.,.57])
    bruma = 1-np.exp(-d[ids]*.00191-.14*np.exp(-y[ids]*.12)*_suave(d[ids]/120))
    cores = _byte(_mistura(base,(131,149,162),bruma)).astype(np.int32)
    quina = (3+13*sorte[ids]**3+26*sol[ids])*(1-bruma)*_sat(tam[ids]/38)
    bordas = _byte(cores+quina[:,None]*np.float32([1.,.82,.28]))
    profundidade = np.clip(np.rint(d[ids]*.5),1,253).astype(np.int32)
    camada = np.zeros((h,w,4),np.uint8)
    invertida = np.zeros((len(dr),w,4),np.uint8)
    for k,(rgb,borda,n) in enumerate(zip(cores.tolist(),bordas.tolist(),profundidade.tolist())):
        cor = (*rgb,n)
        passo = 1 if th[k,0] > 46 else 3 if th[k,0] > 19 else 6
        cv.fillPoly(camada,[np.ascontiguousarray(copas[k,::passo])],(*borda,n))
        if passo < 6:
            cv.fillPoly(camada,[np.ascontiguousarray(escuro[k,::passo])],cor)
        if ref[k,len(ref[k])//2] < len(dr):
            cv.fillPoly(invertida,[np.ascontiguousarray(refletidas[k,::passo])],cor)
    for fundo, mascara, dist in ((saida,camada,prof),(espelho,invertida,dr)):
        val = mascara[...,3]
        metros = val.astype(np.float32)*2
        visivel = (val>0)&(metros <= dist+1.1)
        if fundo is saida:
            visivel[inicio:] &= metros[inicio:] <= d_lago+1.1
            agua[visivel[inicio:]] = False
            dist[visivel] = metros[visivel]
        else:
            visivel &= metros >= d_lago-1.1
        cv.copyTo(cv.cvtColor(mascara,cv.COLOR_RGBA2RGB),visivel.astype(np.uint8),fundo)


def _neblina(im,m,dist,xi,yi,oy,clima,t):
    """Névoa rasteira estratificada. A margem próxima oculta os bancos distantes."""
    a,b = np.searchsorted(-yi,(-.092,.126))
    if b <= a:
        return
    y = yi[a:b,None]
    d = dist[a:b]
    brilho = np.exp(-((xi-SOL_X)*4.6)**2)
    centro = y+.003+oy/490
    u,v = np.broadcast_arrays(xi*40+t*.11, y*168)
    nuvem = cv.remap(m.vento,u,v,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
    altura = _sat(1-(centro+.009*nuvem)**2/.0021)**3
    densidade = _suave((d-56)/160)*altura*(.054+.19*brilho)*_sat(.8+.42*nuvem)
    cor = np.float32(clima.horizonte)*np.float32([.95,.95,1.])
    im[a:b] = _byte(_mistura(im[a:b],cor,densidade))


def _regiao(m,c,t,total,h,esquerda,direita):
    w = direita-esquerda
    clima = CLIMAS[c.luz]
    ox,oy,oz,f,yaw,linha = camera(c,t,total,h)
    centro = total*.5-esquerda
    xi = ((np.arange(w,dtype=np.float32)+.5-centro)/f+yaw)[None,:]
    yi = (linha-np.arange(h,dtype=np.float32)-.5)/f
    # Malha adaptativa em distância logarítmica. Cada coluna cruza o relevo
    # em coordenadas do mundo, inclusive quando a câmera avança lateralmente.
    origem = int(np.searchsorted(m.z,oz+oy*.55))
    linhas = np.arange(origem,LINHAS,dtype=np.float32)
    dist = m.z[origem:]-oz
    escala = (LARGURA-1)/2
    col = ((ox+xi*dist[:,None])/(m.z[origem:,None]+ORIGEM)/LADO+1)*escala
    alt = cv.remap(m.altura,col,np.broadcast_to(linhas[:,None],col.shape),cv.INTER_LINEAR,
                   borderMode=cv.BORDER_REPLICATE)
    del col
    def solo(angulos, olho):
        visivel,d,lin = _projetar(alt,dist,linhas,f,olho,angulos)
        xx = ((ox+xi*d)/(d+oz+ORIGEM)/LADO+1)*escala
        rgb = cv.remap(m.cores,xx,lin,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
        return rgb,d,visivel
    def ceu(angulos):
        xx = (xi+1)*((m.ceu.shape[1]-1)*.5)
        yy = (1-angulos[:,None])*(m.ceu.shape[0]-1)
        return cv.remap(m.ceu,np.broadcast_to(xx,(len(angulos),w)),np.broadcast_to(yy,(len(angulos),w)),
                        cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
    terreno,prof,vis = solo(yi,oy)
    inicio = max(0,min(h-1,math.ceil(linha-.5)))
    saida = ceu(yi)
    cv.copyTo(terreno,vis.astype(np.uint8),saida)
    del terreno
    inclinacao = np.maximum(.0001,-yi[inicio:])
    d_lago = oy/inclinacao[:,None]
    agua = (prof[inicio:] > d_lago) | ~vis[inicio:]
    # Câmara virtual abaixo do plano da água, com a geometria submersa recortada.
    reflexos,dr,vr = solo(inclinacao,-oy)
    espelho = ceu(inclinacao)
    cv.copyTo(reflexos,vr.astype(np.uint8),espelho)
    del reflexos, alt, vr
    _bosque(m,saida,prof,espelho,dr,ox,oy,oz,f,yaw,linha,inicio,agua,d_lago,centro)
    x = ox+xi*d_lago
    z = np.broadcast_to(oz+d_lago,x.shape)
    ond,ond2 = _ondas(m,x,z,d_lago,t)
    u = np.arange(w,dtype=np.float32)[None,:]+f*.0035*ond2
    v = np.arange(h-inicio,dtype=np.float32)[:,None]+f*.0105*ond
    refletido = cv.remap(espelho,u,v,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
    fresnel = .37+.63*(1-inclinacao[:,None])**4
    lago = _mistura(clima.agua,refletido,fresnel)
    # Réstia solar estreita na direção especular, com cintilação das ondas.
    delta = xi-SOL_X+ond2*.009
    erro = np.abs(inclinacao[:,None]-SOL_Y+ond*.042)
    brilho = np.exp(-delta**2/(.00022+.003*inclinacao[:,None]**2) - erro*13)
    brilho *= _sat(ond*1.4+.45)*clima.forca
    lago += brilho[...,None]*np.float32(clima.sol)
    cv.copyTo(_byte(lago),agua.astype(np.uint8),saida[inicio:])
    np.minimum(prof[inicio:],d_lago,out=prof[inicio:])
    _neblina(saida,m,prof,xi,yi,oy,clima,t)
    return saida


def quadro(c,t,w,h):
    """Processa a resolução de entrega com faixas sobrepostas para limitar memória."""
    m = mundo(c.semente,c.luz)
    faixa = min(w,max(384,2_200_000//h))
    if faixa == w:
        return _regiao(m,c,t,w,h,0,w)
    saida = np.empty((h,w,3),np.uint8)
    margem = math.ceil(max(w,h)*.023)+2
    for inicio in range(0,w,faixa):
        fim = min(w,inicio+faixa)
        a,b = max(0,inicio-margem),min(w,fim+margem)
        trecho = _regiao(m,c,t,w,h,a,b)
        saida[:,inicio:fim] = trecho[:,inicio-a:fim-a]
    return saida
