"""Every shot of "What You'd See on 7 Real Alien Planets", drawn to the voices.

    python -m narrated.seven_skies.film stills 12.5 40 ...   # check frames
    python -m narrated.seven_skies.film render                # all shots
"""
import json, math, os, subprocess, sys, wave
from functools import lru_cache
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from ..worlds import *
from .script import LINES
cv2.setNumThreads(1)
W, H, FPS = 1920, 1080, 24
HERE = Path(__file__).parent; ASSETS = Path(os.environ.get("NARRATED_ASSETS", "/home/claude/film")); WORK = Path(os.environ.get("NARRATED_WORK", "/home/claude/work"))
VOICE, PICS = ASSETS/"voice", ASSETS/"img"
LEAD = .35
SUN = .5329

# ---------- time ----------
def durations():
    o = {}; j = HERE/"durations.json"
    if j.exists(): return json.loads(j.read_text())
    for i, *_ in LINES:
        with wave.open(str(VOICE/f"{i}.wav")) as w: o[i] = w.getnframes()/w.getframerate()
    return o
DUR = durations(); START = {}; t = LEAD
for i, v, x, p in LINES: START[i] = t; t += DUR[i]+p
TOTAL = t; SPAN = {i: DUR[i]+p for i, v, x, p in LINES}

# ---------- stars, seen from where the planet really is ----------
_ST = np.load(HERE/"stars.npy")
def radec(ra, de, d): a, b = math.radians(ra), math.radians(de); return np.array([d*math.cos(b)*math.cos(a), d*math.cos(b)*math.sin(a), d*math.sin(b)])
HOME = {"P": radec(318.53, -22.86, 22.2), "X": radec(217.429, -62.680, 1.3012), "K": radec(289.08, 51.76, 75.), "R": radec(140.66, 50.60, 66.), "T": radec(346.62, -5.04, 12.47), "C": radec(133.15, 28.33, 12.6)}
CAS = {"Caph": (2.29, 59.15, 16.8), "Schedar": (10.13, 56.54, 70.), "Navi": (14.18, 60.72, 168.), "Ruchbah": (21.45, 60.24, 30.5), "Segin": (28.60, 63.67, 126.)}
GN = np.array([-.0548755604, -.4941094279, .8676661490]).reshape(3); GP = np.array([-.8676661490, -.1980763734, .4559837762])  # galactic pole / centre (equatorial)
GP = radec(192.859, 27.128, 1.); GC = radec(266.405, -28.936, 1.)
def orient(target, az, el, roll=0.):
    """Rotation: equatorial unit vectors -> local (x right, y up, z forward)."""
    t = target/np.linalg.norm(target); n = np.array([0, 0, 1.]); e = np.cross(n, t); e /= np.linalg.norm(e); u = np.cross(t, e)
    c, s = math.cos(rad(roll)), math.sin(rad(roll)); e2, u2 = e*c+u*s, -e*s+u*c
    d = D(az, el); r = np.array([d[2], 0, -d[0]]); r /= np.linalg.norm(r); v = np.cross(d, r); v = v if v[1] > 0 else -v
    return np.outer(r, -e2)+np.outer(v, u2)+np.outer(d, t)          # east is left when looking up at north-up sky
@lru_cache(8)
def starfield(home):
    p = _ST[:, :3].astype(float)-HOME[home]; d = np.linalg.norm(p, axis=1); ok = d > .3 if home == "X" else d > .3
    p, d = p[ok], d[ok]; m = _ST[ok, 3]+5*np.log10(d/10); u = p/d[:, None]; c = bv_rgb(_ST[ok, 4].astype(float))
    if home == "X":                                                  # Alpha Centauri is too near for the catalogue: placed by hand
        ab = radec(219.90, -60.835, 1.3382)-HOME["X"]; near = u@(ab/np.linalg.norm(ab)) > .999; u, m, c = u[~near | (m > 3)], m[~near | (m > 3)], c[~near | (m > 3)]
        a = ab/np.linalg.norm(ab); s = np.cross(a, [0, 0, 1.]); s /= np.linalg.norm(s)
        u = np.vstack([u, a, a*1.+s*math.radians(.104)]); m = np.append(m, [-6.6, -5.3]); c = np.vstack([c, [[1., .93, .80], [1., .78, .55]]])
    k = m < 7.2; u, m, c = u[k], m[k], c[k]
    r = np.random.default_rng(5); n = 26000; q = r.standard_normal((n, 3)); q[:, 2] *= .16; q[: n//4, 2] *= 5; q /= np.linalg.norm(q, axis=1)[:, None]
    B = np.stack([GC, np.cross(GP, GC), GP]); q = q@B                 # faint background stars, spread along the real Milky Way
    fm = r.uniform(6.6, 8.6, n)-.3*(q@GC > .5)
    u = np.vstack([u, q]); m = np.append(m, fm); c = np.vstack([c, bv_rgb(r.uniform(0, 1.4, n))])
    return u, 10**(-.4*m), c
_mw = band(512, 6, 1.7, 88)
def draw_stars(img, tr, home, R, f, hy, yaw, gain, flux_pow=.74, rad_=.85, mw=1.):
    u, F, c = starfield(home); d = u@R.T
    splat(img, tr, d, np.minimum((F*60)**flux_pow*.30, 26.), c, W, H, f, hy, yaw, gain, rad_)
    if mw:
        s = 8; yy, xx = np.mgrid[0:H//s, 0:W//s]; dx = ((xx+.5)*s-W/2)/f; dy = (hy-(yy+.5)*s)/f; cy, sy = math.cos(yaw), math.sin(yaw)
        v = np.stack([dx*cy+sy, dy, cy-dx*sy], -1); v /= np.linalg.norm(v, axis=-1, keepdims=True); g = v@R
        b = np.arcsin((g@GP).clip(-1, 1)); l = np.arctan2(g@np.cross(GP, GC), g@GC)
        n1 = cv2.remap(_mw, ((l*81) % 511).astype(np.float32), ((b*81) % 511).astype(np.float32), cv2.INTER_LINEAR); n2 = cv2.remap(_mw, ((l*240) % 511).astype(np.float32), ((b*240+90) % 511).astype(np.float32), cv2.INTER_LINEAR)
        w = np.exp(-(b/.16)**2)*(.55+.75*np.exp(-(l/1.0)**2)); dust = smooth(n1*.7+n2*.45-np.abs(b)*9, .0, 1.1)
        g = (w*(1+.35*n1+.22*n2)).clip(0)*(1-.72*dust*np.exp(-(b/.07)**2))
        g = cv2.resize(g.astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)[..., None]
        img += (g.clip(0)**1.5)*tr[..., None]*np.array([.066, .054, .062], np.float32)*gain*mw
def eq_px(R, v, f, hy, yaw):
    d = R@(np.asarray(v, float)/np.linalg.norm(v)); cy, sy = math.cos(yaw), math.sin(yaw); X = d[0]*cy-d[2]*sy; Z = d[0]*sy+d[2]*cy
    return W/2+X/Z*f, hy-d[1]/Z*f
def dir_px(d, f, hy, yaw): cy, sy = math.cos(yaw), math.sin(yaw); X = d[0]*cy-d[2]*sy; Z = d[0]*sy+d[2]*cy; return W/2+X/Z*f, hy-d[1]/Z*f

# ---------- type ----------
FD = "/usr/share/fonts/opentype/inter/"
@lru_cache(64)
def font(sz, w="Bold", disp=True): return ImageFont.truetype(f"{FD}{'InterDisplay' if disp else 'Inter'}-{w}.otf", sz)
TEAL, AMBER, WHITE, SOFT = (64, 220, 190), (255, 184, 64), (255, 255, 255), (214, 220, 230)
def spaced(d, xy, s, f, fill, sp):
    x, y = xy
    for ch in s: d.text((x, y), ch, font=f, fill=fill); x += d.textlength(ch, font=f)+sp
    return x
def layer(): im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); return im, ImageDraw.Draw(im)
def shadowed(im, blur=9, k=.75):
    a = im.getchannel("A").filter(ImageFilter.GaussianBlur(blur)).point(lambda v: min(255, int(v*k*1.5))); b = Image.new("RGBA", im.size, (0, 0, 0, 0)); b.putalpha(a); return Image.alpha_composite(b, im)
def L_(fn):
    @lru_cache(256)
    def g(*a, **k): im = fn(*a, **k); return np.asarray(im.convert("RGBA"), np.float32)
    return g
@L_
def title_card(n, name, sub):
    im, d = layer(); y = 812
    d.rounded_rectangle((96, y+6, 102, y+168), 3, fill=(255, 255, 255, 230))
    spaced(d, (130, y), f"STOP {n}", font(30, "SemiBold"), SOFT, 6); d.text((126, y+36), name, font=font(96, "Bold"), fill=WHITE); d.text((130, y+144), sub, font=font(32, "Medium"), fill=SOFT)
    return shadowed(im)
@L_
def badge(kind, small=""):
    im, d = layer(); c = TEAL if kind == "MEASURED" else AMBER; f = font(34, "Bold"); w = sum(d.textlength(ch, font=f)+4 for ch in kind)
    d.rounded_rectangle((90, 72, 90+w+88, 72+66), 33, fill=(8, 12, 18, 205), outline=c+(255,), width=3)
    if kind == "MEASURED": d.ellipse((116, 95, 136, 115), fill=c)
    else: d.ellipse((115, 94, 137, 116), outline=c, width=4)
    spaced(d, (152, 84), kind, f, c, 4)
    if small: d.text((98, 150), small, font=font(28, "Medium"), fill=SOFT)
    return shadowed(im, 7, .6)
@L_
def note(text, x=1830, y=1030, sz=24, anchor="rs"):
    im, d = layer(); d.text((x, y), text, font=font(sz, "Medium", False), fill=(235, 238, 245, 235), anchor=anchor); return shadowed(im, 5, .9)
@L_
def big(text, sub="", x=130, y=170, sz=150, col=WHITE):
    im, d = layer(); d.text((x, y), text, font=font(sz, "Bold"), fill=col); 
    if sub: d.text((x+6, y+int(sz*1.2)), sub, font=font(42, "Medium"), fill=SOFT)
    return shadowed(im, 12, .7)
@L_
def meter(ratio, label, col, col2=None, r2=0, l2=""):
    """Both suns at one scale."""
    im, d = layer(); X0, Y0, X1, Y1 = 1290, 640, 1836, 968; k = 3
    p = Image.new("RGBA", ((X1-X0)*k, (Y1-Y0)*k), (0, 0, 0, 0)); q = ImageDraw.Draw(p); w, h = p.size
    q.rounded_rectangle((0, 0, w-1, h-1), 30*k, fill=(8, 11, 18, 208), outline=(255, 255, 255, 60), width=k)
    big_ = 192*k; D2 = min(big_, 58*k*ratio) if ratio < 5 else 560*k if ratio > 40 else big_ ; D1 = max(D2/ratio, 5*k); cy = 164*k
    if ratio > 40: cx2 = w-30*k+D2*.18; 
    else: cx2 = w-150*k
    m = Image.new("L", p.size, 0); ImageDraw.Draw(m).rounded_rectangle((2*k, 2*k, w-2*k, h-2*k), 29*k, fill=255)
    s = Image.new("RGBA", p.size, (0, 0, 0, 0)); ImageDraw.Draw(s).ellipse((cx2-D2/2, cy-D2/2, cx2+D2/2, cy+D2/2), fill=col+(255,))
    if r2: dd = D1*r2; ImageDraw.Draw(s).ellipse((cx2+70*k-dd/2, cy-dd/2, cx2+70*k+dd/2, cy+dd/2), fill=col2+(255,))
    p = Image.composite(Image.alpha_composite(p, s), p, m); q = ImageDraw.Draw(p); cx = 118*k
    q.ellipse((cx-D1/2, cy-D1/2, cx+D1/2, cy+D1/2), fill=(255, 246, 224, 255)); f1 = font(24*k, "SemiBold")
    q.text((cx, 34*k), "OUR SUN", font=f1, fill=SOFT, anchor="mm"); 
    q.text((cx, h-32*k), "from Earth", font=font(21*k, "Medium"), fill=SOFT, anchor="mm")
    tx = w-150*k if ratio <= 40 else 330*k
    if ratio <= 40: q.text((tx, 34*k), "THIS SUN" if not r2 else "THESE TWO", font=f1, fill=WHITE, anchor="mm"); q.text((tx, h-32*k), label, font=font(26*k, "Bold"), fill=WHITE, anchor="mm")
    else: q.text((222*k, 34*k), "THIS SUN", font=f1, fill=WHITE, anchor="lm"); q.text((190*k, h-32*k), label, font=font(26*k, "Bold"), fill=WHITE, anchor="lm")
    im.paste(p.resize((X1-X0, Y1-Y0), Image.LANCZOS), (X0, Y0)); return im
def blend(o, lay, a=1., dx=0):
    if a <= .003: return o
    if dx: lay = np.roll(lay, int(dx), 1)
    al = lay[..., 3:]*(a/255); return (o*(1-al)+lay[..., :3]*al)
def env(t, a, b, fi=.35, fo=.35): return max(0., min(1., (t-a)/fi, (b-t)/fo)) if a < t < b else 0.
def ez(u): u = min(1., max(0., u)); return u*u*(3-2*u)
def lerp(a, b, u): return a+(b-a)*u

# ---------- shot kinds ----------
def world(name, f=1500., hy=640., yaw=0., mv=(0, 0, 0), person=(2.2, 12.), seed=1, eye=2.3, floor=True, rise=0, fx=None, stars=None, exp=1., ease=False, frad=None, foff=(1., 9.5), shake=0., post_=None, grain=.006, bloom=.10, near=None, sky_k=None):
    two = lambda v: v if isinstance(v, tuple) else (v, v)
    def draw(u, t, dur, n, holder=None, T=0.):
        w = load_(name); k = ez(u) if ease else u; F = math.exp(lerp(math.log(two(f)[0]), math.log(two(f)[1]), k)); HY = lerp(*two(hy), k); Y = rad(lerp(*two(yaw), k)); E = lerp(*two(eye), k); ex = lerp(*two(exp), k)
        if shake: r = lambda s: math.sin(t*s+1)*.6+math.sin(t*s*2.3+2)*.4; HY += shake*r(9.); Y += shake*r(7.1)/F
        cam = spot(w, seed).copy(); cam[1] += rise if not isinstance(rise, tuple) else lerp(*rise, k); cam = cam+np.array(mv, float)*t
        st = dict(S=w.S.copy(), suns=[list(s) for s in w.suns], discs=[], clouds=[list(c) for c in w.clouds], key=list(w.key), amb=np.array(w.amb, float), shs=w.shs, shc=w.shc, frad=frad, exp=ex, stars=stars, t=t, u=u, F=F, HY=HY, Y=Y, dur=dur, cam=cam, T=T)
        for c in st["clouds"]: c[10] += t*22; c[15] = t*.012
        for s in st["suns"]: s[17] = t*.35
        if fx: fx(st)
        suns = np.array(st["suns"], float).reshape(-1, 18); discs = np.array(st["discs"], float).reshape(-1, 15); cl = np.array(st["clouds"], float).reshape(-1, 16)
        img = np.zeros((H, W, 3), np.float32); tr = np.zeros((H, W), np.float32); dep = np.zeros((H, W), np.float32)
        render(W, H, F, HY, Y, cam, st["S"], suns, discs, cl, w.tex, w.h, w.cell, w.pack, w.offs, w.fog, 1., w.hmax, near or w.near, img, tr, dep)
        if floor:
            kd, ti = w.floor; R_ = st["frad"] or (7.5 if kd else 5.5)
            floor_pass(W, H, F, HY, Y, E, np.array(foff, float), R_, kd, np.array(ti), st["S"], suns, discs, cl, w.tex, SPR, 1.95, np.array(person if person else (99., 99.), float), np.asarray(st["shs"], float).reshape(-1, 3), np.asarray(st["shc"], float).reshape(-1, 3), st["amb"], img, tr, 1.)
        if st["stars"]: s = st["stars"]; draw_stars(img, tr, s["home"], s["R"], F, HY, Y, s.get("gain", 1.), mw=s.get("mw", 1.), rad_=s.get("rad", .85))
        if st.get("mid"): st["mid"](img, tr, st)
        if person and floor: put_traveller(img, tr, F, HY, Y, E, person, W, H, st["key"], st["amb"])
        if st.get("front"): st["front"](img, tr, st)
        o = post(img, exposure=st["exp"], bloom=st.get("bloom", bloom), grain=grain, seed=n).astype(np.float32)
        if holder is not None: holder.update(st)
        if post_: o = post_(o, st)
        return o
    return draw
_W = {}
def load_(n):
    if n not in _W: _W[n] = load(n)
    return _W[n]
_P = {}
def pic(pid, credit, c0=(.5, .5, 1.), c1=(.5, .5, 1.12), dark=1.):
    """A NASA picture filling the frame, drifting; (cx, cy, zoom) at start and end."""
    def draw(u, t, dur, n):
        if pid not in _P: _P[pid] = cv2.imread(str(PICS/f"{pid}.jpg"))[..., ::-1].astype(np.float32)
        a = _P[pid]; h, w = a.shape[:2]; k = u; z = lerp(c0[2], c1[2], k); s = max(W/w, H/h)*z; cx, cy = lerp(c0[0], c1[0], k)*w, lerp(c0[1], c1[1], k)*h
        cx = min(max(cx, W/2/s), w-W/2/s); cy = min(max(cy, H/2/s), h-H/2/s)
        o = cv2.warpAffine(a, np.float32([[s, 0, W/2-cx*s], [0, s, H/2-cy*s]]), (W, H), flags=cv2.INTER_AREA if s < .8 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).clip(0, 255)*dark
        return blend(o, note(credit))
    return draw
def space_bg(seed=1):
    r = np.random.default_rng(seed); o = np.zeros((H, W, 3), np.float32)+np.array([7, 9, 15], np.float32)
    for x, y, b in zip(r.uniform(0, W, 900), r.uniform(0, H, 900), r.pareto(2.2, 900)): cv2.circle(o, (int(x*8), int(y*8)), int(min(14, 4+b*3)), (min(150, 40+b*40),)*3, -1, cv2.LINE_AA, 3)
    return o
_bg = {}
def bg(seed=1):
    if seed not in _bg: _bg[seed] = space_bg(seed)
    return _bg[seed].copy()
def ball(o, x, y, r, col, glow=0.):
    if glow:
        R = int(r*glow); x0, x1, y0, y1 = max(0, int(x-R)), min(W, int(x+R)), max(0, int(y-R)), min(H, int(y+R)); yy, xx = np.mgrid[y0:y1, x0:x1]; d = np.hypot(xx-x, yy-y)
        o[y0:y1, x0:x1] += (np.exp(-np.maximum(d-r, 0)/(r*.5+4))*.55*np.clip((R-d)/(R*.4), 0, 1))[..., None]*np.array(col, np.float32)
    cv2.circle(o, (int(x*16), int(y*16)), int(r*16), tuple(float(c) for c in col), -1, cv2.LINE_AA, 4)
def ring(o, x, y, rx, col, w=2, ry=None): cv2.ellipse(o, (int(x*16), int(y*16)), (int(rx*16), int((ry or rx)*16)), 0, 0, 360, col, w, cv2.LINE_AA, 4)
@L_
def labels(*items):
    im, d = layer()
    for (x, y, s, sz, col, anc) in items: d.text((x, y), s, font=font(sz, "SemiBold"), fill=col, anchor=anc)
    return shadowed(im, 6, .8)
