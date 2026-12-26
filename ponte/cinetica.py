"""Contato, transferência de peso e resposta de tecido em coordenadas do ator."""
from functools import lru_cache
from math import exp, sin, hypot, sqrt
import numpy as np


HZ = 120


def suave(x):
    u = np.clip(x,0.,1.)
    return u*u*(3.-2.*u)


def inercia(cabeca,peito,escala,fps,cortes=None):
    """Molas amortecidas relativas às raízes, com solução exata entre amostras.

    A integração é feita uma vez na linha do tempo de origem. A câmera, a
    cadência de exportação e a ordem dos pedidos de quadro não afetam o estado.
    """
    n = len(peito)
    if cortes is None:
        cortes = np.zeros(n,bool)
    vet = np.column_stack((cabeca,peito,peito))
    w = np.repeat([42.,27.,17.],2)
    amort = w*np.repeat([.56,.65,.52],2)
    freq = np.sqrt(w*w-amort*amort)
    r = np.exp(-amort/fps)
    a = r*np.cos(freq/fps)
    b = r*np.sin(freq/fps)/freq
    xx,xv,vx,vv = a+b*amort,b,-b*w*w,a-b*amort
    # Deslocamento instantâneo da âncora dividido em duas meias etapas
    # simétricas para que o arrasto não dependa do lado da amostragem.
    delta = np.diff(vet,axis=0)/np.maximum(.001,np.asarray(escala)[1:,None])
    estado = np.zeros_like(vet,dtype=np.float64)
    v = np.zeros(6)
    for i in range(1,n):
        if cortes[i]:
            v.fill(0)
            continue
        meia = delta[i-1]*.5
        x = estado[i-1]-meia
        estado[i] = xx*x+xv*v-meia
        v = vx*x+vv*v
    return np.tanh(estado/np.repeat([.092,.15,.22],2))


def tecido(x,y,u,mov,flexibilidade=1.):
    """Propaga o atraso da base à ponta preservando o comprimento de cada segmento."""
    if mov is None:
        return x,y
    dx,dy,ex,ey = mov[2:]
    pesos = suave((u-.19)/.8)
    k = u**1.24*flexibilidade
    vx = x+k*(67*dx*(1-pesos)+103*ex*pesos)
    vy = y+k*(96*dy*(1-pesos)+144*ey*pesos)
    tamanho = np.hypot(np.diff(x),np.diff(y))
    a,b = np.diff(vx),np.diff(vy)
    razao = tamanho/np.maximum(np.hypot(a,b),1.e-5)
    return x[0]+np.r_[0.,np.cumsum(a*razao)], y[0]+np.r_[0.,np.cumsum(b*razao)]


def _grupos(condicao):
    return np.flatnonzero(np.diff(np.r_[False,condicao,False])).reshape(-1,2)


def firmar(pe,solo,escala,fps,valido=None):
    """Estabiliza trechos de contato sem prender o balanço nem o salto."""
    n = len(pe)
    saida = pe.copy()
    tol = .009 if valido is None else .022
    apoio = np.abs(pe[:,1]-solo)<=tol*escala
    if valido is not None:
        apoio &= valido
    if n>1:
        limite = .94 if valido is None else .53
        apoio &= np.abs(np.gradient(pe[:,0]))*fps<limite*escala
    margem = max(1,round(fps*.058))
    grupos = list(_grupos(apoio))
    for i,(a,b) in enumerate(grupos):
        if b-a<max(2,round(fps*.036)):
            continue
        alvo = np.median(pe[a:b,0])
        if np.max(np.abs(pe[a:b,0]-alvo))>.098*escala:
            continue
        l = max(0,a-margem,(grupos[i-1][1]+a)//2 if i else 0)
        r = min(n,b+margem,(grupos[i+1][0]+b)//2 if i+1<len(grupos) else n)
        k = np.arange(l,r)
        peso = suave((k-l+1)/(a-l+1))*suave((r-k)/(r-b+1))
        if valido is not None:
            peso *= valido[l:r]
        # Fora do apoio, conserva a elevação da passada.
        saida[l:r,0] += peso*(alvo-pe[l:r,0])
        saida[l:r,1] += peso*(solo-np.median(pe[a:b,1]))
        saida[a:b,1] = solo
    return saida


def _pouso(tempo,pe,lado):
    """Absorve o impulso com a perna dianteira e recupera a guarda em dois passos."""
    t = tempo
    original = pe.copy()
    def alvo(a,b):
        return suave((t-a)/(b-a))
    def fase(ini,fim,x0,x1,elev):
        u = alvo(ini,fim)
        return np.column_stack((x0+(x1-x0)*u,-.051-elev*4*u*(1-u)))
    def x(ti):
        return original[round(ti*HZ),0]
    if lado==0:
        apoio = fase(5.49,5.85,x(5.34),x(6.),.109)
        guarda = fase(6.94,7.15,x(6.96),x(7.51),.066)
    else:
        apoio = fase(5.31,5.55,x(5.34),x(6.),.109)
        guarda = fase(7.16,7.35,x(6.96),x(7.51),.052)
    k = alvo(5.24,5.34)*(1-alvo(6.02,6.11))
    pe += (apoio-pe)*k[:,None]
    pe += (guarda-pe)*alvo(6.83,6.95)[:,None]


@lru_cache(maxsize=3)
def _trilha(lado):
    """Guarda somente correções, independentes da resolução e da câmera."""
    if lado:
        import duelo
        t = np.arange(HZ*9+1)/HZ
        poses = [duelo._ator(float(x),lado,0,(0.,1.,0.)) for x in t]
    else:
        import acao
        t = np.arange(HZ*8+1)/HZ
        poses = [acao._pose(float(x),0,0,(0.,1.,0.)) for x in t]
    pontos = lambda nome:np.asarray([p[nome] for p in poses])
    movimento = inercia(pontos('cabeca'),pontos('peito'),np.ones(len(t)),HZ)
    dados = [movimento]
    for i,suf in enumerate(('','2')):
        pe = pontos('tornozelo'+suf)
        travado = firmar(pe,-.051,1.,HZ)
        if not lado:
            _pouso(t,travado,i)
        # Ao passar perto do ombro, um deslocamento mínimo da mão pode
        # inverter a dobra do cotovelo. Suavizar a direção em ângulo contínuo
        # dá à mão um arco curto ao redor da articulação durante a passagem.
        mao = pontos('mao'+suf)-pontos('ombro'+suf)
        dist = np.linalg.norm(mao,axis=1)
        ang = np.unwrap(np.arctan2(mao[:,1],mao[:,0]))
        janela = np.hanning(33)
        filtro = np.convolve(np.pad(ang,(16,16),mode='edge'),janela/janela.sum(),mode='valid')
        k = suave((.18-dist)/.113)
        ang += k*(filtro-ang)
        raio = np.maximum(dist,.049)
        guia = raio[:,None]*np.column_stack((np.cos(ang),np.sin(ang)))
        dados.extend((travado-pe,guia,k))
    return np.column_stack(dados)


def aplicar(p,t,lado):
    """Resolve novamente as cadeias de dois ossos após ajustar os apoios."""
    from acao import deslocar,elo
    trilha = _trilha(lado)
    x = max(0.,min(t*HZ,len(trilha)-1.))
    i = int(x)
    dados = trilha[i]+(trilha[min(i+1,len(trilha)-1)]-trilha[i])*(x-i)
    p['inercia'] = tuple(dados[:6])
    s = p['s']
    dt = t-(6.08 if lado else 5.34)
    # Flexão e retorno amortecidos após a aterrissagem. A altura mínima
    # deixa espaço para o joelho mesmo quando a coxa está na vertical.
    dy = s*.026*sin(33*dt)*exp(-11*dt) if 0<dt<.47 else 0.
    limite = p['piso']-.278*s-p['quadril'][1]
    if limite-dy<.018*s:
        dy -= .25*max(0.,.018*s+dy-limite)**2/(.018*s) if dy-limite<.018*s else dy-limite
    if dy:
        for nome in ('quadril','peito','cabeca','ombro','ombro2','cotovelo','cotovelo2','mao','mao2'):
            p[nome] = deslocar(p[nome],0,dy)
    for j,suf in enumerate(('','2')):
        dx,dy,mx,my,k = dados[6+5*j:11+5*j]
        pe = p['tornozelo'+suf]
        jo,tor = elo(p['quadril'],deslocar(pe,dx*s,dy*s),.24*s,1)
        p['joelho'+suf],p['tornozelo'+suf] = jo,tor
        # Ao plantar, gire a sola para o piso em vez de encurtar o pé.
        tx,ty = p['ponta'+suf]
        comprimento = hypot(tx-pe[0],ty-pe[1])
        v = min(ty-pe[1],p['piso']-.017*s-tor[1])
        p['ponta'+suf] = deslocar(tor,sqrt(max(0.,comprimento**2-v*v)),v)
        if k>1.e-6:
            om = p['ombro'+suf]
            cot,mao = elo(om,deslocar(om,mx*s,my*s),.154*s,-1)
            p['cotovelo'+suf],p['mao'+suf] = cot,mao
    return p


def tratar(pontos,escala,fps):
    """Prepara uma trilha COCO18 já normalizada em pixels, sem alterar a fonte."""
    p = pontos.copy()
    n = len(p)
    s = max(1.,escala)
    tronco = p[:,[1,2,5,8,11]]
    presentes = tronco[...,2]>.1
    # Um corte não deve produzir uma travessia artificial de toda a tela.
    mudanca = np.linalg.norm(np.diff(tronco[...,:2],axis=0),axis=2)
    comum = presentes[1:]&presentes[:-1]
    salto = np.sum((mudanca>.47*s)&comum,axis=1)
    cortes = np.r_[False,salto>=np.maximum(2,comum.sum(axis=1)*.66)]
    for j in range(18):
        ponto = p[:,j]
        for a,b in _grupos(ponto[:,2]<=.1):
            if a==0 or b==n or b-a>min(6,int(fps*.125)) or cortes[a:b+1].any():
                continue
            ini,fim = ponto[a-1],ponto[b]
            if np.linalg.norm(ini[:2]-fim[:2])>.29*s or min(ini[2],fim[2])<.21:
                continue
            k = np.arange(1,b-a+1)[:,None]/(b-a+1)
            ponto[a:b] = ini+(fim-ini)*k
            ponto[a:b,2] = min(ini[2],fim[2])*.76
    # A média simétrica cancela o atraso. A influência cai com a velocidade
    # para reter poses de ataque, pausas e mudanças deliberadas de direção.
    if n>=3:
        pos = p[...,:2]
        viz = (pos[2:]+pos[:-2])*.5
        err = viz-pos[1:-1]
        d = np.linalg.norm(err,axis=2)/s
        v = np.linalg.norm(pos[2:]-pos[:-2],axis=2)*fps/(2*s)
        ok = (p[2:,:,2]>.1)&(p[1:-1,:,2]>.1)&(p[:-2,:,2]>.1)
        ok &= ~(cortes[1:-1]|cortes[2:])[:,None]
        ok &= (pos[2:]!=pos[1:-1]).any(axis=2)&(pos[1:-1]!=pos[:-2]).any(axis=2)
        peso = .49*(1-suave((d-.006)/.042))*(1-suave((v-.32)/1.13))
        peso = np.maximum(peso,.89*suave((.66-p[1:-1,:,2])/.46)*(1-suave(v/1.7)))
        pos[1:-1] += (peso*ok)[...,None]*err

    pes = p[:,[10,13],:]
    vis = pes[...,2]>.1
    piso = float(np.percentile(pes[...,1][vis],95)) if vis.any() else None
    if piso is not None:
        for j in (10,13):
            valido = (p[:,j,2]>.1)&~cortes
            p[:,j,:2] = firmar(p[:,j,:2],piso,s,fps,valido)
        # Compressão breve do tronco após uma queda detectada. O deslocamento
        # independe dos pulsos e dos tornozelos, preservando mãos e apoios.
        if n>=3 and fps>=12:
            y = np.max(np.where(vis,pes[...,1],-np.inf),axis=1)
            contato = (np.abs(y-piso)<.021*s)&vis.any(axis=1)
            ultimo = -fps
            for j in np.flatnonzero(contato[1:]&~contato[:-1])+1:
                a = max(0,j-max(2,round(fps*.12)))
                if (j-ultimo<fps*.24 or cortes[a:j+1].any() or not vis[a:j+1].any(axis=1).all()
                        or np.min(y[a:j])>piso-.09*s):
                    continue
                energia = min(1.,(y[j]-y[a])*fps/((j-a)*s*2.2))
                if energia<.18:
                    continue
                ultimo = j
                fim = min(n,j+round(.36*fps))
                proximos = np.flatnonzero(cortes[j:fim])
                if len(proximos):
                    fim = j+proximos[0]
                t = np.arange(fim-j)/fps
                dy = .024*s*energia*np.exp(-14*t)*np.sin(32*t)
                for k in (0,1,2,5,8,11,14,15,16,17):
                    p[j:fim,k,1] += dy*(p[j:fim,k,2]>.1)
    pescoco = np.where(p[:,1,2:3]>.1,p[:,1,:2],(p[:,2,:2]+p[:,5,:2])*.5)
    cabeca = np.where(p[:,0,2:3]>.1,p[:,0,:2],pescoco)
    valido = (p[:,1,2]>.1)|((p[:,2,2]>.1)&(p[:,5,2]>.1))
    reinicio = cortes|~valido|np.r_[False,~valido[:-1]]
    mov = inercia(cabeca,pescoco,np.full(n,s),fps,reinicio)
    return p,mov,piso,cortes


def tangentes(p,cortes=None):
    """Tangentes harmônicas por coordenada. Nunca extrapolam os dois extremos."""
    d = np.diff(p[...,:2],axis=0)
    val = (p[:-1,...,2]>.1)&(p[1:,...,2]>.1)
    d[~val] = 0
    if cortes is not None:
        d[cortes[1:]] = 0
    m = np.zeros_like(p[...,:2])
    if len(d):
        m[0],m[-1] = d[0],d[-1]
    if len(d)>1:
        a,b = d[:-1],d[1:]
        np.divide(2*a*b,a+b,out=m[1:-1],where=(a*b>0))
    return m


def sombra(d,p,chao):
    """Cada bota escurece apenas a região de contato. A sombra difunde no salto."""
    s = p['s']
    pes = [p['tornozelo'+suf] for suf in ('','2')]
    distancia = max(0.,(chao-max(y for x,y in pes))/s-.051)
    x = .58*p['quadril'][0]+.21*(pes[0][0]+pes[1][0])
    for i in range(4):
        r = s*(.44-i*.067+.09*distancia)
        d.ellipse((x-r,chao-.061*r,x+r,chao+.061*r),(10,8,33,round(63/(1+distancia*5))))
    for px,py in pes:
        k = max(0.,1.-abs((chao-py)/s-.051)/.088)
        if k>0:
            d.ellipse((px-.067*s,chao-.012*s,px+.133*s,chao+.009*s),(7,4,24,round(193*k)))
