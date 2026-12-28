"""Flag repeated stretch and recoil in decoded pixels. No skeleton or actor labels needed."""
from collections import deque
import math


class Estabilidade:
    def __init__(self):
        self.anterior=None
        self.history=deque(maxlen=6)
        self.alerts=[]
        self.pairs=0
        self.peak=0.

    def observar(self,gray,index):
        import cv2 as cv
        import numpy as np
        a,self.anterior=self.anterior,gray
        if a is None:
            return
        points=cv.goodFeaturesToTrack(a,96,.018,6)
        if points is None or len(points)<12 or cv.absdiff(a,gray).mean()>48:
            self.history.clear()
            return
        to,ok,errors=cv.calcOpticalFlowPyrLK(a,gray,points,None,winSize=(15,15),maxLevel=2)
        valid=(ok.ravel()==1)&(errors.ravel()<14)
        if valid.sum()<12:
            self.history.clear()
            return
        x,y=points[valid,0],to[valid,0]
        # Estimate the global transform. Normal translation, roll and uniform zoom
        # leave the ratio between the two singular values unchanged.
        matrix,mask=cv.estimateAffine2D(x,y,ransacReprojThreshold=1.25,maxIters=128)
        if matrix is None or mask.sum()<max(10,.60*len(x)):
            self.history.clear()
            return
        tracked=x[mask.ravel()==1]
        if min(np.ptp(tracked,axis=0))<18:
            self.history.clear()
            return
        self.registrar(matrix[:,:2],index)

    def registrar(self,linear,index):
        import numpy as np
        if not np.isfinite(linear).all() or np.linalg.det(linear)<=0:
            self.history.clear()
            return
        _,scales,axes=np.linalg.svd(linear)
        if scales[1]<.65 or scales[0]>1.5:
            self.history.clear()
            return
        self.pairs+=1
        ratio=float(scales[0]/scales[1])
        self.peak=max(self.peak,ratio-1)
        u,v=axes[0]
        delta=math.log(ratio)*np.array([u*u-v*v,2*u*v])
        # Only alert on a short reversal. One stretch can be an intentional smear.
        if ratio>1.035 and any(np.dot(delta,d)<-.035**2 for d in self.history):
            if (not self.alerts or index-self.alerts[-1]>5) and len(self.alerts)<24:
                self.alerts.append(index)
        self.history.append(delta)

    def resumo(self):
        return dict(pares_medidos=self.pairs,pico_pct=round(self.peak*100,2),
                    revisar_quadros=self.alerts,
                    metodo='Oscilação de escala global. Perspectiva e efeitos podem gerar alertas. Sem avaliação anatômica.')
