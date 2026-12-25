"""Original sky and landscape renderer for the narrated videos.

Everything is computed: height fields from noise, suns and neighbor planets
drawn at their true angular size for the lens in use, clouds on a plane, haze.
No AI pictures and no stock. Colors are linear light until post()."""
import math
import numpy as np, cv2
from numba import njit
from PIL import Image, ImageDraw, ImageFilter

# ---------- noise fields (periodic) ----------
def band(n, k0, slope, seed, kmax=None):
    r = np.random.default_rng(seed)
    f = np.fft.rfft2(r.standard_normal((n, n)).astype(np.float32))
    ky = np.fft.fftfreq(n, 1/n)[:, None]; kx = np.fft.rfftfreq(n, 1/n)[None]
    k = np.hypot(kx, ky); k[0, 0] = 1
    a = np.where(k < k0, (k/k0)**2, (k/k0)**-slope)
    if kmax: a *= np.exp(-(k/kmax)**2)
    a[0, 0] = 0
    o = np.fft.irfft2(f*a, (n, n)); o -= o.mean()
    return (o/o.std()).astype(np.float32)

def warp(a, dx, dy):
    n = a.shape[0]; y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    return cv2.remap(np.pad(a, 0), (x+dx) % (n-1), (y+dy) % (n-1), cv2.INTER_LINEAR)

def ridged(n, k0, octs, seed, gain=.5):
    out = np.zeros((n, n), np.float32); w = np.ones((n, n), np.float32); amp = 1.
    for o in range(octs):
        b = band(n, k0*2**o, 3.0, seed+o, kmax=k0*2**o*1.8)
        r = (1-np.abs(b)*.75).clip(0, 1)**2
        out += amp*r*w; w = (r*1.6).clip(0, 1); amp *= gain
    return out/out.max()

def smooth(a, lo, hi):
    t = ((a-lo)/(hi-lo)).clip(0, 1); return t*t*(3-2*t)

# ---------- terrain baking ----------
@njit(fastmath=True, cache=True)
def shadow(h, cell, sx, sy, sz, soft):
    n = h.shape[0]; out = np.ones((n, n), np.float32)
    hor = math.hypot(sx, sz)
    if hor < 1e-4: return out
    ux, uz = sx/hor, sz/hor; tan = sy/hor
    for j in range(n):
        for i in range(n):
            h0 = h[j, i]; m = 1.; t = 1.5
            for s in range(90):
                x = int(i+ux*t) % n; z = int(j+uz*t) % n
                d = (h0+tan*t*cell-h[z, x])/(t*cell)
                m = min(m, .5+d/soft)
                if m <= 0: m = 0.; break
                t *= 1.07; t += .6
            out[j, i] = m
    return out

def normals(h, cell):
    gx = (np.roll(h, -1, 1)-np.roll(h, 1, 1))/(2*cell); gz = (np.roll(h, -1, 0)-np.roll(h, 1, 0))/(2*cell)
    l = 1/np.sqrt(gx*gx+gz*gz+1); return -gx*l, l, -gz*l

def mips(rgb, levels=7):
    out = [rgb.astype(np.float32)]
    for _ in range(levels-1): out.append(cv2.resize(out[-1], None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA))
    n = rgb.shape[0]; pack = np.zeros((n, n+n//2, 3), np.float32); pack[:, :n] = out[0]
    y = 0; offs = [(0, 0, n)]
    for m in out[1:]:
        s = m.shape[0]; pack[y:y+s, n:n+s] = m; offs.append((y, n, s)); y += s
    return pack, np.array(offs, np.int64)

class Terrain:
    def __init__(s, h, cell, albedo, suns, amb, emis=None, soft=.06, wrap=.0):
        """suns: [(dir, rgb)], light baked per texel; emis adds light of its own."""
        s.h = h.astype(np.float32); s.cell = cell
        nx, ny, nz = normals(s.h, cell); lit = np.zeros(h.shape+(3,), np.float32)
        lit += np.asarray(amb, np.float32)*(.45+.55*ny)[..., None]
        for d, c in suns:
            d = np.asarray(d, float)/np.linalg.norm(d)
            nl = ((nx*d[0]+ny*d[1]+nz*d[2]+wrap)/(1+wrap)).clip(0, 1)
            sh = shadow(s.h, cell, d[0], d[1], d[2], soft) if d[1] < .85 else 1
            lit += (nl*sh)[..., None]*np.asarray(c, np.float32)
        c = lit*albedo
        if emis is not None: c = c+emis
        s.pack, s.offs = mips(c)

# ---------- main per-pixel pass ----------
@njit(fastmath=True, cache=True)
def bil(a, x, y):
    n = a.shape[0]; fx = math.floor(x); fy = math.floor(y); u = x-fx; v = y-fy
    i = int(fx) % n; j = int(fy) % n; i1 = (i+1) % n; j1 = (j+1) % n
    return (a[j, i]*(1-u)+a[j, i1]*u)*(1-v)+(a[j1, i]*(1-u)+a[j1, i1]*u)*v

@njit(fastmath=True, cache=True)
def texc(pack, offs, lv, x, y, out):
    oy, ox, s = offs[lv]; k = s/offs[0][2]; x = x*k-.5; y = y*k-.5
    fx = math.floor(x); fy = math.floor(y); u = x-fx; v = y-fy
    i = int(fx) % s; j = int(fy) % s; i1 = (i+1) % s; j1 = (j+1) % s
    for c in range(3):
        out[c] = (pack[oy+j, ox+i, c]*(1-u)+pack[oy+j, ox+i1, c]*u)*(1-v)+(pack[oy+j1, ox+i, c]*(1-u)+pack[oy+j1, ox+i1, c]*u)*v

@njit(fastmath=True, cache=True)
def ss(a, b, x):
    t = (x-a)/(b-a); t = 0. if t < 0 else 1. if t > 1 else t; return t*t*(3-2*t)

# sun row: 0-2 dir, 3 ang radius, 4-6 disc rgb, 7-9 glow rgb, 10 g1, 11 w1, 12 g2, 13 w2, 14 limb, 15 gran, 16 redden
# disc row: 0-2 dir, 3 ang radius, 4-6 rgb, 7-9 light dir (toward its star), 10 tex scale, 11 ambient, 12 seed offset, 13 band, 14 dark
# cloud row: 0 alt, 1 scale, 2 lo, 3 hi, 4-6 lit, 7-9 dark, 10 wx, 11 wz, 12 fade, 13 opacity, 14 silver, 15 morph
@njit(fastmath=True, cache=True)
def sky(dx, dy, dz, px, S, suns, discs, clouds, tex, camx, camz, out, hazeonly):
    l = 1/math.sqrt(dx*dx+dy*dy+dz*dz); dx *= l; dy *= l; dz *= l
    e = dy if dy > 0 else -dy*S[13]
    k = math.exp(-e/S[9]); k2 = math.exp(-e/S[10])
    r = S[0]*(1-k)+S[3]*k+S[6]*k2; g = S[1]*(1-k)+S[4]*k+S[7]*k2; b = S[2]*(1-k)+S[5]*k+S[8]*k2
    trans = 1.
    occl = 0.
    if not hazeonly:
        for q in range(discs.shape[0]):
            D = discs[q]; c = dx*D[0]+dy*D[1]+dz*D[2]
            if c <= 0: continue
            R = D[3]
            if c < math.cos(R*1.03+2*px): continue
            # local tangent coordinates
            ang = math.acos(min(1., c))
            ux, uy, uz = dx-c*D[0], dy-c*D[1], dz-c*D[2]
            # right = up x dir
            rx, rz = D[2], -D[0]; rl = 1/math.sqrt(rx*rx+rz*rz+1e-9); rx *= rl; rz *= rl
            vx = -D[0]*D[1]; vy = 1-D[1]*D[1]; vz = -D[2]*D[1]; vl = 1/math.sqrt(vx*vx+vy*vy+vz*vz+1e-9)
            sl = math.sqrt(ux*ux+uy*uy+uz*uz)+1e-9
            a = ang/R
            X = (ux*rx+uz*rz)/sl*a; Y = (ux*vx+uy*vy+uz*vz)*vl/sl*a
            cov = 1-ss(1-px/R, 1+px/R, a)
            if cov <= 0: continue
            rr = min(X*X+Y*Y, .9999); Z = math.sqrt(1-rr)
            # light in disc frame: x right, y up, z toward viewer
            nl = X*D[7]+Y*D[8]+Z*D[9]; day = ss(-.08, .35, nl)*(.25+.75*max(nl, 0.))
            lat = Y; lon = math.atan2(X, Z)
            t = bil(tex, (lon*160*D[10]+D[12]*1024), (lat*(160+D[13]*500)*D[10]+D[12]*333))
            t2 = bil(tex, (lon*520*D[10]+D[12]*77), (lat*520*D[10]+D[12]*911))
            m = max(.15, .78+.26*t+.12*t2)
            atm = (1-Z)**3
            I = (day+D[11])
            occl = max(occl, cov)
            r += cov*I*(D[4]*m+atm*.35*D[4]+atm*.1); g += cov*I*(D[5]*m+atm*.35*D[5]+atm*.13); b += cov*I*(D[6]*m+atm*.35*D[6]+atm*.2)
            trans *= 1-cov
    for q in range(suns.shape[0]):
        U = suns[q]; c = dx*U[0]+dy*U[1]+dz*U[2]; c = min(1., max(-1., c)); ang = math.acos(c); R = U[3]
        ed = max(0., ang-R)
        gl = (.12 if hazeonly else 1.)*U[10]*math.exp(-ed/U[11])+U[12]*math.exp(-ed/U[13])
        low = 1+S[11]*math.exp(-e/.10)
        r += U[7]*gl*low; g += U[8]*gl*low; b += U[9]*gl*low
        if not hazeonly and ang < R+2*px:
            cov = 1-ss(R-px, R+px, ang)
            mu = math.sqrt(max(0., 1-(ang/R)**2)) if ang < R else 0.
            lim = 1-U[14]*(1-mu)
            ext = 1.; eg = 1.; eb = 1.
            if U[16] > 0:
                tau = U[16]/(max(dy, 0.)+.03); ext = math.exp(-.25*tau); eg = math.exp(-.6*tau); eb = math.exp(-1.2*tau)
            gr = 1.
            if U[15] > 0:
                rx, rz = U[2], -U[0]; X = (dx*rx+dz*rz)/R; Y = (dy-U[1])/R; w = 1/(.35+.65*mu)
                T = U[17]
                n1 = bil(tex, X*w*150+T*3, Y*w*150+T*1.3); n2 = bil(tex, X*w*430-T*2+400, Y*w*430+T+90); n3 = bil(tex, X*w*46+T*.7+800, Y*w*46+700)
                gr = 1+U[15]*(.20*n1+.14*n2)-U[15]*1.1*ss(1.55, 2.3, n3)*mu
                gr = max(.12, gr)
            f = cov*lim*gr*(1-occl)
            r += U[4]*f*ext; g += U[5]*f*eg; b += U[6]*f*eb
            trans *= 1-cov; occl = 1-(1-occl)*(1-cov)
    if not hazeonly and dy > .002:
        for q in range(clouds.shape[0]):
            C = clouds[q]; t = C[0]/dy
            if t > 9*C[12]: continue
            wx = (camx+dx*t+C[10])/C[1]; wz = (camz+dz*t+C[11])/C[1]
            n = bil(tex, wx*64, wz*64)*.62+bil(tex, wx*231+C[15]*9+300, wz*231-C[15]*5)*.27+bil(tex, wx*800+99-C[15]*14, wz*800)*.13
            cv = ss(C[2], C[3], n)*math.exp(-t/C[12])*C[13]
            if cv <= 0: continue
            si = 0.
            for u in range(suns.shape[0]):
                U = suns[u]; c = min(1., dx*U[0]+dy*U[1]+dz*U[2]); a = max(0., math.acos(c)-U[3]); si += C[14]*math.exp(-a/.28)
            th = ss(C[2], C[3]+.9, n)
            L = (1-th)*(1+si*2)
            cr = C[7]+(C[4]-C[7])*L; cg = C[8]+(C[5]-C[8])*L; cb = C[9]+(C[6]-C[9])*L
            r = r*(1-cv)+cr*cv; g = g*(1-cv)+cg*cv; b = b*(1-cv)+cb*cv; trans *= 1-cv
    out[0] = r; out[1] = g; out[2] = b; out[3] = trans*S[12]

@njit(fastmath=True, cache=True)
def render(W, H, f, hy, yaw, cam, S, suns, discs, clouds, tex, h, cell, pack, offs, fogD, hazemix, hmax, near, img, tr, dep):
    cy, sy = math.cos(yaw), math.sin(yaw); n = h.shape[0]; px = 1/f
    o = np.zeros(4); hz = np.zeros(4); c0 = np.zeros(3); c1 = np.zeros(3)
    has = fogD > 0
    for x in range(W):
        dx = (x+.5-W/2)/f; ex = dx*cy+sy; ez = cy-dx*sy
        top = H
        if has:
            sky(ex, .012, ez, px, S, suns, discs, clouds, tex, cam[0], cam[2], hz, True)
            yb = float(H); t = near; first = True; hid = False; pc = np.zeros(3); L = math.sqrt(1+dx*dx)
            while t < fogD*7 and yb > 0:
                wx = (cam[0]+ex*t)/cell; wz = (cam[2]+ez*t)/cell
                hh = bil(h, wx, wz); ys = hy-(hh-cam[1])/t*f
                if ys < yb or first:
                    lvf = math.log2(max(1., t/f/cell*1.6)); lv = min(int(lvf), offs.shape[0]-2); fr = min(1., lvf-lv)
                    texc(pack, offs, lv, wx, wz, c0); texc(pack, offs, lv+1, wx, wz, c1)
                    fg = 1-math.exp(-t*L/fogD)
                    for c in range(3): c0[c] = (c0[c]*(1-fr)+c1[c]*fr)*S[14+c]*(1-fg)+hz[c]*hazemix*fg
                    if first or hid:
                        for c in range(3): pc[c] = c0[c]
                    if ys < yb:
                        y0 = max(0, int(math.floor(ys))); y1 = min(H-1, int(math.floor(yb)))
                        den = max(yb-ys, 1e-6)
                        for y in range(y0, y1+1):
                            cov = min(y+1., yb)-max(float(y), ys)
                            if cov <= 0: continue
                            w = min(1., max(0., (yb-(y+.5))/den))
                            for c in range(3): img[y, x, c] += cov*(pc[c]*(1-w)+c0[c]*w)
                            tr[y, x] += cov; dep[y, x] = t
                        yb = ys
                    for c in range(3): pc[c] = c0[c]
                    first = False; hid = False
                else: hid = True
                t += max(cell*.35, t*.0045)
            top = min(H, int(math.floor(yb))+1)
        for y in range(0, top):
            cov = tr[y, x]
            if cov > .999: tr[y, x] = 0.; continue
            sky(ex, (hy-y-.5)/f, ez, px, S, suns, discs, clouds, tex, cam[0], cam[2], o, False)
            for c in range(3): img[y, x, c] += (1-cov)*o[c]
            tr[y, x] = (1-cov)*o[3]
        for y in range(top, H): tr[y, x] = 0.

# ---------- foreground: floor disc and traveller ----------
@njit(fastmath=True, cache=True)
def floor_pass(W, H, f, hy, yaw, eye, off, rad, kind, tint, S, suns, discs, clouds, tex, spr, sh_h, ppos, shsun, shcol, amb, img, tr, glow):
    """kind 0 glass, 1 rock. off = (x,z) of the disc centre from the camera."""
    cy, sy = math.cos(yaw), math.sin(yaw); o = np.zeros(4); px = 1/f; sh, sw = spr.shape
    for y in range(max(0, int(hy)+2), H):
        dy = (hy-y-.5)/f; t = -eye/dy
        for x in range(W):
            dx = (x+.5-W/2)/f; ex = dx*cy+sy; ez = cy-dx*sy
            wx = ex*t; wz = ez*t; rx = wx-off[0]; rz = wz-off[1]; r = math.sqrt(rx*rx+rz*rz)
            w = t/f*1.6
            if kind == 1: r += .35*bil(tex, wx*22, wz*22)*.5+.12*bil(tex, wx*90, wz*90)
            a = 1-ss(rad-w, rad+w, r)
            if a <= 0: continue
            # light on the floor with the traveller's shadow, per sun
            lr = amb[0]; lg = amb[1]; lb = amb[2]
            for q in range(shsun.shape[0]):
                s0 = shsun[q]; v = 1.
                if s0[2]*(ppos[1]-wz) > 0:
                    tt = (ppos[1]-wz)/s0[2]; X = wx+s0[0]*tt; Y = s0[1]*tt
                    if Y < sh_h:
                        i = (X-ppos[0])/sh_h*sh+sw/2; j = sh-1-Y/sh_h*sh
                        if 0 <= i < sw-1 and 0 <= j < sh-1:
                            v = 1-spr[int(j), int(i)]
                v *= max(.0, s0[1])*.6+.4
                lr += shcol[q, 0]*v; lg += shcol[q, 1]*v; lb += shcol[q, 2]*v
            if kind == 0:
                sky(ex, -dy, ez, px, S, suns, discs, clouds, tex, 0., 0., o, False)
                c = -dy/math.sqrt(1+dx*dx+dy*dy); fr = .06+.75*(1-c)**5
                # hexagon seams
                gx = rx*1.1; gz = rz*1.1; qx = gx/1.7320508; qz = gz/3.
                a1 = abs(gx-1.7320508*round(gx/1.7320508)); b1 = abs(gz-3*round(gz/3))
                a2 = abs(gx-1.7320508*(math.floor(gx/1.7320508)+.5)); b2 = abs(gz-3*(math.floor(gz/3)+.5))
                h1 = max(a1*.8660254*1.1547, a1*.5*1.1547*.8660254+b1*.8660254)  # hex distance
                h2 = max(a2, a2*.5+b2*.8660254); h1 = max(a1, a1*.5+b1*.8660254)
                hd = .8660254-min(h1, h2); lw = .012+w*.55
                ln = (1-ss(lw*.4, lw, hd))*.55*min(1., .012/w*1.8+.25)
                rim = math.exp(-abs(rad-.05-r)/(.03+w))
                K = .30
                for ch, L, O, T in ((0, lr, o[0], tint[0]), (1, lg, o[1], tint[1]), (2, lb, o[2], tint[2])):
                    col = img[y, x, ch]*(1-fr)*.80+min(O, 8.)*fr+T*L*(.10+ln*K)+T*rim*glow
                    img[y, x, ch] = img[y, x, ch]*(1-a)+col*a
                tr[y, x] *= (1-a)
            else:
                q1 = min(1., .02/w)
                n1 = bil(tex, wx*31, wz*31); n1b = bil(tex, wx*31+1.2, wz*31+1.6); n2 = bil(tex, wx*133+200, wz*133); n2b = bil(tex, wx*133+201.5, wz*133+2.); n3 = bil(tex, wx*7+500, wz*7)
                bump = (n1-n1b)*1.1+(n2-n2b)*.7*q1
                m = max(.10, .60+.07*n1+.06*n2*q1+.10*n3+bump)
                edge = .5+.5*ss(0., .9, rad-r)
                for ch, L in ((0, lr), (1, lg), (2, lb)):
                    img[y, x, ch] = img[y, x, ch]*(1-a)+tint[ch]*L*m*edge*a
                tr[y, x] *= (1-a)

def traveller(hh=1000):
    """A plain spacesuit seen from behind, ray-marched from simple solids: no
    agency marks, nobody in particular. Returns alpha, normals, albedo."""
    W = int(hh*.52); u = 104/hh; yy, xx = np.mgrid[0:hh, 0:W].astype(np.float32)
    X = (xx-W/2+.5)*u; Y = 102-(yy+.5)*u; Zr = np.full_like(X, 24.)       # viewer at +z
    def cap(p, a, b, r0, r1):
        a = np.array(a, np.float32); b = np.array(b, np.float32); ab = b-a
        t = (((p[0]-a[0])*ab[0]+(p[1]-a[1])*ab[1]+(p[2]-a[2])*ab[2])/(ab@ab)).clip(0, 1)
        return np.sqrt(sum((p[i]-a[i]-ab[i]*t)**2 for i in range(3)))-(r0+(r1-r0)*t)
    def box(p, c, h, r):
        q = [np.abs(p[i]-c[i])-h[i]+r for i in range(3)]
        return np.sqrt(sum(np.maximum(v, 0)**2 for v in q))+np.minimum(np.maximum(np.maximum(q[0], q[1]), q[2]), 0)-r
    def sm(a, b, k): h = (.5+.5*(b-a)/k).clip(0, 1); return b+(a-b)*h-k*h*(1-h)
    def sdf(p):
        fold = .13*np.sin(p[1]*1.1+np.sin(p[0]*.8)*1.6)+.07*np.sin(p[1]*2.3+p[0]*1.3)
        d = box(p, (0, 65, 0), (11.6, 13.5, 7), 6.5)
        d = sm(d, cap(p, (-3.5, 50, 0), (3.5, 50, 0), 7.6, 7.6), 3)
        for s_, (kn, an) in ((-1, ((-7.4, 27, -1.6), (-8.2, 7.5, 1.2))), (1, ((8.4, 27.5, -.4), (10.2, 7.5, -.6)))):
            d = sm(d, cap(p, (s_*5.3, 47, 0), kn, 5.9, 4.9), 2)+0
            d = sm(d, cap(p, kn, an, 4.9, 4.5), 1.2)
        d = sm(d, cap(p, (-11.8, 74.5, 0), (-17.6, 60.5, .6), 4.6, 4.), 2); d = sm(d, cap(p, (-17.6, 60.5, .6), (-16.8, 47.5, -3.4), 4., 3.5), 1)
        d = sm(d, cap(p, (11.8, 74.5, 0), (16.9, 60.2, .4), 4.6, 4.), 2); d = sm(d, cap(p, (16.9, 60.2, .4), (18.6, 47, -2.2), 4., 3.5), 1)
        d = d+fold*.55
        d = np.minimum(d, cap(p, (-16.6, 45.5, -3.8), (-16.4, 42, -4.2), 3.5, 2.7)); d = np.minimum(d, cap(p, (18.8, 45, -2.6), (18.9, 41.5, -3), 3.5, 2.7))
        d = np.minimum(d, box(p, (-8.5, 3.6, -1.6), (4.6, 3.6, 7), 2.6)); d = np.minimum(d, box(p, (10.8, 3.6, -3.2), (4.6, 3.6, 7), 2.6))
        hel = np.sqrt((p[0]/1.)**2+((p[1]-88.6)/1.06)**2+((p[2]+.6)/1.08)**2)-7.9
        pk = np.minimum(box(p, (0, 66.5, 8.6), (9.6, 13.2, 4.2), 2.2), box(p, (0, 80.2, 7.4), (6.2, 2.4, 3), 1.6))
        pk = np.maximum(pk, -(box(p, (0, 60.5, 13.4), (7.2, .45, 1.2), .3))); pk = np.maximum(pk, -(box(p, (0, 74.5, 13.4), (7.2, .45, 1.2), .3)))
        return d, hel, pk
    p = [X, Y, Zr.copy()]
    for _ in range(70):
        d = np.minimum(np.minimum(*sdf(p)[:2]), sdf(p)[2]); p[2] = p[2]-d*.8
    d3 = sdf(p); d = np.minimum(np.minimum(d3[0], d3[1]), d3[2])
    # coverage from the nearest miss along the ray
    z = np.linspace(-14, 16, 40); m = np.full_like(X, 99.)
    for q in z: m = np.minimum(m, np.minimum(np.minimum(*sdf([X, Y, np.full_like(X, q)])[:2]), sdf([X, Y, np.full_like(X, q)])[2]))
    a = (.5-m/u*1.).clip(0, 1); a[(d > .5) & (m > .3)] = 0
    e = .25; f0 = lambda q: np.minimum(np.minimum(sdf(q)[0], sdf(q)[1]), sdf(q)[2])
    N = np.stack([f0([p[0]+e*(i == 0), p[1]+e*(i == 1), p[2]+e*(i == 2)])-f0([p[0]-e*(i == 0), p[1]-e*(i == 1), p[2]-e*(i == 2)]) for i in range(3)], -1)
    N /= np.linalg.norm(N, axis=-1, keepdims=True)+1e-6
    alb = np.where(d3[1] < d3[0], .62, .55); alb = np.where(d3[2] < np.minimum(d3[0], d3[1]), .42, alb)
    ao = (1-.55*np.exp(-np.abs(np.abs(p[0])-0)/2.2)*(p[1] < 45)).clip(.3, 1)
    return a.astype(np.float32), N.astype(np.float32), (alb*ao).astype(np.float32)

import os, tempfile
_c = os.path.join(tempfile.gettempdir(), "traveller4.npz")
if os.path.exists(_c): _z = np.load(_c); SPR, SPN, SPA = _z["a"], _z["n"], _z["b"]
else:
    SPR, SPN, SPA = traveller(); np.savez(_c, a=SPR, n=SPN, b=SPA)

def put_traveller(img, tr, f, hy, yaw, eye, pos, W, H, lights, amb, height=1.95, flip=False):
    """lights: [(rgb, dir world)], amb: rgb. Lit from its real surface normals."""
    cy, sy = math.cos(yaw), math.sin(yaw); X = pos[0]*cy-pos[1]*sy; Z = pos[0]*sy+pos[1]*cy
    if Z < .5: return
    hh, ww = SPR.shape; ph = height*1.04/Z*f; sc = ph/hh; w = ww*sc; x0 = W/2+X/Z*f-w/2; y0 = hy+eye/Z*f-ph*.982
    y1, y2 = max(0, int(y0)-3), min(H, int(y0+ph)+3); x1, x2 = max(0, int(x0)-3), min(W, int(x0+w)+3)
    if y2 <= y1 or x2 <= x1: return
    M = np.float32([[sc, 0, x0-x1], [0, sc, y0-y1]]); sz = (x2-x1, y2-y1)
    k = max(1, int(1/sc)); g = lambda q: cv2.warpAffine(cv2.blur(q, (k, k)) if k > 1 else q, M, sz, flags=cv2.INTER_LINEAR)
    A = g(SPR); N = g(SPN*SPR[..., None])/(A[..., None]+1e-4); B = g(SPA*SPR)/(A+1e-4)
    if flip: A, B = A[:, ::-1], B[:, ::-1]; N = N[:, ::-1]*np.float32([-1, 1, 1])
    col = np.asarray(amb, np.float32)*(.55+.45*N[..., 1:2])
    fres = (1-np.abs(N[..., 2:3])).clip(0, 1)**3
    for rgb, d in lights:
        L = np.array([d[0]*cy-d[2]*sy, d[1], -(d[0]*sy+d[2]*cy)], np.float32); L /= np.linalg.norm(L)
        nl = ((N@L+.08)/1.08).clip(0, 1)[..., None]
        col = col+np.asarray(rgb, np.float32)*(nl+fres*nl*.8)
    col = col*B[..., None]; A3 = A[..., None]
    img[y1:y2, x1:x2] = img[y1:y2, x1:x2]*(1-A3)+col*A3; tr[y1:y2, x1:x2] *= 1-A

# ---------- stars ----------
@njit(fastmath=True, cache=True)
def splat(img, tr, dirs, flux, cols, W, H, f, hy, yaw, gain, rad):
    cy, sy = math.cos(yaw), math.sin(yaw)
    for k in range(dirs.shape[0]):
        x, y, z = dirs[k]; Z = x*sy+z*cy
        if Z <= .02: continue
        X = x*cy-z*sy; u = W/2+X/Z*f; v = hy-y/Z*f
        if u < -9 or v < -9 or u > W+9 or v > H+9: continue
        F = flux[k]*gain; s = rad*(1+.75*max(0., math.log10(max(F, 1e-3))+.35)); R = int(3*s+1.5)
        p = F/(s*s)
        for j in range(int(v)-R, int(v)+R+1):
            if j < 0 or j >= H: continue
            for i in range(int(u)-R, int(u)+R+1):
                if i < 0 or i >= W: continue
                q = p*math.exp(-((i+.5-u)**2+(j+.5-v)**2)/(2*s*s))*tr[j, i]
                for c in range(3): img[j, i, c] += q*cols[k, c]

def bv_rgb(bv):
    bv = np.clip(np.nan_to_num(bv, nan=.6), -.4, 2.); t = 4600*(1/(.92*bv+1.7)+1/(.92*bv+.62))
    r = np.clip(1.25*(6500/t)**-.0*np.where(t < 6600, 1, (6600/t)**.6), 0, 1.3); g = np.where(t < 6600, (t/6600)**.55, (6600/t)**.35); b = np.where(t < 6600, (t/6600)**1.3, 1.1)
    c = np.stack([r, g, b], 1); return (c/c.max(1, keepdims=True)).astype(np.float64)

# ---------- finishing ----------
_vig = {}
def post(img, exposure=1., bloom=.10, vig=.28, grain=.012, seed=0, sat=1.06):
    x = img*exposure; H, W = x.shape[:2]
    if bloom:
        b = x.clip(0, 14); acc = np.zeros_like(x); lv = b; w = [.30, .26, .20, .14, .10]
        for i in range(5):
            lv = cv2.pyrDown(lv) if i else cv2.resize(lv, (W//4, H//4), interpolation=cv2.INTER_AREA)
            acc += w[i]*cv2.resize(cv2.GaussianBlur(lv, (0, 0), 2.2), (W, H), interpolation=cv2.INTER_LINEAR)
        x = x*(1-bloom)+acc*bloom
    if (H, W) not in _vig:
        yy, xx = np.mgrid[0:H, 0:W]; _vig[(H, W)] = (((xx/W-.5)*1.05)**2+((yy/H-.5)*.95)**2).astype(np.float32)[..., None]
    x = x*(1-vig*2*_vig[(H, W)])
    x = x*(2.51*x+.03)/(x*(2.43*x+.59)+.14)
    x = np.clip(x, 0, 1)**(1/2.2)
    l = x.mean(2, keepdims=True); x = l+(x-l)*sat
    if grain:
        r = np.random.default_rng(seed); g = r.standard_normal((H//2, W//2), dtype=np.float32); x = x+cv2.resize(g, (W, H), interpolation=cv2.INTER_LINEAR)[..., None]*grain
    return (np.clip(x, 0, 1)*255+.5).astype(np.uint8)

@njit(fastmath=True, parallel=False, cache=True)
def full_sky(W, H, f, S, suns, discs, clouds, tex, img, tr):
    """No ground at all: open space straight ahead."""
    o = np.zeros(4); px = 1/f
    for y in range(H):
        for x in range(W):
            sky((x+.5-W/2)/f, (H/2-y-.5)/f, 1., px, S, suns, discs, clouds, tex, 0., 0., o, False)
            for c in range(3): img[y, x, c] = o[c]
            tr[y, x] = o[3]
