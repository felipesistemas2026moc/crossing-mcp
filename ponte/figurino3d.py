"""Parametric character surfaces, face controls and fixed-step secondary dynamics.
Right-handed space in metres, +Y up. All parts keep a constant vertex order.
"""
from functools import lru_cache
from math import pi, sin, cos, exp, ceil
import numpy as np

UP=np.array([0.,1.,0.])
X=np.array([1.,0.,0.])
Z=np.array([0.,0.,1.])


def unit(v, fallback=UP):
    length=float(v@v)**.5
    return v/length if length>1e-7 else fallback


def cross(a,b):
    return np.array((a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]))


@lru_cache(None)
def rings(n,k):
    phase=np.arange(n)*2*pi/n
    i=np.arange(n*(k-1))
    j=i+1-(i%n==n-1)*n
    faces=np.vstack((np.stack([i,j,i+n],1),np.stack([j,j+n,i+n],1)))
    return np.cos(phase),np.sin(phase),faces.astype(np.int32)


class Surface:
    def __init__(self):
        self.coords=[]
        self.faces=[]
        self.colors=[]
        self.count=0

    def loft(self,centres,radii,a,b,color,n=10):
        c,s,idx=rings(n,len(centres))
        r=np.asarray(radii)
        if r.ndim==1:r=np.column_stack((r,r))
        v=(np.asarray(centres)[:,None,:]+(r[:,0:1]*c)[:,:,None]*a+(r[:,1:2]*s)[:,:,None]*b)
        self.coords.append(v.reshape((-1,3)))
        self.faces.append(idx+self.count)
        self.colors.append(np.full(len(idx),color,np.uint32))
        self.count+=v.size//3

    def rod(self,a,b,r,color,n=8,ref=Z):
        axis=unit(b-a)
        side=unit(cross(axis,ref),unit(cross(axis,X),Z))
        norm=cross(axis,side)
        rs=r if isinstance(r,(list,tuple)) else [r,r]
        pos=np.linspace(0,1,len(rs))[:,None]
        self.loft(a+pos*(b-a),rs,side,norm,color,n)

    def oval(self,center,axes,rgb,n=10,basis=(X,UP,Z)):
        a,b,c=basis
        pos=np.array([-.999,-.78,-.38,.1,.57,.88,.999])
        w=np.sqrt(1-pos**2)
        self.loft(center+pos[:,None]*b*axes[1],np.c_[w*axes[0],w*axes[2]],a,c,rgb,n)

    def export(self):
        return np.vstack(self.coords).astype(np.float32),np.vstack(self.faces),np.concatenate(self.colors)


class Chain:
    """Position-based rope, driven by an animated root, with floor and body constraints."""
    def __init__(self,root,direction,n,length):
        self.d=length/n
        u=np.arange(n+1)[:,None]/n
        self.p=root+u*length*direction-UP*(u*u*.37*length)+Z*(.047*np.sin(pi*u))
        self.prev=self.p.copy()
        self.root=root.copy()

    def step(self,root,dt,force,obstacles,wind):
        steps=max(1,ceil(dt*120))
        h=dt/steps
        p=self.p
        for step in range(steps):
            # Damp in seconds, not per rendered frame.
            v=(p-self.prev)*exp(-h*5)
            self.prev[:]=p
            p[1:]+=v[1:]+h*h*force
            p[1:,2]+=wind*h*h
            p[0]=self.root+(root-self.root)*((step+1)/steps)
            for _ in range(5):
                for i in range(1,len(p)):
                    delta=p[i]-p[i-1]
                    diff=delta-self.d*unit(delta)
                    if i>1:
                        p[i-1]+=.46*diff
                        p[i]-=.54*diff
                    else:p[i]-=diff
                for center,r in obstacles:
                    diff=p[1:]-center
                    dist=np.sqrt((diff*diff).sum(1))
                    p[1:]+=diff*np.maximum(0,r/np.maximum(dist,1e-6)-1)[:,None]
                p[1:,1]=np.maximum(.015,p[1:,1])
        self.root=root.copy()
        return p.copy()


def expression(t,idx,events,controls,perfil=None):
    # Curves drive the actual eyelids, iris, brows and jaw, independently per actor.
    anger=.34
    jaw=flinch=0.
    for e in events:
        dt=t-e['segundo']
        if e['ator']==idx:
            anger+=.64*exp(-((dt+.09)/.18)**2)
            jaw+=.53*exp(-((dt+.03)/.13)**2)
        elif e.get('contato') and dt>=0:
            flinch+=exp(-((dt-.036)/.064)**2)
            jaw+=.75*exp(-((dt-.082)/.15)**2)
    result=dict(sobrancelhas=min(1.,anger),boca=min(1.,jaw),piscar=min(1.,flinch+exp(-(((t+.35*idx)%2.7-1.27)/.046)**2)),
                olhar_x=.1*sin(t*6.5+idx),olhar_y=.06*cos(t*4),sorriso=0.,virar=0.,inclinar=0.)
    if perfil is not None:
        # Character acting is the baseline. Authored acting curves always win.
        bias,voice,smile,tilt={'sereno':(-.22,.38,.1,-.012),'focado':(.05,.72,0.,-.035),
                              'feroz':(.34,1.45,-.38,.02),'audaz':(-.06,.94,.69,.05)}[perfil.temperamento]
        result.update(sobrancelhas=max(0.,min(1.,anger+bias)),boca=min(1.,jaw*voice),
                      sorriso=smile*(1-result['piscar']),inclinar=tilt-.12*result['piscar'])
        result['olhar_y']+=tilt
    for name in result:
        seq=[(k['segundo'],k[name]) for k in controls if k['ator']==idx and k.get(name) is not None]
        if seq:
            times,v=zip(*seq)
            result[name]=float(np.interp(t,times,v))
    return result


def weapon_frame(p,weapon,post='_r'):
    """Common palm / tip coordinates for the mesh and technique emitter."""
    shoulder=p['shoulder_l']-p['shoulder_r']
    front=unit(cross(shoulder,p['chest']-p['pelvis']),X)
    fore=unit(p['wrist'+post]-p['elbow'+post],front)
    hand=p['wrist'+post]+.052*fore
    axis=unit(.91*fore+.56*front+.43*UP,front)
    radius={'espada':.93,'adagas':.36,'bastao':.83,'kunai':.316}[weapon]
    if weapon=='bastao':
        # Keep the staff clear of the ground even in a crouching guard.
        axis=unit(front*.56+fore*.59+UP,UP)
    vertical=np.clip(axis[1],-(hand[1]-.03)/radius,
                     (hand[1]-.03)/radius if weapon=='bastao' else 1.)
    if vertical!=axis[1]:
        flat=unit(axis-axis[1]*UP,X)
        axis=flat*max(0.,1-vertical**2)**.5+vertical*UP
    return hand,axis,hand+radius*axis


def _weapon(m,p,weapon,post,trim,ink,cloth):
    grip,d,end=weapon_frame(p,weapon,post)
    side=unit(cross(d,UP),Z)
    normal=cross(side,d)
    if weapon=='bastao':
        m.rod(2*grip-end,end,.021,ink,10)
        for direction in (d,-d):
            m.rod(grip+.61*direction,grip+.83*direction,[.023,.034,.025],trim,10)
            m.rod(grip+.66*direction,grip+.74*direction,.033,cloth)
        return
    if weapon=='kunai':
        # Faceted short blade, wrapped grip and a hollow pommel ring.
        m.rod(grip-.109*d,grip+.092*d,.015,ink)
        for j in range(7):
            u=grip+(.023*j-.081)*d
            m.rod(u,u+.008*d,.016,cloth)
        circle=grip-.133*d
        verts=[circle+.029*(cos(i*pi/6)*d+sin(i*pi/6)*side) for i in range(13)]
        for a,b in zip(verts,verts[1:]):m.rod(a,b,.0055,ink,5,normal)
        m.loft([grip+.087*d,grip+.127*d,end],[(.013,.011),(.049,.019),(.0001,.0001)],
               side,normal,0x526079,4)
        m.rod(grip+.127*d+.017*normal,end,[.004,.0001],0xd8e4eb,5)
        return
    guard=grip+.083*d
    m.rod(grip-.112*d,guard,.021,ink)
    m.oval(grip-.11*d,(.023,.023,.023),trim)
    m.rod(guard-.089*side,guard+.089*side,[.012,.025,.012],trim)
    m.loft([guard,guard+.06*d,.24*guard+.76*end,end],
           [(.026,.009),(.037,.014),(.022,.009),(.0001,.0001)],side,normal,0xd2e7f0,4)
    m.rod(guard+.018*normal,end,[.006,.001],trim,5)


class Actor:
    def __init__(self,idx,perfil=None):
        self.idx=idx
        self.chains={}
        self.perfil=perfil
        if isinstance(perfil,dict):
            from elenco3d import Perfil
            self.perfil=Perfil.model_validate(perfil)

    def chain(self,name,root,direction,n,length,dt,force,obs,wind):
        if name not in self.chains:self.chains[name]=Chain(root,direction,n,length)
        return self.chains[name].step(root,dt,force,obs,wind)

    def mesh(self,p,t,dt,events,controls,wind=1.):
        m=Surface()
        idx=self.idx
        pal=((0x171f39,0x313a54,0xdc3725,0xffae45,0xffc695,0x18223a),
             (0x172336,0x21405b,0x078d9f,0x7cfce7,0xcb8766,0xd0e5f1))[idx]
        profile=self.perfil
        build=profile.porte if profile else 1.
        outfit=profile.traje if profile else 'faixa'
        style=profile.cabelo if profile else ('tranca' if idx else 'curto')
        accessory=profile.acessorio if profile else 'nenhum'
        if profile:
            pal=profile.paleta.cores(pal)
        base,light,cloth,trim,skin,hair=pal
        iris=int(profile.paleta.iris[1:],16) if profile and profile.paleta.iris else cloth
        ink=0x101326
        bone=0xf4f2db
        pelvis,chest,neck,head=[p[k] for k in ('pelvis','chest','neck','head')]
        up=unit(chest-pelvis)
        side=unit(p['shoulder_l']-p['shoulder_r'],Z)
        front=unit(cross(side,up),X)
        side=unit(cross(up,front),side)
        seal=0.
        if any(e.get('encenacao')=='emboscada' and e.get('selo_ator')==idx for e in events):
            seal=max(0.,min(1.,(t-.08)/.38,(1.46-t)/.36))
            seal=seal*seal*(3.-2.*seal)
        # Rounded rib cage tapering through the waist into the hips.
        spine=chest-pelvis
        m.loft([pelvis-.095*up,pelvis,pelvis+.23*spine,pelvis+.55*spine,
                chest-.044*up,chest+.035*up,neck,neck+.014*up],
               [(.081,.063),(.157,.104),(.126,.082),(.142,.095),(.194,.119),
                (.186,.108),(.076,.073),(.02,.02)],side*build,front,base,16)
        m.rod(neck-.057*up,head,.059,skin,12)
        def band(a,b,ra,rb,col):
            m.loft([a,b],[ra,rb],side*build,front,col,16)
        band(pelvis+.048*up,pelvis+.115*up,(.16,.107),(.146,.101),cloth)
        band(pelvis+.068*up,pelvis+.077*up,(.16,.108),(.158,.108),trim)
        band(neck-.086*up,neck+.014*up,(.144,.128),(.11,.101),cloth)
        band(neck+.009*up,neck+.022*up,(.112,.103),(.095,.094),trim)
        if outfit=='armadura':
            for j in range(4):
                pivot=chest-up*(.018+j*.074)
                radius=.208-j*.015
                band(pivot-.078*up,pivot,(radius,.139-.007*j),(radius+.012,.143-.007*j),light)
                band(pivot-.078*up,pivot-.07*up,(radius+.003,.145-.007*j),(radius+.005,.145-.007*j),trim)
            m.oval(chest+.145*front-.067*up,(.036,.051,.014),cloth,6,(side,up,front))
        if outfit=='manto':
            # Three strips share a shoulder yoke, independently constrained by the legs.
            for j in (-1,0,1):
                root=neck-.106*front+.115*j*side
                cable=self.chain('mantle'+str(j),root,unit(-up-.5*front),9,.97,dt,
                                 -UP*10-front*8+side*j*2,[(chest,.196),(pelvis,.226),
                                 (p['hip_l'],.158),(p['hip_r'],.158)],wind*3.5)
                m.loft(cable,[(.088+.008*k,.012) for k in range(10)],side,front,
                       cloth if j==0 else light,8)
                m.rod(cable[-1]-.15*side,cable[-1]+.15*side,.01,trim)
        for sign,post in [(1,'_l'),(-1,'_r')]:
            shoulder,elbow,wrist,hip,knee,ankle,toe=[p[j+post] for j in ('shoulder','elbow','wrist','hip','knee','ankle','toe')]
            s=side*sign
            m.rod(chest+.053*front-.141*up+.061*front,shoulder+.068*front,.013,cloth)
            m.rod(chest+.112*front-.161*up,shoulder+.045*front,.005,trim)
            m.oval(shoulder,(.094*build,.097,.096*build),light,12)
            if outfit=='armadura':
                m.oval(shoulder+.034*up,(.137,.103,.125),light,12,(s,up,front))
                m.rod(shoulder+.007*up,shoulder+.021*up,.132,trim,12,front)
            upper=elbow-shoulder
            m.rod(shoulder,elbow,[r*build for r in (.09,.096,.087,.079,.067,.059)],base,12,front)
            m.rod(shoulder+.37*upper,shoulder+.61*upper,[.095*build,.084*build],cloth,12,front)
            m.rod(shoulder+.38*upper,shoulder+.43*upper,[.097*build,.094*build],trim,12,front)
            m.oval(elbow,(.062,.062,.062),base)
            fore=wrist-elbow
            d=unit(fore)
            m.rod(elbow,wrist,[.059,.076,.069,.058,.041],light,12,front)
            m.rod(wrist-.116*d,wrist,[.066,.055,.046],ink,12,front)
            for v in (.78,.86,.94):
                a=elbow+fore*v
                m.rod(a,a+.012*d,.055+.061*(.91-v),trim if v==.86 else cloth,10,front)
            # Palm with 4 flexed fingers and opposed thumb, directed by forearm and wrist.
            a=unit(cross(d,side),front)
            b=unit(cross(a,d),side)
            palm=wrist+.052*d
            m.oval(palm,(.046,.061,.043),cloth,10,(a,d,b))
            for digit in range(4):
                root=palm+.035*d+.021*(digit-1.5)*a
                bend=root+.026*d+.019*b
                tip=bend-.032*d+.015*b
                if seal and digit in (1,2):
                    guide=up if sign==1 else side
                    bend=(1-seal)*bend+seal*(root+.044*guide)
                    tip=(1-seal)*tip+seal*(root+.086*guide)
                m.rod(root,bend,[.014,.012],skin,6)
                m.rod(bend,tip,[.012,.009],skin,6)
            m.rod(palm-.039*a,palm+.014*a+.039*b+.025*d,[.021,.013],skin)
            if profile and (profile.arma=='adagas' or profile.arma!='nenhuma' and post=='_r'):
                _weapon(m,p,profile.arma,post,trim,ink,cloth)
            m.oval(hip,(.093,.094,.096),base,10)
            thigh=knee-hip
            m.rod(hip,knee,[.09,.105,.103,.096,.079,.064],base,14,front)
            m.rod(hip+.33*thigh,hip+.46*thigh,[.106,.104],light,12,front)
            m.oval(knee,(.071,.074,.074),light)
            shin=ankle-knee
            m.rod(knee,ankle,[.066,.083,.084,.062,.055,.046],base,12,front)
            m.rod(knee+shin*.47,ankle,[.081,.069,.053],ink,12,front)
            m.rod(knee+shin*.49,knee+shin*.57,[.082,.078],cloth,12,front)
            m.rod(ankle-.055*unit(shin),ankle,[.059,.057],trim,12,front)
            aim=toe-ankle
            foot=unit(aim-.046*unit(shin),front)
            lateral=unit(cross(foot,shin),side)
            normal=unit(cross(lateral,foot),UP)
            if normal@UP<0:normal=-normal
            h=ankle-.054*foot
            end=toe+.025*foot
            ctr=np.array([h,h+.025*foot,ankle,ankle+aim*.6,end-.022*foot,end])
            ctr[:,1]=np.maximum(ctr[:,1],np.array([.052,.072,.081,.049,.04,.036]))
            m.loft(ctr,[(.017,.028),(.054,.064),(.057,.078),(.058,.048),(.057,.035),(.034,.026)],lateral,normal,light,12)
            m.rod(ctr[3]+.039*normal,ctr[4]+.028*normal,.013,trim,8,lateral)
            m.rod(ctr[1]-.049*normal,ctr[4]-.02*normal,.02,ink,10,lateral)
            # Two independent split coat panels with thigh and pelvis constraints.
            root=pelvis+s*.134-.038*front+up*.061
            panel=self.chain('coat'+post,root,unit(-up-.36*front),5,.32+.06*idx,dt,
                             -UP*10-front*3+s*2,[(hip+.34*thigh,.122),(pelvis,.15)],wind*2)
            m.loft(panel,[(.071,.014),(.075,.016),(.084,.016),(.092,.014),(.084,.01),(.071,.007)],front,side,light,6)
            m.rod(panel[-1]-.077*front,panel[-1]+.077*front,.009,cloth)
        # A long narrow silk scarf and a separate braid spring in different winds.
        anchor=neck-.108*front-.016*up
        obs=[(neck,.098),(head,.142),(chest,.19),(head+front*.075,.109)]
        for j in range(2 if outfit=='faixa' else 0):
            tail=self.chain('silk'+str(j),anchor+side*.031*(2*j-1),-front,10,.83-.24*j,dt,
                -front*(11+4*j)+UP*(-5+4*sin(7*t+j)),obs,wind*4*cos(6*t+j))
            m.loft(tail,[(.044*(1-k/22),.009) for k in range(11)],up,side,cloth if not j else trim,6)
        e=expression(t,idx,events,controls,profile)
        face=unit(p['nose']-head,front)
        face=unit(face*cos(e['virar'])+side*sin(e['virar'])+UP*e['inclinar'],front)
        a=unit(cross(UP,face),side)
        b=unit(cross(face,a),UP)
        basis=a,b,face
        def point(x,y,z):
            return head+a*x+b*y+face*z
        # Jaw, cheek bones, forehead. Eyes, brows and lips are separate geometry.
        m.loft([point(0,y,z) for y,z in [(-.123,.048),(-.102,.022),(-.046,.009),(.012,0),(.065,0),(.104,0),(.13,0)]],
               [(.011,.014),(.057,.069),(.084,.087),(.091,.096),(.088,.09),(.065,.075),(.012,.01)],a,face,skin,20)
        m.loft([point(0,y,z) for y,z in ((-.05,.092),(-.039,.102),(-.026,.097),(.008,.092))],
               [(.003,.006),(.008,.016),(.005,.011),(.002,.004)],a,face,skin,7)
        def mask(x,y,lift):
            return point(x,y,.096*(max(.002,1-(x/.089)**2))**.5+lift)
        def patch(xx,high,low,lift,color):
            # Ink follows the curvature of the face. Pupils stay between the eyelids.
            vals=np.asarray([mask(u,v,lift) for u,v in zip(xx,high)]+
                            [mask(u,v,lift) for u,v in zip(xx,low)])
            size=len(xx)
            i=np.arange(size-1,dtype=np.int32)
            tris=np.vstack([np.stack((i,i+1,i+size),1),np.stack((i+1,i+size,i+size+1),1)])
            m.coords.append(vals)
            m.faces.append(tris+m.count)
            m.colors.append(np.full(len(tris),color,np.uint32))
            m.count+=len(vals)
        for sign in [-1,1]:
            m.oval(point(sign*.088,-.024,-.002),(.012,.025,.018),skin,8,basis)
            if accessory=='brincos':
                m.rod(point(sign*.094,-.043,.0),point(sign*.1,-.098,.01),.0027,trim,6)
                m.oval(point(sign*.1,-.099,.01),(.008,.018,.009),trim,6,basis)
            x=.037*sign
            blink=1-e['piscar']
            frown=e['sobrancelhas']
            def lids(u):
                shape=np.maximum(0,1-u*u)**.62
                mid=-.009+.006*u*frown
                return mid+.012*shape*blink*(1-.4*frown),mid-.011*shape*blink
            u=np.linspace(-1,1,13)
            xx=x+.025*sign*u
            high,low=lids(u)
            patch(xx,high,low,.002,0xfff7df)
            for width,lift,col in ((.009,.003,ink),(.007,.004,iris),(.004,.005,ink)):
                xx2=x+.011*e['olhar_x']+width*u
                hi,lo=lids((xx2-x)*sign/.025)
                yt=-.01+.009*e['olhar_y']
                shape=(1-u*u)**.5*blink*.011
                patch(xx2,np.clip(yt+shape,lo,hi),np.clip(yt-shape,lo,hi),lift,col)
            patch(xx,high+.003*(1+u*.42),high-.0004,.006,ink)
            patch(xx,low,low-.001,.005,ink)
            brow=.017+u*.012*frown-.004*u*u
            patch(xx,brow+.005*(1-u*.48),brow-.001,.005,hair if idx==0 else 0x273650)
            m.rod(mask(.038*sign,-.036,.003),mask(.066*sign,-.034,.004),.0025,cloth)
        jaw=e['boca']
        m.oval(point(0,-.073,.095),(.021+.009*jaw,.0015+.013*jaw,.005),0x4e2031,12,basis)
        m.oval(point(0,-.073+.007*jaw,.099),(.016,.003*jaw+.0001,.002),bone,10,basis)
        for j in [-1,1]:
            m.rod(point(.014*j,-.073,.098),point(.032*j,-.073+.011*e['sorriso'],.091),.0018,0x4e2031,6)
        if accessory=='mascara':
            m.loft([point(0,y,z) for y,z in [(-.126,.043),(-.094,.034),(-.042,.021),(-.03,.018)]],
                   [(.027,.029),(.073,.082),(.096,.111),(.096,.111)],a,face,base,24)
            for j in (-1,1):
                m.rod(point(0,-.095,.117),point(.076*j,-.048,.084),.0035,trim,6)
        elif accessory=='viseira':
            m.loft([head-.025*b,head+.011*b],[ (.097,.104),(.099,.107)],a,face,ink,18)
            m.rod(point(-.066,-.009,.097),point(.066,-.009,.097),[.003,.009,.003],trim)
        m.oval(point(0,.047,-.026),(.111,.118,.116),hair,20,basis)
        # Keep the hairline above the eyebrows while covering the high forehead.
        m.loft([point(0,.048,-.013),point(0,.09,-.014),point(0,.126,-.017),point(0,.15,-.025)],
               [(.103,.113),(.097,.11),(.081,.09),(.056,.069)],a,face,hair,24)
        if style in ('coque','longo'):
            for sign in (-1,1):
                sway=.012*sin(t*5+idx)*wind
                for strand in range(3):
                    x=sign*(.071+.012*strand)
                    root=point(x*.79,.115,.045-strand*.025)
                    mid=point(x,.052,.078-strand*.026)
                    tip=point(x*.93,-.029-.02*strand,.062-strand*.023+sway)
                    m.loft([root,mid,tip],[(.019,.03),(.015,.017),(.0006,.001)],a,face,hair,7)
        for i in range(17 if style in ('curto','tranca') else 0):
            phi=i*2*pi/17
            radial=a*cos(phi)+face*sin(phi)
            root=head+.054*b+.077*radial
            peak=root+.042*radial+b*(.046+.026*cos(4*phi))
            tip=root+.06*radial-face*(.065+.03*sin(phi*7))+b*(.04+.072*cos(phi*5))
            m.loft([root,peak,tip],[(.042,.04),(.029,.029),(.001,.001)],cross(radial,b),b,hair,7)
        for i in range(7):
            x=(i-3)*.026
            m.rod(point(x,.091,.065),point(x-.022,.032+.021*cos(i*4),.103-abs(x)*.34),[.026,.019,.0005],hair,7,a)
        if style=='coque':
            m.oval(point(0,.125,-.104),(.078,.081,.074),hair,14,basis)
            m.rod(point(-.125,.135,-.086),point(.125,.153,-.112),.006,trim)
            m.oval(point(.125,.153,-.112),(.016,.016,.016),trim,8,basis)
        elif style=='longo':
            for j in (-1,0,1):
                locks=self.chain('lock'+str(j),point(.066*j,.074,-.081),-face,8,.52-.116*abs(j),dt,
                                 -UP*8-face*3+a*j*2,obs,wind*3)
                m.loft(locks,[(.066*(1-i/8.6),.04*(1-i/8.6)) for i in range(9)],a,b,hair,9)
        elif style=='tranca':
            locks=self.chain('hair',point(0,.067,-.11),-face,7,.39,dt,
                             -UP*8-face*4,obs,wind*3)
            m.loft(locks,[(.047*(1-i/7.2),.042*(1-i/7.2)) for i in range(8)],a,b,hair,9)
        return m.export()
