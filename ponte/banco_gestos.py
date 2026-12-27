"""Original, cast-independent choreography in a common horizontal stage. No embedded art."""
import numpy as np

# Seconds, pelvis x/y, thorax inclination, primary wrist, guard, stepping ankle and rear ankle.
# Coordinates use fractions of frame height. Solve elbows and knees on articulated arcs.
BASE=(0,.43,.59,.10,.64,.39,.54,.33,.57,.91,.29,.91)
BLOCOS={
 'avanco':('Preparação, passo de avanço, extensão do braço e retorno à guarda.',[
 BASE,(.35,.38,.65,-.14,.45,.48,.6,.36,.57,.91,.29,.91),
 (.62,.49,.61,.26,.58,.57,.75,.32,.63,.81,.29,.91),
 (.84,.60,.56,.41,.88,.39,.66,.45,.76,.87,.34,.88),
 (1.,.65,.599,.32,1.01,.397,.78,.44,.79,.91,.47,.89),
 (1.12,.66,.61,.29,1.01,.397,.8,.47,.79,.91,.49,.91),
 (1.4,.61,.62,.09,.79,.48,.79,.38,.79,.91,.49,.91),
 (1.76,.58,.58,.03,.76,.36,.69,.32,.72,.91,.49,.91),
 (2,.58,.59,.08,.77,.38,.7,.34,.72,.91,.49,.91)]),
 'bloqueio':('Guarda, interceptação de pulso, absorção de peso e recuperação.',[
 BASE,(.4,.46,.60,.14,.69,.42,.62,.34,.57,.91,.29,.91),
 (.76,.49,.61,.18,.722,.355,.64,.36,.63,.89,.29,.91),
 (1.,.5,.59,.18,16/9-1.01,.397,.66,.35,.66,.91,.29,.91),
 (1.12,.46,.622,-.1,.65,.42,.59,.35,.66,.91,.29,.91),
 (1.39,.39,.62,-.19,.57,.46,.54,.385,.64,.91,.23,.86),
 (1.71,.39,.58,.06,.57,.35,.5,.31,.54,.91,.23,.91),
 (2,.39,.59,.1,.58,.37,.52,.33,.54,.91,.23,.91)]),
 'esquiva':('Desvio baixo, passagem lateral e mudança de apoio.',[
 BASE,(.33,.44,.61,.07,.68,.36,.53,.34,.57,.91,.29,.91),
 (.61,.36,.63,-.5,.58,.37,.33,.38,.57,.91,.26,.91),
 (.92,.37,.706,.35,.65,.53,.37,.58,.57,.91,.26,.91),
 (1.18,.51,.72,.86,.78,.66,.38,.55,.67,.91,.26,.91),
 (1.49,.61,.63,.45,.89,.46,.6,.41,.78,.91,.41,.86),
 (1.79,.62,.58,.08,.81,.37,.76,.31,.78,.91,.48,.91),
 (2,.63,.59,.08,.86,.39,.75,.33,.78,.91,.48,.91)]),
 'salto':('Compressão, impulso, joelho elevado, aterrissagem e recuperação.',[
 BASE,(.32,.46,.68,.55,.37,.62,.29,.51,.57,.91,.29,.91),
 (.48,.49,.55,.34,.68,.23,.45,.41,.57,.91,.32,.86),
 (.72,.56,.41,.15,.66,.065,.54,.36,.75,.57,.41,.73),
 (.86,.62,.396,.08,.78,.12,.54,.36,.84,.50,.48,.67),
 (1.04,.683,.44,.25,.88,.14,.62,.385,.86,.675,.52,.73),
 (1.29,.76,.575,.32,1.01,.48,.75,.32,.91,.91,.64,.86),
 (1.45,.79,.697,.54,1.03,.715,.84,.47,.91,.91,.64,.91),
 (1.8,.79,.59,.15,1.01,.46,.92,.33,.91,.91,.64,.91),
 (2,.78,.59,.1,.99,.39,.90,.33,.91,.91,.64,.91)]),
}
CATALOGO={k:(v[0],[k]) for k,v in BLOCOS.items()}
CATALOGO.update({
 'interceptacao':('Dois atores, avanço contra bloqueio. Contato dos pulsos em 1 s.',['avanco','bloqueio']),
 'contratempo':('Dois atores, ataque alto e esquiva baixa.',['avanco','esquiva']),
 'aereo':('Dois atores, salto e defesa de guarda.',['salto','bloqueio'])})


def _dobrar(a,b,r,sentido):
    v=b-a
    norma=np.maximum(np.linalg.norm(v,axis=1,keepdims=True),.001)
    ort=v[:,::-1]*[1,-1]/norma
    return (a+b)/2+sentido*ort*np.sqrt(np.maximum(0,r*r-(norma/2)**2))


def _solo(nome,t):
    keys=np.asarray(BLOCOS[nome][1],float)
    i=np.searchsorted(keys[:,0],t,side='right').clip(1,len(keys)-1)
    u=((t-keys[i-1,0])/(keys[i,0]-keys[i-1,0])).clip(0,1)[:,None]
    # Shape preserving Hermite. A stationary foot is held throughout the support phase.
    m=np.diff(keys,axis=0)/np.diff(keys[:,0])[:,None]
    tan=np.zeros_like(keys)
    same=m[:-1]*m[1:]>0
    tan[1:-1]=np.divide(2*m[:-1]*m[1:],m[:-1]+m[1:],out=np.zeros_like(m[:-1]),where=same)
    y=keys[i-1]+(keys[i]-keys[i-1])*(u*u*(3-2*u))
    y+=u*(1-u)*((1-u)*tan[i-1]-u*tan[i])*(keys[i,0]-keys[i-1,0])[:,None]
    q=np.zeros((len(t),18,2))
    hip=y[:,1:3]
    angle=y[:,3]
    up=np.column_stack([np.sin(angle),-np.cos(angle)])
    q[:,1]=hip+.207*up
    q[:,0]=q[:,1]+.109*up+[.028,0]
    for j,k in enumerate([2,5]):
        q[:,k]=q[:,1]+[.041*(1-2*j),.014]
        q[:,k+2]=y[:,4+j*2:6+j*2]
        q[:,k+1]=_dobrar(q[:,k],q[:,k+2],.156,-1)
        q[:,k+6]=hip+[.027*(1-2*j),0]
        q[:,k+8]=y[:,8+j*2:10+j*2]
        q[:,k+7]=_dobrar(q[:,k+6],q[:,k+8],.19,1)
    q[:,14:]=q[:,0:1]+np.array([[.013,-.013],[-.018,-.014],[.028,.004],[-.043,.004]])
    q[:,:,0]*=9/16
    return q


def criar(nome,fps=12):
    if nome not in CATALOGO:raise ValueError('COREOGRAFIA_AUSENTE: consulte catalogo_coreografias.')
    t=np.arange(2*fps)/fps
    dados=[]
    for i,k in enumerate(CATALOGO[nome][1]):
        q=_solo(k,t)
        if i:q[:,:,0]=1-q[:,:,0]
        dados.append(q)
    a=np.stack(dados,axis=1)
    return np.concatenate((a,np.ones_like(a[:,:,:,:1])),axis=-1)


def treinar_base():
    """Rebuild from only original articulated motion. Withhold the complete landing sequence."""
    import rede_gesto as rg
    def lote(nomes):
        return np.concatenate([rg._lote(criar(nome,hz),1280,720)
                               for nome in nomes for hz in (12,16,20,24,30,40,48,50,60)])
    return rg.construir(lote(['avanco','bloqueio','esquiva']),lote(['salto']),
                        dict(treino=['avanco','bloqueio','esquiva'],teste=['salto']))


if __name__=='__main__':
    import rede_gesto as rg
    obj=treinar_base()
    print(obj['meta'])
    with rg.ARQUIVO.open('xb') as out:out.write(rg._raw(obj))
