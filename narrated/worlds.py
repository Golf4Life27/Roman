"""The seven worlds (plus Earth): terrain, light and sky for each.

Angular sizes come from facts in seven_skies/facts.py. Colours are our own
estimate from each star's temperature; the landscapes are imagined."""
import math, os
from pathlib import Path
import numpy as np, cv2
from .engine import *

CACHE = Path(os.environ.get("NARRATED_CACHE", "/home/claude/work/cache")); CACHE.mkdir(parents=True, exist_ok=True)
rad = math.radians
def D(az, el): a, e = rad(az), rad(el); return np.array([math.sin(a)*math.cos(e), math.sin(e), math.cos(a)*math.cos(e)])
TEX = None
def tex():
    global TEX
    if TEX is None:
        p = CACHE/"tex.npy"
        if p.exists(): TEX = np.load(p)
        else: t = band(1024, 6, 1.6, 11); TEX = (t/t.std()).astype(np.float32); np.save(p, TEX)
    return TEX
def sun(d, deg, disc, glow, g1=.9, w1=.035, g2=.35, w2=.35, limb=.6, gran=.5, red=0., t=0.):
    return [*d, rad(deg/2), *disc, *glow, g1, w1, g2, w2, limb, gran, red, t]
def sky(zen, hor, mid, h1=.22, h2=.05, low=.6, star=1., refl=.6, gain=(1, 1, 1)):
    return np.array([*zen, *hor, *mid, h1, h2, low, star, refl, *gain], float)
NOSUN = np.zeros((0, 18)); NODISC = np.zeros((0, 15)); NOCLOUD = np.zeros((0, 16))

class World: pass
def _save(name, build):
    p = CACHE/f"{name}.npz"
    if not p.exists():
        T = build(); q = CACHE/f"{name}.{os.getpid()}.npz"; np.savez(q, h=T.h, cell=T.cell, pack=T.pack, offs=T.offs); q.replace(p)
    z = np.load(p); w = World(); w.h, w.cell, w.pack, w.offs = z["h"], float(z["cell"]), z["pack"], z["offs"]; w.hmax = float(w.h.max()); return w

def mountains(seed, n=2048, amp=900, k=5, flat=.15, fine=1.):
    base = band(n, 3, 2.6, seed, kmax=300); r = ridged(n, k, 8, seed+4)
    r = warp(r, band(n, 4, 3, seed+20)*18+band(n, 24, 3, seed+25)*3.5, band(n, 4, 3, seed+21)*18+band(n, 24, 3, seed+26)*3.5)
    h = r**1.6*amp*smooth(base, -.9, 1.2)+base*60
    h += fine*band(n, 60, 1.5, seed+30)*3.2*smooth(r, .1, .5)
    h -= np.percentile(h, 8); return np.maximum(h, h*flat).astype(np.float32)
def billows(seed, n=2048, amp=520, k=5):
    o = np.zeros((n, n), np.float32); a = 1.
    for i in range(6):
        b = band(n, k*2**i, 3., seed+i, kmax=k*2**i*1.7); o += a*(np.sqrt(b*b+.02)); a *= .47
    o = warp(o, band(n, 5, 3, seed+9)*22, band(n, 5, 3, seed+10)*22)
    o = 1-(o-o.min())/np.percentile(o-o.min(), 99.5)
    o = cv2.GaussianBlur(np.pad(o, 8, mode="wrap"), (0, 0), 1.1)[8:-8, 8:-8]
    return (o*amp+band(n, 2, 3, seed+12)*amp*.22).astype(np.float32)

def terr(h, cell, alb, var, suns, amb, seed, emis=None, soft=.05, wrap=0.):
    a = np.array(alb, np.float32)*(1+var*band(h.shape[0], 40, 1.2, seed)[..., None]).clip(.4, 1.7)
    return Terrain(h, cell, a, suns, amb, emis, soft, wrap)

SD = {"K": D(4, 5.5), "KB": D(-9, 7.5), "C": D(0, 21), "B": D(7, 13), "R": D(3, 17), "T": D(9, 11), "X": D(-8, 9), "E": D(5, 8)}
def load(name):
    w = globals()["_"+name](); w.name = name; w.tex = tex(); w.near = getattr(w, "near", 40.); return w

def _K():
    w = _save("K", lambda: terr(billows(31), 22., (.80, .74, .70), .05, [(SD["K"], (3.0, 1.55, .75)), (SD["KB"], (.45, .10, .05))], (.13, .15, .24), 5, soft=.10, wrap=.25))
    w.S = sky((.018, .028, .085), (.52, .27, .17), (.55, .24, .08), .20, .05, .5, .5)
    w.suns = [sun(SD["K"], .49, (16, 8.2, 3.4), (1., .5, .2), 1.3, .02, .30, .30, limb=.5, gran=.2), sun(SD["KB"], .17, (9, 1.7, .5), (.9, .2, .06), .5, .010, .05, .2, limb=.4, gran=.2)]
    w.clouds = [[5200., 15000, .3, 1.9, .95, .45, .25, .16, .13, .20, 0, 0, 60000., .55, .9, 0.]]
    w.fog = 26000.; w.rise = 420; w.floor = (0, (.75, .85, 1.0)); w.amb = (.16, .17, .25); w.key = [((7., 3.6, 1.7), SD["K"]), ((1.5, .3, .1), SD["KB"])]
    w.shs = np.array([SD["K"], SD["KB"]]); w.shc = np.array([[2.6, 1.35, .62], [.62, .11, .05]]); return w

def _C(night=False):
    def b():
        n = 2048; from scipy.spatial import cKDTree
        r = np.random.default_rng(7); P = r.random((900, 2))*n; Q = np.concatenate([P+[i*n, j*n] for i in (-1, 0, 1) for j in (-1, 0, 1)])
        yy, xx = np.mgrid[0:n, 0:n].astype(np.float32); wx, wy = band(n, 8, 2.4, 3)*13, band(n, 8, 2.4, 4)*13
        d, i = cKDTree(Q).query(np.stack([(xx+wx).ravel(), (yy+wy).ravel()], 1), k=2, workers=-1); e = (d[:, 1]-d[:, 0]).reshape(n, n).astype(np.float32); rn = r.random(900)[i[:, 0] % 900].reshape(n, n).astype(np.float32)
        lake = smooth(band(n, 3, 3, 9), .25, 1.05)
        crack = np.exp(-e/3.2)+.35*np.exp(-e/13); fil = np.exp(-np.abs(band(n, 26, 1.8, 14))*7.)*.45*smooth(e, 3, 20)*(rn > .35)
        plate = smooth(e, 1.5, 9)*(1-lake); h = plate*(5+6*rn)+band(n, 30, 1.7, 8)*.9*plate+ridged(n, 6, 7, 40)**2.6*150*smooth(band(n, 3, 3, 12), .5, 1.6)
        heat = crack*(1-lake)+fil*(1-lake)+lake*(.62+.30*band(n, 14, 1.7, 15)).clip(.08, 1.5)
        heat = heat*(h < 34)+0; em = np.stack([8.5*heat**1.25, 2.1*heat**1.9, .30*heat**2.6], -1).astype(np.float32)
        s = D(0, 3) if night else SD["C"]; c = (.5, .16, .05) if night else (3.6, 2.3, 1.35)
        return terr(h.astype(np.float32), 3.2, (.085, .07, .065), .3, [(s, c)], (.10, .035, .02) if night else (.30, .16, .10), 6, emis=em)
    w = _save("Cn" if night else "C", b)
    if night:
        w.S = sky((.006, .005, .010), (.34, .085, .025), (.42, .10, .02), .16, .05, .6, .55); w.suns = []
        w.clouds = [[620., 2600, -.1, 1.5, .10, .05, .05, .95, .27, .075, 0, 0, 9000., .92, 0., 0.], [900., 6000, .3, 1.6, .05, .03, .04, .55, .14, .04, 0, 0, 15000., .7, 0., 0.]]
        w.fog = 5200.; w.amb = (.9, .27, .08); w.key = [((3.2, .85, .2), D(20, -30))]; w.shs = np.zeros((0, 3)); w.shc = np.zeros((0, 3))
    else:
        w.S = sky((.020, .011, .010), (.62, .26, .10), (.75, .25, .06), .14, .045, .5, .12)
        w.suns = [sun(SD["C"], 33.0, (1.75, .98, .40), (1., .55, .25), .28, .06, .26, .30, limb=.60, gran=1.0)]
        w.clouds = NOCLOUD; w.fog = 6500.; w.amb = (.55, .20, .09); w.key = [((9., 5.6, 3.1), SD["C"])]; w.shs = np.array([SD["C"]]); w.shc = np.array([[2.2, 1.35, .8]])
    w.rise = 34; w.near = 14.; w.floor = (1, (.115, .095, .09)); return w
def _Cn(): return _C(True)

def _B():
    w = _save("B", lambda: terr(billows(71, amp=640, k=4), 22., (.30, .52, .95), .05, [(SD["B"], (2.7, 2.0, 1.5))], (.10, .23, .58), 15, soft=.10, wrap=.25))
    w.S = sky((.035, .115, .46), (.36, .60, .98), (.42, .42, .40), .26, .05, .30, 0.)
    w.suns = [sun(SD["B"], 13.35, (1.95, .82, .24), (1., .66, .38), .25, .06, .28, .32, limb=.6, gran=.75)]
    w.clouds = [[3000., 14000, .1, 1.7, 1.0, .95, 1.0, .16, .30, .62, 0, 0, 34000., .72, .7, 0.]]
    w.fog = 17000.; w.rise = 460; w.floor = (0, (.8, .92, 1.)); w.amb = (.16, .27, .55); w.key = [((7.5, 4.6, 2.6), SD["B"])]; w.shs = np.array([SD["B"]]); w.shc = np.array([[2.0, 1.35, .9]]); return w

def _R():
    w = _save("R", lambda: terr(billows(111, amp=560, k=5), 22., (.86, .72, .56), .06, [(SD["R"], (2.6, 2.1, 1.6))], (.16, .17, .22), 25, soft=.10, wrap=.25))
    w.S = sky((.030, .045, .11), (.36, .30, .27), (.35, .25, .15), .22, .05, .4, .35)
    w.suns = [sun(SD["R"], .63, (22, 18, 13), (1., .8, .55), .9, .02, .25, .3, limb=.55, gran=.5)]
    w.clouds = [[4600., 15000, .35, 1.9, .95, .8, .62, .20, .18, .2, 0, 0, 50000., .6, .8, 0.]]
    w.fog = 22000.; w.rise = 440; w.floor = (0, (.95, .93, .88)); w.amb = (.17, .17, .2); w.key = [((4., 3.2, 2.4), SD["R"])]; w.shs = np.array([SD["R"]]); w.shc = np.array([[1.6, 1.25, .95]]); return w

def _P():
    def b():
        h = billows(151, amp=620, k=5); n = h.shape[0]; q = (h-h.min())/(h.max()-h.min()); thin = smooth(.62-q, -.02, .42)
        heat = thin*(.75+.35*band(n, 20, 1.8, 77)).clip(.1, 1.6); em = np.stack([1.75*heat**1.3, .215*heat**2., .035*heat**2.8], -1)
        return terr(h, 22., (.10, .055, .05), .1, [], (.10, .035, .035), 35, emis=em+np.array([.012, .0015, .0008], np.float32))
    w = _save("P", b)
    w.S = sky((.0015, .0012, .0022), (.050, .0085, .003), (.085, .012, .003), .09, .03, .6, 1.); w.suns = []; w.clouds = NOCLOUD
    w.fog = 21000.; w.rise = 420; w.floor = (0, (.75, .8, 1.)); w.amb = (.10, .05, .05); w.key = [((1.5, .22, .07), D(10, -35)), ((.25, .28, .4), D(-40, 40))]; w.shs = np.zeros((0, 3)); w.shc = np.zeros((0, 3)); return w

def _T():
    w = _save("T", lambda: terr(mountains(1), 8., (.42, .30, .24), .18, [(SD["T"], (3.2, .85, .32))], (.10, .05, .06), 9))
    w.S = sky((.045, .020, .050), (.50, .15, .10), (.70, .20, .085), .22, .05, .5, .35)
    w.suns = [sun(SD["T"], 2.17, (2.5, .46, .11), (1., .27, .10), .60, .030, .34, .35, limb=.55, gran=.55)]
    w.clouds = [[2600., 9000, .25, 1.6, .85, .27, .15, .15, .055, .07, 0, 0, 26000., .75, .8, 0.]]
    w.fog = 14000.; w.rise = 60; w.floor = (1, (.42, .29, .23)); w.amb = (.24, .09, .075); w.key = [((9., 2.5, .95), SD["T"])]; w.shs = np.array([SD["T"]]); w.shc = np.array([[2.6, .72, .28]]); return w

def _X():
    def b():
        h = mountains(61, amp=700, k=7); n = h.shape[0]; ice = smooth(band(n, 6, 2.2, 90)-.004*(h-150), .1, .7)[..., None]
        a = (np.array([.20, .135, .12], np.float32)*(1+.2*band(n, 40, 1.2, 91)[..., None]).clip(.4, 1.7))*(1-ice)+np.array([.72, .66, .66], np.float32)*ice
        return Terrain(h, 8., a, [(SD["X"], (2.7, .62, .24))], (.075, .040, .055), None, .05)
    w = _save("X", b)
    w.S = sky((.022, .011, .030), (.36, .090, .065), (.60, .15, .06), .20, .05, .5, .55)
    w.suns = [sun(SD["X"], 1.70, (2.3, .36, .085), (1., .25, .09), .55, .028, .28, .33, limb=.55, gran=.8)]
    w.clouds = [[3000., 12000, .7, 2.2, .7, .2, .12, .10, .035, .05, 0, 0, 26000., .55, .8, 0.]]
    w.fog = 17000.; w.rise = 60; w.floor = (1, (.23, .16, .145)); w.amb = (.17, .07, .08); w.key = [((8., 2., .75), SD["X"])]; w.shs = np.array([SD["X"]]); w.shc = np.array([[2.3, .55, .22]]); return w
def _Xn():
    def b():
        h = mountains(61, amp=700, k=7); n = h.shape[0]; ice = smooth(band(n, 6, 2.2, 90)-.004*(h-150), .1, .7)[..., None]
        a = np.array([.14, .13, .14], np.float32)*(1-ice)+np.array([.75, .80, .90], np.float32)*ice
        return Terrain(h, 8., a, [(D(-60, 34), (.075, .085, .12))], (.014, .018, .030), None, .05)
    w = _save("Xn", b)
    w.S = sky((.0012, .0016, .0036), (.0110, .0105, .0190), (.022, .0095, .0110), .20, .05, .5, 1.); w.suns = []; w.clouds = NOCLOUD
    w.fog = 20000.; w.rise = 60; w.floor = (1, (.20, .20, .22)); w.amb = (.030, .036, .055); w.key = [((.16, .18, .26), D(-60, 34)), ((.10, .11, .16), D(50, 50))]; w.shs = np.array([D(-60, 34)]); w.shc = np.array([[.05, .06, .09]]); return w

def _E():
    def b():
        h = mountains(201, amp=420, k=4, flat=.0, fine=.4); h = np.maximum(h-70, 0)
        n = h.shape[0]; land = smooth(h, .2, 6)[..., None]; a = np.array([.10, .13, .055], np.float32)*(1+.2*band(n, 40, 1.2, 201)[..., None]).clip(.4, 1.6)*land+np.array([.05, .09, .13], np.float32)*(1-land)
        return Terrain(h, 9., a, [(SD["E"], (3.4, 2.5, 1.6))], (.16, .20, .30), None, .05)
    w = _save("E", b)
    w.S = sky((.07, .16, .38), (.62, .55, .52), (.60, .38, .18), .24, .05, .5, 0.)
    w.suns = [sun(SD["E"], .533, (30, 24, 15), (1., .78, .48), 1.0, .025, .34, .33, limb=.4, gran=0.)]
    w.clouds = [[2200., 9000, .5, 1.9, 1.0, .85, .72, .30, .33, .42, 0, 0, 24000., .7, .9, 0.]]
    w.fog = 13000.; w.rise = 50; w.floor = (1, (.13, .15, .07)); w.amb = (.22, .25, .33); w.key = [((7., 5., 3.), SD["E"])]; w.shs = np.array([SD["E"]]); w.shc = np.array([[2.2, 1.6, 1.]]); return w

def spot(w, seed, tries=900, open_=.03, want=.15):
    """A place with room in front and high ground at the sides."""
    p = CACHE/f"spot_{w.name}_{seed}.npy"
    if p.exists(): return np.load(p)
    h, c, n = w.h, w.cell, w.h.shape[0]; r = np.random.default_rng(seed); best = None; dd = np.arange(60, 700, 6)
    for _ in range(tries):
        i, j = r.integers(0, n, 2); y = h[(j+np.arange(-8, 60)) % n][:, (i+np.arange(-22, 22)) % n].max()+w.rise
        if w.name in 'XTE' and w.suns:
            sd = np.array(w.suns[0][:3]); az = math.atan2(sd[0], sd[2]); lim = math.tan(math.asin(sd[1])-w.suns[0][3]*1.9)
            if max((h[(j+int(d*math.cos(az+q))) % n, (i+int(d*math.sin(az+q))) % n]-y)/(d*c) for d in range(10, 900, 5) for q in (-.035, 0, .035)) > lim: continue
        v = np.array([[h[(j+int(d*math.cos(a))) % n, (i+int(d*math.sin(a))) % n]-y for d in dd] for a in np.radians([-28, -14, 0, 14, 28])])/(dd*c)
        m = v.max(1); sc = min(m.max(), want)*3-abs(m[2]-open_)*4-max(0, m.max()-want*1.5)*4+m.std()*2-y/2500
        if best is None or sc > best[0]: best = (sc, i*c, y, j*c)
    q = CACHE/f"spot.{os.getpid()}.npy"; np.save(q, np.array(best[1:])); q.replace(p); return np.array(best[1:])
