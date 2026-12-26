"""Dois atletas em metros. Y para cima, Z para a plateia, piso em Y=0."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import cos, sin, pi, sqrt, exp, ceil


ACOES = ('jab','direto','gancho','chute','giratorio','voadora','joelhada')
RESPOSTAS = ('contato','bloqueio','esquiva')
PADRAO = (
    (.60,0,'jab','esquiva',.85),
    (1.22,1,'direto','bloqueio',1.08),
    (1.89,0,'gancho','contato',1.04),
    (2.81,1,'giratorio','esquiva',1.19),
    (3.53,0,'chute','bloqueio',1.05),
    (4.39,1,'voadora','contato',1.15),
    (5.20,0,'direto','contato',1.28),
)
G = 9.81
COXA,CANELA = .452,.444
BRACO,ANTEBRACO = .326,.295
PE = .202
ACIMA = (0.,1.,0.)
LADOS = (('l',1),('r',-1))


def _sum(a,b):
    return a[0]+b[0],a[1]+b[1],a[2]+b[2]


def _dif(a,b):
    return a[0]-b[0],a[1]-b[1],a[2]-b[2]


def _mul(a,k):
    return a[0]*k,a[1]*k,a[2]*k


def _mais(a,b,k):
    return a[0]+b[0]*k,a[1]+b[1]*k,a[2]+b[2]*k


def _dot(a,b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def _norm(a):
    return sqrt(_dot(a,a))


def _unit(a):
    n = _norm(a)
    return _mul(a,1./n) if n>1.e-10 else ACIMA


def _mix(a,b,t):
    return _mais(a,_dif(b,a),t)


def _eixo(a,frente,lado,dx,dy,dz):
    return _mais(_mais(_mais(a,frente,dx),ACIMA,dy),lado,dz)


def _sat(x):
    return min(1.,max(0.,x))


def _curva(a,b,x):
    u = _sat((x-a)/(b-a))
    return u*u*(3.-2.*u)


def _limite(v,teto,faixa=.036):
    """Mínimo C¹. A perna desacelera antes de atingir a extensão total."""
    return min(v,teto)-.25*max(0.,faixa-abs(v-teto))**2/faixa


def _eixos(ator,ang=0.):
    s = 1-2*ator
    a,b = s*cos(ang),s*sin(ang)
    return (a,0.,b),(b,0.,-a)


def _alcance(origem,fim,a,b):
    v = _dif(fim,origem)
    return _mais(origem,_unit(v),min(a+b-.0002,max(abs(a-b)+.001,_norm(v))))


def _ik(origem,fim,polo,a,b):
    """Interseção de duas esferas, escolhendo a dobra no plano anatômico."""
    alvo = _alcance(origem,fim,a,b)
    v = _dif(alvo,origem)
    d = _norm(v)
    u = _mul(v,1/d)
    h = (a*a-b*b+d*d)/(2*d)
    normal = _mais(polo,u,-_dot(polo,u))
    if _norm(normal)<1.e-6:
        alt = ACIMA if abs(u[1])<.8 else (1.,0.,0.)
        normal = _mais(alt,u,-_dot(alt,u))
    return _mais(_mais(origem,u,h),_unit(normal),sqrt(max(0.,a*a-h*h))),alvo


@dataclass
class _Acao:
    segundo:float
    ator:int
    acao:str
    resposta:str
    intensidade:float
    inicio:float=0.
    fim:float=0.
    impacto:float|None=None
    impulso:float=0.

    @property
    def perna(self):
        return self.acao in ('chute','giratorio','voadora','joelhada')


def _planejar(golpes):
    if golpes is None:
        seq = [_Acao(*p) for p in PADRAO]
    else:
        if not isinstance(golpes,(list,tuple)) or not 1<=len(golpes)<=24:
            raise ValueError('A coreografia requer de 1 a 24 ações.')
        seq = []
        for entrada in golpes:
            if hasattr(entrada,'model_dump'):
                entrada = entrada.model_dump()
            if not isinstance(entrada,dict) or set(entrada)-{'acao','ator','segundo','resposta','intensidade'}:
                raise ValueError('Campos de golpe inválidos.')
            t,ator,nome = (entrada.get(k) for k in ('segundo','ator','acao'))
            resposta = entrada.get('resposta','contato')
            forca = entrada.get('intensidade',1.)
            if (type(t) not in (float,int) or not .55<=t<=29.2 or type(ator) is not int or ator not in (0,1)
                    or nome not in ACOES or resposta not in RESPOSTAS or type(forca) not in (int,float)
                    or not .5<=forca<=1.5):
                raise ValueError('Tempo, atleta, ação, defesa ou intensidade fora do intervalo.')
            seq.append(_Acao(float(t),ator,nome,resposta,float(forca)))
    for n,m in enumerate(seq):
        longo = m.acao in ('giratorio','voadora')
        if n:
            anterior = seq[n-1]
            dt = m.segundo-anterior.segundo
            minimo = .8 if longo else .55
            if dt<minimo-1.e-8:
                raise ValueError(f'Separe as ações {n} e {n+1} por pelo menos {minimo:g} s.')
            fronteira = anterior.segundo+dt*(.41 if longo else .52)
            anterior.fim = min(anterior.segundo+.60,fronteira)
            m.inicio = max(m.segundo-.58,fronteira)
        else:
            m.inicio = max(0.,m.segundo-.58)
        m.fim = m.segundo+.6
    return seq


def _fase(m,t):
    if t<=m.segundo:
        return max(-1.,(t-m.segundo)/(m.segundo-m.inicio))
    return min(1.,(t-m.segundo)/(m.fim-m.segundo))


def _janela(u,a,b,c,d):
    return _curva(a,b,u)*(1-_curva(c,d,u))


def _intervalo_voo(m):
    # Decolagem e aterrissagem pertencem à tomada, mesmo entre ataques rápidos.
    a = m.segundo-min(.315,.68*(m.segundo-m.inicio))
    b = m.segundo+min(.248,.78*(m.fim-m.segundo))
    return a,b


def _voo(m,t):
    if m.acao!='voadora':
        return 0.,0.
    a,b = _intervalo_voo(m)
    if not a<t<b:
        return 0.,0.
    return .5*G*(t-a)*(b-t),(t-a)/(b-a)


def _reacao(m,t):
    if m.impacto is None or t<=m.impacto:
        return 0.,0.
    # Resposta amortecida de dois centros de massa. A velocidade inicial
    # é o impulso normal dividido pela massa efetiva de cada região.
    dt = t-m.impacto
    fim = 1-_curva(.56,1.,_fase(m,t))
    quadril = m.impulso/(68*8)*sin(min(pi,8*dt))*exp(-4.2*dt)
    ombros = m.impulso/(22*11)*sin(11*dt)*exp(-5.7*dt)
    return fim*quadril,fim*ombros


def _base(m,t,i,inerte=False):
    u = _fase(m,t)
    ataque = i==m.ator
    f,l = _eixos(i)
    carga = _janela(u,-1.,-.62,-.62,-.10)
    acao = _janela(u,-.74,-.018,.015,.98)
    guarda = _janela(u,-.76,-.14,.11,.96)
    chute = ataque and m.perna
    salto,fase = _voo(m,t) if ataque else (0.,0.)
    giro = ataque and m.acao=='giratorio'
    cruzado = m.acao not in ('jab','gancho')
    esquiva = guarda if not ataque and not inerte and m.resposta=='esquiva' else 0.
    impulso,recuo = _reacao(m,t) if not ataque and not inerte else (0.,0.)
    signo = 1-2*i
    ritmo = 2*pi*(1.42*t+.24*i)
    centro = (-.685*signo,0.,.041*signo)
    # As botas de apoio têm coordenadas de mundo. O quadril pode viajar
    # entre elas sem arrastar o chão. No recuo há um passo e uma retomada.
    apoio = {}
    for sufixo,lado in LADOS:
        frente = lado==1
        avanco = .248 if frente else -.247
        if ataque and frente and m.acao=='joelhada':
            avancar = _janela(u,-1.,-.77,.82,1.)
            avanco += .136*avancar
            eleva = .065*4*avancar*(1-avancar)
        else:
            eleva = 0.
        apoio[sufixo] = _eixo(centro,f,l,avanco,.088+eleva,.137*lado)
    dx = .018*sin(ritmo*.5)
    lateral = .023*sin(ritmo)
    y = .865+.016*sin(ritmo+.32)
    incl = .168+.047*cos(ritmo)
    flex = .012*sin(ritmo*.53)
    yaw = .49+.079*sin(ritmo*.63)
    bacia = .21
    if ataque:
        escala = .88+.12*m.intensidade
        dx += -.092*carga+acao*(.421 if m.acao=='joelhada' else .262 if chute else .192)*escala
        y += -.128*carga+(.069 if chute else -.013)*acao
        lateral += .086*acao if chute else (.054 if cruzado else -.057)*acao
        bacia += (-.94 if cruzado else .47)*acao+.36*carga
        yaw += ((-1.64 if cruzado else .69)*acao+(.63 if cruzado else -.81)*carga)*escala
        incl += (.13 if chute else .414)*acao-.075*carga
        if chute:
            incl -= (.64 if m.acao in ('chute','giratorio') else .26)*acao
            flex += .29*acao
        if giro:
            volta = 2*pi*_curva(-.995,.18,u)
            yaw += volta
            bacia += volta
            incl += .33*sin(volta*.5)
        if m.acao=='gancho':
            y -= .097*carga
            flex -= .26*acao
        if m.acao=='voadora':
            a,b = _intervalo_voo(m)
            if salto:
                y = .829+salto
                dx = .048+.274*fase
            elif t<=a:
                # Hermite: continuidade da velocidade de saída da compressão
                # e de entrada no arco balístico, inclusive em golpes curtos.
                s = _sat((t-m.inicio)/(a-m.inicio))
                w = s*s*(3-2*s)
                h = (t-a)*s*s
                y += w*(.829-y)+h*.5*G*(b-a)-.032*sin(pi*w)
                dx += w*(.048-dx)+h*.274/(b-a)
            else:
                s = _sat((m.fim-t)/(m.fim-b))
                w = s*s*(3-2*s)
                h = (t-b)*s*s
                y += w*(.829-y)-h*.5*G*(b-a)-.035*sin(pi*w)
                dx += w*(.322-dx)+h*.274/(b-a)
    elif not inerte:
        dx += -.16*esquiva-impulso-.17*_janela(u,.14,.52,.52,.96)*(m.resposta=='contato')
        y -= .318*esquiva+.034*guarda+.31*recuo
        lateral -= .142*esquiva
        flex -= .67*esquiva+.84*recuo
        incl += .46*esquiva-2.76*recuo
        yaw -= .92*esquiva+2.64*recuo
        if m.acao=='joelhada' and not esquiva:
            incl += .32*guarda
            dx += .157*guarda if m.resposta=='contato' else .026*guarda
    _,lh = _eixos(i,bacia)
    ft,lt = _eixos(i,yaw)
    # A altura do quadril respeita o alcance da perna que suporta o peso.
    livre = _janela(u,-.83,-.33,.28,.902) if chute else 0.
    if chute and m.acao=='joelhada':
        livre = _janela(u,-.76,-.34,.33,.81)
    if not salto:
        for suf,k in LADOS:
            if k<0 and livre>.01:
                continue
            h0 = _eixo(centro,f,l,dx,0.,lateral)
            h0 = _mais(h0,lh,k*.097)
            ax,ay,az = apoio[suf]
            ymax = ay+sqrt(max(.08,(COXA+CANELA-.008)**2-(h0[0]-ax)**2-(h0[2]-az)**2))
            y = _limite(y,ymax)
    pelvis = _eixo(centro,f,l,dx,y,lateral)
    eixo = _unit(_eixo((0.,0.,0.),f,l,sin(incl),cos(incl),flex))
    chest = _mais(pelvis,eixo,.427)
    neck = _mais(chest,_unit(_mix(eixo,ACIMA,.34)),.122)
    head = _mais(neck,_unit(_eixo(ACIMA,f,l,.32+incl*.29,0.,flex*.35)),.151)
    rosto = _unit(_eixo(f,l,ACIMA,.20*sin(yaw),0.,-.049+recuo))
    if giro:
        rosto = _eixos(i,2*pi*_curva(-.935,-.107,u))[0]
    p = dict(pelvis=pelvis,chest=chest,neck=neck,head=head,nose=_mais(head,rosto,.111))
    for suf,k in LADOS:
        p['hip_'+suf] = _mais(pelvis,lh,k*.097)
        # A clavícula desliza para a frente na extensão. A linha dos ombros
        # permanece ortogonal ao eixo do tórax.
        lat = _unit(_mais(lt,eixo,-_dot(lt,eixo)))
        p['shoulder_'+suf] = _mais(_mais(chest,eixo,.043),lat,k*.193)
    return p,apoio,(f,l,ft,lt),livre,salto,fase,esquiva


def _extremos(m,t,i,p,apoio,eixos,livre,salto,fase,esquiva):
    f,l,ft,lt = eixos
    apoio_f,apoio_l = f,l
    u = _fase(m,t)
    golpe = i==m.ator
    abrir = _janela(u,-.94,-.56,-.48,.06)
    cobrir = _janela(u,-.93,-.34,.16,.84)
    rodar = golpe and m.acao=='giratorio'
    if rodar:
        f,l = _eixos(i,2*pi*_curva(-.99,.03,u))
    for suf,k in LADOS:
        om = p['shoulder_'+suf]
        hip = p['hip_'+suf]
        mao = _eixo(p['head'],f,l,.235+.044*k,-.102+.046*k,.141*k)
        if golpe:
            se_prepara = k==(1 if m.acao in ('jab','gancho') else -1)
            if se_prepara and not m.perna:
                mao = _mix(mao,_eixo(om,f,l,.115,-.06,.222*k),abrir)
            if m.perna:
                dist = .388 if k<0 else -.25
                alvo = _eixo(om,ft,lt,dist,-.108+.11*k,.266*k)
                if m.acao=='joelhada':
                    # Guarda curta relativa ao ombro. Uma meta relativa à
                    # testa pode coincidir com o ombro ao girar a cintura.
                    alvo = _eixo(om,f,l,.136,.098+.03*k,.147*k)
                mao = _mix(mao,alvo,livre)
        elif m.resposta=='bloqueio':
            lado = -.078 if k<0 else .065
            alvo = _eixo(p['head'],f,l,.212,-.348 if m.acao in ('chute','joelhada') else -.054, lado)
            mao = _mix(mao,alvo,cobrir)
        elif m.resposta=='contato':
            # A defesa chega tarde. Uma mão abre lateralmente e a outra
            # recolhe junto à costela, liberando a trajetória do adversário.
            aberto = k==(1 if m.acao=='direto' else -1) or m.perna or m.acao=='gancho'
            alvo = _eixo(p['head'],f,l,.133 if aberto else .186,
                         -.287 if aberto else -.097,(.241 if aberto else .177)*k)
            mao = _mix(mao,alvo,_janela(u,-.82,-.24,.41,.95))
        polo = _eixo((0.,0.,0.),f,l,-.49,-.97,.57*k)
        if not golpe and m.resposta=='bloqueio':
            polo = _mix(polo,_eixo((0.,0.,0.),f,l,-1.,-.46,1.7*k),cobrir)
        cot,mao = _ik(om,mao,polo,BRACO,ANTEBRACO)
        p['elbow_'+suf],p['wrist_'+suf] = cot,mao
        pe = apoio[suf]
        if k<0 and livre:
            dobrar = _eixo(hip,f,l,-.26,-.47,-.12)
            x,_,z = _mix(pe,dobrar,_curva(.03,1.,livre))
            pe = (x,pe[1]+(dobrar[1]-pe[1])*livre,z)
        if salto and k==1:
            pe = _mix(pe,_eixo(hip,f,l,-.293,-.48,.104),sin(pi*fase)**1.48)
        # O joelho da perna de apoio acompanha o pé, mesmo se os ombros
        # já passaram por 180 graus. O outro abre o quadril antes de estender.
        pf,pl = _eixos(i,_arco(u)) if rodar and k<0 else (apoio_f,apoio_l)
        polo = _dobra(hip,pe,pf,pl,k)
        jo,pe = _ik(hip,pe,polo,COXA,CANELA)
        p['knee_'+suf],p['ankle_'+suf] = jo,pe
        ponta = _unit(_eixo(pf,pl,ACIMA,.18*k,-.239,0.))
        if k<0 and livre:
            ponta = _unit(_mix(ponta,_mais(pf,ACIMA,-1.),livre))
        p['toe_'+suf] = _mais(pe,ponta,PE)


def _dobra(hip,pe,f,l,k):
    v = _dif(pe,hip)
    return _eixo((0.,0.,0.),f,l,-v[1],_dot(v,f),.095*k)


def _arco(u):
    return -1.16*_janela(u,-.86,-.54,-.48,-.09)


def _alvo(m,rival):
    if m.resposta=='bloqueio':
        return 'wrist_l',rival['wrist_l'],.086
    if m.acao in ('chute','joelhada'):
        return 'chest',_mix(rival['chest'],rival['pelvis'],.29),.183
    return 'head',rival['head'],.127


def _resolver(m,t,limitar=True):
    """Resolve os elos contra as esferas de proteção e o volume do adversário."""
    atletas = []
    for i in (0,1):
        partes = _base(m,t,i)
        p = partes[0]
        _extremos(m,t,i,*partes)
        atletas.append(p)
    p = atletas[m.ator]
    rival = atletas[1-m.ator]
    nome,centro,raio = _alvo(m,rival)
    alvo = centro
    if m.resposta=='esquiva':
        # O alvo foi escolhido antes da esquiva. O atacante não rastreia
        # magicamente a cabeça de quem saiu do alcance.
        alvo = _alvo(m,_base(m,t,1-m.ator,True)[0])[1]
    u = _fase(m,t)
    f,l = _eixos(m.ator)
    golpe = m.acao
    gancho = golpe=='gancho'
    suf = 'l' if golpe in ('jab','gancho') else 'r'
    lado = 1 if suf=='l' else -1
    ponto = 'knee_r' if golpe=='joelhada' else 'ankle_r' if m.perna else 'wrist_'+suf
    # O punho desenhado inclui a mão além da articulação do pulso.
    raio_ponta = .101 if m.perna else .104
    distancia = raio+raio_ponta
    inicio = -.57 if m.perna else -.69
    fase = _janela(u,inicio,.012,.018,.63 if golpe=='jab' else .78)
    pressao = .052*m.intensidade
    polo = _eixo((0.,0.,0.),f,l,-.49,-.97,.57*lado)
    if m.perna:
        raiz = p['hip_r']
        polo = _eixo((0.,0.,0.),f,l,1.,.85,-.29)
    else:
        raiz = p['shoulder_'+suf]
    if gancho:
        polo = _mix(polo,_eixo((0.,0.,0.),f,l,-.22,-.23,.87),fase)
    normal = _unit(_dif(raiz,alvo))
    fim = _mais(alvo,normal,distancia-pressao)
    desejado = _mix(p[ponto],fim,fase)
    if gancho:
        desejado = _mais(desejado,l,.318*sin(pi*fase)*(-1 if u>0 else 1))
    if golpe=='giratorio':
        desejado = _mais(desejado,l,.53*sin(pi*fase)*(-1 if u>0 else 1))
    if golpe=='joelhada':
        bruto = _mais(raiz,_unit(_dif(desejado,raiz)),COXA)
    else:
        bruto = _alcance(raiz,desejado,COXA,CANELA) if m.perna else _alcance(raiz,desejado,BRACO,ANTEBRACO)
    contato = _dif(bruto,centro)
    gap = _norm(contato)-distancia
    normal = _unit(contato)
    alvo_real = _mais(centro,normal,distancia) if gap<0 and limitar else bruto
    if fase>0:
        eixo_pe = _dif(p['toe_r'],p['ankle_r'])
        if golpe=='joelhada':
            # A rótula percorre a esfera do quadril. Em contato, o círculo
            # de interseção com o tronco limita a flexão sem alongar a coxa.
            if gap<0 and limitar:
                alvo_real,_ = _ik(raiz,centro,_dif(p['knee_r'],raiz),COXA,distancia)
            dif = _mix(_dif(p['ankle_r'],p['knee_r']),_eixo((0.,0.,0.),f,l,-.25,-.36,-.05),fase)
            p['knee_r'] = alvo_real
            p['ankle_r'] = _mais(alvo_real,_unit(dif),CANELA)
        elif m.perna:
            giro = _arco(u) if golpe=='giratorio' else 0.
            frente,lat = _eixos(m.ator,giro)
            polo = _dobra(raiz,alvo_real,frente,lat,-1)
            p['knee_r'],p['ankle_r'] = _ik(raiz,alvo_real,polo,COXA,CANELA)
        else:
            p['elbow_'+suf],p[ponto] = _ik(raiz,alvo_real,polo,BRACO,ANTEBRACO)
        if m.perna:
            pe = p['ankle_r']
            direcao = _unit(_eixo((0.,0.,0.),f,l,-.135,1.,-.45))
            ponta = _unit(_mais(_mix(_unit(eixo_pe),direcao,fase),l,-.42*sin(pi*fase)))
            p['toe_r'] = _mais(pe,ponta,PE)
    pos = _mais(centro,normal,raio)
    return atletas,gap,pos,nome,ponto


def _colisao(m):
    """Busca o primeiro toque na trajetória contínua antes da reação."""
    n = 48
    dt = (m.segundo-m.inicio)*.71/n
    anterior = m.segundo-n*dt
    melhor = (float('inf'),m.segundo)
    for j in range(n+1):
        t = m.segundo-(n-j)*dt
        _,gap,_,_,_ = _resolver(m,t,False)
        if gap<melhor[0]:
            melhor = gap,t
        if gap<=0:
            a,b = anterior,t
            for _ in range(13):
                meio = .5*(a+b)
                if _resolver(m,meio,False)[1]>0:
                    a = meio
                else:
                    b = meio
            melhor = gap,b
            break
        anterior = t
    gap,t = melhor
    _,_,pos,alvo,ponto = _resolver(m,t,False)
    if gap<=0:
        velocidade = max(0.,(_resolver(m,t-.016,False)[1]-_resolver(m,t,False)[1])/.016)
        massa = 6.9 if m.perna else 4.35
        # Impulso de colisão com massa reduzida e pequeno coeficiente de restituição.
        m.impulso = min(49.,1.14*velocidade*massa*68/(massa+68)*m.intensidade)
        if m.resposta=='bloqueio':
            m.impulso *= .43
        m.impacto = t
    return dict(segundo=round(t,6),apice=m.segundo,ator=m.ator,acao=m.acao,
                resposta=m.resposta,contato=gap<=0,alvo=alvo,membro=ponto,ponto=list(pos),
                intensidade=m.intensidade,impulso=round(m.impulso,4))


def _percurso(seq):
    """Cada troca termina numa nova posição, conservada até a próxima passada."""
    # Instante de plantio, liberação, centro X/Z, giro, afastamento inicial.
    chaves = [(0.,0.,-.14,-.19,-.20,.52)]
    x,z,ang = 0.,0.,0.
    for i,m in enumerate(seq):
        if i:
            anterior = seq[i-1]
            forca = (1-2*anterior.ator)*(.228+min(.176,anterior.impulso*.006))
            x = max(-.88,min(.88,x*.71+forca+.18*cos(i*1.21)))
            z = .28*sin(1.29*i-.16)
            ang = .225*sin(1.14*i)
        chaves.append((m.segundo-.155,m.segundo+.036,x,z,ang,0.))
    m = seq[-1]
    chaves.append((m.segundo+.72,m.segundo+.8,x+.247*(1-2*m.ator),z-.16,-.18,.28))
    return chaves


def _passada(t,chaves):
    for n in range(1,len(chaves)):
        a,b = chaves[n-1],chaves[n]
        if t<=b[1]:
            break
    u = _sat((t-a[1])/(b[0]-a[1]))
    return a,b,u,n


def _local(p,a,b,k,atleta):
    x,z,ang,esp = [i+(j-i)*k for i,j in zip(a[2:],b[2:])]
    px = p[0]+esp*(2*atleta-1)
    c,s = cos(ang),sin(ang)
    return x+c*px-s*p[2],p[1],z+s*px+c*p[2]


def _palco(p,i,seq,passada):
    a,b,u,n = passada
    k = _curva(0.,1.,u)
    q = {nome:_local(pt,a,b,k,i) for nome,pt in p.items()}
    if not 0<u<1:
        return q
    # Um apoio só muda de posição durante a sua própria fase de balanço.
    # Ao girar, os passos são arcos ao redor do mesmo pivô da dupla.
    ang = a[4]+(b[4]-a[4])*k
    f,l = _eixos(i,ang)
    # Escolha o pé inicial uma única vez por passada. Uma oscilação da
    # bacia no meio do giro não pode inverter a perna que está plantada.
    base = (-.685*(1-2*i),0.,.041*(1-2*i))
    rumo = _eixos(i,.5*(a[4]+b[4]))[0]
    vai = _dot(_dif(_local(base,a,b,1,i),_local(base,a,b,0,i)),rumo)>0
    pouso = None
    if n>1 and seq[n-2].perna and seq[n-2].ator==i:
        vai = False
        ant = seq[n-2]
        if ant.acao=='voadora':
            pouso = _sat((_intervalo_voo(ant)[1]-a[1])/(b[0]-a[1]))
    if n<=len(seq) and seq[n-1].perna and seq[n-1].ator==i:
        vai = True
    # O peso passa para o apoio oposto durante o balanço. Desloque o
    # tronco inteiro antes de resolver os joelhos. Não corrija o voo.
    if min(p['ankle_l'][1],p['ankle_r'][1])<.16:
        lado_apoio = 'r' if vai==(u<.5) else 'l'
        base = _mix(q['ankle_'+lado_apoio],q['toe_'+lado_apoio],.4)
        d = _dif(base,q['pelvis'])
        peso = sin(2*pi*u)**2*(1-_curva(.088,.16,q['ankle_'+lado_apoio][1]))
        peso *= _curva(.01,.18,u)*(1-_curva(.82,.99,u))
        v = _mul((d[0],0.,d[2]),.025*peso/sqrt(.04+d[0]**2+d[2]**2))
        for nome in q:
            if not nome.startswith(('ankle_','toe_')):
                q[nome] = _sum(q[nome],v)
    baixar = 0.
    ajuste = {}
    for suf,lado in LADOS:
        atual = q['ankle_'+suf]
        if atual[1]>.365:
            continue
        if pouso:
            # A perna que não golpeia já viaja durante o salto. Deixá-la
            # no ponto antigo cruzaria as canelas ao trazer o pé de volta.
            passo = u/pouso if lado==1 else (u-.38*pouso)/(.62*pouso+.14)
        else:
            passo = u/.49 if vai==(lado==1) else (u-.51)/.49
        # A elevação do calcanhar precede a translação do apoio. Na chegada
        # o pé para de avançar antes de receber o peso do corpo.
        s = _curva(.12,.88,passo)
        apoio = _local(p['ankle_'+suf],a,b,s,i)
        ganho = 1-_curva(.089,.365,atual[1])
        topo = 0. if pouso else (.124 if n==1 else .086)*sin(pi*_sat(passo))**2
        pe = _mix(atual,_mais(apoio,ACIMA,topo),ganho)
        hip = q['hip_'+suf]
        dh = (pe[0]-hip[0])**2+(pe[2]-hip[2])**2
        folga = pe[1]+sqrt(max(.05,(COXA+CANELA-.008)**2-dh))-hip[1]
        baixar = -_limite(-baixar,folga,.019)
        toe = _local(p['toe_'+suf],a,b,s,i)
        vetor = _mix(_dif(q['toe_'+suf],atual),_dif(toe,apoio),ganho)
        ajuste[suf] = (pe,_unit(vetor),lado)
    # Na troca de apoio ao fim do chute, o pé que chega toca o chão
    # antes de liberar o outro. Conserve a fase balística da voadora.
    if len(ajuste)==2 and min(p['ankle_l'][1],p['ankle_r'][1])<.08801:
        suf = min(ajuste,key=lambda chave:ajuste[chave][0][1])
        pe,vetor,lado = ajuste[suf]
        if pe[1]>.088:
            baixar += pe[1]-.088
            ajuste[suf] = ((pe[0],.088,pe[2]),vetor,lado)
    if baixar>0:
        for nome in q:
            q[nome] = _mais(q[nome],ACIMA,-baixar)
    for suf,(pe,vetor,lado) in ajuste.items():
        hip = q['hip_'+suf]
        # Segue a dobra já animada inclusive no giro.
        polo = _unit(_dif(q['knee_'+suf],hip))
        peso = (1-_curva(.091,.345,p['ankle_'+suf][1]))*sin(pi*u)
        polo = _mix(polo,_unit(_dobra(hip,pe,f,l,lado)),peso)
        jo,pe = _ik(hip,pe,polo,COXA,CANELA)
        q['knee_'+suf],q['ankle_'+suf] = jo,pe
        q['toe_'+suf] = _mais(pe,vetor,PE)
    return q


def _media(amostras,chave):
    x=y=z=0.
    for p,w in amostras:
        a,b,c = p[chave]
        x += a*w
        y += b*w
        z += c*w
    return x,y,z


def _continuidade(p,amostras,livre,balistico):
    """Filtro temporal simétrico nos alvos e nos planos de dobra.

    A janela usa segundos, nunca a frequência de exportação. As restrições
    exatas de apoio e impacto têm precedência sobre a suavização. A última
    etapa volta a resolver as cadeias com os comprimentos originais.
    """
    q = dict(p)
    if balistico<1.:
        # Amortecer o deslocamento comum da bacia e do tronco. A altura
        # permitida pelos apoios tem prioridade sobre o filtro.
        dx,dy,dz = _mul(_dif(_media(amostras,'pelvis'),p['pelvis']),livre*(1-balistico))
        for s,_ in LADOS:
            hip = p['hip_'+s]
            pe = p['ankle_'+s]
            if pe[1]<.225:
                plano = (hip[0]+dx-pe[0])**2+(hip[2]+dz-pe[2])**2
                maximo = pe[1]+sqrt(max(.01,(COXA+CANELA-.002)**2-plano))
                dy = min(dy,maximo-hip[1])
        for nome in ('pelvis','chest','neck','head','nose','hip_l','hip_r','shoulder_l','shoulder_r'):
            q[nome] = _sum(p[nome],(dx,dy,dz))
    for sufixo,_ in LADOS:
        for perna in (False,True):
            if perna:
                raiz,pivo,fim = 'hip_','knee_','ankle_'
                a,b = COXA,CANELA
            else:
                raiz,pivo,fim = 'shoulder_','elbow_','wrist_'
                a,b = BRACO,ANTEBRACO
            origem = q[raiz+sufixo]
            junta,ext = pivo+sufixo,fim+sufixo
            peso = livre*_curva(.098,.225,p[ext][1]) if perna else livre
            alvo = _mix(p[ext],_media(amostras,ext),peso)
            polo = _dif(_mix(p[junta],_media(amostras,junta),livre),origem)
            q[junta],q[ext] = _ik(origem,alvo,polo,a,b)
            if perna:
                ponta = 'toe_'+sufixo
                eixo = _dif(_mix(p[ponta],_media(amostras,ponta),peso),alvo)
                # Projete a ponta no círculo da sola. Evita afundar os
                # dedos na aterrissagem sem encolher o comprimento do pé.
                vx,vy,vz = _unit(eixo)
                minimo = (.0417-q[ext][1])/PE
                if vy<minimo:
                    plano = _unit((vx,0.,vz)) if abs(vx)+abs(vz)>1.e-9 else (1.,0.,0.)
                    vx,_,vz = _mul(plano,sqrt(max(0.,1-minimo*minimo)))
                    vy = minimo
                q[ponta] = _mais(q[ext],(vx,vy,vz),PE)
    return {k:list(v) for k,v in q.items()}


def criar(fps=30,golpes=None):
    """Entrega amostras independentes da câmera. Eixo X para a direita e Y para cima."""
    if type(fps) not in (float,int) or not 12<=fps<=120:
        raise ValueError('Escolha uma frequência de 12 a 120 fps.')
    seq = _planejar(golpes)
    eventos = [_colisao(m) for m in seq]
    chaves = _percurso(seq)
    for e in eventos:
        a,b,u,_ = _passada(e['segundo'],chaves)
        e['ponto'] = list(_local(e['ponto'],a,b,_curva(0.,1.,u),e['ator']))
    n = ceil((seq[-1].segundo+.8)*fps-1.e-8)
    quadros = []
    @lru_cache(maxsize=64)
    def amostra(t):
        m = next((x for x in reversed(seq) if t>=x.inicio),seq[0])
        atletas = _resolver(m,t)[0]
        passo = _passada(t,chaves)
        return [_palco(p,idx,seq,passo) for idx,p in enumerate(atletas)],m

    for i in range(n):
        t = i/fps
        atletas,m = amostra(t)
        livre = 1. if m.impacto is None else _curva(.047,.136,abs(t-m.impacto))
        centro = round(t*120)
        janela = [(amostra(max(0.,j/120))[0],exp(-.5*((j-120*t)/3.5)**2))
                  for j in range(centro-11,centro+12)]
        escala = 1/sum(w for _,w in janela)
        voo = 0.
        if m.acao=='voadora':
            a,b = _intervalo_voo(m)
            voo = _janela(t,max(a-.1,m.inicio),a,b,min(b+.1,m.fim))
        quadros.append([_continuidade(p,[(q[idx],w*escala) for q,w in janela],livre,
                                      voo if idx==m.ator else 0.)
                        for idx,p in enumerate(atletas)])
    amostra.cache_clear()
    return dict(fps=fps,quadros=quadros,eventos=eventos)
