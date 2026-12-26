"""Peças articuladas com comprimentos constantes em coordenadas do desenho.
A pose inicial define os pivôs. A guia orienta os ossos, sem deformar as texturas.
"""
from math import atan2,cos,sin,pi,acos
import numpy as np
import cv2 as cv

def ang(v):return atan2(float(v[1]),float(v[0]))
def tam(v):return float(np.linalg.norm(v))
def rot(a):return np.array(((cos(a),-sin(a)),(sin(a),cos(a))),np.float64)
def arco(a,b,t):
    return a+atan2(sin(b-a),cos(b-a))*t
def peso(t):
    t=max(0.,min(1.,t))
    return t*t*(3.-2.*t)


def detectar(a):
    import captura
    if not captura.diagnostico()['disponivel']:
        raise ValueError('Informe juntas COCO18 ou instale o perfil movimento para a pose inicial.')
    alpha=a[:,:,3:4].astype(np.float32)/255
    rgb=np.uint8(alpha*a[:,:,:3]+(1-alpha)*202)
    m=captura._DWPose()
    caixa=cv.boundingRect((a[:,:,3]>82).astype(np.uint8))
    pontos=m.corpo(rgb,caixa)
    if min(pontos[:14,2])<.14:
        raise ValueError('Articulações incompletas. Use uma imagem com as mãos e os pés separados ou preencha juntas COCO18.')
    return [(float(x),float(y)) for x,y in pontos[:,:2]]


def perna(q,p,a,b,duplo):
    """Solução planar com joelho preferencial e distância de alcance limitada."""
    dir=p-q
    d=max(abs(a-b)+1e-5,min(a+b-1e-6,tam(dir)))
    t=ang(dir)
    joelho=q+rot(t+duplo*acos(max(-1.,min(1.,(a*a+d*d-b*b)/(2*a*d)))))@np.array([a,0.])
    return joelho,q+rot(t)@np.array([d,0.])


class Marionete:
    def __init__(self,a,d):
        self.d=d
        self.avisos=[]
        self.juntas=d.juntas or detectar(a)
        if max(a.shape[:2])>1650:
            z=1650/max(a.shape[:2])
            a=cv.resize(a,None,fx=z,fy=z,interpolation=cv.INTER_AREA)
        h,w=a.shape[:2]
        p=np.float64(self.juntas)*[w,h]
        meio=(p[8]+p[11])*.5
        p[1]=(p[2]+p[5])*.5
        self.p=np.vstack([p,meio])
        p=self.p
        _,yt,_,alt=cv.boundingRect((a[:,:,3]>90).astype('uint8'))
        self.alt=alt
        if min(w,h)<32 or alt<55 or tam(p[18]-p[1])<.09*alt or min(tam(p[i]-p[j]) for i,j in
            [(1,0),(2,3),(3,4),(5,6),(6,7),(8,9),(9,10),(11,12),(12,13)])<.026*alt:
            raise ValueError('Pose inválida. Confira ombros, braços, quadril, joelhos e tornozelos no desenho.')
        self.base=np.array([meio[0],yt+alt])
        self.lado=1 if p[2,0]<p[5,0] else -1
        self.guia=None
        if d.guia:
            import coreografia
            largura,altura,self.taxa,g=coreografia.ler(d.guia)
            if d.ator>g.shape[1]:raise ValueError('Ator ausente no arquivo de poses.')
            g=g[:,d.ator-1].copy()
            g[:,:,:2]*=[largura,altura]
            linha=np.arange(len(g))
            for j in range(14):
                bom=g[:,j,2]>.10
                if not bom.any():raise ValueError('Faltam articulações na guia COCO18. Verifique cobertura e ator.')
                if bom.mean()<.8:self.avisos.append(f'Ponto {j} pouco visível na guia. Confira a interpolação.')
                for k in (0,1):g[:,j,k]=np.interp(linha,linha[bom],g[bom,j,k])
            q=(g[:,8,:2]+g[:,11,:2])*.5
            self.fator=tam(meio-p[1])/max(1,np.median(np.linalg.norm(q-g[:,1,:2],axis=1)))
            g=np.concatenate((g[:,:,:2],q[:,None,:]),axis=1)
            self.guia=g
        self.partes=[]
        # O quadril mantém uma peça de ligação contínua atrás das coxas.
        corte=a[int(meio[1]+.02*alt):int(meio[1]+.04*alt)+1,
                max(0,int(meio[0]-.025*alt)):int(meio[0]+.025*alt)+1,:3]
        if not corte.size:raise ValueError('Quadril fora do desenho.')
        self.pelve=np.median(corte.reshape(-1,3),axis=0)
        self.pelve=tuple(int(c) for c in np.nan_to_num(self.pelve,nan=40.))
        # Atribuição por distância a segmentos do esqueleto. Limites arredondados
        # se sobrepõem nos pivôs para não abrir fendas com o movimento.
        yy,xx=np.nonzero(a[:,:,3]>10)
        coords=np.stack((xx,yy),axis=1).astype('float32')
        ids=np.zeros(len(xx),np.int16)
        melhor=np.full(len(xx),np.inf,np.float32)
        pecas=[(8,9,.86),(11,12,.86),(9,10,1.),(12,13,1.),(18,1,.67),(1,0,.85),
               (2,3,1.07),(5,6,1.07),(3,4,1.),(6,7,1.)]
        # Distância até a superfície do tronco, incluindo a largura dos ombros.
        for k,(i,j,mult) in enumerate(pecas):
            v=np.float32(p[j]-p[i])
            xy=coords-np.float32(p[i])
            u=((xy[:,0]*v[0]+xy[:,1]*v[1])/max(1,v@v)).clip(0,1)
            if i==1:u=np.maximum(u,.35)
            if i==18:u=np.minimum(u,.94)
            if i in (8,11):u=np.maximum(u,.035)
            delta=xy-u[:,None]*v
            dis=(delta[:,0]**2+delta[:,1]**2)*mult*mult
            if i==18:dis-=((.029+.033*u)*alt)**2
            usar=dis<melhor
            ids[usar]=k;melhor[usar]=dis[usar]
        # A faixa do rosto jamais deve rodar com ombro ou tórax.
        eixo=(coords[:,0]-p[1,0])/alt
        nivel=(coords[:,1]-p[1,1])/alt
        face=(np.abs(eixo)<.141)&(nivel<-.039)
        ids[face]=5
        for om,braco in ((2,6),(5,7)):
            x=(coords[:,0]-p[om,0])/alt*np.sign(p[om,0]-p[1,0])
            y=(coords[:,1]-p[om,1])/alt
            ids[(ids==4)&(x>.022)&(y>-.032)&(y<.14)]=braco
        # Unir apenas as partes vizinhas. Rótulos corporais permanecem rígidos.
        for k,(i,j,_) in enumerate(pecas):
            mask=np.zeros((h,w),np.uint8)
            mask[yy[ids==k],xx[ids==k]]=255
            for n in (i,j):
                if n in (0,4,7,10,13):continue
                raio=.031 if n in (3,6,9,12) else (.069 if n in (8,11) else .045)
                cv.circle(mask,tuple(np.int32(p[n])),int(raio*alt),255,-1)
            if i==18:
                for n in (2,5,8,11):cv.circle(mask,tuple(np.int32(p[n])),int((.047 if n in (2,5) else .06)*alt),255,-1)
            mask=cv.dilate(mask,cv.getStructuringElement(cv.MORPH_ELLIPSE,(5,5)))
            if i!=1:
                mask[:max(0,round(p[1,1]-.039*alt)),max(0,round(p[1,0]-.128*alt)):round(p[1,0]+.128*alt)]=0
            if i==18:
                for om in (2,5):
                    cx=round(p[om,0])
                    if cx<p[1,0]:mask[:,:max(0,cx-round(.023*alt))]=0
                    else:mask[:,cx+round(.023*alt):]=0
            mask[a[:,:,3]<10]=0
            count,labels,stats,_=cv.connectedComponentsWithStats(mask)
            if count>2:
                area=stats[1:,cv.CC_STAT_AREA]
                mask[np.r_[False,area<max(8,area.max()*.025)][labels]]=0
            x,y,l,b=cv.boundingRect(mask)
            if not l or not b:raise ValueError('Parte corporal vazia. Confira o desenho e os pivôs.')
            rec=a[y:y+b,x:x+l].copy()
            rec[:,:,3]=cv.min(rec[:,:,3],mask[y:y+b,x:x+l])
            rec[:,:,:3]=np.uint8(rec[:,:,:3]*(rec[:,:,3:4].astype('float32')/255.))
            self.partes.append((i,j,p[i]-[x,y],rec))

    def pose(self,t):
        p=self.p
        q=p.copy()
        if self.guia is not None:
            z=t*self.taxa
            z=z%len(self.guia) if self.d.ciclo else min(len(self.guia)-1,z)
            k=int(z)
            b=(k+1)%len(self.guia) if self.d.ciclo else min(k+1,len(self.guia)-1)
            y=self.guia[k]+(self.guia[b]-self.guia[k])*(z-k)
            q[18]=p[18]+(y[18]-self.guia[0,18])*self.fator
            tronco=ang(y[1]-y[18])-ang(p[1]-p[18])
            for i in (8,11,1,2,5):q[i]=q[18]+rot(tronco)@(p[i]-p[18])
            for i,j in ((1,0),(2,3),(5,6),(3,4),(6,7),(8,9),(11,12),(9,10),(12,13)):
                angulo=ang(y[j]-y[i]) if tam(y[j]-y[i])>1 else ang(p[j]-p[i])
                q[j]=q[i]+tam(p[j]-p[i])*np.array([cos(angulo),sin(angulo)])
            return q
        # Antecipar, recolher, estender em arco e assentar o peso na perna de apoio.
        d=self.d; ciclo=2.3
        u=(t%ciclo if d.ciclo else min(t,ciclo))/ciclo
        levantar=peso((u-.18)/.22)*(1-peso((u-.58)/.27)) if d.acao=='chute' else 0
        bater=peso((u-.38)/.085)*(1-peso((u-.485)/.135)) if d.acao=='chute' else 0
        onda=sin(2*pi*u)
        prepara=sin(pi*min(u/.26,1)) if d.acao=='chute' else 0
        s=self.lado
        q[18]+=self.alt*np.array([s*(.064*levantar+.007*onda),.004+.003*onda+.027*prepara-.012*levantar])
        giro=s*(.065*onda+.21*levantar+.13*bater)
        for j in (1,2,5):q[j]=q[18]+rot(giro)@(p[j]-p[18])
        q[0]=q[1]+rot(.38*giro+.04*sin(2*pi*u+.5))@(p[0]-p[1])
        for i,l in ((8,-s),(11,s)):
            q[i]=q[18]+rot(s*.24*levantar)@(p[i]-p[18])
            a,b=tam(p[i+1]-p[i]),tam(p[i+2]-p[i+1])
            destino=p[i+2].copy()
            if i==8:
                alvo=q[i]+(a+b)*np.array([l*(.46+.49*bater),.285-.54*bater])
                destino+=(alvo-destino)*levantar
            q[i+1],q[i+2]=perna(q[i],destino,a,b,-l)
        for i,l in ((2,-s),(5,s)):
            def vetor(r):return np.array([l*sin(r),cos(r)])
            cota=.63+.14*onda+.55*levantar
            ponta=2.98+.27*onda-.6*levantar
            if d.acao=='aceno':
                acenar=peso(u/.16)*(1-peso((u-.82)/.18)) if i==5 else 0.
                cota=.36+.93*acenar+.064*onda
                ponta=.24+(2.68+.44*sin(8*pi*u))*acenar
            else:
                entrada=.38+.62*peso(u/.15)*(1-peso((u-.8)/.20))
                ponta=.42+entrada*(ponta-.42)
            q[i+1]=q[i]+tam(p[i+1]-p[i])*vetor(cota)
            q[i+2]=q[i+1]+tam(p[i+2]-p[i+1])*vetor(ponta)
        return q

    def desenhar(self,img,t,x,y,altura,lado,pose=None,mascara=False,projetada=False):
        q=self.pose(t) if pose is None else pose
        escala=altura/self.alt
        H,W=img.shape[:2]
        escala_xy=np.diag([escala*lado,escala])
        def tela(pt):return np.rint(np.array([x,y])+escala_xy@(pt-self.base)).astype(np.int32)
        anel=np.int32([tela(q[18]+rot(a)@np.array([self.alt*.091,0])) for a in np.linspace(0,2*pi,26)])
        tinta=(255,255,255) if mascara else self.pelve
        cv.fillConvexPoly(img,anel,tinta,cv.LINE_AA)
        for i,j in ((8,9),(11,12)):
            cv.line(img,tela(q[18]),tela(q[i]+(q[j]-q[i])*.16),tinta,max(1,int(altura*.097)),cv.LINE_AA)
        camadas=self.partes
        if projetada:
            # A manga passa atrás da frente do tronco, a mão passa à frente.
            camadas=sorted(camadas,key=lambda p: {2:1,5:1,18:2,1:3,3:4,6:4}.get(p[0],0))
        for i,j,origem,rec in camadas:
            R=escala_xy@rot(ang(q[j]-q[i])-ang(self.p[j]-self.p[i]))
            if projetada and i not in (1,18):
                v=self.p[j]-self.p[i]
                l=tam(v)
                eixo=v/l
                R=R@(np.eye(2)+(tam(q[j]-q[i])/l-1)*np.outer(eixo,eixo))
            pos=np.array([x,y])+escala_xy@(q[i]-self.base)-R@origem
            h,w=rec.shape[:2]
            pts=np.float64([[0,0],[w,0],[0,h],[w,h]])@R.T+pos
            x0,y0=np.maximum(np.floor(pts.min(0)).astype(int)-1,0)
            x1,y1=np.minimum(np.ceil(pts.max(0)).astype(int)+1,[W,H])
            if x1<=x0 or y1<=y0:continue
            m=np.column_stack((R,pos-[x0,y0]))
            pixel=cv.warpAffine(rec,m,(int(x1-x0),int(y1-y0)),flags=cv.INTER_LINEAR)
            area=img[y0:y1,x0:x1]
            a=(255-pixel[:,:,3:4]).astype(np.float32)/255.
            tinta_pixel=pixel[:,:,3:4] if mascara else pixel[:,:,:3]
            area[:]=np.minimum(255.,area*a+tinta_pixel).astype(np.uint8)
