"""Ground, gravity and water in shot coordinates, before the camera pass.

The actor, effect anchors and contact graph share one affine transform. Only
their shadow and reflection are projected here. No second translation of feet.
"""
from math import sin
import cv2 as cv
import numpy as np


def _separar_linha(row,n):
    """Recover spillover at a nominal grid split with an empty gutter nearby.

    Only shift a split when a single ink region actually crosses it. Keep an
    isotropic fit and the full adjacent drawing, including weapon extremities.
    """
    if n<2:
        return
    h,width = row.shape[:2]
    step = width//n
    opaque = row[:,:,3]>35
    empty = ~opaque.any(axis=0)
    for i in range(1,n):
        split = width*i//n
        if np.count_nonzero(opaque[:,split-1]&opaque[:,split])<.055*h:
            continue
        pad = int(.10*step)
        search = empty[split-pad:split+pad]
        edge = np.flatnonzero(np.diff(np.r_[False,search,False]))
        candidates = [(a,b) for a,b in zip(edge[::2],edge[1::2]) if b-a>=.03*step]
        if len(candidates)!=1:
            continue
        a,b = candidates[0]
        left = b<=pad
        cut = split-pad+(b if left else a)
        if abs(cut-split)>.06*step:
            continue
        start,end = (split,width*(i+1)//n) if left else (width*(i-1)//n,split)
        source = row[:,min(start,cut):max(end,cut)]
        # An isolated fragment or a prop that is not part of the adjacent
        # body must not cause re-registration.
        _,lab,stats,_ = cv.connectedComponentsWithStats(np.uint8(source[:,:,3]>35))
        main = 1+np.argmax(stats[1:,4])
        if (stats[main,3]<.45*h or stats[main,4]<.06*h*step or
            np.count_nonzero(lab[:,split-min(start,cut)]==main)<.045*h):
            continue
        target = row[:,start:end]
        new_h = round(h*target.shape[1]/source.shape[1])
        fitted = cv.resize(source,(target.shape[1],new_h),interpolation=cv.INTER_AREA)
        row[:,min(cut,split):max(cut,split)] = 0
        target[:] = 0
        offset = (h-new_h)//2
        target[offset:offset+new_h] = fitted


def limpar_sombras(img, grade):
    """Remove baked pencil shadows only from the decoded working copy.

    A candidate must be long, pale, near the baseline and exposed to
    transparency on both sides across most of its width. Outlined shoes,
    trousers and suspended props should not pass this last test.
    """
    nx, ny = grade
    H,W = img.shape[:2]
    if min(H//ny,W//nx)<64:
        return
    for j in range(ny):
        y0,y1 = j*H//ny,(j+1)*H//ny
        h = y1-y0
        _separar_linha(img[y0:y1],nx)
        for i in range(nx):
            cell = img[y0+round(.75*h):y1,i*W//nx:(i+1)*W//nx]
            w = cell.shape[1]
            color = cell[:,:,:3]
            alpha = cell[:,:,3]
            lo,hi = color.min(axis=2),color.max(axis=2)
            gray = (lo>=110)&(hi<=211)&(hi-lo<=21)&(alpha>=125)
            if gray.sum()<.12*w:
                continue
            _,lab,stats,_ = cv.connectedComponentsWithStats(np.uint8(gray))
            for k,(x,y,dx,dy,area) in enumerate(stats[1:],1):
                if dx<max(.056*w,2.1*dy) or dy>.128*h or y<.028*h or area<.21*dx*dy:
                    continue
                region = np.s_[y:y+dy,x:x+dx]
                stroke = lab[region]==k
                if np.std(lo[region][stroke])>(7 if dy>.085*h or dx<3.9*dy else 14):
                    continue
                xs = x+np.arange(dx)
                gap = max(2,round(.009*h))
                top = y+np.argmax(stroke,axis=0)-gap
                bottom = y+dy-1-np.argmax(stroke[::-1],axis=0)+gap
                clear = ((top>=0)&(bottom<len(cell))&(alpha[top.clip(0),xs]<55)&
                         (alpha[bottom.clip(max=len(cell)-1),xs]<55))
                if np.mean(clear)<.46:
                    continue
                # Keep the dark ink of the shoe edge intact.
                box = np.s_[y-1:y+dy+1,max(0,x-1):x+dx+1]
                rim = cv.dilate(np.uint8(lab[box]==k),np.ones((3,3),'uint8'))
                cell[box][(rim>0)&(lo[box]>=94)&(hi[box]-lo[box]<=26)]=0


def _grade(w, h):
    return np.meshgrid(np.linspace(0, 1, w, dtype='f'), np.linspace(0, 1, h, dtype='f'))


def _rampa(x):
    x = np.clip(x, 0, 1)
    return x*x*(3-2*x)


def _queda(bg):
    """Find persistent bright, cool vertical streams clear of sky and banks."""
    h, w = bg.shape[:2]
    x, y = _grade(w, h)
    rgb = bg.astype('f')
    light = rgb.mean(axis=2)
    cool = _rampa((rgb[:, :, 2]-rgb[:, :, 0]+4)/22)
    stream = cv.blur(_rampa((light-115)/90)*cool, (3, max(5, h//5)))
    top = max(.09, 1-.51*max(1,w/h))
    stream *= _rampa((y-top)/.095)*_rampa((.89-y)/.14)
    stream *= _rampa((.46-np.abs(x-.5))/.13)
    strength = np.mean(stream, axis=0)
    if strength.max() < .06:
        return None
    center = float(x[0, strength.argmax()])
    blend = _rampa((stream-.05)/.65)*_rampa((.25-np.abs(x-center))/.16)
    return x, y, blend, center


class Solo:
    def __init__(self, fundo, ambiente, grafo=None):
        self.h, self.w = fundo.shape[:2]
        self.fase = ambiente.fase
        self.agua = ambiente.terreno in ('agua', 'cachoeira')
        self.passos = tuple(self._passadas(grafo)) if grafo is not None else ()
        self.cascata = None
        self.copa = None
        if not self.agua:
            return
        # Bound temporary maps even at export resolution. The base drawing
        # retains its original resolution above the waterline.
        w, h = min(640, self.w), min(360, self.h)
        mini = cv.resize(fundo, (w, h), interpolation=cv.INTER_AREA)
        if ambiente.terreno=='cachoeira':
            self.cascata = _queda(mini)
            if ambiente.vento and self.cascata is not None:
                # Only vary light on textured greenery. Never displace cliffs,
                # the sky or outlines to fake a more active background.
                r,g,b=cv.split(mini.astype('f'))
                green=_rampa((g-r+1)/12)*_rampa((g-b+2)/16)
                # Normalize the blur inside green areas so a bright strip of
                # white water next to a flat bank cannot activate that bank.
                weight=cv.GaussianBlur(green,(9,9),2)
                mean=cv.GaussianBlur(g*green,(9,9),2)/np.maximum(weight,1e-4)
                texture=green*cv.absdiff(g,mean)
                leaves=green.copy()
                leaves*=_rampa(cv.blur(texture,(9,9))/7)
                leaves*=_rampa((ambiente.linha_agua-self.cascata[1])/.1)
                if leaves.max()>.05:
                    self.copa=(green*cv.GaussianBlur(leaves,(5,5),1),ambiente.vento)
            self.vazao=.76+.57*ambiente.reflexo
        self.top = min(self.h-1, int(self.h*min(.8, ambiente.linha_agua)))
        x, z = self.grid = _grade(w, max(2, round(h*(1-self.top/self.h))))
        # The river broadens toward the camera. Even a tightly cropped ravine
        # has a foreground surface at the support line.
        center = self.cascata[3] if self.cascata else .5
        edge = (.07+.90*z-np.abs(center-x)+.024*np.sin(44*x+9*z))
        self.shore = (_rampa(z*5)*_rampa(edge*9))[:, :, None]
        self.source = cv.GaussianBlur(mini, (5, 3), .9)
        self.ref = (self.top/self.h)*(h-1)
        # Material tint follows the scene's exposure instead of a fixed blue.
        luminance = float(np.mean(mini))
        self.tint = np.array([.34, .88, 1.12], 'f')*max(20., luminance)

    def _passadas(self, grafo):
        # Emit in world space at touchdown. A splash must stay behind after
        # the runner leaves, including when frames are rendered out of order.
        for c in grafo.order:
            if c.papel!='ator' or c.pai or 'apoio' not in c.poses[0].ancoras:
                continue
            last = -.2
            direction = -1 if c.poses[-1].centro[0]<c.poses[0].centro[0] else 1
            for pose in c.poses:
                t = pose.segundo+c.atraso
                if t-last<.17 or not pose.acao.startswith(('passada','corrida','avanco')):
                    continue
                if abs(pose.centro[1]-pose.chao)>.025:
                    continue
                state = grafo.estados(t)[0].get(c.nome)
                if state is None or state.alfa<.5:
                    continue
                x, y = state.ponto('apoio')
                if abs(y/self.h-state.chao)>.023 or not 0<=x<self.w:
                    continue
                last = t
                yield t, round(x), round(y), direction

    def _particulas(self,img,t):
        for hit,x,y,direction in self.passos:
            age = t-hit
            if not 0<age<.36:
                continue
            h = self.h
            r = round(h*.19)
            left,top = max(0,x-r),max(0,y-r)
            patch = img[top:y+r+1,left:x+r+1]
            if not patch.size:
                continue
            fog = patch.copy()
            for i in range(14):
                u = age-(i%4)*.008
                if u<=0:
                    continue
                vx = -.33*direction+.24*sin(i*17)
                vy = .44+.30*sin(i*2.3)
                px = x-left+round(u*vx*h)
                if self.agua:
                    height = u*(vy-2.5*u)
                    if height<=0:
                        continue
                    py = y-top-round(height*h)
                    end = px-round(h*.015*vx),py+round(h*.015*(vy-5*u))
                    cv.line(fog,(px,py),end,(208,239,251),max(1,h//425),cv.LINE_AA)
                else:
                    py = y-top-round(u*vy*h*.36)
                    cv.circle(fog,(px,py),max(1,round(h*(.005+.07*u))),
                              (198,179,141),-1,cv.LINE_AA)
            k = (.9 if self.agua else .33)*(1-age/.36)
            cv.addWeighted(patch,1-k,fog,k,0,dst=patch)

    def animar(self, img, t):
        if not self.agua:
            self._particulas(img,t)
            return
        local = t
        t += self.fase
        if self.cascata is not None:
            x, y, mask, center = self.cascata
            # Faster descent near the bottom, irregular filaments against
            # the spray. Keep the mountains' edges stationary.
            u = np.sqrt(y+.05)
            lane = 2*np.sin(82*x)+np.sin(228*x+5*y)
            v = 54*u-12*t+lane
            flow = np.sin(v)+.62*np.sin(1.6*v+7*lane)+.51*np.sin(2.8*v-3*lane)
            mist = np.exp(-((x-center+.014*sin(t*2))/.138)**2-((y-.717)/.093)**2)
            foam = np.sin(62*x+44*y+4*t+2*np.sin(27*y+6*t))
            # Bright filaments travel down the stream in the direction of
            # gravity. Wind moves the spray at the base on a separate clock.
            ribbons=np.maximum(0,flow-.47)**2
            spray=np.sin(37*x-4*t+2*np.sin(27*y+3*t)+np.sin(89*x+48*y-5*t))
            opacity = mask*(17*flow+8*ribbons+2)*self.vazao
            opacity += mist*(23+8*foam+16*spray)
            if self.copa is not None:
                leaves,wind=self.copa
                phase=57*x+37*y-12*wind*t+2*np.sin(39*y+3*t)
                flecks=np.sin(phase)+.65*np.sin(phase*1.7+42*y)
                opacity+=leaves*(13*flecks+12*np.maximum(0,flecks)**2)*abs(wind)
            glow = cv.resize(opacity, (self.w,self.h))
            cv.add(img, cv.cvtColor(glow, cv.COLOR_GRAY2RGB), img, dtype=cv.CV_8U)
        x, z = self.grid
        h, w = self.source.shape[:2]
        u = np.log1p(z*2)
        a = 46*u-4.2*t+1.38*np.sin(16*x+9*z+t)
        b = 81*u-6.3*t+1.81*np.sin(26*x-13*z-2*t)
        swell = np.sin(a)+.57*np.sin(b)+.31*np.sin(2.2*b+45*x)
        mx = (x+.006*swell)*(w-1)
        my = self.ref-(.53*z+.045*swell)*h
        mirror = cv.remap(self.source, mx, my, cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT101)
        shine = np.maximum(0,swell-.89)**2
        water = np.clip(.65*mirror+.48*self.tint+66*shine[:, :, None],0,255)
        roi = img[self.top:]
        original = cv.resize(roi, (x.shape[1], x.shape[0]))
        # Add only the difference, so pixels outside the bank stay sharp.
        delta = (water-original)*self.shore
        cv.add(roi, cv.resize(delta, (self.w, len(roi))), roi, dtype=cv.CV_8U)
        self._particulas(img,local)

    def _refletir(self, img, state, a, x, y, linha):
        """Flip the already projected premultiplied cel about its support."""
        if linha < self.top or linha>=self.h:
            return
        n = min(self.h-linha, max(2, round(.16*self.h)))
        t = self.fase+state.local
        dx, dy = _grade(a.shape[1], n)
        scale = n/self.h
        wave = np.sin(99*scale*dy-6*t+3*np.sin(9*dx+4*dy))+.6*np.sin(212*scale*dy+4*t+10*dx)
        mx = dx*(a.shape[1]-1)+wave*dy*(.015*self.h)
        my = (linha-y-1)-n*dy*1.48+wave*dy*(.017*self.h)
        ref = cv.remap(a, np.float32(mx), np.float32(my), cv.INTER_LINEAR)
        roi = img[linha:linha+n,x:x+a.shape[1]]
        factor = (state.alfa*(1-dy)*(.43+.08*wave))[:, :, None]
        roi[:] = np.minimum(255, roi*(1-ref[:, :, 3:4]*(factor/255))+ref[:, :, :3]*factor)

    def projetar(self, img, state, a, x, y):
        if state.alfa<=0:
            return
        ground = round(self.h*state.chao)
        if not 0<=ground<self.h:
            return
        # Detect bottom strokes *after* mesh animation, mirroring and rotation.
        # This ties the contact shadow to the drawn sole, not the cel's center.
        last = min(len(a),ground-y+max(2,round(.045*self.h)))
        if last<=0:
            return
        first = max(0,ground-y-round(self.h*.085))
        strip = a[first:last, :, 3]
        opaque = strip>128
        if not opaque.any():
            if self.agua:
                self._refletir(img,state,a,x,y,ground)
            self._sombra(img,state.centro[0],ground,.105,.014,.33*state.alfa*state.sombra)
            return
        lowest = last-1-opaque[::-1].argmax(axis=0)
        visible = opaque.any(axis=0)
        yfoot = int(lowest[visible].max())
        bottom = y+yfoot
        margin = max(2, round(.019*self.h))
        attached = abs(ground-bottom)<=margin
        plane = bottom if attached else ground
        if self.agua:
            self._refletir(img,state,a,x,y,plane)
        # Broad occlusion under the center of mass, concentrated at each
        # distinct sole. Leave air between the shadow and a jumping character.
        factor = state.alfa*state.sombra
        self._sombra(img,state.centro[0],ground,.145,.021,.61*factor)
        close = np.flatnonzero(visible & (lowest>=yfoot-margin))
        if attached and getattr(getattr(state,'desenho',None),'acao','')=='guarda_sustentada':
            # Perspective puts the far sole above the near one. Resolve each
            # support locally, without grounding a raised foot during a kick.
            cols=np.flatnonzero(visible)
            groups=np.split(cols,np.flatnonzero(np.diff(cols)>max(2,.012*self.h))+1)
            bases=[g[lowest[g]>=lowest[g].max()-margin] for g in groups
                   if len(g)>.018*self.h and lowest[g].max()>=yfoot-.072*self.h]
            if len(bases)==2 and bases[1][0]-bases[0][-1]>.04*self.h:
                close=np.concatenate(bases)
        runs = np.split(close,np.flatnonzero(np.diff(close)>max(2,.009*self.h))+1)
        for run in sorted(runs,key=len,reverse=True)[:2]:
            px = x+.5*(run[0]+run[-1])
            py = y+int(lowest[run].max()) if attached else ground
            radius = min(.115,max(.025,len(run)/self.h*.81))
            self._sombra(img,px,py,radius,.009, min(.8,(1.84 if attached else .8)*factor))
            if attached and self.agua and py>=self.top:
                self._esteira(img,int(px),py,radius,state)

    def _sombra(self,img,cx,cy,width,height,opacity):
        rx,ry = max(2,round(width*self.h)), max(2,round(height*self.h))
        cx = round(cx)
        x1,x2 = max(0,cx-rx),min(self.w,cx+rx+1)
        y1,y2 = max(0,cy-ry),min(self.h,cy+ry+1)
        if x1>=x2 or y1>=y2:
            return
        yy,xx = np.ogrid[y1:y2,x1:x2]
        mask = np.maximum(0,1-((xx-cx)/rx)**2-((yy-cy)/ry)**2)**1.3
        area = img[y1:y2,x1:x2]
        area[:] = area*(1-opacity*mask[:,:,None])

    def _esteira(self,img,cx,cy,radius,state):
        h = self.h
        rx = max(4,round(h*(radius+.06)))
        ry = max(3,round(h*.035))
        x,y = max(0,cx-rx),max(0,cy-ry)
        area = img[y:cy+ry+1,x:cx+rx+1]
        if not area.size:
            return
        t = state.local+self.fase
        for delta in (0.,.5):
            phase = (t*2.4+delta)%1
            ring = area.copy()
            r = round((radius*.79+.055*phase)*h)
            axes = max(3,r), max(1,round(.16*r))
            for angle in (8,142,223):
                cv.ellipse(ring,(cx-x,cy-y),axes,0,angle,angle+56,(216,244,253),max(1,h//540),cv.LINE_AA)
            k = .69*(1-phase)*state.alfa
            cv.addWeighted(area,1-k,ring,k,0,dst=area)
