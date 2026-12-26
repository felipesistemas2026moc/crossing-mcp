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


def _canal(z):
    return 4 + .042*z + 6*np.sin(.046*z-.8)


# Profundidade, afastamento lateral do canal, raios e cota acima da água.
# As pontas alternam de lado para que o voo revele sucessivos planos de relevo.
ILHAS = ((32, 12, 7.4, 10, 3.8), (55, -13, 8, 11, 4.2),
         (78, 14, 8.8, 11, 2.9), (103, -12, 6.6, 9, 2.1),
         (130, 14, 9, 13, 3.4), (162, -16, 9, 15, 4.6),
         (193, 21, 13, 12, 3.7))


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
    for pos,lado,rx,rz,alto in ILHAS:
        a,b = np.searchsorted(z[:,0], (pos-rz*2,pos+rz*2))
        fatia = slice(a,b)
        u = (x[fatia]-float(_canal(pos))-lado+.64*medio[fatia])/rx
        v = (z[fatia]-pos+.4*fino[fatia])/rz
        relevo = alto*(1-u*u-v*v+.27*u*v) + .48*fino[fatia] + .39*medio[fatia]
        relevo += .17*ruido(x[fatia],z[fatia],.36)
        np.maximum(colina[fatia],relevo,out=colina[fatia])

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
    solo = np.maximum(colina,rocha)
    # Mantém livre um corredor de voo para todas as sementes, inclusive em órbita.
    canal = np.abs(x-_canal(z)) - 5 + .4*fino + 80*_suave((z-190)/55)
    return np.minimum(solo,canal), detalhe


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
    luz_lago: np.ndarray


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
    # Pinheiros maduros sobre as cristas e arbustos novos mais perto da água.
    altos = rng.uniform(2.3,6.9,len(a))
    altos *= 1+.67*_suave((altura[a,b]-.4)/2.8)*_suave((160-z[a,0])/130)
    arvores = np.column_stack([x[a,b],z[a,0],altura[a,b],altos,
                              sombra[a,b],rng.random(len(a))]).astype(np.float32)
    contato = np.zeros_like(altura,np.uint8)
    obstaculos = np.maximum(altura,0)
    for row,coluna,arv in zip(a,b,arvores):
        dx = 2*LADO*(arv[1]+ORIGEM)/(LARGURA-1)
        raio = max(1,round(.13*arv[3]/dx))
        ponto = (int(coluna),int(row))
        # Envoltória das copas para testar a direção solar na superfície do
        # lago. Cada ponto projeta uma sombra, mesmo fora do enquadramento.
        r = max(1,int(.64*raio))
        copa = obstaculos[row,max(0,coluna-r):coluna+r+1]
        np.maximum(copa,arv[2]+.84*arv[3],out=copa)
        if arv[4] > .08:
            cv.line(contato,ponto,(int(coluna)-raio,int(row)-raio*6),
                    int(30+arv[4]*48),raio,cv.LINE_AA)
        cv.ellipse(contato,ponto,(raio,max(1,raio//2)),0,0,360,74,-1,cv.LINE_AA)
    contato = cv.GaussianBlur(contato,(0,0),1.26)
    cores = cv.multiply(cores,cv.cvtColor(255-contato,cv.COLOR_GRAY2RGB),scale=1/255.)
    del Z, x, detalhe, sombra, cima, contato
    luz_lago = cv.GaussianBlur(_byte(255*_sombra(obstaculos,z)),(0,0),1.65)
    del obstaculos
    vento = rng.standard_normal((512,512),dtype=np.float32)
    vento = cv.GaussianBlur(vento,(0,0),.84)
    return Mundo(z[:,0],altura,cores,_firmamento(rng,clima),vento,arvores,luz_lago)


def _tempo(c,t):
    k = min(1.,max(0., t/c.duracao))
    u = .82*k + .18*k*k*(3-2*k)
    return 1-u if c.movimento == 'afastar' else u


def camera(c, t, w, h):
    """Voo em S. A câmera antecipa a próxima curva e raspa a água na saída."""
    u = _tempo(c,t)
    x0,y0,x1,y1,z0,z1,_,_ = c.camera
    forca = min(1.,c.intensidade)
    avanco = u*(125*forca+41*max(0.,c.intensidade-1))
    lado = c.movimento in ('lateral','orbita')
    curva = .046*avanco-.15
    x = float(_canal(avanco)) + (2.2*math.cos(curva)*forca if lado else 0.)
    mergulho = math.sin(math.pi*u)**2*forca
    olho = 16.2 - 10.95*mergulho - 4.1*u*forca
    f = .753*max(w,h)*(1+.24*(1-(z0+(z1-z0)*u))+.036*mergulho)
    yaw = .044+(.224 if lado else .161)*math.cos(curva)+.15*(x0+(x1-x0)*u-.5)
    linha = h*(.413+.129*mergulho+.056*u*forca+.13*(y0+(y1-y0)*u-.5))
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
    # Ondas de gravidade mais longas e duas frentes de marolas em sentidos
    # diferentes. As frequências menores que um pixel somem com a distância.
    fundo = vento(.38*x+.22*z+t*.55,z*2.9-t*1.48)
    misto = vento(1.8*x+.38*z+t*.9,z*11.8+t*2.2+.9*fundo)
    onda = vento(5.7*x-t*1.7,26*z+t*3.6)
    mascara = _sat(128/np.maximum(d,1))
    onda *= _sat(39/np.maximum(d,1))
    return (.62*fundo+misto+.54*onda)*mascara, (onda+.58*misto)*mascara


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


def _folhagem(m,img,visivel,dist,ox,oy,f,yaw,linha,centro,reflexo):
    """Sombra das agulhas em coordenadas métricas das copas próximas."""
    py,px = np.nonzero(visivel & (dist<76))
    for a in range(0,len(py),30000):
        pos = py[a:a+30000],px[a:a+30000]
        d = dist[pos]
        x = ox+((pos[1].astype(np.float32)-centro)/f+yaw)*d
        y = oy+(linha-pos[0].astype(np.float32))*d/f
        if reflexo:
            y = -y
        u = (x*6.5+.85*d)[:,None]
        v = (y*12-x*2.2)[:,None]
        folhas = cv.remap(m.vento,u,v,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
        agulhas = cv.remap(m.vento,u*3.5+v*.52,v*2,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
        ganho = (.49*folhas+.41*agulhas)*_sat((76-d[:,None])/49)
        cor = img[pos]
        img[pos] = _byte(cor*(1+ganho)+_sat(ganho-.21)**2*np.float32([68,55,12]))


def _bosque(m,saida,prof,espelho,dr,ox,oy,oz,f,yaw,linha,inicio,agua,d_lago,centro,t):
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
    vento = np.sin(x[ids]*.92+z[ids]*.47+1.7*t)
    ramos[...,0] += .009*th*vento[:,None]*(1-modelos[...,1])**2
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
    quina = (2+8*sorte[ids]**3+19*sol[ids])*(1-bruma)*_sat(tam[ids]/38)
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
            dist[visivel] = metros[visivel]
        cv.copyTo(cv.cvtColor(mascara,cv.COLOR_RGBA2RGB),visivel.astype(np.uint8),fundo)
        _folhagem(m,fundo,visivel,metros,ox,oy,f,yaw,linha if fundo is saida else linha-inicio,
                  centro,fundo is espelho)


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


def _aves(im,prof,espelho,dr,ox,oy,oz,f,yaw,linha,inicio,centro,t):
    """Bando em voo oblíquo, com batimentos individuais e trechos de planeio."""
    for i in reversed(range(8)):
        lado = (-1)**i
        j = (i+1)//2
        d = 105+lado*j*5.2+1.4*t-oz
        if d < 3:
            continue
        a = 10.1*t+2.3*i
        x = 28-7.7*t+j*4.1+1.3*math.cos(.81*t+i)
        y = 10.5+.76*j+.9*math.sin(.82*t+i)+.056*math.cos(a)
        tam = .97*f/d
        px = centro+f*((x-ox)/d-yaw)
        if px < -tam or px >= im.shape[1]+tam:
            continue
        batida = .08+.65*math.sin(a)*min(1.,max(0.,.68+math.sin(t+i)))
        curva = .14*math.sin(.85*t-.72*i)
        asa = np.float32([[-1,batida],[-.51,.52*batida+.13],[0,.02],
                          [.51,.52*batida+.13],[1,batida],[.52,.49*batida+.024],
                          [.15,-.05],[0,-.13],[-.15,-.05],[-.52,.49*batida+.024]])
        asa[:,1] += curva*asa[:,0]
        asa[:,0] *= 1-.32*batida**2
        cor = (35+int(d*.24),43+int(d*.23),48+int(d*.24))
        for img,dist,sinal,base in ((im,prof,-1,linha),(espelho,dr,1,linha-inicio)):
            py = base+f*(oy+sinal*y)/d
            if py < -tam or py >= img.shape[0]+tam:
                continue
            if d > dist[min(max(0,int(py)),len(img)-1),min(max(0,int(px)),img.shape[1]-1)]:
                continue
            pontos = np.rint((asa*(tam,tam*sinal)+(px,py))*16).astype(np.int32)
            cv.fillPoly(img,[pontos],cor,lineType=cv.LINE_AA,shift=4)


def _luz(im,xi,yi,clima):
    """Espalhamento da luz solar na névoa entre os planos das árvores."""
    a,b = np.searchsorted(-yi,(-SOL_Y-.31,-SOL_Y+.31))
    l,r = np.searchsorted(xi[0],(SOL_X-.31,SOL_X+.31))
    if a >= b or l >= r:
        return
    raios = (xi[:,l:r]-SOL_X)**2+(yi[a:b,None]-SOL_Y)**2
    halo = _sat(1-raios/.095)**3
    halo *= (.096+.19*np.exp(-raios*405))*clima.forca
    recorte = im[a:b,l:r]
    efeito = halo[...,None]*(np.float32(clima.sol)/255)
    recorte[:] = _byte(recorte+(255-recorte)*efeito)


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
        # Textura de fraturas em coordenadas da encosta. A amostragem segue
        # o ponto de interseção, inclusive na vista virtual abaixo da água.
        perto = (d<150)&visivel
        if perto.any():
            pedra = cv.remap(m.vento,xx*2.31-lin,lin*2.8+.25*xx,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
            filao = cv.remap(m.vento,xx*.66-lin*.16,lin*.51+.08*xx,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
            k = _sat((150-d[perto])/110)*(.38*pedra[perto]+.22*filao[perto])
            rgb[perto] = _byte(rgb[perto]*(1+k[:,None]))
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
    _bosque(m,saida,prof,espelho,dr,ox,oy,oz,f,yaw,linha,inicio,agua,d_lago,centro,t)
    _aves(saida,prof,espelho,dr,ox,oy,oz,f,yaw,linha,inicio,centro,t)
    x = ox+xi*d_lago
    z = np.broadcast_to(oz+d_lago,x.shape)
    ond,ond2 = _ondas(m,x,z,d_lago,t)
    u = np.arange(w,dtype=np.float32)[None,:]+f*.0047*ond2
    v = np.arange(h-inicio,dtype=np.float32)[:,None]+f*.016*ond
    refletido = cv.remap(espelho,u,v,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
    fresnel = .37+.63*(1-inclinacao[:,None])**4
    lago = _mistura(clima.agua,refletido,fresnel)
    # A cor em águas rasas segue a cota real do leito. O vento recorta a
    # linha de espuma contra as pedras na mesma escala espacial do reflexo.
    ix = (x/(z+ORIGEM)/LADO+1)*escala
    iz = np.log1p(z/ORIGEM)/PASSO
    leito = cv.remap(m.altura,ix,iz,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
    incid = cv.remap(m.luz_lago,ix,iz,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE).astype(np.float32)/255.
    incid += (1-incid)*_suave((d_lago-210)/50)
    raso = _sat((leito+3)/3)*_sat((165-d_lago)/95)
    espuma = _sat((leito+.35+.14*ond)/.36)*_sat(.41+.83*ond2)*raso
    lago += raso[...,None]*np.float32([5,22,17])+espuma[...,None]*50
    lago *= (.78+.22*incid)[...,None]
    # Réstia solar estreita na direção especular, com cintilação das ondas.
    delta = xi-SOL_X+ond2*.009
    erro = np.abs(inclinacao[:,None]-SOL_Y+ond*.042)
    brilho = np.exp(-delta**2/(.00022+.003*inclinacao[:,None]**2) - erro*13)
    brilho *= _sat(ond*1.42+.48)*clima.forca
    brilho *= _sat((dr-d_lago)/40+.05)
    brilho += _sat((ond-.39)*4)*np.exp(-delta**2*115-erro*8)*.74*_sat((dr-d_lago)/30)
    lago += (brilho*incid)[...,None]*np.float32(clima.sol)
    cv.copyTo(_byte(lago),agua.astype(np.uint8),saida[inicio:])
    np.minimum(prof[inicio:],d_lago,out=prof[inicio:])
    _neblina(saida,m,prof,xi,yi,oy,clima,t)
    _luz(saida,xi,yi,clima)
    return saida


def _faixas(c,t,w,h):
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


def quadro(c,t,w,h):
    """Inclinação da câmera nas curvas com recorte fixo para evitar bordas."""
    saida = _faixas(c,t,w,h)
    u = _tempo(c,t)
    r0,r1 = c.camera[6:]
    voo = min(c.intensidade,1.)*(3.2 if c.movimento in ('orbita','lateral') else 2.1)
    angulo = r0+(r1-r0)*u + voo*math.sin(2*math.pi*u)
    maximo = min(7.,max(abs(r0),abs(r1))+voo)
    if maximo == 0:
        return saida
    zoom = 1+max(w/h,h/w)*math.sin(math.radians(maximo))
    mat = cv.getRotationMatrix2D(((w-1)*.5,(h-1)*.5), np.clip(angulo,-7.,7.),zoom)
    return cv.warpAffine(saida,mat,(w,h),flags=cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
