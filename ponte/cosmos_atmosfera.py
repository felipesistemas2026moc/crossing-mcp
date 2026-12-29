"""CPU cloud flight. Integrate extinction along perspective rays in a seeded 3-D field."""

from math import sin
import re

import cv2 as cv
import numpy as np

# Art direction, not calibrated spectra. Sky, shadow, rim, optical thickness and wind.
PERFIS = {
    "venus": ((237, 161, 65), (87, 39, 15), (255, 236, 168), 1.38, .24),
    "terra": ((78, 154, 227), (52, 79, 118), (255, 251, 234), .94, .17),
    "marte": ((227, 143, 100), (100, 44, 34), (255, 216, 169), .64, .36),
    "jupiter": ((236, 191, 145), (94, 48, 41), (255, 241, 211), 1.21, .61),
    "saturno": ((218, 187, 126), (99, 78, 56), (255, 245, 193), 1.12, .42),
    "urano": ((104, 191, 198), (25, 77, 94), (206, 255, 250), 1.06, .34),
    "netuno": ((65, 128, 209), (24, 48, 104), (211, 245, 255), 1.15, .72),
    "tita": ((213, 122, 54), (79, 32, 10), (255, 209, 124), 1.49, .13),
}


def planejar(s, mundo, modo, estilo, fonte, fixa, intensidade):
    explicito = modo == "imersao"
    if not explicito:
        if fonte or modo not in ("automatico", "obrigatorio") or estilo not in ("automatico", "simulacao", "artistico"):
            return
        gas = re.search(r"\b(nuvens?|nuvem|nevoa|neblina|atmosfer\w*|gas|gases|clouds?|fog|haze|atmospher\w*)\b", s)
        voo = re.search(r"\b(entr\w*|desc\w*|nave|voa\w*|voo|atravess\w*|mergulh\w*|adentr\w*|sobrevo\w*|cruz\w*|viag\w*|viaja\w*|penetr\w*|dive|diving|flight|fly\w*|enter\w*|descent|descend\w*|through)\b", s)
        if not (gas and voo) or re.search(r"\b(orbita|pous\w*|landing|orbit|sem nuvens|no clouds)\b", s):
            return
    if mundo not in PERFIS:
        raise ValueError("COSMOS_IMERSAO: escolha um mundo com perfil atmosférico disponível.")
    if fixa:
        raise ValueError("COSMOS_CAMERA: o voo atmosférico exige deslocamento da câmera.")
    if fonte or estilo in ("acervo", "filmagem", "observacional"):
        raise ValueError("COSMOS_IMERSAO: o voo é procedural e não substitui uma fonte selecionada.")
    avisos = ["Reconstrução artística em primeira pessoa, sem escala física."]
    if mundo in ("jupiter", "saturno", "urano", "netuno"):
        avisos.append("Travessia das nuvens sem pouso em superfície sólida.")
    sentido = "travessia" if re.search(r"\b(entre|atraves|through|cruza\w*|atravessa\w*)\b", s) else "entrada"
    return dict(tema=mundo, mundo=mundo, motor="imersao", classe="Simulação atmosférica",
                avisos=avisos, intensidade=intensidade, trajeto=sentido, camera_fixa=False)


def _volume(rng):
    # Smooth correlated slices. World coordinates are fixed as the camera travels.
    volume = np.zeros((82, 192, 192), np.float32)
    for k, amp in ((6, 1.), (13, .6), (26, .38), (52, .24), (104, .16), (192,.10)):
        depth = min(81,k)
        grid = rng.standard_normal((depth + 1, k, k), dtype=np.float32)
        layers = [cv.resize(a, (192, 192), interpolation=cv.INTER_CUBIC) for a in grid]
        for z, v in enumerate(np.linspace(0, depth - .001, len(volume))):
            i = int(v)
            t = v - i
            t *= t * (3 - 2 * t)
            volume[z] += amp * cv.addWeighted(layers[i], 1-t, layers[i+1], t, 0)
    return volume


def preparar(p, w, h):
    sky, dark, lit, opacity, wind = PERFIS[p["mundo"]]
    rng = np.random.default_rng([p["semente"], *map(ord, p["mundo"])])
    flow = _volume(rng)
    travel = p["trajeto"] == "travessia"
    stretch = 1.65 if p["mundo"] in ("saturno", "jupiter") else 1.
    # Sculpt the cloud banks in world space. A low channel opens at the end.
    y, x = np.mgrid[:384, :384].astype("f")*.5
    micro = rng.standard_normal((384,384),dtype=np.float32)
    textures = []
    for z, sl in enumerate(flow):
        sl = cv.remap(sl,96+(x-96)/stretch,y,cv.INTER_CUBIC,borderMode=cv.BORDER_REFLECT)
        edge = sl + .055*np.roll(micro,(z*19,z*23),(0,1))
        ridge = 94 + 8*np.sin(.065*x + z*.17) + 5*sin(.45*z)
        bank = np.maximum(0,np.abs(x-96)-18)*.037
        d = (edge*1.08 + (y-ridge)*.115 + bank - .77).clip(0, 2.7)
        # Side light plus self shadowing. Keep density and source radiance together.
        shade = cv.GaussianBlur(d, (0, 0), 4)
        shadow = cv.remap(shade, 2*x-7, 2*y-10, cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT)
        overhead = cv.remap(shade, 2*x-13, 2*y-25, cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT)
        direct = cv.exp(-(.32*shadow + .53*overhead + .13*d))
        light = (.04 + .89*direct + (d-shade)*.27).clip(.025, 1)
        textures.append(cv.GaussianBlur(cv.merge((d,light)), (3,3), .65))
    scale = min(1., 640/max(w, h))
    width, height = max(2,round(w*scale)), max(2,round(h*scale))
    v, u = np.mgrid[:height,:width].astype("f")
    u = (u-width*.5)/max(width,height)
    v = (v-height*.5)/max(width,height)
    # A finite column has constant cost per frame, independent of video length.
    sky, dark, lit = [np.float32(a) for a in (sky, dark, lit)]
    rim = np.exp(-((u+.29)**2 + (v+.16)**2)*15)
    daylight = np.clip(.67+v*1.4+rim*.6,.18,1.2)
    background = daylight[...,None]*sky + rim[...,None]*39
    sun = np.exp(-((u+.29)**2 + (v+.16)**2)*2450)
    background += sun[...,None]*155
    phase = rng.uniform(0,6.28)

    def frame(t):
        speed = p["intensidade"]
        pos = 2 + 45*t
        angle = .076*sin(t*5+phase)
        # Move down into the bank, occasionally breaking through a thinner patch.
        cam_y = (87 if travel else 51) + (5 if travel else 48)*t + 4*sin(t*7+phase)
        cam_x = 96 + 6*sin(t*4+phase)
        slope = .02 if travel else .205-.16*t
        dx = (u+angle*v)*4.8
        dy = (v-angle*u+slope)*4.8
        trans = np.ones_like(u)
        emission = np.zeros_like(u)
        # Fixed z planes avoid slicing a fresh, unrelated noise field every frame.
        for k in range(int(pos)+1, int(pos)+33):
            depth = k-pos
            drift = wind*t*speed*(18+7*sin(k*.24))
            a = cam_x + depth*dx + drift
            b = cam_y + depth*dy + 2.1*sin(t*4+k*.3)
            density, light = cv.split(cv.remap(textures[k],2*a,2*b,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT))
            taper = min(1.,depth/2.5,(32-depth)/4)
            tau = density*(.48*opacity*speed*taper)
            absorbed = trans*(1-cv.exp(-tau))
            emission += absorbed*light
            trans -= absorbed
        rgb = background*trans[...,None]+dark*(1-trans)[...,None]+(lit-dark)*emission[...,None]
        rgb += (rim*(1-trans)*40)[...,None]
        rgb += .36*(rgb-cv.GaussianBlur(rgb,(0,0),1.55))
        return cv.resize(rgb.clip(0,255).astype("uint8"),(w,h),interpolation=cv.INTER_CUBIC)
    return frame
