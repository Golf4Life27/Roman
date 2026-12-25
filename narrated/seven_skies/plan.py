"""The shot list. Each entry: the lines it covers, then (share, shot) pairs."""
from .film import *
P1 = "Our drawing. Sun size is true to scale."
NJ = "NASA/JPL-Caltech illustration"
def T(line, at=0.): return START[line]+at*DUR[line]

# ---- effects ----
def f_k_set(lag):                                  # both suns sinking; the red one trails by `lag` degrees
    def fx(s):
        u = s["u"]; e = lerp(3.2, -1.3, u); a, b = s["suns"]; a[0:3] = D(3, e); b[0:3] = D(-1.2 if lag < 2 else -3.6, e+lag); a[16] = b[16] = .06
        k = ez((e+1.0)/3.4); s["S"][3:6] *= lerp(.30, 1.1, k); s["S"][6:9] *= lerp(.35, 1.5, k); s["S"][0:3] *= lerp(.45, 1., k); s["S"][14:17] = lerp(.28, .8, k)
        if lag > 2 and k < .4: s["S"][6:9] += np.array([.35, .05, .01])*(1-k)
        s["key"] = [((7*k, 3.6*k, 1.7*k), D(3, 4)), ((1.8, .35, .1), D(-3, 6))]; s["shc"] = np.array(s["shc"])*np.array([[k], [1.]]); s["exp"] = lerp(1.5, 1., k)
    return fx
def f_k_ecl(s):                                    # telephoto: the red star slides across the orange one
    c = D(4, 14); a, b = s["suns"]; o = lerp(-.62, .62, s["u"]); a[0:3] = c; b[0:3] = D(4+o, 14+.07); a[4:7] = (2.6, 1.15, .42); b[4:7] = (1.35, .20, .045); b[10] = .05; a[15] = b[15] = .5; a[10] = .5; s["suns"] = [b, a]
def f_shadow(s):
    q = .5+.5*math.cos(min(1., s["u"]*1.25)*math.pi) if s.get("fold") else 1
def f_fold(s):
    q = ez(1-s["u"]*1.15); d2 = D(lerp(4, -14, q), lerp(20, 24, q)); s["shs"] = np.array([D(4, 20), d2]); s["shc"] = np.array([[2.6, 1.35, .62], [1.15, .18, .06]]); s["key"] = [((7., 3.6, 1.7), D(4, 20)), ((1.5, .3, .1), d2)]
def f_two(s): s["shs"] = np.array([D(4, 20), D(-14, 24)]); s["shc"] = np.array([[2.6, 1.35, .62], [1.15, .18, .06]]); s["key"] = [((7., 3.6, 1.7), D(4, 20)), ((1.5, .3, .1), D(-14, 24))]
def f_tele(name, cols):
    def fx(s):
        for q, c in zip(s["suns"], cols): q[4:7] = c; q[10] *= .5
    return fx
def f_glass(s): s["frad"] = 5.5*ez(s["t"]/1.7)+.01
GL = None
def f_glints(img, tr, s):                          # mineral grains catching the lava light
    r = np.random.default_rng(4); n = 900; az = r.uniform(-60, 60, n); el = np.degrees(np.arctan(620/r.uniform(700, 9000, n))); ph = r.uniform(0, 6.28, n); sp = r.uniform(1.5, 5, n)
    a = np.maximum(0, np.sin(ph+sp*s["t"]))**14; d = np.stack([D(x-s["t"]*.15, y) for x, y in zip(az, el)]); one = np.ones((H, W), np.float32)*(tr > .05)
    c = np.tile(np.array([[1., .62, .28]]), (n, 1)); splat(img, one, d, a*r.uniform(.4, 2.2, n), c, W, H, s["F"], s["HY"], s["Y"], 3.0, .9)
def f_rain(img, tr, s):                            # glass, sideways
    r = np.random.default_rng(int(s["t"]*FPS)*7+1); lay = np.zeros((H, W, 3), np.float32)
    for k in range(260):
        z = r.random()**1.6; y = r.uniform(-60, H+60); L = lerp(90, 900, z); x = r.uniform(-L, W); b = lerp(.25, 1.5, z)*r.uniform(.4, 1); th = 1 if z < .6 else 2 if z < .9 else 4
        cv2.line(lay, (int(x*8), int(y*8)), (int((x+L)*8), int((y+L*.055)*8)), (b*.75, b*.92, b*1.15), th, cv2.LINE_AA, 3)
    img += cv2.blur(lay, (31, 1))*1.05
A_, E_, RR, TT = .4603, .93183, 1.05, 111.4368
def r_au(days):                                    # HD 80606 b: distance at `days` before the closest point
    M = 2*math.pi*days/TT; E = M+E_*math.sin(M)
    for _ in range(80): E -= (E-E_*math.sin(E)-M)/(1-E_*math.cos(E))
    return A_*(1-E_*math.cos(E))
def r_deg(days): return 2*math.degrees(math.asin(RR*695700/(r_au(days)*1.496e8)))
KEYS = [("r1", 0, 55.7), ("r2", 1.0, 55.7), ("r3", .75, 25.7), ("r4", .0, 21.), ("r4", .65, 7.), ("r5", .0, 5.), ("r5", .55, 2.), ("r6", .0, 1.6), ("r6", .25, 1.)]
def r_days(t):
    k = [(START[a]+b*DUR[a], d) for a, b, d in KEYS]+[(START["r7"]-.1, 0.)]
    if t <= k[0][0]: return k[0][1]
    for (t0, d0), (t1, d1) in zip(k, k[1:]):
        if t < t1: u = ez((t-t0)/(t1-t0)); return d0+(d1-d0)*u
    return 0.
def f_grow(days, glare=True):
    def fx(s):
        d = days(s) if callable(days) else days; deg = r_deg(d); L = (r_au(55.7)/r_au(abs(d)))**2; q = math.log(L)/math.log(803); z = s["suns"][0]
        el = 17; z[0:3] = D(3, el); z[3] = rad(deg/2); z[4:7] = lerp(np.array([22, 18, 13.]), np.array([2.3, 1.22, .50]), ez(q*1.5)); z[15] = lerp(.5, 1.05, q); z[10] = lerp(.9, .55, q); z[11] = lerp(.02, .07, q); z[12] = lerp(.25, .8, q); z[13] = lerp(.3, .5, q); z[7:10] = lerp(np.array([1., .8, .55]), np.array([1., .70, .40]), q)
        g = 1+2.6*q**1.6; s["S"][14:17] = np.array([1.1, .80, .52])*q*g+(1-q)*.8; s["S"][0:3] = lerp(s["S"][0:3]*.55, np.array([.33, .17, .085]), q**1.3); s["S"][3:6] = lerp(s["S"][3:6]*.6, np.array([1.20, .68, .32]), q**1.3); s["S"][6:9] = lerp(s["S"][6:9]*.6, np.array([.95, .42, .13]), q)
        for c in s["clouds"]: c[13] = lerp(.6, .25, q); c[4:7] = [v*(.6+q*1.2) for v in c[4:7]]
        s["key"] = [(tuple(np.array([4., 3.2, 2.4])*(.8+3.*q)), D(3, 17))]; s["shc"] = np.array(s["shc"])*(.7+1.6*q); s["amb"] = s["amb"]*(.8+2.5*q); s["days"], s["deg"] = d, deg
        s["exp"] = s["exp"]*lerp(1., .50, q)
    return fx
def T_disc(az, el, deg=.552, li=(-.10, .12, .97), col=(.62, .44, .34), sd=.3, amb=.02): return [*D(az, el), rad(deg/2), *col, *li, 1., amb, sd, .8, 0]
def f_tplanets(*ds):
    def fx(s): s["discs"] = [d(s) if callable(d) else d for d in ds]
    return fx
def f_trise(s): s["discs"] = [T_disc(-13+s["u"]*1.2, lerp(3.0, 12.5, s["u"]))]
def f_transit(s):
    s["suns"][0][0:3] = D(0, 12); s["suns"][0][4:7] = (2.0, .46, .12); s["suns"][0][10] = .35; o = lerp(-1.35, 1.05, s["u"])
    s["discs"] = [[*D(o/math.cos(rad(12)), 12+.22), rad(.551/2), .5, .4, .4, 0, 0, -1, 1, 0, .1, .5, 0]]
def f_flare(s):
    u = s["u"]; q = math.exp(-((u-.42)/.05)**2) if u < .42 else math.exp(-(u-.42)/.22); s["suns"][0][4:7] = np.array(s["suns"][0][4:7])*(1+5*q)+np.array([6., 7., 9.])*q; s["suns"][0][7:10] = np.array(s["suns"][0][7:10])*(1+2.6*q)+np.array([1.6, 1.9, 2.4])*q
    s["S"][:9] *= 1+1.1*q; s["S"][:9] += np.tile([.10, .13, .18], 3)*q; s["S"][14:17] = 1+2.6*q; s["key"] = [(tuple(np.array([8., 2., .75])*(1+2*q)+np.array([5, 7, 9.])*q), SD["X"])]; s["shc"] = np.array(s["shc"])*(1+2.6*q)
CR = orient(sum(radec(*CAS[k][:2], 1.) for k in ("Navi", "Segin", "Ruchbah")), 4, 27, 200)
AR = orient(radec(219.90, -60.835, 1.3382)-HOME["X"], -4, 24, 20)
SUNV = -HOME["X"]
def star(home, R, gain=1., mw=1., rad=.85): return dict(home=home, R=R, gain=gain, mw=mw, rad=rad)
RP = orient(GC, 10, 32, -58); RX = orient(GC, -20, 30, 35)
# ---- overlays that need the picture ----
def o_cas(lines=True, names=True, ring_=None):
    def g(o, s):
        P = {k: eq_px(CR, radec(*v)-HOME["X"], s["F"], s["HY"], s["Y"]) for k, v in CAS.items()}; q = list(P.values()); lay = np.zeros((H, W, 4), np.float32)
        if lines:
            a = np.zeros((H, W), np.uint8); L = ez(s["t"]/2.4)*4
            for i in range(4):
                e = min(1., max(0., L-i)); 
                if e <= 0: break
                (x0, y0), (x1, y1) = q[i], q[i+1]; dx, dy = x1-x0, y1-y0; n = math.hypot(dx, dy); g0 = 20/n; x2, y2 = x0+dx*(g0+(1-2*g0)*e), y0+dy*(g0+(1-2*g0)*e)
                cv2.line(a, (int((x0+dx*g0)*8), int((y0+dy*g0)*8)), (int(x2*8), int(y2*8)), 255, 3, cv2.LINE_AA, 3)
            k = env(s["t"], 0, s["dur"]+9, .3) if lines is True else lines(s); lay[..., :3] = (170, 205, 255); lay[..., 3] = a*.75; o = blend(o, lay, k)
        if ring_:
            x, y = eq_px(CR, SUNV, s["F"], s["HY"], s["Y"]); r, al, txt = ring_(s)
            if al > 0:
                a = np.zeros((H, W), np.uint8); cv2.circle(a, (int(x*8), int(y*8)), int(r*8), 255, 4, cv2.LINE_AA, 3); lay = np.zeros((H, W, 4), np.float32); lay[..., :3] = (255, 226, 150); lay[..., 3] = a; o = blend(o, lay, al)
                if txt: o = blend(o, labels((int(x), int(y)+int(r)+44, txt, 46, (255, 232, 170), "mm")), al)
        return o
    return g
def o_alpha(o, s):
    x, y = eq_px(AR, radec(219.90, -60.835, 1.3382)-HOME["X"], s["F"], s["HY"], s["Y"]); return blend(o, labels((int(x)+46, int(y)-6, "Alpha Centauri A and B", 40, SOFT, "lm")), env(s["t"], .9, 99))
def o_grow(o, s):
    d, r = s["days"], s["deg"]/SUN; el = 55.7-d
    im, dr = layer(); dr.text((130, 92), "CLOSEST POINT" if d < .02 else (f"{d:.0f} days" if d >= 2.5 else f"{d*24:.0f} hours")+" to closest point", font=font(40, "SemiBold"), fill=SOFT); dr.text((124, 136), f"{r:.1f}×" if r < 10 else f"{r:.0f}×", font=font(150, "Bold"), fill=WHITE); dr.text((132, 312), "as wide as our sun", font=font(38, "Medium"), fill=SOFT)
    o = blend(o, np.asarray(shadowed(im, 12, .8), np.float32)); return inset_orbit(o, d)
def inset_orbit(o, d, a=1.):
    X, Y, S_ = 1330, 150, 1000.; c = np.zeros((H, W, 3), np.float32); al = np.zeros((H, W), np.float32); pts = []
    for k in range(361):
        E = 2*math.pi*k/360; pts.append((X+(E_-math.cos(E))*-1*A_*S_*.52*-1*-1, Y+math.sqrt(1-E_*E_)*math.sin(E)*A_*S_*.52))
    pts = [(X+S_*.52*A_*(E_-math.cos(2*math.pi*k/360)), Y+S_*.52*A_*math.sqrt(1-E_*E_)*math.sin(2*math.pi*k/360)) for k in range(361)]
    m = np.zeros((H, W), np.uint8); cv2.polylines(m, [np.int32(np.array(pts)*8)], True, 255, 3, cv2.LINE_AA, 3); lay = np.zeros((H, W, 4), np.float32); lay[..., :3] = 255; lay[..., 3] = m*.65; o = blend(o, lay, a)
    M = 2*math.pi*d/TT; E = M+E_*math.sin(M)
    for _ in range(60): E -= (E-E_*math.sin(E)-M)/(1-E_*math.cos(E))
    o = np.ascontiguousarray(o, np.float32); cv2.circle(o, (int(X*8), int(Y*8)), 12*8, (255., 214., 130.), -1, cv2.LINE_AA, 3); cv2.circle(o, (int((X+S_*.52*A_*(E_-math.cos(E)))*8), int((Y-S_*.52*A_*math.sqrt(1-E_*E_)*math.sin(E))*8)), 9*8, (120., 220., 255.), -1, cv2.LINE_AA, 3); return o
# ---- diagrams ----
def d_k16(u, t, dur, n):
    o = bg(3); cx, cy, S_ = 960, 540, 620.; a = 2*math.pi*t/5.2; M = .69+.20; ra, rb = .2257*.20/M, .2257*.69/M
    ring(o, cx, cy, .7048*S_, (110, 130, 165), 2); ring(o, cx, cy, ra*S_, (150, 110, 60), 1); ring(o, cx, cy, rb*S_, (130, 60, 45), 1)
    ball(o, cx+ra*S_*math.cos(a), cy+ra*S_*math.sin(a), 24, (255, 186, 96), 4.5); ball(o, cx-rb*S_*math.cos(a), cy-rb*S_*math.sin(a), 12, (255, 92, 56), 5)
    b = -1.0+2*math.pi*t/5.2*41.08/228.8; ball(o, cx+.7048*S_*math.cos(b), cy+.7048*S_*math.sin(b), 11, (190, 214, 235), 3)
    o = blend(o, labels((cx, 1016, "Orbits to scale. Stars and planet drawn larger.", 26, SOFT, "mm"))); return blend(o, big("41 days", "for the two suns to go around each other", 110, 90, 110), env(t, .4, 99))
def d_trap(u, t, dur, n):
    o = bg(5); cx, cy = 960, 560; k = ez(t/3.0); S_ = lerp(1150., 7600., k); Ms = .387*S_
    if Ms < 1500: ring(o, cx, cy, Ms, (150, 160, 180), 3)
    R = [("b", .01154, 1.511), ("c", .0158, 2.422), ("d", .02227, 4.049), ("e", .02925, 6.101), ("f", .03849, 9.208), ("g", .04683, 12.352), ("h", .06189, 18.773)]
    ball(o, cx, cy, max(6, .1192*.00465*S_*3), (255, 110, 60), 5)
    for nm, a, p in R:
        ring(o, cx, cy, a*S_, (120, 220, 200) if nm == "e" else (90, 105, 140), 3 if nm == "e" else 1); q = -2*math.pi*t/p*1.5+a*90; r = 11 if nm == "e" else 7
        ball(o, cx+a*S_*math.cos(q), cy+a*S_*math.sin(q), r*lerp(.5, 1, k), (140, 240, 215) if nm == "e" else (205, 190, 180), 3 if nm == "e" else 0)
    o = blend(o, labels((cx, int(cy-Ms-24), "Mercury's orbit, same scale", 30, SOFT, "mm")), 1-ez((t-.9)/.8)); return blend(o, big("7 planets", "TRAPPIST-1e in green. Orbits to scale.", 110, 90, 110), env(t, 1.6, 99))
def d_near(u, t, dur, n):
    o = bg(7); k = ez(t/3.2); ball(o, 380, 560, 30, (255, 240, 205), 5); x = lerp(380, 1500, k)
    for q in range(38, int(x-380)-10, 26): cv2.circle(o, (380+q, 560), 3, (150., 170., 205.), -1, cv2.LINE_AA)
    if k > .97: ball(o, 1500, 560, 13, (255, 96, 60), 6); ball(o, 1610, 470, 26, (255, 236, 200), 4); ball(o, 1655, 486, 21, (255, 205, 150), 4)
    o = blend(o, labels((380, 640, "Our sun", 40, SOFT, "mm"))); o = blend(o, labels((1430, 640, "Proxima", 40, WHITE, "mm"), (1650, 400, "Alpha Centauri A and B", 32, SOFT, "mm")), ez((t-3.1)/.4)); return blend(o, big(f"{4.25*k:.1f} light-years", "Sizes and the gap to Alpha Centauri are not to scale", 110, 90, 110), 1.)
def d_bars(o, s):
    k = ez((s["t"]-(T("c5", .52)-s["t0"]))/.8); q = ez((s["t"]-(T("c5", .80)-s["t0"]))/.8); im, d = layer()
    for y, v, a, c, l in ((640, 2800, k, TEAL, "Measured by Webb"), (800, 4000, q, AMBER, "Expected with no air")):
        if a > 0: d.rounded_rectangle((130, y, 130+max(16, v/4000*1250*a), y+74), 14, fill=c+(235,)); d.text((130, y-46), l, font=font(32, "SemiBold"), fill=SOFT); d.text((154, y+37), f"about {v:,}°F", font=font(42, "Bold"), fill=(10, 14, 20), anchor="lm")
    return blend(o, np.asarray(shadowed(im), np.float32))
# ---- plants and grazers ----
@lru_cache(4)
def plant_sprites():
    out = []; r = np.random.default_rng(9)
    for v in range(7):
        k = 2; S_ = 620*k; im = Image.new("L", (S_, S_), 0); rim = Image.new("L", (S_, S_), 0); d = ImageDraw.Draw(im); e = ImageDraw.Draw(rim); n = [1, 2, 3, 3, 4, 2, 5][v]
        for j in range(n):
            x = S_/2+(j-(n-1)/2)*S_*.19+r.uniform(-.03, .03)*S_; top = S_*r.uniform(.16, .50); w = S_*r.uniform(.13, .24)*(1 if n > 1 else 1.35); hh = w*r.uniform(.42, .55); tilt = r.uniform(-9, 9)
            px = [(S_/2+(x-S_/2)*(1-(1-q)**2)+math.sin(q*3+j)*6*k, S_-(S_-top)*q) for q in np.linspace(0, 1, 24)]
            for a, b in zip(px, px[1:]): d.line((*a, *b), fill=255, width=int(k*lerp(13, 6, (S_-a[1])/S_)))
            L = Image.new("L", (S_, S_), 0); dl = ImageDraw.Draw(L); dl.ellipse((x-w, top-hh, x+w, top+hh), fill=255); dl.pieslice((x-w*.16, top-hh*1.3, x+w*.16, top-hh*.4), 60, 120, fill=0); L = L.rotate(tilt, center=(x, top), resample=Image.BICUBIC); im.paste(255, (0, 0), L)
            Q = Image.new("L", (S_, S_), 0); dq = ImageDraw.Draw(Q); dq.ellipse((x-w, top-hh, x+w, top+hh), fill=255); dq.ellipse((x-w*1.01, top-hh+5*k, x+w*1.01, top+hh+5*k), fill=0)
            for g in range(9): z = (g-4)/4; dq.line((x, top+hh*.9, x+z*w*.95, top-hh*math.sqrt(max(0, 1-z*z*.9))), fill=58, width=2*k)
            rim.paste(255, (0, 0), Q.rotate(tilt, center=(x, top), resample=Image.BICUBIC).point(lambda q: q)) if False else rim.paste(Q.rotate(tilt, center=(x, top), resample=Image.BICUBIC), (0, 0), L)
        out.append((np.asarray(im.resize((620, 620), Image.LANCZOS), np.float32)/255, np.asarray(rim.resize((620, 620), Image.LANCZOS), np.float32)/255))
    return out
def field(n=520, seed=2, z0=6., z1=260., keep=lambda x, z: True, hmin=1.6, hmax=5.5, sway=1.):
    r = np.random.default_rng(seed); z = z0*(z1/z0)**r.random(n); x = r.uniform(-1, 1, n)*(z*.75+4); P = sorted([(z_, x_, r.uniform(hmin, hmax), int(r.integers(0, 7)), r.uniform(0, 6)) for x_, z_ in zip(x, z) if keep(x_, z_)], reverse=True)
    def g(img, tr, s):
        sp = plant_sprites(); F, HY, t = s["F"], s["HY"], s["t"]; cx = s.get("walk", 0.)*t; sx = dir_px(D(9, 11), F, HY, 0)[0]
        for z, x, h, v, ph in P:
            z = z-cx
            if z < 3.2: continue
            ph_ = h/z*F; X = W/2+x/z*F; Y = HY+2.3/z*F; a, q = sp[v]; k = ph_/620
            x0, x1, y0, y1 = int(X-ph_/2)-3, int(X+ph_/2)+3, int(Y-ph_)-3, int(Y)+3
            if x1 < 0 or x0 >= W or ph_ < 3: continue
            X0, X1, Y0, Y1 = max(0, x0), min(W, x1), max(0, y0), min(H, y1)
            if X1 <= X0 or Y1 <= Y0: continue
            sh = math.sin(t*.9+ph)*.012*sway; M = np.float32([[k, -sh*k, X-ph_/2-X0+sh*ph_], [0, k, Y-ph_-Y0]]); fl = cv2.INTER_LINEAR; b = max(1, int(1/k)); src = cv2.blur(a, (b, b)) if b > 1 else a; rm = cv2.blur(q, (b, b)) if b > 1 else q
            A = cv2.warpAffine(src, M, (X1-X0, Y1-Y0), flags=fl)[..., None]; Q = cv2.warpAffine(rm, M, (X1-X0, Y1-Y0), flags=fl)[..., None]; fg = 1-math.exp(-z/330.); near = math.exp(-abs(X-sx)/700.)
            c = np.array([.010, .006, .009], np.float32)*(1-fg)+np.array([.62, .19, .09], np.float32)*fg+Q*np.array([2.1, .52, .17], np.float32)*(1-fg)*(.35+.9*near)
            img[Y0:Y1, X0:X1] = img[Y0:Y1, X0:X1]*(1-A)+c*A; tr[Y0:Y1, X0:X1] *= 1-A[..., 0]
    return g
def both(*g):
    def f(img, tr, s):
        for q in g: q(img, tr, s)
    return f
def grazers(img, tr, s):
    """A herd in silhouette on a ridge, under the neighbour world at full."""
    t = s["t"]; k = 2; im = Image.new("L", (W*k//2*2//1, H*k), 0); d = ImageDraw.Draw(im); xs = np.arange(0, W+8, 8); ridge = H*.80+18*np.sin(xs/310)+9*np.sin(xs/97+1)+3*np.sin(xs/31)
    d.polygon([(float(x*k), float(y*k)) for x, y in zip(xs, ridge)]+[(W*k, H*k), (0, H*k)], fill=255); yy = lambda x: float(np.interp(x, xs, ridge))
    for i, (x0, S_) in enumerate(((430, 1.), (640, .62), (905, 1.12), (1180, .9), (1390, .55))):
        x = x0+t*13*S_; y = yy(x)+3; L = 88*S_; q = t*2.1/S_+i*1.7
        for j in range(6):
            lx = x-L*.62+j*L*.25; sw = math.sin(q+j*2.1)*L*.10; lf = max(0, math.cos(q+j*2.1))*L*.05; hy_ = y-L*.62; d.line([(lx*k, hy_*k), ((lx+sw*.3+L*.03)*k, (y-L*.30)*k), ((lx+sw)*k, (yy(lx+sw)+2-lf)*k)], fill=255, width=int(L*.055*k), joint="curve")
        d.ellipse(((x-L*.78)*k, (y-L*.98)*k, (x+L*.74)*k, (y-L*.50)*k), fill=255)
        n0 = [(x+L*(.55+.75*a), y-L*(.74+.62*a-.10*math.sin(a*3.1)+.03*math.sin(q*.5)*a)) for a in np.linspace(0, 1, 14)]
        for a, b, w in zip(n0, n0[1:], np.linspace(.20, .085, 13)): d.line((a[0]*k, a[1]*k, b[0]*k, b[1]*k), fill=255, width=int(L*w*k)); d.ellipse(((b[0]-L*w/2)*k, (b[1]-L*w/2)*k, (b[0]+L*w/2)*k, (b[1]+L*w/2)*k), fill=255)
        hx, hy_ = n0[-1]; d.ellipse(((hx-L*.06)*k, (hy_-L*.075)*k, (hx+L*.23)*k, (hy_+L*.06)*k), fill=255)
        f = [(x-L*.60, y-L*.86)]+[(x+L*(-.60+1.05*a), y-L*(.90+.62*math.sin(math.pi*a)**.8*(1+.06*math.sin(a*22)))) for a in np.linspace(.03, .97, 26)]+[(x+L*.45, y-L*.86)]; d.polygon([(a*k, b*k) for a, b in f], fill=255)
    A = np.asarray(im.resize((W, H), Image.LANCZOS), np.float32)[..., None]/255; img[:] = img*(1-A)+np.array([.006, .003, .004], np.float32)*A
def o_grid(o, s=None):
    return o

def f_dim(k, inner=None):
    """A telescope view: dim the sky so the disc can be seen."""
    def fx(s):
        if inner: inner(s)
        s["S"][:9] *= k
        for z in s["suns"]: z[10] *= k; z[12] *= k
    return fx

def f_home(s):
    """Back on Earth, late in the day."""
    el = lerp(6.0, 3.6, s["u"]); s["suns"][0][:3] = D(5, el); s["suns"][0][4:7] = (24, 13, 5); s["suns"][0][7:10] = (1., .52, .22); s["S"][3:6] *= np.array([1.45, .86, .50]); s["S"][0:3] *= np.array([.85, .85, 1.05]); s["S"][6:9] *= np.array([1.5, .8, .4])
