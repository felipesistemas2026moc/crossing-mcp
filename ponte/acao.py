"""Coreografia em unidades de altura corporal. A câmera e os pés compartilham o mesmo chão."""
from math import cos, sin, pi, hypot, sqrt, exp, atan2
import numpy as np
from PIL import ImageDraw
import cv2

BATIDAS=(.62,3.06,4.51,5.34,6.565)


def relogio(t,batidas):
    """Hermite monótona. O pé e a câmera usam sempre a mesma fase, sem saltos de velocidade."""
    if not batidas or tuple(batidas)==BATIDAS:return t
    tempos=(0.,*batidas,8.)
    ref=(0.,*BATIDAS,8.)
    taxas=[(b-a)/(v-u) for a,b,u,v in zip(ref,ref[1:],tempos,tempos[1:])]
    derivadas=[taxas[0]]+[2*a*b/(a+b) for a,b in zip(taxas,taxas[1:])]+[taxas[-1]]
    for i,(a,b) in enumerate(zip(tempos,tempos[1:])):
        if t<=b:
            k=sat((t-a)/(b-a))
            return (ref[i]+(ref[i+1]-ref[i])*k*k*(3-2*k)
                    +(b-a)*k*(1-k)*((1-k)*derivadas[i]-k*derivadas[i+1]))
    return t


def sat(x):
    return min(1.,max(0.,x))


def curva(a,b,t):
    u=sat((t-a)/(b-a))
    return u*u*(3-2*u)


def pulso(t,c,escala):
    return exp(-((t-c)/escala)**2)


def perfil(t,*pares):
    for (a,x),(b,y) in zip(pares,pares[1:]):
        if t<=b:return x+(y-x)*curva(a,b,t)
    return pares[-1][-1]


def deslocar(p,x,y):
    return p[0]+x,p[1]+y


def juntar(a,b,u):
    return tuple(x+(y-x)*u for x,y in zip(a,b))


def elo(a,b,raio,sinal):
    # Interseção dos dois círculos dos membros. A distância máxima é 2r.
    x,y=b[0]-a[0],b[1]-a[1]
    d=max(.00001,hypot(x,y))
    k=min(1.,1.9999*raio/d)
    x,y=x*k,y*k
    h=sinal*sqrt(max(0.,raio**2-(d*k*.5)**2))/(d*k)
    return (a[0]+x*.5+y*h,a[1]+y*.5-x*h),(a[0]+x,a[1]+y)


def trajeto(t):
    # Integrar velocidades lineares mantém contínua a posição no início e no fim da corrida.
    x=0.
    for a,b,vi,vf in ((.62,1.16,0,4.55),(1.16,3.08,4.55,4.55),(3.08,3.94,4.55,1.42),
                       (3.94,4.32,1.42,1.42),(4.32,4.63,1.42,6.7),(4.63,5.34,6.7,3.8),
                       (5.34,5.96,3.8,0),(6.06,6.34,0,8.2),(6.34,6.57,8.2,8.2),(6.57,6.95,8.2,0)):
        dt=max(0,min(t,b)-a)
        x+=vi*dt+.5*(vf-vi)*dt*dt/(b-a)
    return x


def passo(distancia,lado):
    # Apoio real em 0..0.40. Na recuperação o pé descreve um arco de volta à frente.
    u=(distancia+lado+.2)%2.
    if u<.40:return .20-u,-.051,0.
    # Hermite com tangentes iguais nos limites do apoio, inclusive ao fechar o ciclo.
    pontos=((.40,-.20,-.051,0.,-1.,0.),(.80,-.398,-.29,.98,.09,-.46),
            (1.18,-.157,-.295,1.13,.79,.20),(1.62,.19,-.203,.48,.81,.26),
            (1.86,.29,-.09,-.12,-.1,.53),(2.,.20,-.051,0.,-1.,0.))
    for a,b in zip(pontos,pontos[1:]):
        if u<=b[0]:
            dt=b[0]-a[0]
            v=(u-a[0])/dt
            def bez(i):
                return a[i]+(b[i]-a[i])*v*v*(3-2*v)+dt*v*(1-v)*((1-v)*a[i+3]-v*b[i+3])
            return bez(1),bez(2),a[3]+(b[3]-a[3])*curva(0,1,v)


def estado(t):
    x=trajeto(t)
    corrida=curva(.56,1.04,t)*(1-curva(2.86,3.24,t))
    # Ação aérea em tempo dilatado no ápice. A aceleração da gravidade é
    # constante no tempo da personagem, mesmo durante a rampa de velocidade.
    u=sat((t-3.06)/2.28)
    fase=u+.068*sin(2*pi*u)
    salto=4*1.33*fase*(1-fase)
    voo=curva(3.01,3.42,t)*(1-curva(4.89,5.34,t))
    golpe=curva(4.24,4.63,t)
    arranque=curva(6.04,6.3,t)*(1-curva(6.55,6.96,t))
    agacha=perfil(t,(0,.465),(.36,.426),(.62,.26),(1,.447),(2.78,.447),(2.98,.325),
                   (3.15,.492),(4.97,.492),(5.32,.443),(5.47,.223),(5.84,.32),
                   (6.08,.254),(6.34,.356),(6.55,.346),(6.78,.26),(7.44,.461),(8,.45))
    quadril=agacha+salto+corrida*(.032-.033*cos(2*pi*x))
    incl=perfil(t,(0,.19),(.4,.32),(.7,1.),(1.13,.53),(2.83,.62),(3.,.96),
                (3.57,-.12),(4.15,-.26),(4.62,.85),(5.17,.28),(5.48,1.08),
                (5.92,.74),(6.22,1.18),(6.63,.94),(6.95,.58),(7.65,.08),(8,.14))
    incl+=.046*cos(pi*x)*corrida
    forca=min(1.,.13+.35*pulso(t,.78,.15)+.68*pulso(t,4.2,.71)+.66*pulso(t,4.52,.14)
              +.7*pulso(t,6.47,.36)+.27*pulso(t,7.31,.58))
    return x,quadril,incl,corrida,voo,golpe,arranque,salto,forca


def camera(t,w,h):
    x,_,_,_,_,_,_,salto,_=estado(t)
    z=perfil(t,(0,1.68),(.55,.96),(.98,.68),(1.64,.64),(2.55,.82),(3.18,.572),
             (3.67,.51),(4.18,.585),(4.6,.49),(5.4,.71),(5.81,.76),(6.43,.521),
             (6.9,.6),(7.98,.865))
    s=z*min(h,w*.82)
    # Retardo do enquadramento e pequena resposta amortecida aos impactos.
    atraso=perfil(t,(0,.17),(.78,.53),(1.4,.39),(2.9,.55),(3.66,.13),(4.25,.29),
                   (4.66,-.08),(5.32,.29),(6.06,.52),(6.56,-.31),(7.11,.17),(8,.22))
    resposta=sum(sin((t-ti)*62)*exp(-(t-ti)*12)*g for ti,g in ((4.535,.024),(5.34,.032),(6.56,.021)) if t>=ti)
    chao=h*perfil(t,(0,1.70),(.35,1.22),(.6,.88),(1.21,.82),(2.48,.91),(3.12,.79),(4.18,.918),
                  (5.31,.79),(5.51,.85),(6.44,.73),(7.99,.91))+s*salto*.98+h*resposta
    return x+atraso+resposta*.55,s,chao


def pose(t,w,h,visor=None):
    from cinetica import aplicar
    return aplicar(_pose(t,w,h,visor),t,0)


def _pose(t,w,h,visor=None):
    x,altura,ang,correr,voo,golpe,dash,salto,forca=estado(t)
    cam,s,chao=visor or camera(t,w,h)
    base=(w*.5+(x-cam)*s,chao)
    q=deslocar(base,0,-altura*s)
    tronco=deslocar(q,.262*s*sin(ang),-.262*s*cos(ang))
    rosto=.32*ang+.1*sin(t*5)-.2*pulso(t,3.87,.46)
    cab=deslocar(tronco,s*(.126*sin(ang)+.029),-s*(.136*cos(ang*.70)))
    p=dict(s=s,quadril=q,peito=tronco,cabeca=cab,angulo=ang,rosto=rosto,piso=chao)
    for lado,suf in ((0,''),(1,'2')):
        k=1-2*lado
        # Alternância dos pés e inversão na saída do salto.
        u,v,torno=passo(x,lado)
        a=perfil(t,(0,.145),(.66,.19),(2.97,.19),(3.36,-.22),(4.3,-.29),(5.1,.235),(5.57,.315),
                 (6.04,.28),(6.4,-.24),(6.8,-.31),(7.36,-.15),(8,-.15))
        alvo=(k*a,-.051)
        if 2.75<t<3.5:
            alvo=juntar(alvo,(-.15,-.056) if lado else (.04,-.13),curva(2.85,3.11,t))
        if lado:
            ar=(.212-.56*golpe,-.323+.132*golpe)
        else:ar=(-.31+.59*golpe,-.242-.077*golpe)
        passo_voo=juntar(alvo,ar,voo)
        px,py=juntar(passo_voo,(u,v),correr)
        py-=salto+dash*(.22 if lado else .051)
        torno=torno*correr+voo*(.58-k*.48*(2*golpe-1))+dash*.64
        dobra=curva(5.34,5.46,t)*(1-curva(5.56,5.93,t)) if lado else 0.
        torno+=.85*dobra
        py-=.065*dobra
        joelho,pe=elo(q,deslocar(base,s*px,s*py),.24*s,1)
        p['joelho'+suf],p['tornozelo'+suf]=joelho,pe
        p['ponta'+suf]=(pe[0]+s*(.104*cos(torno)-.033*sin(torno)),min(chao-.012*s,pe[1]+s*(.104*sin(torno)+.033*cos(torno))))
        osc=cos(pi*x)*k
        ombro=deslocar(tronco,-s*.036*k*(1+.4*osc),s*(.022+.018*k))
        p['ombro'+suf]=ombro
        if lado:
            reposo=(.133,.19)
            alto=(.258-.423*golpe,-.024+.15*golpe)
            final=(.26-.46*curva(6.25,6.58,t),.044)
        else:
            reposo=(-.113,.252)
            alto=(-.21+.46*golpe,-.168+.275*golpe-.16*sin(golpe*pi))
            final=(-.26+.534*curva(6.25,6.58,t),.03+.102*curva(6.25,6.58,t))
        braco=juntar(reposo,(-.198*osc+.052,.095+.068*osc),correr)
        braco=juntar(braco,alto,curva(3.03,3.68,t)*(1-curva(4.94,5.64,t)))
        braco=juntar(braco,final,curva(5.6,6.14,t)*(1-curva(6.95,7.8,t)))
        cot,mao=elo(ombro,deslocar(ombro,s*braco[0],s*braco[1]),s*.154,-1)
        p['cotovelo'+suf],p['mao'+suf]=cot,mao
    p['vento']=min(1.,.18+correr*.69+voo*.52+dash*.8+.3*pulso(t,5.4,.23))
    p['forca']=forca
    p['lamina']=perfil(t,(0,2.57),(.84,3.17),(2.98,3.28),(3.7,3.86),(4.24,4.11),(4.65,6.98),
                       (4.87,7.34),(5.31,9.53),(5.93,9.23),(6.26,9.6),(6.62,12.21),(7.35,13.24),(8,13.14))
    return p


def ponta(p,r=.603):
    a=p['lamina']
    return deslocar(p['mao'],p['s']*r*cos(a),p['s']*r*sin(a))


def arma(d,p,violeta=False):
    m=p['mao']
    a=p['lamina']
    s=p['s']
    def xy(x,y):
        return deslocar(m,s*(x*cos(a)-y*sin(a)),s*(x*sin(a)+y*cos(a)))
    def pol(c,*pts):
        d.polygon([xy(x,y) for x,y in pts],fill=c)
    d.line([xy(-.115,0),xy(-.036,0)],fill='#100f27',width=max(2,round(s*.022)))
    for n in range(4):
        x=-.113+n*.017
        d.line([xy(x,-.01),xy(x+.008,.01)],fill='#ffb253',width=max(1,round(s*.004)))
    pol('#121335',(.029,-.023),(.521,-.017),(.621,-.059),(.568,.002),(.45,.028),(.029,.021))
    pol('#fc9dff' if violeta else '#65efff',(.039,-.017),(.517,-.01),(.603,-.05),(.557,-.004),(.425,.016),(.039,.014))
    pol('#952cbd' if violeta else '#127bb9',(.064,-.017),(.521,-.011),(.428,.006),(.082,.001))
    pol('#fffdf6',(.07,.012),(.434,.006),(.556,-.007),(.612,-.055),(.562,0),(.426,.021))
    pol('#211c3a',(.025,-.073),(.073,-.026),(.061,.027),(.022,.075),(.038,.01))
    pol('#ffc36e',(.025,-.073),(.067,-.025),(.046,.002),(.053,-.024))
    pol('#fff5a1',(.045,.003),(.061,.027),(.024,.065))


def prisma(d,luz,t,ti,x,y,s,ruido):
    # O alvo gira sobre seu eixo. Cada fragmento herda parte da velocidade do impacto.
    dt=t-ti
    if dt<-.99 or dt>.69:return
    escala=curva(-.99,-.52,dt)
    x-=s*dt*(1.06 if dt<0 else -.52)
    y+=s*.08*sin(dt*6)
    r=s*.19*escala
    if dt<0:
        cima=(x,y-r);baixo=(x,y+r)
        lados=[(x+r*.62*cos(i*pi/3+t*4),y+r*.18*sin(i*pi/3+t*4)) for i in range(6)]
        cores=['#74165b','#fb387c','#f693d4','#bf35be','#521968','#8a1a8f']
        for i in sorted(range(6),key=lambda i:sin((i+.5)*pi/3+t*4)):
            a=lados[i];b=lados[(i+1)%6]
            j=int((cos((i+.5)*pi/3+t*4)+1)*2.49)
            d.polygon((a,b,cima),cores[j],outline='#ff9ccb')
            d.polygon((a,b,baixo),cores[5-j],outline='#411854')
        d.line([cima,(x-.14*r,y+.1*r),baixo],fill='#fffbf4',width=max(1,round(r*.043)))
        for i in (0,1):
            cv2.ellipse(luz,(round(x),round(y)),(round(r*.89),round(r*.24)),20+31*sin(6*t),
                        180*i+60*t,180*i+154+60*t,(244,42,137),max(1,round(.0026*s)),cv2.LINE_AA)
    else:
        for i,(a,b,c,m,n,_) in enumerate(ruido[:36]):
            if dt>.5+.19*b:continue
            vx=cos(a*2*pi)*1.36*c
            vy=sin(a*2*pi)*1.46*c
            px=x+s*vx*dt
            py=y+s*(vy*dt+dt*dt)
            ang=dt*(19*n-7)+m*6
            raio=s*(.006+.051*m)*(1-dt/.7)
            pts=[(px+raio*cos(ang+k)*f,py+raio*sin(ang+k)*f) for k,f in ((0,1),(2,.44),(3.55,.74))]
            d.polygon(pts,fill=('#ff8bc8','#fd3872','#9b40d2','#ffd4e6')[i%4])
            d.line(pts[:2],fill='#ffedf3')


class Sequencia:
    def __init__(self,w,h,semente):
        from telhado import Palco
        self.palco=Palco(w,h,semente)
        self.w,self.h=w,h
        self.ruido=np.random.default_rng(semente).random((146,6)).tolist()

    def quadro(self,t,impacto=1.,fps=60):
        from corpo_acao import desenhar
        w,h=self.w,self.h
        cam,s,chao=visor=camera(t,w,h)
        p=pose(t,w,h,visor)
        z=p['forca']*impacto
        img=self.palco.quadro(t,cam,s,chao,min(1,z))
        if img.mode!='RGB':img=img.convert('RGB')
        # Tempo de exposição proporcional ao intervalo entre amostras e à velocidade.
        vel=abs(cam-camera(t-.45/fps,w,h)[0])
        raio=min(22,round(vel*s*.44))
        if raio>1:
            from PIL import Image
            a=np.array(img)
            i=max(0,min(h,round(chao-.05*s)))
            if i<h:a[i:]=cv2.blur(a[i:],(2*raio+1,1))
            if i and raio>4:a[:i]=cv2.blur(a[:i],(1+2*(raio//4),1))
            img=Image.fromarray(a)
        d=ImageDraw.Draw(img,'RGBA')
        x,y=p['quadril']
        altura=max(0,(chao-y)/s-.48)
        if chao<h+.05*s:
            for n in range(6):
                r=s*(.55-n*.055+altura*.1)
                d.ellipse((x-r,chao-r*.075,x+r,chao+r*.075),(7,5,28,int(70/(1+altura*6))))
            for k in ('tornozelo','tornozelo2'):
                px,py=p[k]
                if abs(chao-py)<.08*s:
                    d.ellipse((px-.082*s,chao-.013*s,px+.152*s,chao+.012*s),(3,8,34,200))
        # Linha de ação. Rastro em coordenadas de mundo, com paralaxe e largura variável.
        pico=max(pulso(t,4.52,.21),pulso(t,6.49,.215))
        carga=max(pulso(t,.93,.26),pulso(t,3.12,.16),pulso(t,6.38,.24))
        for n,(u,v,a,b,c,r) in enumerate(self.ruido):
            px=(u*w-t*(16+a*24)-cam*s*(.23+.74*r))%(w*1.18)-.09*w
            py=(v*h-t*22+sin(6*t+a*12)*11)%(h*1.08)
            comp=(.002+(.058*vel*7+.095*carga)*b)*h
            alpha=sat((.32+carga*.62+z*.24)*r)
            d.line([(px-comp,py+.022*comp),(px,py)],(120,222,255,int(200*alpha)),max(1,round(s*.0025*a)))
        luz=np.zeros((h,w,3),np.uint8)
        def trilha(pts,cor,espessura):
            cv2.polylines(luz,[np.rint(pts).astype('int32')],False,cor,max(1,round(espessura)),cv2.LINE_AA)
        if pico>.02 or carga>.06:
            for i in range(10):
                energia=impacto*(pico*.59+carga*.68)
                pts=[]
                for j in range(13):
                    r=j/12
                    yy=y+s*((i-4)*.026-.12+.103*r*sin(r*10+i*.5-t*18))
                    pts.append((x-s*r*(.33+i*.096),yy))
                trilha(pts,tuple(min(255,int(q*energia)) for q in (15,111,217)),s*.003)
        impactos=[]
        for ti in (4.51,6.565):
            if abs(t-ti)>1:continue
            alvo=pose(ti,w,h,visor)
            ax,ay=ponta(alvo,.483)
            impactos.append((ti,ax,ay))
            prisma(d,luz,t,ti,ax,ay,s,self.ruido)
        antes=np.asarray(img) if pico>.01 else None
        desenhar(img,p,t,p['vento'],min(1,z))
        arma(d,p)
        # Rastro curvo dos golpes. A abertura cresce no centro e se fecha nas pontas.
        if pico>.01:
            hist=[pose(t-j*.0075,w,h,visor) for j in range(27)]
            for k in range(26):
                a,b=hist[k:k+2]
                r=k/26
                cor=tuple(min(255,round(c*impacto*pico**.55*(1-r)**.62)) for c in (34,184,255))
                borda=.49-.175*sin(pi*r)
                pts=[ponta(a,.598),ponta(b,.598),ponta(b,borda),ponta(a,borda)]
                cv2.fillConvexPoly(luz,np.rint(pts).astype('int32'),cor,cv2.LINE_AA)
            for r in (.565,.612,.679,.701):
                trilha([ponta(a,r) for a in hist[:19]],tuple(round(q*pico) for q in (185,255,251)),s*(.008 if r==.612 else .0026))
        trilha([ponta(p,.065),ponta(p,.51),ponta(p,.596)],(0,int(78*min(1,z)),int(123*min(1,z))),s*.006)
        # Os centros dos rastros e dos detritos permanecem fixos no mundo após cada impulso.
        for ti,ax,ay in ((.79,-.19,0.),(3.06,-.15,0.),(5.34,.13,0.),(6.21,-.25,0.),*impactos):
            dt=t-ti
            if not 0<=dt<.78:continue
            origem=estado(ti)
            ox=(origem[0]-cam+ax)*s+w*.5
            oy=chao+(ay-origem[7])*s
            if ay:
                ox,oy=ax,ay
                for i in range(4):
                    r=s*(.12+dt*(1.24+i*.16))
                    amp=max(0,1-dt*2.75)
                    cor=tuple(round(j*amp) for j in (137,255,248))
                    cv2.ellipse(luz,(round(ox+dt*s*1.74),round(oy)),(round(r*.31),round(r)),25,
                                96*i+dt*290,96*i+91+dt*290,cor,max(1,round(.014*s*amp)),cv2.LINE_AA)
            for j,(u,v,a,b,c,r) in enumerate(self.ruido[:98]):
                if dt>=.18+.6*r:continue
                vx,vy=(u-.52)*4.65,(-v*2.7 if not ay else (v-.48)*4.25)
                py=oy+s*(dt*vy+dt*dt*(1.3 if ay else 3.4))
                if py>=chao:continue
                px=ox+s*dt*vx
                cor=(116,232,255) if ay or j%3 else (255,149,62)
                c0=tuple(int(k*(1-dt/.8)) for k in cor)
                trilha([(px,py),(px-vx*.022*s*b,py-vy*.023*s*b)],c0,s*(.001+a*.004))
        base=np.asarray(img)
        if antes is not None:
            mascara=cv2.cvtColor(cv2.absdiff(antes,base),cv2.COLOR_RGB2GRAY)
            luz[mascara>8]//=5
        mini=cv2.resize(luz,(max(2,w//5),max(2,h//5)),interpolation=cv2.INTER_AREA)
        brilho=cv2.resize(cv2.GaussianBlur(mini,(0,0),max(1.5,h*.004)),(w,h))
        fx=cv2.addWeighted(luz,.89,brilho,1.65,0)
        return cv2.addWeighted(base,1.,fx,min(1.4,impacto),0)
