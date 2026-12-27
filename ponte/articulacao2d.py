"""Shared forward kinematics for rendering, prop registration and contact checks."""
from bisect import bisect_right
from math import ceil, hypot, sqrt

import cv2 as cv
import numpy as np


def inicio(c):
    return c.atraso+c.poses[0].segundo


def validar_grafo(p):
    by={c.nome:c for c in p.camadas}
    def ancora(nome,rotulo,a,b):
        c=by.get(nome)
        if (not c or rotulo not in c.poses[0].ancoras or a<inicio(c) or
                b>(c.fim or p.duracao) or a>=(c.fim or p.duracao)):
            raise ValueError(f'PLANO_ANCORA: {nome}.{rotulo} ausente ou fora de tempo.')
    if sum(len(c.instancias) for c in p.camadas)>96:
        raise ValueError('PLANO_INSTANCIA: use até 96 cópias no plano.')
    for c in p.camadas:
        if any(inicio(c)+i.defasagem>=(c.fim or p.duracao) for i in c.instancias):
            raise ValueError('PLANO_INSTANCIA: defasagem fora da camada.')
        if c.pai:
            ancora(c.pai,c.encaixe,inicio(c),c.fim or p.duracao)
            pai=c.pai
            seen={c.nome}
            while pai:
                if pai in seen or pai not in by:
                    raise ValueError('PLANO_HIERARQUIA: ciclo ou pai ausente.')
                seen.add(pai)
                pai=by[pai].pai
    for e in p.efeitos:
        if e.ancora:ancora(e.seguir,e.ancora,e.inicio,e.fim)
        if e.seguir_destino:ancora(e.seguir_destino,e.ancora_destino,e.inicio,e.fim)
    for k in p.contatos:
        if k.inicio>=p.duracao or (k.fim is not None and not k.inicio<k.fim<=p.duracao):
            raise ValueError('PLANO_CONTATO: intervalo inválido.')
        if bool(k.outra)!=bool(k.oposta) or (k.outra and k.alvo is not None):
            raise ValueError('PLANO_CONTATO: use alvo fixo ou outra e oposta em conjunto.')
        if k.fim is None and not k.outra and k.alvo is None:
            raise ValueError('PLANO_CONTATO: para avaliar deriva, forneça fim.')
        ancora(k.camada,k.ancora,k.inicio,k.fim or k.inicio)
        if k.outra:ancora(k.outra,k.oposta,k.inicio,k.fim or k.inicio)
    membros=set()
    for k in p.cadeias:
        a,b=by.get(k.primeiro),by.get(k.segundo)
        if not a or not b or b.pai!=a.nome or a.nome in membros or b.nome in membros:
            raise ValueError('PLANO_IK: informe dois segmentos exclusivos, com o segundo ligado ao primeiro.')
        membros.update([a.nome,b.nome])
        if (a.papel=='plano' or a.instancias or inicio(a)!=inicio(b) or
                (a.fim or p.duracao)!=(b.fim or p.duracao) or any(
                pose.centro!=(.5,.5) or pose.arco!=(0,0) for pose in b.poses)):
            raise ValueError('PLANO_IK: use peças simultâneas, segundo segmento centrado no encaixe.')
        ancora(k.segundo,k.ponta,inicio(b),b.fim or p.duracao)
        if k.alvos[0].segundo!=inicio(a) or k.alvos[-1].segundo>(a.fim or p.duracao) or any(
                m.segundo>=n.segundo for m,n in zip(k.alvos,k.alvos[1:])):
            raise ValueError('PLANO_IK: ordene os alvos desde o início da peça.')
    if (p.contatos or p.cadeias) and p.tipo!='anime':
        raise ValueError('PLANO_IK: use cadeias e contatos em anime.')


def interp(a,b,k):
    return (1-k)*np.asarray(a)+k*np.asarray(b)


def sample(keys,t):
    i=bisect_right(keys,t,key=lambda x:x.segundo)-1
    a=keys[max(0,i)]
    if i<0 or i+1>=len(keys):return a,a,0.
    b=keys[i+1]
    return a,b,(t-a.segundo)/(b.segundo-a.segundo)


class Estado:
    """The affine matrix maps cell pixels into the shot before camera motion."""
    def __init__(self,c,t,dims,tela,painel=0,pai=None,copia=None):
        W,H=tela
        self.local=t-c.atraso-(0 if copia is None else copia.defasagem)
        p,q,k=sample(c.poses,self.local)
        k={'linear':k,'suave':k*k*(3-2*k),'antecipar':k*k,'frear':1-(1-k)**2,'segurar':0.}[p.curva]
        self.desenho=q if p.pontos and k>=.5 else p
        self.marcos=interp(p.pontos,q.pontos,k)
        centro=interp(p.centro,q.centro,k)+np.array(p.arco)*4*k*(1-k)
        altura,ang,alfa,sombra,chao=interp(
            [p.altura,p.giro,p.opacidade,p.sombra,p.chao],
            [q.altura,q.giro,q.opacidade,q.sombra,q.chao],k)
        # A cut to another drawing also swaps all its local landmarks. Only
        # blend within a cel or when a registered mesh has actually moved.
        av=k if p.pontos or p.celula==q.celula else 0.
        self.anchors={n:interp(v,q.ancoras[n],av) for n,v in p.ancoras.items()}
        iw,ih=dims
        nx,ny=c.grade
        row,col=divmod(self.desenho.celula-1,nx)
        self.x,self.y=iw*col//nx,ih*row//ny
        w,h=iw*(col+1)//nx-self.x,ih*(row+1)//ny-self.y
        self.dim=(w,h)
        self.pivo=interp(p.pivo,q.pivo,av)*self.dim
        self.tela=np.asarray(tela)
        self.painel=painel
        if copia is not None:
            altura*=copia.escala
            centro+=copia.deslocamento
            chao+=copia.deslocamento[1]
            alfa*=copia.opacidade
        self.sombra,self.chao=sombra,chao
        self.alfa=alfa
        if c.papel=='plano':
            scale=max(W*(.552 if painel else 1)/w,H/h)
            cx={-1:.25,0:.5,1:.75}[painel]*W
            m=np.float32([[scale,0,cx-w*scale*.5],[0,scale,(H-h*scale)*(.245 if painel else .5)]])
            if not painel and 'alvo_inserto' in self.anchors:
                # The point of interest can be a fingertip, eye or the space
                # between two hands. Only pan within real image bounds.
                u,v=self.anchors['alvo_inserto']
                m[0,2]=np.clip(cx-w*scale*u,W-w*scale,0)
                m[1,2]=np.clip(H*.5-h*scale*v,H-h*scale,0)
            if c.espelhar:
                m[0,0]*=-1
                m[0,2]+=scale*(w-1)
            self.m=m
            self.heranca=m[:,:2]/scale
            return
        local=cv.getRotationMatrix2D((0,0),float(ang),1.)[:,:2]
        if c.espelhar != self.desenho.inverter_vista:local[:,0]*=-1
        if pai is None:
            self.centro=centro*self.tela
        else:
            self.centro=pai.ponto(c.encaixe)+pai.heranca@((centro-.5)*self.tela)
            local=pai.heranca@local
            self.alfa*=pai.alfa
        self.heranca=local*(altura/c.poses[0].altura)
        self.altura=altura*hypot(*local[:,0])
        if self.altura>16 or np.max(np.abs(self.centro))>max(tela)*100:
            raise ValueError('PLANO_ESCALA: escala ou deslocamento acumulado excessivo.')
        linear=local*(altura*H/h)
        self.m=np.column_stack((linear,self.centro-linear@self.pivo))

    def uv(self,xy):
        return self.m@[*np.multiply(xy,self.dim),1.]

    def ponto(self,nome):
        return self.uv(self.anchors[nome])

    def orientar(self,origem,ponta,alvo):
        antes=self.ponto(ponta)-self.centro
        depois=alvo-origem
        denom=np.linalg.norm(antes)*np.linalg.norm(depois)
        if denom<1.e-12:raise ValueError('PLANO_IK: segmento degenerado.')
        co,si=(antes@depois)/denom,(antes[0]*depois[1]-antes[1]*depois[0])/denom
        rot=np.array([[co,-si],[si,co]])
        self.heranca=rot@self.heranca
        self.centro=origem
        self.m[:,:2]=rot@self.m[:,:2]
        self.m[:,2]=self.centro-self.m[:,:2]@self.pivo

def resolver(a,b,junta,k,t):
    p,q,u=sample(k.alvos,t)
    alvo=interp(p.centro,q.centro,u*u*(3-2*u))*a.tela
    eixo=alvo-a.centro
    d=hypot(*eixo)
    eixo=eixo/d if d>1.e-9 else np.array([0.,1.])
    normal=np.array([-eixo[1],eixo[0]])*k.dobra
    l=hypot(*(a.ponto(junta)-a.centro))
    r=hypot(*(b.ponto(k.ponta)-b.centro))
    if min(l,r)<1.e-5:raise ValueError('PLANO_IK: a junta coincide com o pivô.')
    reach=max(1.e-8,min(l+r,max(d,abs(l-r))))
    err=abs(reach-d)/a.tela[1]
    if err>k.tolerancia+1e-8:
        raise ValueError(f'PLANO_IK: {k.segundo}.{k.ponta} fora de alcance em {t:.4f}s. Erro {err:.4f} da altura.')
    x=(reach*reach+l*l-r*r)/(2*reach)
    cotovelo=a.centro+eixo*x+normal*sqrt(max(0,l*l-x*x))
    a.orientar(a.centro,junta,cotovelo)
    b.orientar(cotovelo,k.ponta,a.centro+eixo*reach)
    return err


class Grafo:
    """Evaluate dependencies separately from back-to-front drawing order."""
    def __init__(self,p,dims,w,h):
        self.tela=(w,h)
        self.dims=dims
        self.layers={c.nome:c for c in p.camadas}
        self.painel={c.nome:(-1,1)[i] for i,c in enumerate(p.camadas[:2])} if p.tela_dividida else {}
        self.chains={k.primeiro:k for k in p.cadeias}
        self.order=[]
        seen=set()
        def visit(c):
            if c.nome in seen:return
            if c.pai:visit(self.layers[c.pai])
            seen.add(c.nome)
            self.order.append(c)
        for c in p.camadas:visit(c)

    def estados(self,t):
        states={}
        erros={}
        for c in self.order:
            if c.nome in states or t<inicio(c) or (c.fim is not None and t>=c.fim):continue
            a=Estado(c,t,self.dims[c.nome],self.tela,self.painel.get(c.nome,0),states.get(c.pai))
            states[c.nome]=a
            if c.nome in self.chains:
                k=self.chains[c.nome]
                filha=self.layers[k.segundo]
                b=Estado(filha,t,self.dims[filha.nome],self.tela,pai=a)
                erros[c.nome]=resolver(a,b,filha.encaixe,k,t)
                states[filha.nome]=b
        return states,erros

    def copias(self,c,t):
        for inst in c.instancias:
            if t>=inicio(c)+inst.defasagem:
                yield Estado(c,t,self.dims[c.nome],self.tela,copia=inst)


def articulados(p):
    by={c.nome:c for c in p.camadas}
    nomes=set()
    for k in p.cadeias:
        if len({a.centro for a in k.alvos})<2:continue
        chave=k.segundo
        while chave:
            nomes.add(chave)
            chave=by[chave].pai
    return nomes


def auditar(p,dims,tela,fps):
    g=Grafo(p,dims,*tela)
    n=round(p.duracao*fps)
    erros={k.primeiro:0. for k in p.cadeias}
    medidos={k.primeiro:0 for k in p.cadeias}
    controles=[]
    for k in p.contatos:
        a=round(k.inicio*fps) if k.fim is None else ceil(k.inicio*fps-1.e-8)
        b=a+1 if k.fim is None else min(n,ceil(k.fim*fps-1.e-8))
        if not a<b<=n:raise ValueError('PLANO_CONTATO: o contato não aparece na cadência escolhida.')
        if not k.outra and k.alvo is None and b-a<2:
            raise ValueError('PLANO_CONTATO: medir deriva exige ao menos dois quadros.')
        controles.append([k,a,b,None,0.,a])
    for i in range(n):
        if not p.cadeias and not any(a<=i<b for _,a,b,*_ in controles):continue
        estados,desvios=g.estados(i/fps)
        for nome,desvio in desvios.items():
            erros[nome]=max(erros[nome],desvio)
            medidos[nome]+=1
        for item in controles:
            k,a,b,base,maior,_=item
            if not a<=i<b:continue
            if any(x and (x not in estados or estados[x].alfa<=0) for x in (k.camada,k.outra)):
                raise ValueError(f'PLANO_CONTATO: camada ausente ou invisível no quadro {i}.')
            atual=estados[k.camada].ponto(k.ancora)
            if k.outra:alvo=estados[k.outra].ponto(k.oposta)
            elif k.alvo:alvo=np.multiply(k.alvo,tela)
            else:
                if base is None:item[3]=atual
                alvo=item[3]
            distancia=hypot(*(atual-alvo))/tela[1]
            if distancia>maior:item[4:]=[distancia,i]
    if any(n==0 for n in medidos.values()):
        raise ValueError('PLANO_IK: peça sem exposição na cadência solicitada.')
    contato=[]
    for k,a,b,_,erro,quadro in controles:
        ok=erro<=k.tolerancia+1.e-8
        if k.exigir and not ok:
            raise ValueError(f'PLANO_CONTATO: {k.camada}.{k.ancora} no quadro {quadro}, erro {erro:.4f} acima de {k.tolerancia:.4f}.')
        contato.append(dict(camada=k.camada,ancora=k.ancora,quadros=b-a,pior_quadro=quadro,
                            erro_maximo=round(erro,7),aprovado=bool(ok)))
    return dict(fps=fps,unidade='fração da altura antes da câmera',
                limite='Compara marcos declarados. Revise o desenho e as oclusões na prévia.',
                contatos=contato,erro_ik={k:round(v,7) for k,v in erros.items()})
