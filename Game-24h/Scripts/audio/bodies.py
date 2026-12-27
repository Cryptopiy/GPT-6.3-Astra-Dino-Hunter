"""Hunter (steps, gear, breath, heart) and heavy bodies (steps of animals, falls, brush, horns)."""
import sys
from core import *
from mats import *

def cloud(n, r, make, k, t0, spread, shape=1.8, gain=.5, alpha=2.3):
    """k grains with a gamma shaped density starting at t0"""
    x = np.zeros(n); g = pareto(k, r, alpha, 5) * gain / np.sqrt(max(k, 1)) * 2
    for a, q in zip(t0 + r.gamma(shape, spread / shape, k), g): add(x, make(r), ns(a), q * r.choice([-1, 1]) * np.exp(-.45 * max(a - t0 - spread, 0) / spread))
    return x

def snowgrain(r):
    c = np.exp(r.uniform(np.log(450), np.log(4200))); d = r.uniform(.0012, .0045)
    return burst(d * 2, [(c / 4, -22), (c / 1.6, -3), (c, 0), (c * 1.9, -5), (c * 5, -26)], r, .0003, d)
def bladegrain(r):
    c = np.exp(r.uniform(np.log(1100), np.log(5200))); d = r.uniform(.006, .022); return burst(d * 2, [(c / 5, -26), (c / 2, -7), (c, 0), (c * 2, -6), (c * 5, -26)], r, d * .4, d)
def squelch(n, r, size=1., g=1.):
    """wet earth closes and lets go: strings of bubbles through mud and a sucking noise"""
    x = np.zeros(n)
    for a in np.sort(r.uniform(.005, .10 * size + .05, int(14 * size ** .5))): add(x, bubble(np.exp(r.normal(np.log(420 / size ** .5), .5)), r, r.uniform(70, 260)), ns(a), r.uniform(.1, .6))
    m = min(n, ns(.16 * size ** .5 + .05)); u = np.linspace(0, 1, m); s = noise(m, [(60, -14), (240 / size ** .4, 0), (700, -4), (1800, -9), (5000, -20), (14000, -42)], r) * np.sin(np.pi * u ** .6) ** 1.5 * np.exp(.8 * slow(m, 18, 110, r))
    x[:m] += .45 * s; return x * g

def hstep(s, run, r):
    n = ns(.75); x = np.zeros(n); u = r.uniform; gap = u(.045, .075) if run else u(.10, .165); p = 1.0 if run else .62
    beats = [(0, 1.), (gap, u(.5, .8))]                       # heel, then the ball of the foot
    for j, (t0, g) in enumerate(beats):
        g = g * p; sp = (.030 if run else .050) * (1 + .5 * j); T = ns(t0)
        if s == "forest":
            add(x, thud(r, u(78, 105), .055, .8), T, .55 * g); x += g * cloud(n, r, lambda q: leafcrumb(q, .45), int(u(80, 130)), t0, sp, gain=.9); add(x, burst(.09, [(120, -10), (400, 0), (1200, -5), (4000, -18), (10000, -36)], r, .006, .07), T, .22 * g)
            if r.random() < .3: add(x, twig(r, u(.4, 1.)), T + ns(u(0, .04)), .22 * g)
        elif s == "leaves":         # dry autumn litter: every leaf folds and cracks
            add(x, thud(r, u(78, 105), .05, .8), T, .35 * g); x += g * cloud(n, r, lambda q: leafcrumb(q, 1.), int(u(170, 260)), max(t0 - .015, 0), sp * 1.35, 2., 1.5, 2.2)
            x += .55 * g * cloud(n, r, lambda q: twig(q, q.uniform(.15, .4)), int(u(8, 16)), t0, sp * 1.2, 1.8, .9)
        elif s == "moss":           # deep moss and needles: almost nothing but air pressed out
            add(x, thud(r, u(70, 92), .07, 1.), T, .6 * g); add(x, burst(.14, [(100, -8), (300, 0), (900, -7), (2500, -18), (8000, -38)], r, .02, .11), T, .28 * g); x += .5 * g * cloud(n, r, clod, 50, t0, sp, gain=.8); x += .10 * g * cloud(n, r, lambda q: leafcrumb(q, .1), 40, t0, sp * 1.2, gain=.8)
        elif s == "mud":
            add(x, thud(r, u(70, 90), .06, .8), T, .6 * g); x[T:] += squelch(n - T, r, 1., .8 * g); 
            if j: x[ns(t0 + .14):] += squelch(n - ns(t0 + .14), r, .5, .35 * g)
        elif s == "grass":
            add(x, thud(r, u(75, 100), .05, .85), T, .5 * g); x += g * cloud(n, r, bladegrain, int(u(26, 44)), max(t0 - .02, 0), sp * 1.7, 2.4, .75, 3.); x += .3 * g * cloud(n, r, leafcrumb, 14, t0, sp)
        elif s == "gravel":
            add(x, thud(r, u(85, 110), .04, .8), T, .35 * g); x += g * cloud(n, r, lambda q: stone(q, q.uniform(.7, 2.6)), int(u(70, 110)), t0, sp * .9, 1.5, 1.5, 2.1); x += .35 * g * cloud(n, r, lambda q: leafcrumb(q, 1.), 40, t0, sp)
        elif s == "rock":
            f = u(210, 330); add(x, modes(.07, f * np.array([1, 1.9, 3.1, 4.7, 7.2]), [.030, .024, .016, .010, .006], [1, .8, .5, .3, .2], r, .0006), T, .5 * g); add(x, thud(r, 120, .03, .7), T, .45 * g)
            add(x, burst(.05, [(300, -12), (1400, 0), (3500, -3), (9000, -13), (20000, -30)], r, .002, .032), T, .20 * g); x += .4 * g * cloud(n, r, lambda q: leafcrumb(q, 1.), 22, t0 + .005, sp, gain=.7)
        elif s == "water":
            add(x, splash(r, .36 if run else .30, .9 if run else .5, 1. if run else .5, .7), T, .8 * g); add(x, thud(r, u(85, 110), .05), T, .22 * g)
        elif s == "snow":
            add(x, thud(r, u(70, 90), .05, .9), T, .22 * g); k = int(u(420, 640)); m = u(.10, .15) * (.75 if run else 1.15)
            at = t0 + m * np.sort(r.beta(1.5, 1.7, k)); q = pareto(k, r, 2.6, 6)
            for a, b in zip(at, q): add(x, snowgrain(r), ns(a), .085 * g * b)
            c = noise(ns(m), [(200, -14), (700, 0), (1600, -2), (4000, -12), (12000, -32)], r) * np.sin(np.pi * np.linspace(0, 1, ns(m))) * np.exp(.5 * slow(ns(m), 40, 260, r)); add(x, c, T, .16 * g)
    add(x, cloth(r, .22, .4, 1), 0, .05 if not run else .10); return x

def hunter():
    print("-- hunter steps"); L = dict(forest=-30, mud=-30, grass=-32, gravel=-28, rock=-31, water=-28, snow=-30, leaves=-27, moss=-36)
    for s in L:
        for run in (0, 1):
            for i in range(1, 8):
                r = rng(f"hs{s}{run}{i}"); save(f"step_{s}_{'run' if run else 'slow'}_{i:02d}", place(hstep(s, run, r), "forest", -30, .3, mono=True), loud=L[s] + 5 * run, peak=-2, use=f"hunter on {s}, {'running' if run else 'slow walk'}", radius=(1, 35), hpf=35, gain=0)
    for s in L:
        for i in (1, 2):
            r = rng(f"land{s}{i}"); x = 1.2 * hstep(s, 1, r); add(x, thud(r, 62, .11), 0, .9); add(x, hstep(s, 1, r), ns(.03), .8); add(x, cloth(r, .35, .7, 3), ns(.02), .3); add(x, metal(r, seed="rifsling", t60=.04), ns(.05), .05)
            save(f"step_{s}_land_{i:02d}", place(x, "forest", -28, .4, mono=True), loud=L[s] + 7, peak=-1.5, use=f"landing on {s}", radius=(1.5, 50), hpf=32)
    print("-- gear, brush")
    for i in range(1, 9): r = rng(f"cl{i}"); save(f"gear_cloth_{i:02d}", cloth(r, r.uniform(.25, .55), .4, 2), loud=-36, peak=-6, use="jacket moves with a step or a turn", radius=(1, 10), hpf=80)
    for i in range(1, 7):
        r = rng(f"gr{i}"); x = np.zeros(ns(.7)); add(x, cloth(r, .5, .8, 3), 0, .5)
        for a in r.uniform(.02, .45, r.integers(2, 5)): add(x, metal(r, 1600, 8000, 10, .03, .5, .5, seed=f"buckle{r.integers(0, 3)}"), ns(a), r.uniform(.04, .14)); add(x, thud(r, r.uniform(180, 300), .025, .9), ns(a), .1)
        save(f"gear_rustle_{i:02d}", x, loud=-34, peak=-5, use="pack, sling and buckles, running or crouching", radius=(1, 14), hpf=70)
    for i in range(1, 9):
        r = rng(f"fern{i}"); d = r.uniform(.45, .9); n = ns(d + .1); x = cloud(n, r, bladegrain, int(110 * d), .0, d * .38, 2.6, .8, 3.) + .5 * cloud(n, r, lambda q: leafcrumb(q, .3), int(90 * d), .02, d * .4, 2.4, .6)
        save(f"brush_fern_{i:02d}", place(x * fadeout(n, .25), "forest", -30, .3, mono=True), loud=-33, peak=-4, use="ferns and low leaves brush the hunter", radius=(1, 25), hpf=120)

def nz(n, pts, r, e): return noise(n, pts, r) * e
def mouth(r, d, kind, eff=.3):
    n = ns(d); u = np.linspace(0, 1, n); s = r.uniform(.95, 1.05); w = np.exp(.10 * slow(n, 4, 30, r))
    if kind == "in": e = np.sin(np.pi * u ** .75) ** 1.3; p = [(120, -34), (500, -14), (1150 * s, -3), (1900 * s, 0), (3000 * s, -3), (4600, -8), (8000, -17), (16000, -36)]
    elif kind == "nose": e = np.sin(np.pi * u ** .8) ** 1.5; p = [(100, -24), (300, -9), (800 * s, -2), (1500, 0), (2600, -5), (5000, -13), (11000, -30)]
    else: e = np.clip(u / .09, 0, 1) ** 1.3 * np.exp(-u * 2.2) * np.clip((1 - u) / .4, 0, 1); p = [(100, -20), (350, -7), (700 * s, 0), (1250 * s, -2), (2600 * s, -8), (5000, -17), (12000, -36)]
    x = nz(n, p, r, e * w)
    if eff > .5 and kind == "out": x += .22 * voice(n, 105 * (1.1 - .25 * u), e, lambda v, f: tract([(620, 160, 0), (1150, 200, -5), (2500, 300, -16)], f), r, 420, 13, .03, .15, .1, 0, frames=4)
    return x
def human():
    print("-- breath, heart")
    def loop(name, br, per, r, a, b, eff, loud, use):
        n = ns(br * per); x = np.zeros(n)
        for k in range(br):
            t0 = k * per + r.uniform(0, .05) * per; di = per * r.uniform(.30, .36); add(x, mouth(r, di, a), ns(t0), .75 * r.uniform(.85, 1.1), True); add(x, mouth(r, per * r.uniform(.40, .48), b, eff), ns(t0 + di + per * .05), r.uniform(.85, 1.1), True)
        save(name, x, loud=loud, peak=-4, loop=True, use=use, hpf=60)
    loop("breath_calm_loop_01", 6, 4.6, rng("bcalm"), "nose", "nose", 0, -40, "calm, through the nose, 13 per minute")
    loop("breath_effort_loop_01", 7, 2.7, rng("beff"), "in", "out", .3, -33, "after walking uphill")
    loop("breath_exhausted_loop_01", 10, 1.45, rng("bexh"), "in", "out", 1., -26, "after a sprint")
    for i in range(1, 4):
        r = rng(f"hold{i}"); x = np.zeros(ns(1.5)); add(x, mouth(r, .75, "in"), 0, 1); add(x, burst(.03, [(150, -6), (400, 0), (1200, -8), (5000, -28)], r, .003, .02), ns(.76), .12); save(f"breath_hold_{i:02d}", x, loud=-34, peak=-4, use="breath in and hold before the shot", hpf=60)
        r = rng(f"rel{i}"); x = mouth(r, 1.5, "out", .2); save(f"breath_release_{i:02d}", x, loud=-32, peak=-4, use="held breath let go", hpf=60)
        r = rng(f"gasp{i}"); x = np.zeros(ns(1.4)); add(x, mouth(r, .32, "in"), 0, 1.3); add(x, mouth(r, .75, "out", 1.), ns(.36), 1); save(f"breath_gasp_{i:02d}", x, loud=-27, peak=-3, use="sudden fright, hit, waking up", hpf=60)
    def beat(r, hard):
        n = ns(.62); x = np.zeros(n)
        for t0, f, d, g in ((0, 44, .13, 1), (r.uniform(.29, .33) - .05 * hard, 56, .09, .62)):
            m = ns(d * 2.4); t = tt(m); y = np.sin(2 * np.pi * np.cumsum(f * (1 + .5 * np.exp(-t / .02))) / SR) * np.exp(-6.9 * t / (d * 1.9)) * np.clip(t / .014, 0, 1) + .45 * noise(m, [(25, -10), (60, 0), (130, -5), (300, -20), (900, -44)], r) * perc(m, .012, d); y = soft(y * 1.3, 2.4); add(x, y * fadeout(m), ns(t0), g * (1 + .3 * hard))
        return lp(x, 420 + 300 * hard, 1)
    for i in range(1, 5): r = rng(f"hb{i}"); save(f"heart_beat_{i:02d}", beat(r, i > 2), loud=-28 + 4 * (i > 2), peak=-3, use=("calm" if i < 3 else "hard") + " single heartbeat, trigger at pulse rate", hpf=24)
    for nm, bpm, h, lo in (("calm", 64, 0, -32), ("hard", 118, 1, -26)):
        k = 16; n = ns(k * 60 / bpm); x = np.zeros(n); r = rng("hl" + nm)
        for j in range(k): add(x, beat(r, h), ns((j + r.normal(0, .012)) * 60 / bpm), r.uniform(.88, 1.08), True)
        save(f"heart_{nm}_loop_01", x, loud=lo, peak=-3, loop=True, use=f"heartbeat {bpm} per minute", hpf=24)

# ---------- animals
CL = dict(giant=(27, .42, 1.0, 2.6), large=(36, .30, .8, 1.9), medium=(58, .15, .5, 1.1), light=(92, .07, .28, .6))
def bigthud(r, f, d, size):
    """tonnes on soil: the ground gives way, no drum: pitch falls, most of it is noise, upper harmonics keep it audible"""
    n = ns(d * 3.2); t = tt(n); x = noise(n, [(16, -9), (f, 0), (f * 2.2, -1), (f * 4, -7), (f * 9, -19), (f * 25, -38), (9000, -80)], r) * perc(n, .004 + .008 * size, d * 1.1, .85)
    fr = f * (1 + .9 * np.exp(-t / (d * .12))); y = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-6.9 * t / (d * 1.5)) * np.clip(t / (.004 + .006 * size), 0, 1)
    y = soft(y * 1.1, 1.6)
    return (unit(x) * .8 + unit(y) * .55) * fadeout(n)
def dstep(c, s, r):
    f, d, w, z = CL[c]; n = ns(1.5 if z > 1.5 else 1.0); x = np.zeros(n); u = r.uniform; f *= u(.93, 1.08)
    add(x, bigthud(r, f, d, w), 0, 1.0 if s != "water" else .6)
    if z > 1.5: add(x, bigthud(r, f * 1.4, d * .6, w), ns(u(.05, .11)), .35)       # toes and sole roll on
    k = lambda q: int(q * z); thump = x; x = np.zeros(n)
    if s == "soil":
        x += .5 * w * cloud(n, r, clod, k(60), .005, .07 * z ** .5, gain=1.) + .45 * cloud(n, r, lambda q: leafcrumb(q, .4), k(60), .0, .06 * z ** .5, gain=.8); [add(x, twig(r, u(.8, .6 + z * .7)), ns(u(0, .09)), u(.08, .3)) for _ in range(r.poisson(.7 * z))]
        add(x, burst(.12 * z ** .5, [(90, -8), (260, 0), (800, -6), (3000, -20), (9000, -40)], r, .01, .1 * z ** .5), 0, .22)
    if s == "mud": x += squelch(n, r, z * 1.3, .8); q = ns(u(.32, .45) * z ** .3); x[q:] += squelch(n - q, r, z * .8, .45); x += .35 * cloud(n, r, lambda q: drop(q, 1.5), k(12), .08, .14, gain=.8)
    if s == "gravel": x += 1.5 * cloud(n, r, lambda q: stone(q, q.uniform(.7, 1. + z)), k(75), 0, .07 * z ** .5, 1.4, 1.1, 2.1) + .5 * cloud(n, r, clod, k(30), 0, .08, gain=.8)
    if s == "water": add(x, splash(r, .45 + .25 * z, z * 1.6, .8, 1.), ns(.004), .75)
    if s == "snow":
        m = .13 + .07 * z; kk = int(500 + 260 * z)
        for a, b in zip(m * r.beta(1.4, 1.9, kk), pareto(kk, r, 2.6, 6)): add(x, snowgrain(r), ns(a), .085 * b)
        add(x, noise(ns(m), [(120, -8), (400, 0), (1200, -4), (4000, -15), (12000, -36)], r) * np.sin(np.pi * np.linspace(0, 1, ns(m)) ** .7) * np.exp(.5 * slow(ns(m), 30, 200, r)), 0, .22)
    return thump + x * dict(soil=4.5, mud=1.9, gravel=4.5, water=1.3, snow=4.5)[s] * (1 if z > 1.5 else .75)
def heavy():
    print("-- animal steps"); lv = dict(giant=-20, large=-23, medium=-28, light=-33); rad = dict(giant=(8, 220), large=(7, 150), medium=(4, 80), light=(2, 35))
    for c in CL:
        for s in ("soil", "mud", "gravel", "water", "snow"):
            for i in range(1, 6): r = rng(f"ds{c}{s}{i}"); save(f"dstep_{c}_{s}_{i:02d}", place(dstep(c, s, r), "forest", -26, .7, mono=True), loud=lv[c], peak=-1.5, use=f"{c} animal steps on {s}", radius=rad[c], hpf=17 if c == "giant" else 24)
    print("-- falls, brush")
    for c in CL:
        f, d, w, z = CL[c]
        for i in range(1, 4):
            r = rng(f"fall{c}{i}"); n = ns(1.5 + z); x = np.zeros(n); t0 = 0
            for t0, g, q in ((0, .4, 1.5), (r.uniform(.16, .26) * z ** .5, 1., 1.), (r.uniform(.42, .55) * z ** .5, .45, 1.45), (r.uniform(.75, .95) * z ** .5, .22, 1.8)):       # knees, trunk, neck and head, settling limb
                add(x, bigthud(r, f * q * .92, d * 1.25 / q ** .5, w), ns(t0), g); m = n - ns(t0); x[ns(t0):] += g * 3. * (.4 * cloud(m, r, clod, int(60 * z), 0, .10 * z ** .5, gain=1.) + .45 * cloud(m, r, leafcrumb, int(90 * z), 0, .12 * z ** .5, gain=.8))
            for a in r.uniform(.1, .6, r.poisson(1.5 * z)): add(x, twig(r, r.uniform(1, 1 + z)), ns(a), r.uniform(.08, .3))
            m = ns(.3 + .25 * z); u = np.linspace(0, 1, m); add(x, noise(m, [(50, -14), (220 / z ** .4, 0), (700, -5), (2200, -15), (9000, -38)], r) * np.clip(u / .1, 0, 1) * np.exp(-4 * u) * (1 - u), ns(.28 * z ** .5), .5)          # air pressed out of the lungs
            save(f"fall_{c}_{i:02d}", place(x, "forest", -23, 1., mono=True), loud=lv[c] + 3, peak=-1, use=f"body of a {c} animal falls", radius=(rad[c][0] * 1.5, rad[c][1] * 1.6), hpf=18)
    for sz, q in (("small", .8), ("big", 2.6)):
        for i in range(1, 6):
            r = rng(f"br{sz}{i}"); n = ns(.5 + .5 * q); x = np.zeros(n)
            for a in np.sort(r.exponential(.05 * q, 2 + int(3 * q))): add(x, twig(r, q * r.uniform(.6, 1.2)), ns(a), r.uniform(.2, 1) * np.exp(-a * 3))
            x += .3 * cloud(n, r, leafcrumb, int(50 * q), .03, .12 * q); 
            if q > 1: add(x, thud(r, 95, .1, .8), ns(r.uniform(.2, .4)), .35)
            save(f"branch_break_{sz}_{i:02d}", place(x, "forest", -20, 1., mono=True), loud=-26 + 3 * (q > 1), peak=-1, use=f"{sz} branch breaks under an animal", radius=(4 + 3 * q, 90 + 60 * q), hpf=40)
    for i in range(1, 5):
        r = rng(f"trunk{i}"); n = ns(2.6); x = np.zeros(n); f = r.uniform(62, 90) * np.array([1, 1.9, 3.2, 4.7, 7.1, 11, 17]) * r.uniform(.95, 1.05, 7); add(x, modes(.5, f, np.array([.24, .18, .12, .08, .05, .03, .016]), [1, .9, .8, .5, .4, .25, .15], r, .0008), 0, .7); add(x, bigthud(r, 48, .2, .9), 0, .9); add(x, burst(.05, [(150, -8), (700, 0), (2500, -5), (9000, -18)], r, .0004, .03), 0, .7)
        for a in r.exponential(.05, 5): add(x, twig(r, 2.), ns(a), r.uniform(.05, .3))
        x += .5 * cloud(n, r, leafcrumb, 240, .25, .75, 2.6, 1.) + .35 * cloud(n, r, bladegrain, 120, .12, .6, 2.6, 1.)       # crown shakes, needles rain down
        save(f"trunk_hit_{i:02d}", place(x, "forest", -20, 1.2, mono=True), loud=-20, peak=-1, use="animal runs into a tree, the crown answers", radius=(10, 350), hpf=25)
    for sz, q in (("big", 1.), ("small", .45)):
        for i in range(1, 5):
            r = rng(f"bush{sz}{i}"); d = r.uniform(1.1, 1.8) * (.6 + .5 * q); n = ns(d + .3); e = np.sin(np.pi * np.clip(tt(n) / (d + .2), 0, 1) ** .8) ** 1.2 * np.exp(.5 * slow(n, 1.5, 9, r)); x = np.zeros(n)
            pool = [leafcrumb(r, .5) for _ in range(40)] + [bladegrain(r) for _ in range(60)]; x += .5 * unit(scatter(n, pool, 700 * q * e, r, stereo=False, wrap=False)); x += .20 * noise(n, [(100, -16), (400, -5), (1200, 0), (3500, -2), (8000, -10), (18000, -30)], r) * e
            for a in r.uniform(.1, d * .8, r.poisson(5 * q) + 1): add(x, twig(r, 1.6 * q + .3), ns(a), r.uniform(.2, .9))
            save(f"bush_push_{sz}_{i:02d}", place(x * fadeout(n), "forest", -24, .7, mono=True), loud=-26 + 4 * (q > .9), peak=-2, use=f"{sz} body pushes through bushes", radius=(5 + 5 * q, 60 + 120 * q), hpf=60)
    for i in range(1, 5):
        r = rng(f"horn{i}"); n = ns(1.2); x = np.zeros(n); f = r.uniform(290, 400) * np.array([1, 1.72, 2.6, 3.9, 5.4, 7.4]) * r.uniform(.94, 1.06, 6)
        for t0, g in ((0, 1.), (r.uniform(.05, .12), r.uniform(.2, .5)), (r.uniform(.2, .4), r.uniform(.1, .3))): add(x, modes(.2, f, np.array([.10, .08, .055, .04, .025, .016]), [1, .9, .7, .5, .35, .25], r, .0002), ns(t0), .6 * g); add(x, burst(.02, [(300, -10), (1300, 0), (4000, -3), (12000, -16)], r, .0001, .009), ns(t0), .7 * g); add(x, thud(r, 80, .09), ns(t0), .7 * g)
        m = ns(.35); y = noise(m, [(300, -14), (900, 0), (2200, -3), (6000, -16), (16000, -36)], r) * np.sin(np.pi * np.linspace(0, 1, m)) * np.exp(.9 * slow(m, 25, 160, r)); add(x, y, ns(.08), .10)            # horn slides along horn
        save(f"horn_clash_{i:02d}", place(x, "forest", -22, 1., mono=True), loud=-21, peak=-1, use="triceratops horns meet", radius=(12, 450), hpf=35)
    for i in range(1, 5):
        r = rng(f"paw{i}"); n = ns(1.1); m = ns(.5); e = np.sin(np.pi * np.linspace(0, 1, m) ** .7) ** 1.3; x = np.zeros(n); add(x, noise(m, [(50, -8), (160, 0), (600, -5), (2000, -14), (8000, -32)], r) * e * np.exp(.6 * slow(m, 10, 70, r)), 0, .5); x += .6 * cloud(n, r, clod, 130, .08, .28, 2.2, 1.) + .35 * cloud(n, r, leafcrumb, 90, .1, .3, 2.2, 1.)
        save(f"ground_scrape_{i:02d}", place(x, "forest", -26, .6, mono=True), loud=-25, peak=-2, use="triceratops paws the ground before a charge", radius=(8, 160), hpf=30)

if __name__ == "__main__":
    for k in sys.argv[1:] or ["hunter", "human", "heavy"]: robust(globals()[k])
