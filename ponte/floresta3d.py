"""Seeded woodland in metres. All motion is sampled in absolute scene time."""
from math import cos, pi, sin
from copy import copy

import cv2 as cv
import numpy as np

from palco3d import Stage


UP = np.array([0., 1., 0.])
SUN = np.array([-.58, .71, -.39])
TAU = pi * 2
MIST = np.array([132., 192., 185.], np.float32)


def _radial(angle):
    return np.array([cos(angle), 0., sin(angle)])


def _noise(rng, size):
    # A linked, tileable set of octaves in world space.
    texture = np.zeros((size, size), np.float32)
    weights = (1., .65, .45, .33, .20, .14, .09)
    for n, amp in enumerate(weights):
        grid = rng.normal(size=(8 << n, 8 << n)).astype(np.float32)
        grid = cv.copyMakeBorder(grid, 2, 2, 2, 2, cv.BORDER_WRAP)
        m = 2 * size // (8 << n)
        texture += amp * cv.resize(grid, (size+2*m,)*2,
                                   interpolation=cv.INTER_CUBIC)[m:-m, m:-m]
    return texture


def _woodland(rng):
    """Bake geometry once. Fourth vertex may duplicate the third for a triangle."""
    vertices, palette, flexibility, branches, landings = [], [], [], [], []

    def quad(a, b, c, d, color, bend=(0., 0., 0., 0.)):
        vertices.append((a, b, c, d))
        palette.append(color)
        flexibility.append(bend)

    def crown(p, size, warm, phase):
        # Offset leaf sprays on several intersecting planes, with lit tips.
        for k in range(29):
            angle = k*2.39996 + phase
            along, side = _radial(angle), _radial(angle+pi/2)
            origin = p + size*(along*rng.uniform(.08, .78)+UP*rng.uniform(-.18, .15))
            arm = size*(along*rng.uniform(.22, .53)+UP*rng.uniform(-.21, .11))
            width = side*size*rng.uniform(.10, .23)
            shade = (origin[1]-p[1])/size + rng.uniform(-.05, .10)
            color = np.array((154, 57, 27) if warm else (21, 69, 50))
            color = color + np.array((302, 244, 54) if warm else (239, 239, 12))*shade
            quad(origin-arm*.64, origin-width, origin+arm, origin+width,
                 color, (.16, .55, 1., .6))
            for offset in (-.72, .05, .77):
                end = origin + arm*.75 + width*offset
                tip = end + arm*.47 - UP*size*.044
                quad(end-arm*.3, end-width*.35, tip, end+width*.31,
                     color+rng.uniform(0., 27.), (.4, .8, 1.2, .8))

    def limb(p, q, r, s, base, bend):
        axis = q-p
        side = np.cross(axis, UP)
        side /= np.linalg.norm(side)
        perp = np.cross(side, axis)/np.linalg.norm(axis)
        for i in range(4):
            a = side*cos(i*pi/2) + perp*sin(i*pi/2)
            b = side*cos((i+1)*pi/2) + perp*sin((i+1)*pi/2)
            quad(p+r*a, p+r*b, q+s*b, q+s*a,
                 base+np.dot(SUN, a+b)*9., (0., 0., bend, bend))

    for layer, (radius, number) in enumerate(((6.9, 15), (11., 24), (17., 39), (25., 52))):
        for i in range(number):
            a = (i+rng.random()*.65)*TAU/number
            root = _radial(a)*radius*rng.uniform(.92, 1.13)
            springboard = layer == 0 and i == 7
            if springboard:
                root = np.array([-6.9, 0., 0.])
            lean = _radial(rng.random()*TAU)*rng.uniform(.02, .13)
            if springboard:
                lean *= 0.
            radius0 = rng.uniform(.19, .52) + .055*layer
            tall = rng.uniform(8., 14.)
            warm = rng.random() < .20
            bark = np.array((32., 33., 37.)) + rng.uniform(-8, 14)
            sections = 11 if layer == 0 else 7 if layer == 1 else 5
            dark = rng.uniform(-7, 7, sections)
            radii = rng.uniform(.85, 1.19, sections)*radius0
            # The buttressed roots give a broad silhouette at ground level.
            levels = [(-.28, 2.8), (.16, 1.49), (1.1, 1.), (3.4, .87),
                      (5., .73), (tall, .31)]
            last = None
            for y, scale in levels:
                ring = [root + (lean + UP)*y + _radial(j*TAU/sections+a)*radius*scale
                        for j, radius in enumerate(radii)]
                if last is not None:
                    for j in range(sections):
                        normal = _radial((j-.5)*TAU/sections+a)
                        bright = max(0., normal @ SUN)
                        color = bark + bright*np.array([50., 29., 8.])+dark[j]
                        if y < 1.2:
                            color += np.array([0., 19., -12.])
                        quad(last[j-1], last[j], ring[j], ring[j-1], color)
                        if layer < 2:
                            for k in (.13, .62):
                                u = last[j-1]*(1-k) + last[j]*k
                                v = ring[j-1]*(1-k) + ring[j]*k
                                w = (last[j]-last[j-1])*.083
                                quad(u, u+w, v+w*.35, v, color*.66)
                last = ring
            if layer > 1:
                continue
            if springboard:
                # A flat broken bough with a known landing surface at (-4,1.5,0).
                a0 = root+UP*1.50
                a1 = a0+np.array([3.95, 0., 0.])
                width = np.array([0., 0., .28])
                quad(a0-width, a0+width, a1+width, a1-width, (83, 114, 53))
                for edge in (width, -width):
                    quad(a0+edge, a1+edge, a1+edge*.6-UP*.18,
                         a0+edge*.55-UP*.48, (56, 39, 35))
                quad(a0-width*.55-UP*.48, a0+width*.55-UP*.48,
                     a1+width*.6-UP*.18, a1-width*.6-UP*.18, (35, 37, 42))
                quad(a1+width, a1-width, a1-width*.6-UP*.18,
                     a1+width*.6-UP*.18, (165, 117, 62))
                for j in range(36):
                    side = 1 if j%2 else -1
                    start = a0 + (a1-a0)*(j/36)+side*width
                    end = start + UP*rng.uniform(-.13, .11) + width*side*.3
                    across = np.array([.075, 0., 0.])
                    quad(start-across, end, start+across, start, (65, 94+rng.integers(36), 38),
                         (0., .33, 0., .12))
                for j in range(6):
                    r = .95-j*.14
                    tip = a1 + np.array([.014+j*.003, -.09, 0.])
                    quad(tip+r*(width+UP*.093), tip+r*(-width+UP*.093),
                         tip+r*(-.60*width-UP*.093), tip+r*(.60*width-UP*.093),
                         (135+j%2*34, 85+j%2*29, 53))
            for j in range(4 if not layer else 2):
                y = 2.7 + j*1.44 + rng.uniform(-.4, .46)
                start = root + (lean+UP)*y
                direct = _radial(a+pi+rng.uniform(-1.33, 1.33))
                mid = start + direct*rng.uniform(1., 1.65)+UP*rng.uniform(.10, .60)
                end = mid + direct*rng.uniform(.41, 1.2) + UP*rng.uniform(.34, .95)
                first = len(palette)
                limb(start, mid, radius0*.42, .095, bark, .04)
                limb(mid, end, .095, .026, bark, .16)
                crown(end, rng.uniform(1.15, 1.8), warm, a)
                if j == 0 and layer == 0:
                    branches.append((first, len(palette), start, end))
                    landings.append(mid)

    # Ferns, sword grass and mossy stones. Keep a clearing around the performers.
    for i in range(760):
        angle = rng.random()*TAU
        r = 2.2+8*rng.random()**.73
        pos = _radial(angle)*r
        if abs(pos[0]) < 1.1:
            continue
        scale = rng.uniform(.18, .58)*min(1., (r-2.1)*.8)
        if i % 5 == 0:
            size = scale*1.29
            center = pos + .63*size*UP
            for k in range(6):
                a, b = _radial(k*TAU/6), _radial((k+1)*TAU/6)
                quad(pos+a*size, pos+b*size, center+b*.6*size, center+a*.6*size,
                     (np.array([48., 62., 65.]) + 15*np.dot(a+b, SUN)))
                quad(center+a*.6*size, center+b*.6*size, center+.19*size*UP,
                     center+.19*size*UP, (63+4*k, 93+3*k, 48))
        else:
            green = np.array([58, 114, 38])*rng.uniform(.46, 1.28)
            for j in range(13):
                a = angle + j*2.4
                arm = scale*_radial(a)*rng.uniform(.21, .85)
                bend = pos + arm*.45 + UP*scale*rng.uniform(.34, .84)
                side = scale*_radial(a+pi*.5)*.073
                tip = bend + arm*.6 + UP*scale*rng.uniform(-.27, .39)
                quad(pos, bend-side, tip, bend+side, green*rng.uniform(.71, 1.41),
                     (0., .22, .52, .22))
    for i in range(680):
        pos = _radial(rng.random()*TAU)*rng.uniform(2.55, 6.63)
        if abs(pos[0]) < 1.47:
            continue
        for j in range(5):
            side = _radial(2.4*j)*.018
            end = pos+UP*rng.uniform(.085, .26)+_radial(i*j)*.091
            quad(pos-side, pos+side, end, end, (83, 132, 46), (0., 0., .21, .21))
    return (np.asarray(vertices, np.float32), np.asarray(palette, np.float32),
            np.asarray(flexibility, np.float32), branches, np.asarray(landings))


def _contacts(events):
    for e in events:
        if not e.get('contato'):
            continue
        try:
            p = np.asarray(e['ponto'], float)
            if p.shape == (3,) and (np.abs(p) < 1000.).all():
                yield e['segundo'], p
        except (KeyError, TypeError, ValueError, OverflowError):
            pass


def _steps(frames, fps):
    for n in range(1, len(frames)):
        for old, new in zip(frames[n-1], frames[n]):
            for joint in ('ankle_l', 'ankle_r'):
                x, y, z = new[joint]
                if old[joint][1] > .122 >= y:
                    yield n/fps, np.array([x, 0., z])


class Floresta(Stage):
    """Forest stage with depth-tested vegetation and analytically timed responses."""
    def __init__(self, vento, eventos, semente, quadros=(), fps=30):
        self.kind = 'floresta'
        self.wind = vento
        rng = np.random.default_rng(semente)
        self.v, self.color, self.bend, self.branches, self.perches = _woodland(rng)
        self.texture = _noise(rng, 1024)
        self.shadow = np.zeros((768, 768), np.uint8)
        x, h, z = self.v.transpose(2, 0, 1)
        points = np.stack((x-h*SUN[0]/SUN[1], z-h*SUN[2]/SUN[1]), axis=2)
        points = np.rint(384.+points*32.).astype(np.int32)
        for p in points[np.max(h, axis=1)>1.3]:
            cv.fillConvexPoly(self.shadow, p, 255)
        self.shadow = cv.GaussianBlur(self.shadow, (0, 0), 2.)
        self.hits = list(_contacts(eventos))
        self.steps = list(_steps(quadros, fps))
        self.drifts = rng.uniform([-6, 0, -6], [6, 5, 6], (220, 3))
        self.seed = semente
        self.broken = {}
        for then, pos in self.hits:
            # The pressure front reaches each branch at a finite speed. Fractures
            # are stable across shots regardless of which frame the worker starts at.
            d = np.linalg.norm(self.perches-pos, axis=1)
            index = int(np.argmin(d))
            if d[index] < 7.:
                self.broken.setdefault(index, then + d[index]/18.)

    def _geometry(self, t):
        v = self.v.copy()
        flex = self.bend
        if self.wind:
            gust = min(3., self.wind)*.11
            phase = v[:, :, 0]*.6+v[:, :, 2]*.9
            v[:, :, 2] += gust*flex*(.96+np.sin(phase-t*2.16)+.28*np.sin(phase*2-t*4.6))
            v[:, :, 1] += gust*flex*np.sin(.54*phase+t*3.4)*.41
        for index, when in self.broken.items():
            age = t-when
            if age <= 0:
                continue
            first, last, start, end = self.branches[index]
            falling = v[first:last]
            # Pivot at the fork, then settle onto the bank.
            direction = end-start
            direction[1] = 0.
            direction /= np.linalg.norm(direction)
            angle = min(pi*.46, age*age*5.)
            along = (falling-start) @ direction
            height = falling[:, :, 1]-start[1]
            falling += (along*(cos(angle)-1.)+height*sin(angle))[:, :, None]*direction
            falling[:, :, 1] = np.maximum(.026, start[1]+height*cos(angle)-along*sin(angle)
                                         - 4.905*max(0., age-.23)**2)
        return v

    def _plants(self, cam, v, t, img):
        # OpenCV covers the projected faces. Reconstruct reciprocal Z from their
        # plane equations at the pixel centres for the actor/foreground test.
        q = cam.project(v)
        x, y, z = q.transpose(2, 0, 1)
        keep = ((z.min(1) > .08) & (x.min(1) < cam.w) & (x.max(1) >= 0) &
                (y.min(1) < cam.h) & (y.max(1) >= 0))
        i = np.flatnonzero(keep)
        if not len(i):
            return
        order = i[np.argsort(-z[i].mean(1), kind='stable')]
        xy = np.rint(q[order, :, :2]*16.).astype(np.int32)
        index = np.zeros((cam.h, cam.w), np.int32)
        for j, polygon in enumerate(xy, 1):
            cv.fillConvexPoly(index, polygon, j, shift=4)
        # The mean inverse Z is a fallback on thin, edge-on slivers.
        corners = q[order]
        depth = corners[:, :, 2]
        uv = corners[:, :, :2]
        p = np.concatenate((uv, 1./depth[:, :, None]), axis=2)
        n = np.cross(p[:, 1]-p[:, 0], p[:, 2]-p[:, 0])
        coeff = np.zeros((len(p), 3), np.float32)
        valid = abs(n[:, 2]) > .08
        coeff[valid, :2] = -n[valid, :2]/n[valid, 2:]
        coeff[:, 2] = p[:, 0, 2] - np.sum(coeff[:, :2]*p[:, 0, :2], axis=1)
        # A low, moving mist gathers between the distant trunks.
        centers = v[order].mean(axis=1)
        d = np.linalg.norm(centers-cam.eye, axis=1)
        shade = np.sin(centers[:, 0]*2.4 + centers[:, 1]*3.8-t*.44*self.wind)
        fog = 1.-np.exp(-np.maximum(0., d-6.)*(.042+.022*np.exp(-abs(centers[:, 1]))))
        rgb = self.color[order] + np.maximum(0., shade-.48)[:, None]*[34., 30., 10.]
        rgb = np.clip(rgb*(1-fog[:, None])+MIST*fog[:, None], 0, 255).astype(np.uint8)
        zmin = 1./depth.max(1)
        zmax = 1./depth.min(1)
        for y0 in range(0, cam.h, 192):
            yy, xx = np.nonzero(index[y0:y0+192])
            yy += y0
            face = index[yy, xx]-1
            iz = coeff[face, 0]*xx+coeff[face, 1]*yy+coeff[face, 2]
            iz = np.clip(iz, zmin[face], zmax[face])
            ok = iz > self.depth[yy, xx]
            self.depth[yy[ok], xx[ok]] = iz[ok]
            img[yy[ok], xx[ok]] = rgb[face[ok]]
            if getattr(cam, 'reflection', False):
                continue
            # World-space vertical grain, moss and canopy light. Sampling after
            # occlusion avoids processing texture on hidden surfaces. Horizontal
            # bands keep UV buffers bounded when supersampling.
            window = img[y0:y0+192]
            yy, xx = np.indices(window.shape[:2], np.float32)
            yy += y0
            xx -= float(cam.offset[0])
            yy -= float(cam.offset[1])
            local_z = self.depth[y0:y0+192]
            metric = 1./np.maximum(local_z, .025)
            u, v, y = [
                float(cam.eye[j])+metric*((xx*cam.basis[0,j]+yy*cam.basis[1,j])/
                                         float(cam.focal)+cam.basis[2,j])
                for j in (0, 2, 1)]
            bark = cv.remap(self.texture, u*461.+v*317., y*37., cv.INTER_LINEAR,
                            borderMode=cv.BORDER_WRAP)
            mottled = cv.remap(self.texture, u*183.+y*131., v*156.-y*63.,
                               cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP)
            light = cv.remap(self.texture, (u+y*.81)*57.+sin(t*.75)*self.wind*2.,
                             (v+y*.53)*48.+t*self.wind, cv.INTER_LINEAR,
                             borderMode=cv.BORDER_WRAP)
            mask = (index[y0:y0+192]!=0)*np.clip(1.-metric*.038, 0., 1.)
            patches = np.clip((1.05-y)*1.7+mottled-.8, 0., 1.)
            base = mask*(bark*3.8+mottled*2.5)
            highlights = mask*np.clip(light-1.2, 0., 1.)
            for c, (moss, glow) in enumerate(((6., 44.), (21., 39.), (-12., 13.))):
                delta = base + moss*patches*mask + glow*highlights
                window[:, :, c] = np.clip(window[:, :, c]+delta, 0., 255.)

    @staticmethod
    def _people(img, camera, actors, shadow):
        """Projected, articulated shadow/reflection proxies including the head."""
        bones = [('head', 'neck', .108), ('neck', 'pelvis', .163)]
        for side in ('_r', '_l'):
            bones += [('hip'+side, 'knee'+side, .087), ('knee'+side, 'ankle'+side, .062),
                      ('shoulder'+side, 'elbow'+side, .06),
                      ('elbow'+side, 'wrist'+side, .05)]
        for i, actor in enumerate(actors):
            for j, (a, b, radius) in enumerate(bones):
                if a not in actor or b not in actor:
                    continue
                v = np.array([actor[a], actor[b]], np.float32)
                if shadow:
                    v -= (v[:, 1:2]/SUN[1])*SUN
                    color = 88
                else:
                    color = (21, 36, 53) if j == 1 else ((90, 43, 39) if i == 0 else (18, 81, 84))
                p, q = camera.project(v)
                if min(p[2], q[2]) > .15:
                    width = int(4*camera.focal*radius/(p[2]+q[2]))
                    cv.line(img, tuple(p[:2].astype(int)), tuple(q[:2].astype(int)),
                            color, max(1, min(1024, width)), cv.LINE_AA)
            if shadow:
                for joint in ('ankle_l', 'ankle_r'):
                    if joint not in actor:
                        continue
                    x, y, z = actor[joint]
                    p = camera.project([x, 0., z])
                    if p[2] > .15 and y < .36:
                        length = max(1, int(camera.focal*.19/p[2]))
                        cv.ellipse(img, tuple(p[:2].astype(int)), (length, max(1, length//4)),
                                   0, 0, 360, max(0, 188-round(y*464)), -1, cv.LINE_AA)

    def _floor(self, cam, v, t, actors):
        # The stream reflects a second perspective view about the water plane.
        # Shade a bounded plate, retaining full-size vegetation and characters.
        small = copy(cam)
        scale = min(1., 1152/cam.w)
        small.w, small.h = w, h = max(1, round(scale*cam.w)), max(1, round(scale*cam.h))
        small.focal = float(cam.focal)*scale
        small.offset = np.asarray(cam.offset*scale, np.float32)
        mirror = copy(small)
        mirror.reflection = True
        mirror.w, mirror.h = max(1, w//2), max(1, h//2)
        mirror.offset = small.offset*.5
        mirror.focal = small.focal*.5
        mirror.eye = cam.eye.copy()
        mirror.eye[1] *= -1
        mirror.basis = cam.basis.copy()
        mirror.basis[:, 1] *= -1
        self.depth = np.zeros((mirror.h, mirror.w), np.float32)
        sky = np.full((mirror.h, mirror.w, 3), (173, 221, 197), np.uint8)
        self._plants(mirror, v, t, sky)
        self._people(sky, mirror, actors, False)
        sky = cv.GaussianBlur(sky, (3, 3), .73)

        iy, ix = np.indices((h, w), np.float32)
        rays = np.stack(((ix-small.offset[0])/small.focal, (iy-small.offset[1])/small.focal,
                         np.ones((h, w), np.float32)), axis=2) @ cam.basis
        alt = rays[:, :, 1]
        # Use a finite distance to the horizon so shallow rays don't overflow.
        dist = np.clip(max(.01, float(cam.eye[1]))/np.maximum(.0001, -alt), .06, 80.)
        self.depth = cv.resize(np.where(alt<0, 1./dist, 0.), (cam.w, cam.h))
        x = np.asarray(float(cam.eye[0])+dist*rays[:, :, 0], np.float32)
        z = np.asarray(float(cam.eye[2])+dist*rays[:, :, 2], np.float32)
        texture = cv.remap(self.texture, x*56., z*56., cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP)
        detail = cv.remap(self.texture, x*570., z*570., cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP)
        swaying = .13*self.wind*sin(t*1.8)
        shade = cv.remap(self.shadow, 384.+x*32.+swaying*4., 384.+z*32.+swaying*6.,
                         cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP)
        light = np.clip(1.-shade.astype(np.float32)/297.+texture*.28, .06, 1.)
        r = np.abs(x+.49*np.sin(z*.85)+.11*texture)
        width = 1.29+.2*np.cos(z)
        water = np.clip((width-r)*17., 0., 1.)
        moss = np.clip((r-width)*.62 + texture*.32+detail*.16, 0., 1.)
        floor = np.empty_like(rays)
        floor[:] = (100., 81., 62.)
        floor += moss[:, :, None]*np.array([-47., 8., -28.], np.float32)
        floor += texture[:, :, None]*9.+detail[:, :, None]*10.
        floor *= (.75+.41*light)[:, :, None]
        floor += (light**4)[:, :, None]*np.array([34., 26., 6.], np.float32)
        # Surface normal perturbations and propagating capillary waves.
        wave = np.sin(41.*z + 3.*x-t*4.+detail*.43+texture)*.46
        wave += np.sin(13.*z-4.*x+t*2.+texture*.73)*.48
        for entries, speed, power in ((self.hits, 2.9, .9), (self.steps, 1.31, .7)):
            for then, p in entries:
                age = t-then
                if 0. < age < 1.2:
                    radius = .10+age*speed
                    # A coarse spatial rejection prevents unnecessary full-screen work.
                    if abs(p[0]) > 2.6+radius:
                        continue
                    distance = np.sqrt((x-p[0])**2+(z-p[2])**2)-radius
                    wave += power*np.sin(distance*67.)*np.exp(-104.*distance**2-age*2.1)
        reflection = cv.remap(sky, ix*.5+wave*small.focal*.002,
                              iy*.5+wave*small.focal*.006, cv.INTER_LINEAR,
                              borderMode=cv.BORDER_REFLECT).astype(np.float32)
        reflection *= (.22+.58*(1.-np.minimum(1., abs(alt)))**3)[:, :, None]
        reflection += np.array([7., 35., 43.], np.float32)
        reflection += np.maximum(0., wave-.64)[:, :, None]*np.array([192., 198., 174.], np.float32)
        reflection += (light*.16)[:, :, None]*np.array([97., 126., 97.], np.float32)
        floor += (reflection-floor)*water[:, :, None]
        shadow = np.zeros((h, w), np.uint8)
        self._people(shadow, small, actors, True)
        floor *= (1.-cv.GaussianBlur(shadow, (0, 0), max(1., h*.003)).astype(np.float32)/255.)[:, :, None]
        fog = np.clip((dist-4.)/25., 0., 1.)
        floor += (MIST-floor)*fog[:, :, None]
        # Background visible through gaps in the high canopy.
        sun = np.maximum(0., rays @ SUN.astype(np.float32)/np.linalg.norm(rays, axis=2))
        sky_rgb = MIST + np.clip(alt, 0., 1.)[:, :, None]*np.array([-88., -42., -21.], np.float32)
        sky_rgb += (sun**18)[:, :, None]*np.array([146., 87., 35.], np.float32)
        base = np.where((alt > 0.)[:, :, None], sky_rgb, floor)
        return cv.resize(np.clip(base, 0, 255).astype(np.uint8), (cam.w, cam.h))

    def _haze(self, img, cam, t):
        # Sample streaks through a low drifting mist in the plane normal to
        # the sunlight, so shafts stay aligned when the camera rolls or orbits.
        h, w = max(1, cam.h//4), max(1, cam.w//4)
        iy, ix = np.indices((h, w), np.float32)
        rays = np.stack(((ix*4.-cam.offset[0])/cam.focal, (iy*4.-cam.offset[1])/cam.focal,
                         np.ones_like(ix)), axis=2) @ cam.basis
        z = np.minimum(36., 1./np.maximum(.001, cv.resize(self.depth, (w, h))))
        strength = np.zeros_like(z)
        for step in (.24, .51, .78):
            p = cam.eye.astype(np.float32) + rays*(step*z[:, :, None])
            u = p[:, :, 0] - p[:, :, 1]*float(SUN[0]/SUN[1])
            v = p[:, :, 2] - p[:, :, 1]*float(SUN[2]/SUN[1])
            shafts = np.sin(2.93*u+.49*v + .15*sin(t*.63*self.wind))
            shafts += np.sin(4.76*u+.77*v+.08*t*self.wind)
            strength += np.maximum(0., shafts-.91)*np.clip(z/19., 0, 1)
        haze = strength[:, :, None]*np.array([58., 48., 26.], np.float32)
        cv.add(img, cv.resize(np.clip(haze, 0, 255).astype(np.uint8),
                              (cam.w, cam.h)), dst=img)

    def _birds(self, img, cam, t):
        for i, perch in enumerate(self.perches):
            start = min((when+np.linalg.norm(p-perch)/32. for when, p in self.hits),
                        default=float('inf'))
            delay = max(0., t-start)
            base = perch + UP*.102
            if delay > 0.:
                # Dive from the branches across the glade, then climb to safety.
                base -= perch*np.array([1., 0., 1.])*min(1.45, delay*.61)
                base += _radial(i*1.63)*delay*1.8 + UP*(delay*1.64-3.1*sin(min(pi, delay*1.77)))
            else:
                base += UP*(.021*sin(5*t+i))
            phase = .90*sin(27*delay+i) if delay else -.27
            travel = _radial(i*1.63)
            span = _radial(i*1.63+pi*.5)
            a = base + travel*.137
            b = base - travel*.17
            pts = [a, b]
            for side in (-1., 1.):
                d = span*side
                pts += [base+d*.119+UP*(.14*phase+.055),
                        base+d*.302-travel*.083+UP*(.27*phase)]
            points = cam.project(pts)
            if points[:, 2].min() < .18:
                continue
            x, y, z = cam.project(base)
            if not (0 <= x < cam.w and 0 <= y < cam.h and 1./z >= self.depth[int(y), int(x)]):
                continue
            uv = points[:, :2].astype(np.int32)
            thick = max(1, round(cam.focal*.048/z))
            cv.line(img, tuple(uv[0]), tuple(uv[1]), (24, 32, 47), thick, cv.LINE_AA)
            cv.line(self.depth, tuple(uv[0]), tuple(uv[1]), float(1./z), thick)
            for j in (2, 4):
                cv.fillConvexPoly(img, uv[[0, j, j+1, 1]], (28, 39, 56), cv.LINE_AA)
                cv.fillConvexPoly(self.depth, uv[[0, j, j+1, 1]], float(1./z))

    def _debris(self, img, cam, t):
        def leaves(pos, colors, size, phase):
            q = cam.project(pos)
            valid = np.flatnonzero((q[:, 0]>=0)&(q[:, 0]<cam.w)&(q[:, 1]>=0)&
                                   (q[:, 1]<cam.h)&(q[:, 2]>.36))
            for i in valid:
                x, y, z = q[i]
                if 1./z < self.depth[int(y), int(x)]:
                    continue
                r = max(1, min(cam.w//48+1, round(cam.focal*size/z)))
                height = max(1, round(r*(.28+.22*sin(phase*3.+i))))
                cv.ellipse(img, (int(x), int(y)), (r, height), i*137.+phase*112.,
                           0, 360, colors[i%len(colors)], -1, cv.LINE_AA)
                cv.ellipse(self.depth, (int(x), int(y)), (r, height), i*137.+phase*112.,
                           0, 360, float(1./z), -1)

        petals = ((248, 164, 57), (178, 70, 36), (232, 215, 125), (152, 170, 57))
        drifting = self.drifts.copy()
        phase = self.drifts[:, 2]*3.+t*2.8
        drifting[:, 0] += .21*np.sin(phase)
        drifting[:, 2] = (drifting[:, 2]+6.+t*self.wind*.53)%12.-6.
        drifting[:, 1] = (drifting[:, 1]-t*.36+.16*np.sin(phase*.54))%5.
        leaves(drifting, petals, .025, t)
        for i, (when, p) in enumerate(self.hits):
            age = t-when
            if age < 0 or age > 1.63:
                continue
            rng = np.random.default_rng(self.seed+783+i)
            speed = rng.uniform([-5., .3, -5.], [5., 5.1, 5.], (65, 3))
            pos = p+speed*age-UP*4.905*age**2
            leaves(pos[pos[:, 1]>.015], ((100, 72, 55), (158, 123, 71), (182, 171, 104)),
                   .023, age*2.)
            pos = p+speed*age*.65+UP*(.6-2.4*age**2)
            leaves(pos[pos[:, 1]>.015], petals, .022, age)
            # Soft dust catches light just above the ground.
            center = cam.project([p[0], .09+age*.41, p[2]])
            x, y, z = center
            if z>.3 and age<.94 and 0<=x<cam.w and 0<=y<cam.h and 1./z>=self.depth[int(y), int(x)]:
                radius = min(round(cam.focal*(.21+age*1.12)/z), cam.w//3)
                mask = np.zeros((max(1, cam.h//4), max(1, cam.w//4)), np.uint8)
                cv.ellipse(mask, (int(x/4), int(y/4)), (radius//4, radius//10),
                           0, 0, 360, round(76*(1-age)**2), -1)
                soft = cv.GaussianBlur(mask, (0, 0), max(1., radius/16.))
                dust = (soft[:, :, None]*[1., .84, .59]).astype(np.uint8)
                cv.add(img, cv.resize(dust, (cam.w, cam.h)), dst=img)

    def _wake(self, img, cam, t):
        # Each clump leaves the ground once. Horizontal drag slows the
        # expanding rim as fragments arc up, turn in the air and settle.
        for i, (when, point) in enumerate(self.hits):
            age = t-when
            if not 0. < age < 1.05:
                continue
            rng = np.random.default_rng(self.seed+6201+i)
            angles = rng.uniform(-pi, pi, 64)
            dt = age-rng.uniform(0., .094, len(angles))
            lift = rng.uniform(1.25, 4.6, len(dt))
            speed = rng.uniform(1.8, 5.1, len(dt))
            radius = .08+speed*dt/(1.+.9*dt)
            height = dt*(lift-4.905*dt)
            pos = np.stack([point[0]+radius*np.cos(angles), height,
                            point[2]+radius*np.sin(angles)], axis=1)
            sizes = rng.uniform(.009, .058, len(dt))
            for j, (x, y, z) in enumerate(cam.project(pos)):
                if height[j]<=0 or z<=.35 or not (0<=x<cam.w and 0<=y<cam.h):
                    continue
                if self.depth[int(y), int(x)]>1./z:
                    continue
                r = min(cam.h*.035, cam.focal*sizes[j]/z, cam.focal*height[j]/z)
                if r<.65:
                    continue
                a = angles[j]+dt[j]*(4.+j%11)
                axis = np.array([cos(a), sin(a)])*r
                perp = np.array([-axis[1], axis[0]])*.55
                c = np.array([x,y])
                shape = np.int32([c-axis, c+perp, c+axis, c+.24*axis-1.4*perp])
                cv.fillConvexPoly(img, shape, (60, 48, 44), cv.LINE_AA)
                cv.fillConvexPoly(img, shape[:3], (138, 113, 83), cv.LINE_AA)
                cv.fillConvexPoly(self.depth, shape, float(1./z))

    def draw(self, cam, t, actors, props):
        v = self._geometry(t)
        img = self._floor(cam, v, t, actors)
        self._plants(cam, v, t, img)
        self._haze(img, cam, t)
        self._birds(img, cam, t)
        self._debris(img, cam, t)
        self._wake(img, cam, t)
        return img
