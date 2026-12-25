"""The edit: which shot covers which line, with what on top."""
from .plan import *
LINE = {i: (v, x, p) for i, v, x, p in LINES}
def V(shot, *ov, w=1., fin=0., fout=0., x=0.): return dict(shot=shot, ov=ov, w=w, fin=fin, fout=fout, x=x)
def at(lay, a, b=None, fi=.35, fo=.35): return ("lay", lay, a, b, fi, fo)
MEAS, IMAG = badge("MEASURED"), badge("IMAGINED")
def mb(i, a=0., b=None): return at(MEAS, T(i)+a, (b or T(i, 1)+.25))
def ib(i, a=0., b=None): return at(IMAG, T(i)+a, (b or T(i, 1)+.25))
def card(n, name, sub, i): return at(title_card(n, name, sub), T(i)+.25, T(i)+min(SPAN[i]-.3, 6.2), .5, .4)
OUR = at(note(P1), 0, 1e9)
G = lambda i: START[i]
KC, KD = (255, 178, 92), (255, 84, 50)
MK = meter(.92, "0.9× and 0.3×", KC, KD, .33); MC = meter(62, "62× as wide", (255, 206, 128)); MB_ = meter(25, "25× as wide", (255, 170, 84)); MT = meter(4.1, "4× as wide", (255, 104, 56)); MX = meter(3.2, "3× as wide", (255, 92, 50))
def sevens(tt):                                                     # quick look at each sky
    a = dict(person=(2.2, 12.))
    return [world("K", 1500, 640, 0, (3, 0, 12), **a), world("C", (900, 960), 720, 0, **a), world("B", 1300, 640, 0, (6, 0, 20), **a), world("R", 1300, 660, fx=f_grow(.35), **a), world("P", 1300, 660, 0, (4, 0, 12), stars=star("P", RP, 1.3), **a), world("T", 1500, 660, fx=f_tplanets(T_disc(-13, 12.)), **a), world("X", 1500, 640, **a)]
S7 = sevens(0)
num = lambda k: labels((960, 200, str(k), 170, WHITE, "mm"))
def two_views(a, b, q):
    """One shot number, two camera places, with a hard cut at share q."""
    def view(u, t, dur, n): return a(u/q, t, dur*q, n) if u < q else b((u-q)/(1-q), t-dur*q, dur*(1-q), n)
    return view
PLAN = [
 (["h1"], [V(world("C", (880, 1000), (820, 800), person=(2.0, 11.), fx=None), OUR, fin=.25)]),
 (["h2"], [V(world("P", 1150, (760, 720), 0, (6, 0, 26), person=(-1.6, 11.), stars=star("P", RP, 1.5)), at(note("Our drawing"), 0, 1e9))]),
 (["h3"], [V(world("X", (1500, 1750), 650, (4, -1), person=(1.8, 11.)), OUR, w=4.3), V(world("Xn", 1050, (900, 850), 0, person=(-2.2, 14.), stars=star("X", CR, 1.5)), at(note("Our drawing. Real star positions."), 0, 1e9), w=6.6)]),
 (["h4"], [V(S7[k], at(num(k+1), 0, 1e9, .08, .08), w=1.) for k in range(7)]),
 (["h5"], [V(world("T", (1500, 1650), 640, (-2, 1), person=(2.2, 11.), fx=f_tplanets(T_disc(-13, 13))), at(MEAS, T("h5", .33), T("h5", .62)), at(IMAG, T("h5", .66), T("h5", 1.1)))]),
 (["h6"], [V(world("K", 1300, (700, 760), 0, (10, 0, 30), person=None, floor=False), w=.52), V(world("K", 1300, 690, 0, (4, 0, 14), person=None, fx=f_glass), w=.24), V(world("K", 1300, 690, 0, (4, 0, 14), person=(1.8, 10.5)), w=.24)]),
 (["h7"], [V(world("E", (1400, 1600), 660, 0, person=(-2.6, 11.)), w=.22), V("finger", w=.50), V(world("E", (6500, 7200), 1500, 5, floor=False, person=None, fx=f_dim(.45)), at(labels((960, 260, "Remember this size", 60, WHITE, "mm")), 0, 1e9), w=.30, fout=.35)]),
 (["k1"], [V(world("K", (1500, 1700), (560, 640), 0, (6, 0, 22), person=(2.4, 12.), ease=True), card(1, "Kepler-16b", "More than 200 light-years away", "k1"), OUR, fin=.4)]),
 (["k2"], [V(world("K", (3600, 4000), (900, 930), -2.5, (4, 0, 10), floor=False, person=None, fx=f_dim(.55, f_tele("K", [(4.4, 2.1, .85), (2.4, .42, .11)]))), at(labels((1408, 690, "0.9× our sun", 40, SOFT, "mm"), (506, 545, "0.3×", 40, SOFT, "mm")), T("k2", .3), 1e9), w=.62), V(world("K", 1500, 640, (0, 1), (5, 0, 14), person=(-2.2, 11.5)), at(MK, 0, 1e9), w=.38)]),
 (["k3"], [V(d_k16, w=.36), V(world("K", 2100, 700, 0, (3, 0, 8), person=(1.6, 13.), fx=f_k_set(.6)), w=.23), V(world("K", 2100, 700, 0, (3, 0, 8), person=(-1.6, 13.), fx=f_k_set(4.2), seed=2), w=.41)]),
 (["k4"], [V(world("K", (1600, 1500), (760, 800), 3, (6, 0, 14), person=(-1.8, 11.), seed=2, fx=lambda s: f_k_set(4.2)(dict(s, u=.93)) or s.update()), mb("k4"), w=1.)]),
 (["k5"], [V(world("K", 1150, (560, 40), 0, person=(1.2, 9.), eye=(2.4, 4.2), fx=f_two, ease=True), OUR, w=1.)]),
 (["k6"], [V(world("K", 9500, 2900, 4, floor=False, person=None, fx=f_dim(.35, f_k_ecl)), at(note("Zoomed in"), 0, 1e9), w=.52), V(world("K", 1150, 20, 0, person=(1.2, 9.), eye=4.2, fx=f_fold), w=.48)]),
 (["k7"], [V(world("K", (1300, 1200), (660, 700), (-3, 0), (8, 0, 20), person=(2.4, 13.), seed=3), at(big("−100° to −150°F", "around the cloud tops"), T("k7", .24), T("k7", .82)))]),
 (["k8"], [V(world("K", (1700, 2300), (640, 720), 1, (2, 0, 6), person=(1.4, 15.), seed=3), fout=.4)]),
 (["c1"], [V(world("C", (1300, 1200), (520, 560), (-24, -14), (2, 0, 9), floor=False, person=None, rise=20), card(2, "55 Cancri e", "41 light-years away", "c1"), fin=.4)]),
 (["c2"], [V(world("C", 900, 430, (6, 10), (5, 0, 14), floor=False, person=None, rise=46))]),
 (["c3"], [V(world("C", (1000, 900), (420, 880), 0, person=(2.0, 11.), ease=True), at(MC, T("c3", .25), 1e9), OUR, w=.62), V(world("C", 1500, 1180, (-2, 2), floor=False, person=None), at(note("Three fists wide at arm's length"), 0, 1e9), w=.38)]),
 (["c4"], [V(pic("PIA22069", NJ, (.42, .5, 1.02), (.55, .5, 1.12)), at(big("1 year = 18 hours", "a bit less, in fact", 130, 110, 100), T("c4", .04), 1e9), w=.30), V(world("C", 1000, 860, 0, (0, 0, 2), person=(-2.4, 10.)), OUR, w=.40), V(world("C", (1100, 1250), 900, (-5, -2), person=(2.4, 14.), seed=2), w=.30)]),
 (["c5"], [V(pic("GSFC_20171208_Archive_e000079", "Webb's mirror. Photo: NASA", (.5, .5, 1.02), (.5, .46, 1.14)), mb("c5"), w=.40), V(pic("PIA20068", NJ, (.60, .5, 1.1), (.52, .5, 1.18), .55), mb("c5"), d_bars, w=.60)]),
 (["c6"], [V(world("C", (1200, 1100), (700, 640), (8, 4), (3, 0, 8), floor=False, person=None, rise=30, seed=2), w=.5), V(world("C", 950, 800, 0, person=(1.6, 9.5)), w=.5)]),
 (["c7"], [V(world("Cn", (1200, 1300), (700, 760), (4, 0), person=(-2., 11.)), at(IMAG, T("c7", .30), 1e9), w=.5), V(world("Cn", 1050, (980, 1040), 0, floor=False, person=None, fx=lambda s: s.update(front=f_glints)), at(IMAG, 0, 1e9), w=.5)]),
 (["c8"], [V(world("Cn", 1050, 820, 4, person=(2.2, 12.), fx=lambda s: s.update(mid=f_glints), seed=2), ib("c8"))]),
 (["c9"], [V(world("Cn", (1300, 1150), (760, 700), 0, person=(1.6, 12.), fx=lambda s: s.update(mid=f_glints)), fout=.4)]),
 (["b1"], [V(two_views(world("B", (1500, 1350), (520, 660), 0, (6, 0, 26), person=(2.4, 12.), ease=True), world("B", (1150, 1300), (600, 640), -6, (6, 0, 22), person=(2.2, 9.5), seed=3), .40), at(title_card(3, "HD 189733 b", "About 64 light-years away"), T("b1", .45), 1e9, .5, .3), OUR, fin=.4)]),
 (["b2"], [V(pic("GSFC_20171208_Archive_e001427", "Illustration: NASA, ESA, M. Kornmesser", (.5, .5, 1.0), (.5, .5, 1.12)), mb("b2"), w=.52), V(pic("s31-76-034", "Hubble. Photo: NASA", (.55, .42, 1.0), (.45, .46, 1.1)), mb("b2"), w=.48)]),
 (["b3"], [V(world("B", 1100, (300, 240), (-4, 2), (10, 0, 40), floor=False, person=None), w=.42), V(world("B", (1900, 2100), 560, -14, (16, 0, 30), floor=False, person=None, seed=2), w=.58)]),
 (["b4"], [V(world("B", 1250, 640, 0, (70, 0, 20), person=(2., 11.), shake=3., seed=2), at(big("5,000 mph", "winds"), T("b4", .12), 1e9), w=.32), V(world("B", 1350, 640, 0, (120, 0, 10), person=(1.8, 10.), shake=5., fx=lambda s: s.update(front=f_rain)), at(IMAG, T("b4", .42), 1e9), w=.36), V(world("B", 1900, 720, 4, (160, 0, 10), person=(1.2, 10.), shake=7., fx=lambda s: s.update(front=f_rain)), at(IMAG, 0, 1e9), w=.32)]),
 (["b5"], [V(world("B", 1100, 600, 0, (90, 0, 10), person=(-2., 11.), shake=3., fx=lambda s: s.update(front=f_rain) if s["t"] > .45*s["dur"] else None), at(MEAS, T("b5"), T("b5", .42), .2, .12), at(IMAG, T("b5", .46), T("b5", 1.1), .12, .3))]),
 (["b6"], [V(world("B", (1500, 1650), 700, 2, (5, 0, 16), person=(1.8, 11.5)), at(MB_, T("b6", .1), 1e9), OUR, w=.36), V(world("B", (1300, 1500), (620, 660), -6, (6, 0, 14), person=(-1., 7.5), seed=3), at(big("Hydrogen sulfide", "the rotten egg smell, found in Webb's data", 130, 150, 110), T("b6", .52), 1e9), w=.64)]),
 (["b7", "b8"], [V(world("B", (1500, 1200), (640, 700), 0, (4, 0, 14), person=(1.6, 13.), seed=2), fout=.4)]),
 (["r1", "r2"], [V(two_views(world("R", 1500, (560, 690), 0, (3, 0, 9), person=(2.2, 12.), ease=True, fx=f_grow(55.7)), world("R", (2100, 1900), 690, (-3, 1), (2, 0, 6), person=(-1.6, 14.), fx=f_grow(55.7), seed=2), .52), card(4, "HD 80606 b", "About 200 light-years away", "r1"), OUR, fin=.4)]),
 (["r3", "r4", "r5", "r6"], [V(world("R", (1500, 1320), 690, 0, (3, 0, 9), person=(2.2, 12.), fx=f_grow(lambda s: r_days(s["T"])), seed=1), o_grow)]),
 (["r7"], [V(world("R", (1320, 1250), (690, 720), 0, (3, 0, 9), person=(2.2, 12.), fx=f_grow(0.)), o_grow, w=.5), V(world("R", 1250, 800, (-3, 1), (6, 0, 16), person=(-1.8, 11.5), fx=f_grow(0.02), seed=2), at(big("800×", "the light of two months ago"), 0, 1e9), w=.5)]),
 (["r8"], [V(pic("PIA20913", "Spitzer. "+NJ, (.45, .5, 1.02), (.55, .5, 1.12)), mb("r8"), w=.42), V(pic("PIA20066", "Simulation: NASA/JPL-Caltech/MIT/Principia College", (.5, .5, 1.0), (.5, .5, 1.25), .8), mb("r8"), at(big("980°F → 2,240°F", "in six hours", 130, 820, 110), T("r8", .55), 1e9), w=.58)]),
 (["r9"], [V(pic("GSFC_20171208_Archive_e000079", "Webb's mirror. Photo: NASA", (.62, .4, 1.5), (.5, .42, 1.3)), mb("r9"), at(big("+1,100°F", "Webb, shared in June 2026", 130, 800, 130), T("r9", .45), 1e9))]),
 (["r10", "r11"], [V(world("R", 1200, 680, (0, 5), (110, 0, 20), person=(2., 11.), shake=5., fx=f_grow(-.10), seed=2), at(big("11,000 mph", "storms, in computer models", 130, 170, 104), T("r10", .18), 1e9), w=.40), V(world("R", (1250, 1500), (690, 660), 0, (3, 0, 9), person=(-2.2, 12.), fx=f_grow(lambda s: -55.*ez(s["u"]*1.1)**2.2-.1)), w=.60)]),
 (["r12"], [V(world("R", (1500, 1800), 660, 0, (3, 0, 9), person=(1.8, 12.), fx=f_grow(-55.7), seed=3), at(labels((960, 210, "SUBSCRIBE", 92, WHITE, "mm"), (960, 292, "something real from space, every day", 38, SOFT, "mm")), T("r12", .32), T("r12", .66)), fout=1.3)]),
 (["p1"], [V(world("P", (1100, 1200), (860, 780), (4, -2), (4, 0, 20), person=(1.8, 12.), stars=star("P", RP, 1.5)), card(5, "PSO J318.5−22", "About 75 light-years away. No sun.", "p1"), fin=1.2)]),
 (["p2"], [V("rogue", w=.55), V(world("P", 1400, 700, (-20, -16), (8, 0, 30), person=(-1.4, 12.), stars=star("P", RP, 1.5)), w=.45)]),
 (["p3"], [V(world("P", 1100, (1010, 220), 0, (4, 0, 22), person=(1.6, 11.), eye=(2.3, 3.6), stars=star("P", RP, 1.5), ease=True))]),
 (["p4"], [V(world("P", (1000, 900), 170, (0, 6), (10, 0, 46), floor=False, person=None), at(big("20 million years old", "a newborn, for a planet", 130, 110, 104), T("p4", .02), T("p4", .5)), w=.55), V(world("P", 1500, (420, 330), -10, (10, 0, 40), floor=False, person=None, seed=2), at(big("Over 1,400°F", "hot enough to glow", 130, 110, 120), T("p4", .72), 1e9), w=.45)]),
 (["p5"], [V(world("P", 1200, (520, 480), (10, 4), (8, 0, 30), person=(2., 12.), stars=star("P", RP, 1.5), seed=3), at(MEAS, T("p5"), T("p5", .52)), at(IMAG, T("p5", .56), T("p5", 1.1)))]),
 (["p6"], [V(world("P", 1050, (560, 1060), 0, (4, 0, 16), person=(-1.8, 12.), stars=star("P", RP, 1.7), ease=True))]),
 (["p7"], [V("many", w=.50), V(pic("KSC-20260821-PH-SER01_0006", "Roman before launch. Photo: NASA/Sydney Rohde", (.5, .55, 1.0), (.5, .45, 1.12)), w=.22), V(pic("KSC-20260830-PH-SER01_0002", "Roman launches, Aug 30, 2026. Photo: NASA/Sydney Rohde", (.5, .60, 1.0), (.5, .52, 1.10)), w=.28)]),
 (["p8"], [V(world("P", (1400, 1050), (760, 860), 2, (4, 0, 14), person=(1.4, 12.), stars=star("P", RP, 1.6), seed=2), fout=.5)]),
 (["t1"], [V(world("T", (1300, 1450), (560, 660), 0, (0, 0, 1.2), person=(2.2, 12.), ease=True), card(6, "TRAPPIST-1e", "40 light-years away", "t1"), OUR, w=.36, fin=.4), V(d_trap, w=.64)]),
 (["t2"], [V(world("T", (1500, 1700), 660, 1, person=(-2., 11.), seed=1), at(MT, T("t2", .1), 1e9), OUR, w=.55), V(world("T", 2600, 820, 6, floor=False, person=None, seed=2), w=.45)]),
 (["t3"], [V(world("T", 2300, 760, -13, floor=False, person=None, fx=f_trise, seed=1))]),
 (["t4"], [V(world("T", (2300, 9000), (760, 2470), (-13, -12), floor=False, person=None, fx=f_tplanets(T_disc(-12, 12.5)), ease=True, seed=1), at(note("Zoomed in"), T("t4", .2), 1e9), at(labels((1180, 520, "Next planet out, seen from here", 38, SOFT, "lm"), (1180, 570, "a little wider than our moon looks", 38, SOFT, "lm")), T("t4", .52), 1e9))]),
 (["t5"], [V(pic("PIA21423", "The view from the planet next door, 1f. "+NJ, (.5, .55, 1.0), (.42, .42, 1.25)), at(MEAS, T("t5"), T("t5", .28)))]),
 (["t6"], [V(world("T", 12500, 3197, 0, floor=False, person=None, fx=f_dim(.55, f_transit)), at(note("Zoomed in"), 0, 1e9))]),
 (["t7"], [V(world("T", (1500, 1650), 640, -4, person=(1.2, 10.), seed=3, fx=f_tplanets(T_disc(-13, 14))))]),
 (["t8"], [V(pic("GSFC_20171208_Archive_e000079", "Webb's mirror. Photo: NASA", (.4, .5, 1.25), (.5, .5, 1.1)), w=.42), V(pic("PIA22097", NJ, (.5, .5, 1.02), (.55, .5, 1.2), .75), at(big("50 / 50", "Is there air? The researchers' odds in 2025", 130, 800, 140), T("t8", .44), 1e9), w=.58)]),
 (["t9"], [V(world("T", (1650, 1500), 640, 0, person=(1.6, 11.), seed=1))]),
 (["t10", "t11"], [V(world("T", (1250, 1350), (600, 640), 0, person=(1.6, 11.), foff=(0., 60.), frad=400., fx=lambda s: s.update(mid=field(160, 5, 14, 300, lambda x, z: abs(x-1.4) > 2.2 or z > 16))), at(IMAG, T("t10"), 1e9), w=.42), V(world("T", 1500, 640, 0, person=None, foff=(0., 60.), frad=400., fx=lambda s: s.update(mid=field(420, 2, 6), walk=1.1)), at(IMAG, 0, 1e9, 0.01), w=.58)]),
 (["t12"], [V(world("T", 1250, 660, 0, person=(.9, 11.), foff=(0., 60.), frad=400., seed=2, fx=lambda s: s.update(mid=field(520, 8, 5.5, 260, lambda x, z: abs(x-.9) > 1.5 or z > 13), walk=.0)), at(IMAG, 0, 1e9, .01), w=.5), V(world("T", (2100, 2300), 700, 5, person=None, foff=(0., 60.), frad=400., seed=1, fx=lambda s: s.update(mid=field(600, 11, 9, 320, hmin=2.4, hmax=7.), walk=.8)), at(IMAG, 0, 1e9, .01), w=.5)]),
 (["t13"], [V(world("T", 6200, 1650, -40, floor=False, person=None, seed=2, fx=lambda s: (s.update(front=grazers), f_tplanets(T_disc(-40, lerp(10.3, 11.2, s["u"])))(s), s["S"].__setitem__(slice(0, 9), s["S"][:9]*np.tile([.42, .40, .50], 3)))), at(IMAG, 0, 1e9, .01), w=.62), V(world("T", 1250, 640, -14, person=None, foff=(0., 60.), frad=400., seed=1, fx=lambda s: (s.update(mid=field(300, 14, 8)), f_tplanets(T_disc(-12, 14))(s))), at(IMAG, 0, 1e9, .01), at(big("Every 18 days", "the neighbor is full", 130, 170, 100), T("t13", .55), 1e9), w=.38)]),
 (["t14"], [V(world("T", (1700, 2100), (680, 740), 6, person=(1.9, 13.), seed=1), fout=.5)]),
 (["x1"], [V(world("X", (1350, 1500), (560, 660), -3, person=(2.2, 12.), ease=True), card(7, "Proxima b", "4.2 light-years away. The closest one.", "x1"), OUR, w=.45, fin=.4), V(d_near, w=.55)]),
 (["x2"], [V(world("X", (1600, 1750), 660, -5, person=(-3.0, 11.5)), at(MX, T("x2", .08), T("x2", .40)), OUR, w=.44), V(world("X", 1700, 680, -8, person=(1.6, 12.), fx=f_flare), at(big("~70× brighter", "one flare, March 2016", 130, 170, 110), T("x2", .66), 1e9), w=.56)]),
 (["x3"], [V(pic("PIA21473", "Illustration: NASA/ESA/STScI/G. Bacon", (.5, .45, 1.02), (.52, .5, 1.15)), mb("x3", 0, T("x3", .5)))]),
 (["x4"], [V(world("X", 1400, 660, (-8, -40), person=(-1., 12.), ease=True, exp=(1., .8)), w=.55, fout=.6), V(world("Xn", 1100, (800, 850), (-30, -8), person=(2., 14.), stars=star("X", RX, 1.5), ease=True), w=.45, fin=.6)]),
 (["x5"], [V(world("Xn", (1100, 1230), 850, -4, person=(1.9, 14.), stars=star("X", AR, 1.6)), o_alpha, at(note("Our drawing. Real star positions."), 0, 1e9))]),
 (["x6"], [V(world("Xn", (1100, 1230), 850, 4, person=(-3.4, 14.), stars=star("X", CR, 1.7)), o_cas(lambda s: env(s["t"], T("x6", .36)-s["t0"], 99)), at(labels((960, 90, "Cassiopeia", 50, SOFT, "mm")), T("x6", .36), 1e9))]),
 (["x7", "x8"], [V(world("Xn", (1230, 1560), (850, 930), 4, person=(-3.4, 14.), stars=star("X", CR, 1.8)), o_cas(lambda s: 1-ez((s["t"]-5.6)/.8)))]),
 (["x9", "x10"], [V(world("Xn", (1560, 1200), (930, 850), 4, person=(-3.4, 14.), stars=star("X", CR, 1.8), ease=True), o_cas(lines=False, ring_=lambda s: (lerp(90, 34, ez(s["t"]/.8)), ez(s["t"]/.5), "Our sun")))]),
 (["x11"], [V(S7[k], at(num(k+1), 0, 1e9, .1, .1), w=[1.0, 1.6, 1.45, 1.5, 1.35, 1.35, 1.35, 2.][k]) for k in range(1)] and [V(world("Xn", 1150, 850, 4, person=(-3.4, 14.), stars=star("X", CR, 1.7)), w=1.25)]+[V(S7[k], w=q) for k, q in enumerate([1.45, 1.75, 1.4, 1.85, 1.55, 1.9])]+[V(world("Xn", (1100, 1230), 850, 4, person=(-3.4, 14.), stars=star("X", CR, 1.8)), w=1.7)]),
 (["x12"], [V("grid")]),
 (["x13"], [V(world("E", (2200, 1700), (760, 680), 3, person=(-1.8, 11.), exp=(1., .92), fx=f_home), w=1., fin=.3, fout=2.6)]),
]
# ---- special shots ----
def s_finger(u, t, dur, n):
    base = world("E", (2600, 5200), (820, 1130), 5, floor=False, person=None, ease=True, fx=f_dim(.55)); o = base(min(1, u*1.7), t, dur, n); k = min(1, u*1.7); F = math.exp(lerp(math.log(2600), math.log(5200), ez(k))); HY = lerp(820, 1130, ez(k)); x, y = dir_px(D(5, 8), F, HY, rad(5)); r = math.tan(rad(SUN/2))*F
    a = ez((u-.40)/.16)*(1-ez((u-.80)/.12))
    if a > 0:
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); w = r*2.05; top = lerp(H+40, y-w*1.25, a); d.rounded_rectangle((x-w, top, x+w, H+400), w, fill=(70, 46, 38, 255)); d.rounded_rectangle((x-w*.62, top+w*.30, x+w*.62, top+w*2.1), w*.55, fill=(104, 72, 62, 255)); d.arc((x-w, top, x+w, top+2*w), 180, 360, fill=(255, 214, 160, 255), width=4)
        o = blend(o, np.asarray(im.filter(ImageFilter.GaussianBlur(2)), np.float32)); 
    return blend(o, labels((int(x)+int(r*2.6)+60, int(y)-10, "Our sun: half a degree wide", 44, WHITE, "lm")), env(u, .05, .42, .05, .05))
def s_rogue(u, t, dur, n):
    S = np.zeros(17); S[9] = S[10] = .2; S[12] = 1; S[14:17] = 1; img = np.zeros((H, W, 3), np.float32); tr = np.ones((H, W), np.float32); dep = tr.copy(); h = np.zeros((8, 8), np.float32)
    ds = np.array([[*D(lerp(6, 3, u), 0), rad(7.8), .50, .066, .016, -.2, .1, .97, .75, .55, .13+t*.004, 2.2, 0]]); w = load_("P")
    full_sky(W, H, 1900., S, NOSUN, ds, NOCLOUD, w.tex, img, tr); draw_stars(img, tr, "P", orient(GC, -20, 8, 40), 1900., 540., 0., 1.6)
    return blend(post(img, grain=.006, bloom=.16, seed=n).astype(np.float32), big("8 Jupiters", "of mass, and no star", 130, 130, 120), env(t, 1.6, 99))
_mm = None
def s_many(u, t, dur, n):
    o = bg(21); r = np.random.default_rng(12); k = ez((t-.6)/3.2)*400; ball(o, 960, 540, 34, (255, 226, 160), 5)
    for q in range(20):
        a = q*2.399963; R = 130+72*math.sqrt(q)+r.uniform(-14, 14); x, y = 960+R*1.55*math.cos(a+t*.02), 560+R*math.sin(a+t*.02)*.92; s = ez((t-.5-q*.10)/.35)
        if s > 0: c = r.uniform(.6, 1.); ball(o, x, y, r.uniform(9, 19)*s, (150*c, 52*c, 40*c), 2.2)
    return blend(o, big("20 to 1", "lonely planets for every star, one team's estimate", 110, 90, 120), env(t, .8, 99))
_g = {}
def s_grid(u, t, dur, n):
    o = np.zeros((H, W, 3), np.float32)+np.array([9, 11, 17], np.float32); cw, ch, g = 440, 248, 24; names = ["Two suns", "The giant sun", "The blue lie", "The charging sun", "No sun", "The neighbors", "The one with us in it"]
    shots = S7[:6]+[world("Xn", 1150, 850, 4, person=(-3.4, 14.), stars=star("X", CR, 1.8))]; im, d = layer()
    for k in range(7):
        if k not in _g: _g[k] = cv2.resize(shots[k](.5, 1.2, 3., k), (cw, ch), interpolation=cv2.INTER_AREA)
        row, col = (0, k) if k < 4 else (1, k-4); n_ = 4 if row == 0 else 3; x = int((W-(n_*cw+(n_-1)*g))/2+col*(cw+g)); y = 190+row*(ch+110); a = ez((t-.12*k)/.4)
        o[y:y+ch, x:x+cw] = o[y:y+ch, x:x+cw]*(1-a)+_g[k]*a
        d.text((x+16, y+8), str(k+1), font=font(74, "Bold"), fill=WHITE+(int(255*a),)); d.text((x+cw/2, y+ch+36), names[k], font=font(31, "SemiBold"), fill=SOFT+(int(255*a),), anchor="mm")
    d.text((960, 100), "Which sky would you stay for?", font=font(66, "Bold"), fill=WHITE, anchor="mm"); d.text((960, 985), "Number in the comments", font=font(40, "Medium"), fill=SOFT, anchor="mm")
    return blend(o, np.asarray(shadowed(im, 6, .7), np.float32))
SPECIAL = {"finger": s_finger, "rogue": s_rogue, "many": s_many, "grid": s_grid}

SHOTS = []
for ids, shots in PLAN:
    a = 0. if ids[0] == "h1" else START[ids[0]]; b = START[ids[-1]]+SPAN[ids[-1]]; tot = sum(s["w"] for s in shots)
    for s in shots: e = a+(b-(0. if ids[0] == "h1" else START[ids[0]]))*s["w"]/tot; SHOTS.append(dict(s, t0=a, t1=e, line=ids[0])); a = e
for s, q in zip(SHOTS, SHOTS[1:]+[None]):
    s["f0"] = round(s["t0"]*FPS); s["f1"] = round(s["t1"]*FPS)
assert all(a["f1"] == b["f0"] for a, b in zip(SHOTS, SHOTS[1:])), "gap between shots"
def frame(k, n):
    s = SHOTS[k]; tt = n/FPS; t = tt-s["t0"]; dur = s["t1"]-s["t0"]; u = min(1., max(0., t/dur)); info = dict(t=t, u=u, dur=dur, t0=s["t0"], T=tt); sh = s["shot"]; sh = SPECIAL[sh] if isinstance(sh, str) else sh
    holder = {}
    if getattr(sh, "__closure__", None) and sh.__qualname__.startswith("world"):
        o = sh(u, t, dur, n, holder, tt)
    else: o = sh(u, t, dur, n)
    info.update({q: holder[q] for q in ("F", "HY", "Y", "days", "deg") if q in holder})
    for v in s["ov"]:
        if callable(v): o = v(o, info)
        else: _, lay, a, b, fi, fo = v; a = max(a, s["t0"]) if a else s["t0"]; b = min(b or 1e9, s["t1"]); o = blend(o, lay, env(tt+1e-4, a-1e-3, b+.02, fi, fo))
    f = 1.
    if s["fin"]: f = min(f, ez((t+.02)/s["fin"]))
    if s["fout"]: f = min(f, ez((s["t1"]-tt)/s["fout"]))
    return np.clip(o*f, 0, 255).astype(np.uint8)
def render_shot(k):
    s = SHOTS[k]; p = WORK/"shots"/f"{k:03d}.mp4"; p.parent.mkdir(exist_ok=True, parents=True); q = p.with_suffix(".tmp.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "13", "-pix_fmt", "yuv420p", "-threads", "1", str(q)], stdin=subprocess.PIPE)
    for n in range(s["f0"], s["f1"]): ff.stdin.write(frame(k, n).tobytes())
    ff.stdin.close(); assert ff.wait() == 0; q.rename(p); return k
if __name__ == "__main__":
    if sys.argv[1] == "list":
        for k, s in enumerate(SHOTS): print(k, s["line"], round(s["t0"], 2), round(s["t1"]-s["t0"], 2))
        print(len(SHOTS), TOTAL/60)
    elif sys.argv[1] == "still":                      # one mid frame of each shot named
        for a in sys.argv[2:]:
            k, _, u = a.partition("@"); k = int(k); s = SHOTS[k]; n = int(lerp(s["f0"], s["f1"]-1, float(u or .6))); (WORK/"st").mkdir(parents=True, exist_ok=True); cv2.imwrite(str(WORK/"st"/f"{k:03d}_{u or 6}.jpg"), cv2.resize(frame(k, n), (960, 540), interpolation=cv2.INTER_AREA)[..., ::-1])
    else:
        for k in map(int, sys.argv[2:]): render_shot(k); print(k, flush=True)
