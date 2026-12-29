"""Procedural fields for short astrophysics shots. Illustrative, without physical units."""
import numpy as np
from math import pi


def _ease(z):
    z = np.clip(z, 0, 1)
    return z*z*(3-2*z)


def _tempo(t, curva):
    if not curva:
        return t
    # Monotone, limited retiming. Keep the take's first and last instants fixed.
    return .45*t + .55*float(np.interp(t, np.linspace(0, 1, len(curva)), curva))


def casca(x, y, t, a, b, vapor, amp):
    r = np.hypot(x, y)
    theta = np.arctan2(y, x)
    age = max(0, (t-.105)/.895)
    # Expansion slows with age. Fixed angular structure moves with both shells.
    lobes = .068*np.sin(5*theta+.6) + .037*np.cos(11*theta) + .021*np.sin(19*theta)
    radius = .019 + .53*age**.72
    u = r/(radius*(1+lobes+.029*a+.016*b))
    ribs = .62 + .23*np.sin(31*theta + 5*u + 2*a) + .14*np.cos(47*theta - 9*u + 3*b)
    front = np.exp(-((u-1)/.068)**2)
    fil = np.exp(-((u-.82-.06*b)/.16)**2)*ribs
    wake = np.exp(-((u-.59-.075*a)/.085)**2)
    impulse = np.exp(-((t-.12)/.067)**2 - (r/.12)**2)
    interior = _ease((.89-u)*1.7)*np.maximum(0, .28+.16*a+.12*b)*ribs
    light = .73*impulse + _ease(age*9)*(1-.52*age)*(.23*front + .70*fil + .21*wake + interior)
    flow = _ease(age*8)*(.055*front + age*.11*vapor*_ease((1.17-u)*3)) * min(amp, 1.6)
    return -x*flow, -y*flow, light, (255, 204-76*age, 163+90*age)


def arcos(x, y, t, a, b, vapor, amp, raio, angulo):
    # Transform into a local frame tangent to the detected limb. Anchor both feet.
    cs, sn = np.cos(angulo), np.sin(angulo)
    u = (y*cs-x*sn)/raio
    v = (x*cs+y*sn)/raio - .965
    light = np.zeros_like(x)
    for i in range(6):
        phase = np.clip(t*1.32-.057*i, 0, 1)
        half = .13+.017*i
        path = (u-.035*np.sin(2*pi*t+i/4))/(half+.035*phase)
        lift = (.07+.31*_ease(phase)+.026*i)*(1-path**2)
        strand = np.exp(-((v-lift-.012*a)/(.012+.005*i))**2)
        pulse = .48+.52*np.exp(-((path-1.7*np.sin(phase*pi-.95+i*.17))/.48)**2)
        light += .31*strand*pulse*_ease(phase*7)*_ease((1.1-np.abs(path))*7)
    active = _ease((.45-np.abs(u))*6)*_ease((v+.22)*7)*_ease((.69-v)*5)
    rise = (.015+.053*t)*vapor*active*amp
    return -cs*rise*(1+.3*a), -sn*rise*(1+.3*b), light*active, (255, 162, 64)


def disco(x, y, t, a, b, vapor, amp):
    # Projected differential flow with a protected dark center and a moving hot spot.
    v = y/.34
    r = np.hypot(x, v)
    mask = _ease((r-.084)*12)*_ease((.66-r)*6)*_ease((np.hypot(x, y)-.057)*26)
    angle = (t-.5)*min(amp, 1.6)*.86/(.52+(r/.25)**1.5)*mask
    c, s = np.cos(angle), np.sin(angle)
    dx, dy = (c-1)*x-s*v, ((c-1)*v+s*x)*.34
    theta = np.arctan2(v, x)
    rings = .5+.5*np.sin(106*r+2*theta+2*a-9*t)
    hot = np.exp(4.2*(np.cos(theta+7*t+.25*b)-1))
    light = mask*vapor*(.025+.19*hot)*(.46+.54*rings)
    return dx, dy, light, (255, 189, 113)


def jatos(x, y, t, a, b, vapor, amp):
    angle = .39+.041*np.sin(2*pi*t)
    along = y*np.cos(angle)-x*np.sin(angle)
    u = x*np.cos(angle)+y*np.sin(angle)
    v = np.abs(along)
    width = .009+.095*v
    front = .06+.61*t**.81
    band = _ease((front-v)/.08)*np.exp(-((u+.18*a*width)/width)**2)
    knots = .48+.52*np.cos(59*v-24*t+b)**2
    cap = np.exp(-((v-front)/.036)**2-(u/(2.5*width))**2)
    sheath = _ease((front-v)/.14)*np.exp(-((u+.15*b*width)/(2.6*width))**2)
    light = (.81*band*knots+.52*cap+.16*sheath+.33*np.exp(-(u*u+v*v)/.002))*_ease(t*12)
    flow = .16*amp*band*vapor
    return -x*flow, -y*flow, light, (146, 195, 255)


def dupla(x, y, t, a, b, vapor, amp, fusao=False):
    # Two emitters rotate around their common center. Their orbital rate accelerates.
    angle = 2*pi*(.94*t+.83*t*t)
    radius = .235*(1-(1 if fusao else .78)*t**2)
    c, s = np.cos(angle), np.sin(angle)
    u, v = x*c+y*s, y*c-x*s
    r1 = (u-radius)**2+v*v
    r2 = (u+radius*.75)**2+v*v
    light = sum(.94*np.exp(-rr/.0013) + .42*np.exp(-rr/.005)
                + .21*np.exp(-rr/.021) for rr in (r1, r2))
    flow = (.008/(.018+r1)+.008/(.018+r2))*.08*amp*vapor
    return y*flow, -x*flow, light, (180, 221, 255)


def campos(config, x, y, t, a, b, vapor, amp, raio):
    t = _tempo(t, config.get("curva"))
    args = x, y, t, a, b, vapor, amp
    nome = config["efeito"]
    if nome == "quilonova":
        p, q, _ = config.get("limites", [.5, .72, 1.])
        ritmo = config.get("ritmos", [None]*3)
        if t < p:
            return dupla(x, y, _tempo(t/p, ritmo[0]), a, b, vapor, amp, True)
        jt = _tempo(min(1., (t-p)/(q-p)), ritmo[1])
        ex = _tempo(max(0., (t-q)/(1-q)), ritmo[2])
        u, v, l, _ = jatos(x, y, jt, a, b, vapor, amp)
        r2 = x*x+y*y
        core = (1.88*np.exp(-r2/(.0013+.011*jt))+.84*np.exp(-r2/.005)
                +.42*np.exp(-r2/.021))*np.exp(-5*jt)
        if t <= q:
            return u, v, l+core, (180+75*jt, 221-90*jt, 255)
        dx, dy, luz, _ = casca(x, y, ex, a, b, vapor, amp)
        fade = 1.-_ease(ex*1.8)
        return dx+u*fade, dy+v*fade, luz+(l+core)*fade, (255-108*ex, 131+81*ex, 255)
    if nome == "arcos_coronais":
        return arcos(*args, raio, config.get("angulo", -.74))
    if nome == "jatos_polares" and config.get("sombra"):
        dx, dy, light, cor = jatos(*args)
        mask = _ease((np.hypot(x, y)-.133)/.058)
        return dx*mask, dy*mask, light*mask, cor
    return {"ejecta": casca, "disco_relativistico": disco, "jatos_polares": jatos,
            "binarias": dupla}[nome](*args)
