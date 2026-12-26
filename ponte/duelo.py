"""Eclipse. Combate coreografado com duas cadeias cinemáticas e alvos comuns."""
from math import asin, pi, sin, cos, atan2, exp
import cv2
import numpy as np
from PIL import Image, ImageDraw

from acao import (curva, perfil, deslocar, pulso, juntar, elo, passo, sat, ponta, arma)
from arena import Arena
import corpo_acao
import vesper
import filme as f
import fotografia as foto
import cinetica

CONTATOS = (1.68, 2.56, 3.38, 5.24, 7.32)
ALTURAS = (.74, .47, .77, .64, .72)


def tempo(t, golpes):
    """Interpola a cadência dos golpes com derivadas contínuas e positivas."""
    if not golpes or tuple(golpes)==CONTATOS:return t
    a=(0.,*golpes,9.)
    b=(0.,*CONTATOS,9.)
    v=[(b[i+1]-b[i])/(a[i+1]-a[i]) for i in range(6)]
    m=[v[0]]+[2*x*y/(x+y) for x,y in zip(v,v[1:])]+[v[-1]]
    for i in range(6):
        if t<=a[i+1]:
            d=a[i+1]-a[i]
            u=sat((t-a[i])/d)
            return b[i]+(b[i+1]-b[i])*u*u*(3-2*u)+d*u*(1-u)*((1-u)*m[i]-u*m[i+1])
    return t


def salto(t):
    u=sat((t-3.92)/2.16)
    u+=.069*sin(2*pi*u)
    return 4.72*u*(1-u)


def visor(t,w,h):
    # Abertura acompanhando Hana, recuo, contra-ataque, subida e aproximação final.
    z=perfil(t,(0,1.36),(.36,1.24),(1.09,.456),(1.68,.814),(2.14,.66),(2.62,.82),
             (3.16,.73),(3.42,.88),(3.96,.548),(4.46,.45),(5.24,.79),(5.73,.50),
             (6.14,.59),(6.71,.49),(7.38,.87),(7.8,.64),(8.43,.47),(9,.52))
    s=min(z*h,w*min(.6,z*.60))
    tremor=sum(sin((t-ti)*65)*exp(-12*(t-ti))*(.032 if ti==7.32 else .016)
               for ti in (*CONTATOS,6.09) if ti<=t)
    cam=perfil(t,(0,-2.38),(.34,-2.22),(1.08,-.14),(1.76,.067),(2.18,.265),(2.62,.04),
               (3.16,-.17),(3.83,.05),(4.64,-.235),(5.3,.043),(5.88,.14),(6.35,.018),
               (6.71,-.11),(7.46,0),(8.68,.044),(9,.06))+tremor*.55
    y=perfil(t,(0,1.35),(.39,1.13),(1.1,.755),(1.73,.928),(2.22,.817),(3.42,.958),
             (4.21,.754),(5.24,.885),(5.9,.768),(6.77,.789),(7.45,.916),(8.34,.78),(9,.792))
    return cam,s,(y+tremor)*h+salto(t)*s*.93


def distancia(t,lado):
    # Cada rival planta um pé e recua distâncias diferentes entre os contatos.
    return perfil(t,(0,2.62),(.28,2.57),(1.64,.765),(1.74,.765),(2.11,1.035-.125*lado),
                  (2.54,.765),(2.63,.765),(2.98,1.02+.12*lado),(3.36,.765),(3.46,.765),
                  (3.92,1.28+.072*lado),(4.3,1.43),(5.215,.765),(5.30,.765),
                  (6.16,1.44-.08*lado),(6.43,1.52-.10*lado),(7.308,.765),(7.43,.765),
                  (8.21,1.317+.056*lado),(9,1.334+.056*lado))


def recuo(t):
    # Os dois pés só deixam o chão no impulso. Ao voltar para a guarda, o
    # apoio dianteiro alcança o piso antes do traseiro.
    for a,b,passos in ((1.74,2.54,2),(2.63,3.36,2),(3.46,3.89,1),(6.14,6.46,1),(7.43,8.21,2)):
        if a<t<b:
            u=(t-a)*passos/(b-a)
            return u%1,(-1 if u>=1 else 1)
    return 0.,1


def ator(t,lado,w,v):
    """Pose local orientada para a direita. O segundo ator é espelhado na composição."""
    p=_ator(t,lado,w,v)
    x,y,ataque=p.pop('alvo_arma')
    mx,my=p['mao']
    antes=atan2(y-my,x-mx)
    cinetica.aplicar(p,t,lado)
    mx,my=p['mao']
    depois=atan2(y-my,x-mx)
    p['lamina']+=ataque*atan2(sin(depois-antes),cos(depois-antes))
    return p


def _ator(t,lado,w,v):
    cam,s,chao=v
    x=w*.5-lado*cam*s
    d=distancia(t,lado)
    fase,direcao=recuo(t)
    impulso=sin(pi*fase)**2
    pulo=impulso*(.036+.063*curva(7.36,7.48,t))
    base=(x-d*s,chao-(salto(t)+pulo)*s)
    corrida=curva(.25,.52,t)*(1-curva(1.31,1.61,t))
    voo=curva(3.91,4.23,t)*(1-curva(5.70,6.08,t))
    arranque=curva(6.48,6.82,t)*(1-curva(7.19,7.34,t))
    carga=0.
    ataque=0.
    mira=.67
    # Em cada encontro, uma guarda ascendente intercepta um corte descendente.
    preparacao=0.
    volta=0.
    for n,ti in enumerate(CONTATOS):
        dt=t-ti
        a=curva(-.255,-.026,dt)*(1-curva(.06,.34,dt))
        ataque+=a
        mira+=(ALTURAS[n]-.67)*a
        k=lado*(-1 if n%2 else 1)
        preparacao+=k*curva(-.48,-.262,dt)*(1-curva(-.262,-.004,dt))
        volta+=k*curva(.026,.215,dt)*(1-curva(.215,.42,dt))
        carga+=pulso(dt,0,.23)
    stride=2.58-d+(.67 if lado<0 else 0.)
    abaixa=(.13*pulso(t,.32,.173)+.15*pulso(t,3.85,.14)+.178*pulso(t,6.17,.16)
            +.123*pulso(t,6.53,.22)+.126*pulso(t,7.98,.25)+.077*pulso(t,2.56,.22))
    altura=.435+.012*sin(6*t+lado)+corrida*(.025-.03*cos(2*pi*stride))-(.054+.037*lado*cos(3.69*(t-1.68)))*ataque-abaixa-.066*arranque
    ang=(.195+.104*sin(6*t+lado)+.51*corrida+(.35+.18*lado*cos(3.69*(t-1.68)))*ataque+.78*arranque+abaixa*3.
         -.33*preparacao+.19*volta+.32*voo*sin(4*t+lado))
    q=deslocar(base,0,-altura*s)
    peito=deslocar(q,.262*s*sin(ang),-.262*s*cos(ang))
    cab=deslocar(peito,s*(.126*sin(ang)+.029),-s*.136*cos(ang*.70))
    p=dict(s=s,quadril=q,peito=peito,cabeca=cab,angulo=ang,rosto=.26*ang-.055+.072*sin(5*t+lado),piso=chao)
    troca=curva(4.35,5.23,t)
    for j,suf in enumerate(('','2')):
        k=1-2*j
        # A distância ao centro permanece constante durante a parte apoiada de cada passada.
        u,b,r=passo(stride,j)
        alcance=.148+.082*ataque+.063*abaixa/.18+.053*arranque
        passo_curto=impulso*(-1 if direcao*k>0 else 1)
        apoio=(k*alcance+.074*passo_curto,-.051-impulso*(.128 if k*direcao>0 else .024))
        ar=(k*(.279-.556*troca),-.2-k*(.098-.19*troca)-.052*sin(t*5+lado))
        px,py=juntar(juntar(apoio,ar,voo),(u,b),corrida)
        px,py=juntar((px,py),(-.394,-.17) if j else (.046,-.062),arranque)
        torno=.51*max(0,passo_curto)+r*corrida+voo*(.74-.44*k*(1-2*troca))+.81*j*arranque
        joelho,pe=elo(q,deslocar(base,s*px,s*py),.24*s,1)
        p['joelho'+suf],p['tornozelo'+suf]=joelho,pe
        p['ponta'+suf]=(pe[0]+s*(.104*cos(torno)-.033*sin(torno)),min(chao-.012*s,pe[1]+s*(.104*sin(torno)+.033*cos(torno))))
        ombro=deslocar(peito,-s*.033*k,s*(.021+.014*k))
        p['ombro'+suf]=ombro
        if j:
            braco=juntar((.154,.101),(-.218,.124),ataque)
            braco=juntar(braco,(.23,.032),abs(preparacao))
            braco=juntar(braco,(.17*cos(pi*stride)+.052,.122),corrida)
        else:
            braco=juntar((.119,.165),(-.145,-.215 if preparacao>0 else .198),abs(preparacao))
            braco=juntar(braco,(.105,.215 if volta>0 else -.18),abs(volta))
            braco=juntar(braco,(-.204,.112),max(corrida,arranque))
            braco=juntar(braco,(.267,.019+.12*lado),ataque)
        p['cotovelo'+suf],p['mao'+suf]=elo(ombro,deslocar(ombro,s*braco[0],s*braco[1]),s*.154,-1)
    mx,my=p['mao']
    alvo=atan2(base[1]-mira*s-my,x-mx)
    p['alvo_arma']=(x,base[1]-mira*s,ataque)
    repouso=-.83+.105*sin(t*5+lado)
    # O ângulo da lâmina converge para o alvo real, sem atravessar a descontinuidade ±π.
    angulo=repouso*(1-ataque)+ataque*alvo
    angulo+=(-1.76 if preparacao>0 else -1.56)*preparacao
    angulo+=volta*1.12
    angulo+=(-2.32+.17*sin(t*7))*max(corrida,arranque)*(1-ataque)*(1-abs(preparacao))
    angulo+=.158*impulso*lado
    # O extremo inferior da espada não atravessa o plano do chão.
    angulo=min(angulo,asin(sat((chao-my-.045*s)/(.62*s))))
    p.update(lamina=angulo,vento=sat(.28+corrida*.63+voo*.56+arranque+.27*carga),
             forca=sat(.21+carga*.83+arranque*.5+.17*voo))
    return p


class Duelo:
    def __init__(self,w,h,c):
        self.w,self.h,self.c=w,h,c
        import elenco2d
        self.artes=elenco2d.carregar(c)
        self.arena=Arena(w,h,c.semente,f.recurso(c.fundo_duelo,f.FOTOS) if c.fundo_duelo else None)
        self.arena.integral=c.fundo_integral
        for arte in self.artes:arte.variar=c.variar_duelo
        self.particulas=np.random.default_rng(c.semente+88).random((108,5)).tolist()

    def quadro(self,segundo,fps=60):
        w,h,c=self.w,self.h,self.c
        config=c.direcao_acao
        passe=config.passe if config else 'final'
        real=tempo(segundo,c.golpes_duelo)
        t=foto.relogio(segundo,c.golpes_duelo,config)
        visao=foto.enquadrar(segundo,t,real,w,h,config)
        if c.variar_duelo and config and config.estilo=='classico' and not config.tomadas:
            # Duas composições fixas. Abrir espaço para o salto com corte, sem giro ou zoom.
            visao=(0.,min(h*(.36 if 3.91<t<6.08 else .59),w*.232),h*.883,0.,0.)
        cam,s,chao=v=visao[:3]
        energia=max(pulso(real,a,.122) for a in CONTATOS)
        img=foto.criar_fundo(self.arena,real,visao,sat(c.intensidade*energia),config)
        luz=np.zeros((h,w,3),np.uint8)
        foto.raios(luz,real,energia,self.particulas,config)
        def fio(pts,cor,larg):
            cv2.polylines(luz,[np.rint(pts).astype(np.int32)],False,cor,max(1,round(s*larg)),cv2.LINE_AA)
        def xy(pt,lado):
            return (pt[0] if lado>0 else w-1-pt[0],pt[1])
        for lado,desenhar,cor in ((1,corpo_acao.desenhar,(30,182,255)),(-1,vesper.desenhar,(232,79,247))):
            if passe=='fundo' or passe==('hana' if lado<0 else 'vesper'):continue
            p=ator(t,lado,w,v)
            arte=self.artes[int(lado<0)] if self.artes else None
            espada=arte is None or (arte.rig is not None and arte.d.espada)
            if lado<0:img=img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            d=ImageDraw.Draw(img,'RGBA')
            if config and config.arrasto and passe=='final' and s<=2*h and (not arte or arte.rig):
                foto.arrastar(img,p,ator(t-.048,lado,w,v),cor,config.arrasto)
            if passe=='final':
                cinetica.sombra(d,p,chao)
            if passe!='efeitos':
                if arte is None:
                    desenhar(img,p,t,p['vento'],sat(p['forca']*c.intensidade))
                else:
                    indice=min(range(len(CONTATOS)),key=lambda j:abs(t-CONTATOS[j]))
                    dt=t-CONTATOS[indice]
                    peso=curva(-.21,-.026,dt)*(1-curva(.06,.31,dt))
                    alvo=(w*.5-lado*cam*s,chao-(salto(t)+ALTURAS[indice])*s)
                    arte.desenhar(img,p,t,passe,alvo,peso)
                if espada:arma(ImageDraw.Draw(img,'RGBA'),p,lado<0)
            if lado<0:img=img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if not espada:continue
            pico=max(pulso(t,ti-.047,.187) for ti in CONTATOS)
            if pico>.025:
                hist=[ator(t-i*.0065,lado,w,v) for i in range(22)]
                for j,(a,b) in enumerate(zip(hist,hist[1:])):
                    u=j/21
                    r=.535-.143*sin(pi*u)
                    pts=[xy(ponta(q,l),lado) for q,l in ((a,.592),(b,.592),(b,r),(a,r))]
                    cv2.fillConvexPoly(luz,np.rint(pts).astype(np.int32),tuple(int(ch*pico*(1-u)**.66) for ch in cor),cv2.LINE_AA)
                for raio in (.57,.62,.663):
                    fio([xy(ponta(a,raio),lado) for a in hist[:17]],tuple(int(ch*pico) for ch in cor),.005 if raio==.62 else .002)
            fio([xy(ponta(p,r),lado) for r in (.085,.54)],tuple(int(ch*.52*p['forca']) for ch in cor),.009)
        # Faíscas, ondas de pressão e poeira nascem em coordenadas de mundo.
        eventos=[(ti,0.,alt+salto(ti)) for ti,alt in zip(CONTATOS,ALTURAS)]
        eventos.extend((ti,-k*distancia(ti,k),0.) for k in (-1,1) for ti in (3.92,6.09,6.64,7.89))
        for ti,xx,yy in eventos:
            dt=real-ti
            if not 0<=dt<.73:continue
            ax=w*.5+(xx-cam)*s
            ay=chao-yy*s
            if yy:
                for j in range(3):
                    k=max(0,1-dt*2.55)
                    r=(.035+dt*(1.98+j*.29))*s
                    cv2.ellipse(luz,(round(ax),round(ay)),(round(r*.59),round(r)),(ti*160)%90-45,
                                j*120+dt*240,111+j*120+dt*240,tuple(round(a*k) for a in (242,139,73)),
                                max(1,round(.012*s*k)),cv2.LINE_AA)
                # Clarão largo ligeiramente posterior ao núcleo laranja do contato.
                brilho=exp(-((dt-.083)/.047)**2)
                if brilho>.025:
                    cv2.circle(luz,(round(ax),round(ay)),max(1,round(s*.053*brilho)),
                               tuple(int(c*brilho) for c in (254,247,224)),-1,cv2.LINE_AA)
                a=exp(-dt*23)
                for i in range(8):
                    j=i*pi/4+.19
                    raio=a*s*(.15 if i%2 else .282)
                    fio([(ax,ay),(ax+raio*cos(j),ay+raio*sin(j))],(255,248,180),.012*a)
            for i,(angulo,rapidez,tam,brilho,vida) in enumerate(self.particulas):
                if dt>.19+.54*vida or (not yy and i>48):continue
                j=angulo*2*pi
                vx,vy=(.42+rapidez*3)*cos(j),(.63+rapidez*2)*sin(j)
                if not yy:vy=-abs(vy)*.6
                px,py=ax+vx*dt*s,ay+s*(vy*dt+dt**2*(2 if yy else 3))
                if py>chao:continue
                cc=(255,183,83) if i%3 or not yy else (227,240,255)
                fio([(px,py),(px-.024*s*tam*vx,py-.024*s*tam*vy)],
                    tuple(round(ch*(1-dt/.74)*(.58+.42*brilho)) for ch in cc),.0015+.004*tam)
        golpes=c.golpes_duelo or CONTATOS
        impacto=any(round(segundo*fps)==round(golpes[i]*fps) for i in (3,4))
        out=foto.compor(np.asarray(img),luz,config,c.intensidade,energia,visao[3],impacto)
        return cv2.flip(out,1) if c.inverter_duelo else out
