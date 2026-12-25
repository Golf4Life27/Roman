"""The soundtrack: composed here for this film, note by note, against the voice timing.

No samples and no outside music. Held notes stay under 420 Hz on purpose, because
long high pure tones have drawn false music claims on the channel before."""
import math, sys, wave
from functools import lru_cache
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve
from .film import START, SPAN, DUR, TOTAL, WORK, LINES
SR = 48000; N = int((TOTAL+.5)*SR); R = np.random.default_rng(77)
VOICE = WORK.parent/"film"/"voice"
music = np.zeros((2, N), np.float32); wet = np.zeros((2, N), np.float32); fx = np.zeros((2, N), np.float32); fxwet = np.zeros((2, N), np.float32)
hz = lambda m: 440*2**((m-69)/12)
def put(bus, x, t, g=1., pan=0., send=0., wbus=None):
    i = int(t*SR); x = x[:max(0, N-i)]
    if i < 0 or not len(x): return
    l, r = math.cos((pan+1)*math.pi/4), math.sin((pan+1)*math.pi/4)
    for c, k in ((0, l), (1, r)):
        bus[c, i:i+len(x)] += x*g*k*1.414
        if send: (wbus if wbus is not None else wet)[c, i:i+len(x)] += x*g*k*send
def T(i, k=0.): return START[i]+k*DUR[i]
def E(i): return START[i]+SPAN[i]
def ar(n, a, r): e = np.ones(n, np.float32); a, r = max(1, int(a*SR)), max(1, int(r*SR)); a = min(a, n//2); r = min(r, n//2); e[:a] = np.sin(np.linspace(0, math.pi/2, a))**2; e[n-r:] *= np.cos(np.linspace(0, math.pi/2, r))**2; return e
def pad(m, t, d, g=.05, br=1.7, a=1.6, r=2.2, pan=0.):
    n = int((d+r)*SR); tt = np.arange(n)/SR; f = hz(m); o = np.zeros(n)
    for dt, p in ((-.0032, .1), (.0, 1.7), (.0037, 4.)):
        for h in range(1, 7):
            if f*h > 2600: break
            o += np.sin(2*math.pi*f*(1+dt)*h*tt+p*h)/h**br
    o *= .85+.15*np.sin(2*math.pi*.13*tt+m); put(music, (o/3*ar(n, a, r)).astype(np.float32), t, g, pan, .5)
def chord(ms, t, d, g=.05, **k):
    for q, m in enumerate(ms): pad(m, t, d, g, pan=(-.6, .5, -.2, .35, 0)[q % 5], **k)
@lru_cache(400)
def _pl(m, d, b):
    n = int(d*SR); tt = np.arange(n)/SR; f = hz(m); o = sum(np.sin(2*math.pi*f*h*(1+.0004*h*h)*tt)*np.exp(-tt*(2.2+h*1.7)/d*1.5)/h**b for h in range(1, 9) if f*h < 9000)
    o *= 1-np.exp(-tt*900); o[-800:] *= np.linspace(1, 0, 800); return o.astype(np.float32)
def pluck(m, t, g=.08, d=1.4, b=1.3, pan=0., send=.45): put(music, _pl(m, d, b), t, g, pan, send)
@lru_cache(100)
def _ps(m, d):
    n = int(d*SR); tt = np.arange(n)/SR; f = hz(m); o = sum(np.sin(2*math.pi*f*h*tt)/h*np.exp(-tt*(4+h*5)) for h in range(1, 10)); o *= (1-np.exp(-tt*500)); o[-600:] *= np.linspace(1, 0, 600); return np.tanh(o*1.2).astype(np.float32)
def pulse(m, t, g=.1, d=.34, pan=0.): put(music, _ps(m, d), t, g, pan, .08)
def sub(m, t, d, g=.12): n = int(d*SR); tt = np.arange(n)/SR; put(music, (np.tanh(1.4*np.sin(2*math.pi*hz(m)*tt))*ar(n, .08, .3)).astype(np.float32), t, g)
@lru_cache(8)
def _kick(lo): n = int(.55*SR); tt = np.arange(n)/SR; f = lo+95*np.exp(-tt*34); return (np.sin(2*math.pi*np.cumsum(f)/SR)*np.exp(-tt*7.5)).astype(np.float32)
def kick(t, g=.22, lo=46): put(music, _kick(lo), t, g, 0, .05)
def noise(d, lo, hi): n = int(d*SR); return sosfilt(butter(2, [lo, hi], "band", fs=SR, output="sos"), R.standard_normal(n)).astype(np.float32)
_HAT = [noise(.09, 5200, 11000)*np.exp(-np.arange(int(.09*SR))/SR*60).astype(np.float32) for _ in range(4)]
def hat(t, g=.05, pan=.2): put(music, _HAT[R.integers(4)], t, g, pan, .1)
def boom(t, g=.5, lo=34):                                           # big low hit at a scene change
    n = int(3.2*SR); tt = np.arange(n)/SR; f = lo+70*np.exp(-tt*9); o = np.sin(2*math.pi*np.cumsum(f)/SR)*np.exp(-tt*1.9)+noise(3.2, 60, 320)*np.exp(-tt*6)*.6; put(fx, o.astype(np.float32), t, g, 0, .35, fxwet)
def whoosh(t, d=1.1, g=.12, up=True):
    n = int(d*SR); u = np.linspace(0, 1, n); u = u if up else 1-u; a = noise(d, 200, 900)*(1-u)+noise(d, 900, 5200)*u*.8; put(fx, (a*u**2.2*np.minimum(1, (1-np.linspace(0, 1, n))*30)).astype(np.float32), t-d if up else t, g, 0, .3, fxwet)
def wind(t0, t1, g=.05, lo=150, hi=900, gust=.5):
    d = t1-t0; n = int(d*SR); e = np.interp(np.arange(n), np.linspace(0, n, max(3, int(d*.8))), 1-gust+gust*R.random(max(3, int(d*.8)))).astype(np.float32)
    for c, p in ((0, -.7), (1, .7)): put(fx, noise(d, lo, hi)*e*ar(n, 1.2, 1.2), t0, g, p, .15, fxwet)
def rumble(t0, t1, g=.12): n = int((t1-t0)*SR); put(fx, noise(t1-t0, 28, 95)*ar(n, 1., 1.), t0, g)
def glass(t0, t1, rate=9, g=.03):                                   # small shards
    for t in np.sort(R.uniform(t0, t1, int((t1-t0)*rate))):
        f = R.uniform(2400, 6800); n = int(.35*SR); tt = np.arange(n)/SR; put(fx, ((np.sin(2*math.pi*f*tt)+.5*np.sin(2*math.pi*f*1.52*tt))*np.exp(-tt*R.uniform(16, 40))).astype(np.float32), t, g*R.uniform(.3, 1), R.uniform(-.9, .9), .5, fxwet)
def bubble(t0, t1, rate=1.6, g=.10):                                # lava
    for t in R.uniform(t0, t1, int((t1-t0)*rate)):
        n = int(.4*SR); tt = np.arange(n)/SR; f = R.uniform(50, 90)*(1+1.1*tt/.4); put(fx, (np.sin(2*math.pi*np.cumsum(f)/SR)*np.sin(math.pi*tt/.4)**2).astype(np.float32), t, g*R.uniform(.3, 1), R.uniform(-.7, .7), .3, fxwet)
def groove(t0, t1, bpm, roots, bars=1, kg=.2, pg=.09, hg=.03, sixteen=False, ramp=None):
    b = 60/bpm; s = b/4 if sixteen else b/2; k = 0; t = t0
    while t < t1-.05:
        u = (t-t0)/(t1-t0); q = ramp(u) if ramp else 1.; beat = k/(4 if sixteen else 2); m = roots[int(beat//(4*bars)) % len(roots)]
        pulse(m+(12 if k % 8 in (3, 6) else 0), t, pg*q*(1.15 if k % (4 if sixteen else 2) == 0 else .8), .30)
        if kg and k % (4 if sixteen else 2) == 0 and int(beat) % 2 == 0: kick(t, kg*q)
        if hg and k % 2 == 1: hat(t, hg*q, .3 if k % 4 == 1 else -.3)
        k += 1; t = t0+k*s
def seq(t0, t1, chords, each, g=.045, **k):
    t = t0; q = 0
    while t < t1-.3: d = min(each, t1-t); chord(chords[q % len(chords)], t, d, g, **k); t += each; q += 1
def arp(t0, t1, chords, each, step, g=.06, d=1.6, b=1.5, hum=.3):
    t = t0; k = 0
    while t < t1-.2:
        c = chords[int((t-t0)//each) % len(chords)]; o = [0, 2, 1, 3, 2, 4, 1, 3][k % 8]; m = c[o % len(c)]+12*(1+o//len(c)); m -= 12*(m > 80); pluck(m, t+R.uniform(0, .012), g*(1 if k % 4 == 0 else .7)*(1-hum*R.random()), d, b, .5*math.sin(k*1.7)); k += 1; t = t0+k*step
Dm, Bb, F, Gm, Am, Eb, Bbm = [38, 50, 57, 62, 65], [34, 46, 58, 62, 65], [41, 53, 57, 60, 65], [43, 50, 58, 62, 67], [45, 52, 57, 60, 64], [39, 51, 58, 63, 67], [34, 46, 58, 61, 65]
G, D, Em, Bm, A = [43, 50, 59, 62, 67], [38, 50, 57, 62, 66], [40, 52, 59, 64, 67], [35, 47, 59, 62, 66], [45, 52, 57, 61, 64]
def compose():
    # hook: pushes from the first second
    rumble(0, 5.2, .10); boom(.02, .55); seq(0, E("h3"), [Dm, Bb], 4.9, .05); groove(4.9, E("h3"), 100, [38, 34], 1, .16, .085, .02)
    whoosh(START["h4"], 1.2, .16); boom(START["h4"], .45); q = SPAN["h4"]/7
    for k in range(7): t = START["h4"]+k*q; kick(t, .30); pulse([38, 38, 41, 41, 43, 45, 46][k]+12, t, .14); pulse([38, 38, 41, 41, 43, 45, 46][k]+12, t+q/2, .10); hat(t+q/2, .05); pluck([62, 65, 69, 72, 74, 69, 74][k], t, .10, 1.2)
    seq(START["h4"], E("h4"), [Dm], q*4, .045); chord(Bb, START["h5"], SPAN["h5"], .045); groove(START["h5"], E("h5"), 100, [34], 1, .12, .06, .02)
    whoosh(T("h6", .5), .7, .10); chord(Gm, START["h6"], SPAN["h6"], .04); arp(START["h6"], E("h6"), [Gm], 9, .3, .05); chord(F, START["h7"], 6.4, .04); chord(Bb, START["h7"]+6.4, SPAN["h7"]-6.8, .04); arp(START["h7"], E("h7")-.6, [F, Bb], 6.4, .6, .045)
    # 1 two suns: warm, open
    a, b = START["k1"], E("k8"); whoosh(a, 1.4, .13); boom(a, .40); seq(a, START["k7"], [Bb, F, Gm, Dm], 6.4, .05); arp(a+.4, START["k5"], [Bb, F, Gm, Dm], 6.4, .4, .06); groove(START["k3"], START["k5"], 75, [34, 41, 43, 38], 2, .14, .05, .015); arp(START["k5"], START["k7"], [Gm, Dm], 6.4, .2, .045, 1.1)
    seq(START["k7"], b, [Gm, Dm], 6.8, .045); wind(a, START["k7"], .035); wind(START["k7"], b, .10, 300, 1800); arp(START["k7"], b-.5, [Gm, Dm], 6.8, .85, .04, 2.4)
    # 2 lava: heavy and slow
    a, b = START["c1"], E("c9"); whoosh(a, 1.4, .18); boom(a, .75, 30); rumble(a, b, .15); bubble(a, b); seq(a, START["c7"], [Dm, Eb], 6.6, .05, br=1.4)
    t = a+3.3
    while t < START["c5"]: kick(t, .30, 40); kick(t+.45, .18, 40); t += 3.3
    boom(START["c3"], .5, 30); groove(START["c4"], START["c6"], 82, [38, 38, 39, 38], 1, .22, .10, .02); seq(START["c7"], b, [Bb, Gm, Dm], 6., .05); arp(START["c7"], b-.4, [Bb, Gm, Dm], 6., .24, .040, 1.8, 1.1); glass(T("c7", .3), E("c8"), 2.2, .012)
    # 3 blue: sweet, then it turns
    a, b = START["b1"], E("b8"); whoosh(a, 1.4, .12); boom(a, .28); seq(a, START["b4"], [D, Bm, G, A], 5.4, .05); arp(a, START["b4"], [D, Bm, G, A], 5.4, .45, .06, 2.2); wind(a, START["b4"], .035)
    boom(START["b4"], .6); wind(START["b4"]-1, START["b6"], .20, 250, 2600, .6); rumble(START["b4"], START["b6"], .12); groove(START["b4"], START["b6"], 132, [35, 35, 38, 34], 1, .24, .11, .035, ramp=lambda u: .6+.4*min(1, u*2)); seq(START["b4"], START["b6"], [Bm, Bb], 4.6, .045, br=1.4); glass(T("b4", .42), START["b6"]-.4, 16, .035)
    wind(START["b6"], b, .05); seq(START["b6"], b, [G, D, Bm, G], 6.4, .045); arp(START["b6"], b-.8, [G, D, Bm, G], 6.4, .64, .045, 2.)
    # 4 the charging sun: one long build
    a, b, pk = START["r1"], E("r12"), START["r7"]; whoosh(a, 1.4, .12); boom(a, .35); wind(a, pk, .05); L = pk-a
    seq(a, a+L*.5, [Dm], 7., .04); seq(a+L*.5, pk, [Dm, Bb, Gm, Eb], L*.125, .05, br=1.5)
    t, k = a+2., 0
    while t < pk-.15:                                               # the beat closes in like the planet does
        u = (t-a)/L; pulse(38+(12 if k % 4 == 3 else 0), t, .05+.11*u); 
        if k % 2 == 0: kick(t, .05+.27*u**1.3)
        if u > .4: hat(t, .02+.05*(u-.4), .3*(-1)**k)
        t += .95-.72*u; k += 1
    whoosh(pk, 6., .30); boom(pk, .9, 30); rumble(pk-9, START["r10"], .18); groove(pk, START["r10"], 128, [38, 34, 43, 39], 1, .26, .11, .035); seq(pk, START["r10"], [Dm, Bb, Gm, Eb], 3.75, .055, br=1.4); wind(pk, E("r10"), .16, 200, 2200, .6)
    boom(START["r10"], .5); groove(START["r10"], E("r10"), 128, [38, 38], 1, .22, .09, .03, ramp=lambda u: 1-.6*u); seq(START["r10"], b, [Dm, Bb, F, Gm], 5.4, .05); arp(START["r11"], b-1.5, [Bb, F, Gm, Dm], 5.4, .4, .05); wind(START["r11"], b, .05)
    # 5 no sun: almost nothing
    a, b = START["p1"], E("p8"); sub(26, a+.6, 12, .16); pad(50, a+.5, 13, .05); pad(57, a+3, 11, .04); rumble(a, b, .09)
    for t, m in ((a+2.6, 74), (a+6., 69), (a+9.4, 77), (a+13.1, 74), (a+15.5, 65)): pluck(m, t, .06, 3.2, 2.)
    boom(START["p3"], .45); seq(START["p3"], START["p7"], [Dm, Bbm], 7.2, .055, br=1.5); bubble(START["p3"], START["p7"], 1., .10); t = START["p4"]
    while t < START["p7"]: kick(t, .15, 38); kick(t+.32, .09, 38); t += 1.9
    arp(START["p6"], START["p7"], [Dm], 20, .62, .05, 2.6, 1.8); seq(START["p7"], b, [Bb, F, Dm], 5.6, .05); arp(START["p7"], b-.6, [Bb, F, Dm], 5.6, .28, .05); groove(START["p7"], START["p8"], 107, [34, 41, 38], 2, .15, .06, .02)
    # 6 the neighbours: wonder, then a walk through the garden
    a, b = START["t1"], E("t14"); whoosh(a, 1.4, .12); boom(a, .35); wind(a, b, .035); seq(a, START["t9"], [G, D, Em, Bm], 6., .05); arp(a+.3, START["t6"], [G, D, Em, Bm], 6., .375, .06); groove(START["t2"], START["t5"], 80, [43, 38, 40, 35], 2, .13, .05, .018); whoosh(T("t4", .5), 2., .10)
    arp(START["t6"], START["t9"], [G, D, Em, Bm], 6., .5, .05, 2.2); boom(START["t10"], .3); seq(START["t9"], b, [Em, G, D, Bm], 5.45, .05)
    c = [Em, G, D, Bm]; t = START["t10"]; k = 0
    while t < START["t14"]:                                         # wooden, off the beat
        q = c[int((t-START["t9"])//5.45) % 4]; pluck(q[[1, 3, 2, 4, 1, 2, 4, 3][k % 8]]+(12 if k % 3 == 0 else 0), t, .08 if k % 8 in (0, 3, 6) else .045, .5, .9, .6*math.sin(k)); 
        if k % 8 in (0, 5): kick(t, .15)
        if k % 4 == 2: hat(t, .025)
        k += 1; t = START["t10"]+k*.227
    arp(START["t14"], b-.6, [G, D], 5., .5, .05, 2.4)
    # 7 the closest one, the long pause, and home
    a = START["x1"]; whoosh(a, 1.4, .12); boom(a, .4); wind(a, START["x4"], .05); seq(a, START["x4"], [Em, Bm, G, Bm], 6., .05); groove(START["x2"], START["x3"], 88, [40, 35, 43, 35], 2, .16, .07, .02)
    t = T("x2", 0)+SPAN["x2"]*.44+SPAN["x2"]*.56*.42; whoosh(t, 1.6, .28); boom(t, .75, 32); arp(START["x3"], START["x4"], [Em], 9, .5, .04)
    wind(START["x4"], E("x10"), .07, 250, 1200); seq(START["x4"], START["x7"], [Em, G, D, Bm], 6.6, .045); arp(START["x5"], START["x7"], [G, D, Bm, Em], 6.6, .66, .05, 2.6)
    pad(47, START["x7"], DUR["x7"]+1.4, .035, r=3.); s = START["x9"]; whoosh(s, 2.4, .14); boom(s, .35); seq(s, E("x10"), [G, D, Em, Bm], 5.4, .06, a=.8)
    for k, (m, w) in enumerate(((67, .0), (66, .9), (62, 1.8), (69, 3.6), (67, 4.5), (64, 5.4), (62, 7.2), (59, 8.1), (62, 9.4))): pluck(m, s+w, .12, 3.2, 1.7); pluck(m-12, s+w, .05, 3., 2.)
    s, e = START["x11"], START["x12"]; groove(s, e, 104, [43, 38, 40, 35], 1, .20, .09, .03, ramp=lambda u: .5+.5*u); seq(s, e, [G, D, Em, Bm], 4.6, .05); arp(s, e, [G, D, Em, Bm], 4.6, .29, .05); boom(e, .45)
    seq(START["x12"], START["x13"], [G, D], 2.6, .055); groove(START["x12"], START["x13"], 104, [43, 38], 1, .18, .08, .03); arp(START["x12"], START["x13"], [G, D], 2.6, .29, .05); s = START["x13"]; boom(s, .3); chord(Em, s, 3.2, .05); chord(G, s+3.2, TOTAL-s-5.0, .06, r=2.2); arp(s, TOTAL-2.6, [Em, G], 3.2, .5, .055, 2.6)
def reverb(x, T60=2.8, seed=3, lo=180, hi=6000):
    r = np.random.default_rng(seed); n = int(T60*SR); e = np.exp(-6.9*np.arange(n)/n); so = butter(2, [lo, hi], "band", fs=SR, output="sos"); o = np.zeros_like(x)
    for c in (0, 1): ir = sosfilt(so, r.standard_normal(n))*e; ir[:int(.018*SR)] = 0; ir /= np.sqrt((ir**2).sum()); o[c] = fftconvolve(x[c], ir)[:x.shape[1]]
    return o
def voices():
    from scipy.signal import resample_poly
    v = np.zeros(N, np.float32); who = np.zeros(N, np.int8)
    for i, w, _, _ in LINES:
        f = wave.open(str(VOICE/f"{i}.wav")); x = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32)/32768; x = resample_poly(x, SR, f.getframerate()) if f.getframerate() != SR else x
        rms = np.sqrt((x[np.abs(x) > .02]**2).mean()); x = x*(.115/rms); k = int(START[i]*SR); v[k:k+len(x)] += x[:N-k].astype(np.float32)
    v = sosfilt(butter(2, 75, "high", fs=SR, output="sos"), v); b = sosfilt(butter(1, [2600, 6500], "band", fs=SR, output="sos"), v)*.18; v = v+b
    env = np.sqrt(sosfilt(butter(1, 18, fs=SR, output="sos"), v**2).clip(1e-9)); g = np.minimum(1, (np.maximum(env, 1e-4)/.12)**-.38*1.); g = np.minimum(g, 1.35); return (v*g*1.12).astype(np.float32)
def lim(x, c=.89):
    w = int(.004*SR); p = np.abs(x).max(0); from_ = np.lib.stride_tricks.sliding_window_view(np.pad(p, (w, w)), 2*w+1)[::1].max(1) if False else p
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    p = maximum_filter1d(p, 2*w+1); g = uniform_filter1d(np.minimum(1, c/np.maximum(p, 1e-6)), 2*w+1); return x*g
def main(out):
    from scipy.ndimage import uniform_filter1d, maximum_filter1d
    compose(); v = voices(); mu = music+reverb(wet)*.55; ef = fx+reverb(fxwet, 2.2, 9)*.4
    act = maximum_filter1d((np.abs(v[::480]) > .012).astype(np.float32), 45); act = np.interp(np.arange(N), np.arange(len(act))*480, uniform_filter1d(act, 40)).astype(np.float32)
    print("music rms", np.sqrt((mu**2).mean()), "fx", np.sqrt((ef**2).mean()), "voice", np.sqrt((v**2).mean()))
    m = mu*.62*(1-.44*act)+ef*.62*(1-.45*act)
    k = np.ones(N, np.float32)                                      # no line is ever fought by a storm or a drum
    for i in START:
        a, b = int(START[i]*SR), int((START[i]+DUR[i])*SR); q = max(np.sqrt((m[:, c:c+SR//2]**2).mean()) for c in range(a, max(a+1, b-SR//2), SR//4)) if b-a > SR//2 else .02
        k[a:b] = min(1., .040/max(q, 1e-6))
    m = m*uniform_filter1d(k, int(.30*SR)); room = reverb(np.stack([v, v])*.5, .5, 21, 250, 5000)*.05
    x = lim(np.tanh((m+v+room)*1.52*.8)/.8); f = int(.9*SR); x[:, -f:] *= np.linspace(1, 0, f)
    for name, y in ((out, x), (str(out).replace(".wav", "_music.wav"), m)):
        w = wave.open(str(name), "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(y.T, -1, 1)*32767).astype("<i2").tobytes()); w.close()
if __name__ == "__main__": main(sys.argv[1])
