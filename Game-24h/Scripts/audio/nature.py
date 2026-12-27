"""Beds, wind, water, rain, thunder, ice. All loops are circular."""
import sys
from core import *
from mats import *

def st(x): return x if x.ndim == 2 else np.stack([x, x], 1)

def gusts(n, r, lo=.02, hi=.16, depth=.5, lag=.35):
    """stereo wind speed curve around 1, the right ear a little later"""
    g = slow(n, lo, hi, r) * .85 + slow(n, .2, 1.1, r) * .35
    g = np.exp(depth * np.tanh(g / 2.2) * 2.); g /= g.mean()
    return np.stack([g, np.roll(g, ns(lag))], 1)

def layers(n, pts, g, r, powers, corr=.2, flut=.12):
    """noise split into octave-like bands, each band follows the wind speed with its own power and its own flutter"""
    edges = [20, 120, 400, 1000, 2200, 4500, 9000, 23000]; out = 0
    f = np.fft.rfftfreq(n, 1 / SR); G = gains(f, pts)
    ref = np.sqrt((G ** 2).sum())
    for i in range(7):
        a, b = edges[i], edges[i + 1]; lf = np.log2(np.maximum(f, 1))
        w = np.clip((lf - np.log2(a)) * 2 + .5, 0, 1) * np.clip((np.log2(b) - lf) * 2 + .5, 0, 1); m = G * np.sqrt(w)
        lvl = np.sqrt((m ** 2).sum()) / ref
        if lvl < 1e-5: continue
        A, B, C = [cnoise(r, m) for _ in range(3)]
        c = corr if a > 300 else .75
        x = np.stack([sfft.irfft(np.float32(np.sqrt(c)) * C + np.float32(np.sqrt(1 - c)) * k, n) for k in (A, B)], 1)
        e = g ** np.interp(i, np.linspace(0, 6, len(powers)), powers) * np.exp(flut * np.stack([slow(n, .7, 9, r), slow(n, .7, 9, r)], 1))
        out = out + x / rms(x) * lvl * e
    return out

AIR = [(20, -20), (50, -9), (120, -5), (250, -6), (400, -10), (1000, -18), (3000, -26), (8000, -40), (16000, -56), (23000, -70)]
# leaves: broad smooth maximum, no resonance
BROAD = [(20, -34), (150, -24), (500, -12), (1200, -4), (2600, 0), (4500, -2), (8000, -9), (13000, -19), (22000, -32)]
CONIF = [(20, -26), (120, -16), (350, -6), (700, -1), (1300, 0), (2400, -5), (5000, -15), (10000, -30), (22000, -52)]
GRASS = [(20, -40), (300, -26), (1000, -13), (2200, -3), (3800, 0), (6000, -3), (9000, -9), (13000, -17), (22000, -32)]

def leafpool(r, k=48, dry=.4): return [leafcrumb(r, dry) for _ in range(k)]
def flutter(r):
    """one leaf shaking on its stalk: 3-9 soft taps"""
    k = r.integers(3, 10); f = r.uniform(9, 24); x = np.zeros(ns(k / f + .05)); c = leafcrumb(r, .35)
    for i in range(k): add(x, c, ns(i / f * r.uniform(.92, 1.08)), np.sin(np.pi * (i + .7) / (k + .4)) * r.uniform(.5, 1))
    return x

def wind(kind, s, sec=64):
    r = rng(f"wind2{kind}{s}"); n = ns(sec); g = gusts(n, r, depth=[.22, .27, .31][s - 1])
    pts = dict(broad=BROAD, conifer=CONIF, grass=GRASS)[kind]
    x = layers(n, pts, g, r, dict(broad=(.8, 1.2, 1.8, 2.2, 2.6), conifer=(.9, 1.3, 1.7, 2.0, 2.4), grass=(.8, 1., 1.6, 2.2, 2.6))[kind])
    x = unit(x) + [.10, .15, .24][s - 1] * unit(layers(n, AIR, g, r, (1.6, 1.2, 1.))) * (1.3 if kind == "conifer" else 1)
    e = g.mean(1) ** 2.5; e /= e.mean()
    if kind == "broad":
        y = scatter(n, [flutter(r) for _ in range(40)], e * [5, 16, 34][s - 1], r); z = scatter(n, leafpool(r), e * [60, 260, 700][s - 1], r)
        x += .30 * unit(y) * g ** 1.5 + .34 * unit(z) * g ** 1.5
    if kind == "conifer":
        x += [0, .03, .05][s - 1] * unit(scatter(n, [twig(r, .5) for _ in range(20)], e * .3, r))
        x += .12 * unit(scatter(n, leafpool(r, 40, .9), e * 200, r)) * g ** 1.5
    if kind == "grass":
        x += .45 * unit(scatter(n, leafpool(r, 48, 1.), e * [120, 380, 900][s - 1], r)) * g ** 1.5
    nm = dict(broad="wind_leaves_broad", conifer="wind_leaves_conifer", grass="wind_grass")[kind]
    save(f"{nm}_{s:02d}", x, loud=[-34, -28, -23][s - 1], peak=-3, loop=True, use=f"wind in {kind}, strength {s} of 3; crossfade by wind speed", hpf=25)

# ---------- small animals of the beds
def syl(r, dur, f0, f1, bend=0., vib=0., vr=30, h2=.04, breath=.02, a=.25):
    n = ns(dur); u = np.linspace(0, 1, n); f = f0 * (f1 / f0) ** u * 2 ** (bend * np.sin(np.pi * u)) * (1 + vib * np.sin(2 * np.pi * vr * tt(n) + r.uniform(0, 6))) * (1 + .004 * slow(n, 5, 80, r))
    e = np.sin(np.pi * u ** a) ** 1.3 * (1 + .12 * slow(n, 10, 90, r)); ph = 2 * np.pi * np.cumsum(f) / SR
    return (np.sin(ph) + h2 * np.sin(2 * ph + 1) + h2 * .4 * np.sin(3 * ph)) * e + breath * eq(r.standard_normal(n), [(f0 / 3, -20), (f0, 0), (f0 * 3, -20)])[:n] * e

class Singer:
    """an individual with its own fixed phrase, so repeats differ slightly like a real animal"""
    def __init__(s, kind, seed): s.k, s.p = kind, rng(f"singer{kind}{seed}"); s.b = s.p.uniform(.85, 1.18); s.seed = seed
    def phrase(s, r):
        p, b = rng(f"ph{s.k}{s.seed}"), s.b * (1 + .012 * r.standard_normal()); parts = []; k = s.k
        def put(x, gap, g=1): parts.append((x * g * r.uniform(.8, 1.1), gap * r.uniform(.88, 1.15)))
        if k == "whistle":
            for i in range(p.integers(2, 5)): f = b * 2100 * 2 ** (p.integers(-3, 5) / 9); put(syl(r, p.uniform(.22, .6), f, f * p.uniform(.86, 1.08), p.uniform(-.05, .05)), p.uniform(.07, .22))
        elif k == "trill":
            f = b * 4200; m = p.integers(8, 20); sw = p.uniform(.86, 1.12)
            for i in range(m): put(syl(r, .045, f * sw ** (i / m) * 1.12, f * sw ** (i / m) * .9, h2=.03), .018, .4 + .6 * np.sin(np.pi * (i + 1) / (m + 1)))
        elif k == "warble":
            for i in range(p.integers(6, 15)): f = b * p.uniform(2300, 4600); put(syl(r, p.uniform(.04, .16), f, f * p.uniform(.7, 1.4), p.uniform(-.3, .3), .02 * p.random(), 40), p.uniform(.015, .09), p.uniform(.4, 1))
        elif k == "dove":
            f = b * 390
            for d, q, g in ((.18, 1.0, .5), (.65, 1.08, 1), (.4, .97, .8), (.42, .95, .7)): n = ns(d); put(syl(r, d, f * q * .95, f * q * .93, .10, .008, 13, .12, .05, .5), .09, g)
        elif k == "rasp":
            f = b * 620
            for i in range(p.integers(2, 5)):
                n = ns(p.uniform(.13, .30)); u = np.linspace(0, 1, n)
                x = voice(n, f * (1 + .25 * np.sin(np.pi * u) - .15 * u), np.sin(np.pi * u ** .6) ** .8, lambda v, q: tract([(1500 * b, 500, 0), (2700 * b, 700, -3), (4300, 1200, -10)], q), r, 1500, 9, .06, .3, .3, .5)
                put(x * .5, p.uniform(.12, .3))
        elif k == "peep":
            for i in range(p.integers(1, 4)): put(syl(r, .09, b * 3600, b * 2900, .08), p.uniform(.3, .9))
        elif k == "frog":
            f = b * 1150
            for i in range(p.integers(3, 9)):
                n = ns(.09); y = np.zeros(n + 2000)
                for j in range(5): add(y, modes(.03, [f, f * 1.03, f * 2.05], [.022, .018, .010], [1, .5, .15], r, .001), ns(j * .014 * r.uniform(.95, 1.05)), np.sin(np.pi * (j + 1) / 6))
                put(y[:n + 900], .16)
        elif k == "owl":
            f = b * 310
            for d, g in ((.35, .7), (.14, .5), (.14, .6), (.75, 1)): put(syl(r, d, f * 1.02, f * .93, .04, .01, 7, .08, .06, .5), .16, g)
        n = sum(len(a) + ns(q) for a, q in parts); x = np.zeros(n + 10); i = 0
        for a, q in parts: add(x, a, i); i += len(a) + ns(q)
        return x / np.abs(x).max()

def sing(n, cast, r, wet_near=-9):
    """cast = [(kind, seed, metres, pan -1..1, calls per minute)]. Air, leaves and forest reverb by distance."""
    dry = np.zeros((n, 2)); send = np.zeros((n, 2))
    for kind, seed, m, pan, rate in cast:
        S = Singer(kind, seed); k = max(1, r.poisson(rate * n / SR / 60)); 
        at = (np.arange(k) + r.uniform(.05, .95, k)) / k * n
        if k > 3 and r.random() < .7: at = (at * .55 + r.uniform(0, .4) * n) % n        # sings in bouts, then is silent
        th = (pan + 1) * np.pi / 4
        for t0 in at:
            x = S.phrase(r); x = np.pad(air(np.pad(x, (0, 2000)), m, .8), (0, 100)) * 12 / (12 + m) * r.uniform(.55, 1.1)
            for ch, g, dl in ((0, np.cos(th), max(pan, 0)), (1, np.sin(th), max(-pan, 0))):
                add(dry[:, ch], x, t0 + dl * 28, g, True); add(send[:, ch], x, t0 + 200, (.35 + .65 * g) * min(1.8, .45 + m / 60), True)
    return 5 * (dry + db(wet_near) * conv(send, ir("forest", 5), True) * 3)

def insects(n, r, k=6, lo=3800, hi=8500, style="day"):
    out = np.zeros((n, 2))
    for i in range(k):
        f = r.uniform(lo, hi); q = noise(n, [(f * .80, -60), (f * .93, -14), (f, 0), (f * 1.07, -14), (f * 1.25, -60)], r)
        rate = r.uniform(18, 60); t = tt(n); ph = rate * t * 1 + .25 * slow(n, .5, 5, r)
        rate_c = np.round(rate * n / SR) / n * SR; ph = rate_c * t + .3 * slow(n, .3, 4, r)
        am = np.clip(np.cos(2 * np.pi * ph) + .15, 0, 1) ** .8
        if style == "night": c = np.round(r.uniform(1.6, 2.6) * n / SR) / n * SR; am = am * np.clip(np.cos(2 * np.pi * (c * t + .12 * slow(n, .05, .5, r))) * 3 + .3, 0, 1)
        e = np.clip(slow(n, .01, .07, r) + r.uniform(-.2, .7), 0, 1.2); e = sos(e, "lowpass", 3, 1, True)
        pan = r.uniform(-1, 1); th = (pan + 1) * np.pi / 4; m = r.uniform(5, 40)
        x = q * am * e * 6 / (6 + m); out[:, 0] += x * np.cos(th); out[:, 1] += np.roll(x, int(pan * 25)) * np.sin(th)
    return out

def flyby(r, dur=None):
    """an insect passes the head"""
    d = dur or r.uniform(1.2, 2.8); n = ns(d); t = tt(n) - d / 2; v = r.uniform(1.2, 3); dist = np.sqrt(.25 + (v * t) ** 2)
    f = r.uniform(130, 260) * (1 - .035 * np.tanh(t * 4)) * (1 + .03 * slow(n, 1, 12, r))
    x = tone(n, f, [1, .8, .6, .35, .25, .16, .1, .06, .04], r, .01) * .3 * (.5 / dist) ** 1.4 * (1 + .25 * slow(n, 5, 50, r)) * np.sin(np.pi * np.linspace(0, 1, n)) ** .5
    p = np.tanh(v * t) * r.choice([-1, 1]); th = (p * .9 + 1) * np.pi / 4; return np.stack([x * np.cos(th), x * np.sin(th)], 1)

def creak(r, dur=None):
    """two trunks lean on each other: stick-slip pulses through wood"""
    d = dur or r.uniform(.7, 2.2); n = ns(d); x = np.zeros(n + ns(.2)); u = 0.
    f = r.uniform(230, 900, 7); a = r.uniform(.3, 1, 7); base = r.uniform(18, 55); g = modes(.10, f, r.uniform(.02, .07, 7), a, r, .0004); w = slow(n, .5, 5, r)
    while u < d - .02:
        k = ns(u); add(x, g, k, np.sin(np.pi * u / d) ** .8 * r.uniform(.4, 1)); u += 1 / (base * 2 ** (.7 * w[k] + .5 * np.sin(np.pi * u / d))) * r.uniform(.85, 1.2)
    return unit(x) * .3

def at_dist(x, m, pan, fol=.7):
    x = air(np.pad(x, (0, 2000)), m, fol); th = (pan + 1) * np.pi / 4; w = conv(x, ir("forest", 7)[:ns(1.6)]) * .5 * min(2, m / 30)
    w[:len(x), 0] += x * np.cos(th); w[:len(x), 1] += x * np.sin(th); return w * 10 / (10 + m)

def sprinkle(n, fn, k, r, dist=(15, 60)):
    out = np.zeros((n, 2))
    for t0 in (np.arange(k) + r.uniform(.1, .9, k)) / k * n:
        w = at_dist(fn(r), r.uniform(*dist), r.uniform(-.9, .9))
        for c in (0, 1): add(out[:, c], w[:, c], t0, 1, True)
    return out

def bed_day():
    r = rng("bed_day"); n = ns(84); g = gusts(n, r, .015, .1, .26)
    x = 1.0 * unit(layers(n, AIR, g, r, (1.2, 1., 1.))) + .34 * unit(layers(n, BROAD, g, r, (1, 1.4, 2, 2.4))) + .26 * unit(layers(n, CONIF, np.roll(g, ns(7), 0), r, (1, 1.4, 2)))
    x += .05 * scatter(n, leafpool(r), 9, r) + .05 * scatter(n, [flutter(r) for _ in range(20)], .8, r)
    x += 3.2 * sing(n, [("whistle", 1, 70, -.6, 3), ("trill", 2, 55, .7, 2.2), ("warble", 3, 90, .1, 2), ("dove", 4, 85, .4, 1.5), ("rasp", 5, 120, -.8, .8), ("peep", 6, 30, -.2, 3), ("whistle", 7, 130, .9, 2)], r)
    x += .24 * insects(n, r, 4) + .5 * sprinkle(n, creak, 2, r, (30, 60)) * .5 + .35 * sprinkle(n, lambda q: twig(q, 1.2), 2, r, (30, 70))
    save("bed_forest_day_01", x, loud=-32, peak=-4, loop=True, use="old forest by day", gain=0, hpf=25)

def bed_day2():
    r = rng("bed_day2"); n = ns(70); g = gusts(n, r, .015, .1, .26)
    x = unit(layers(n, AIR, g, r, (1.2, 1., 1.))) + .4 * unit(layers(n, BROAD, g, r, (1, 1.4, 2, 2.4))) + .05 * scatter(n, leafpool(r), 12, r)
    x += 3.2 * sing(n, [("warble", 11, 45, .6, 2.5), ("peep", 12, 60, -.7, 3), ("dove", 13, 110, -.3, 1.6), ("trill", 14, 110, 0, 2), ("rasp", 15, 80, .8, .8)], r) + .2 * insects(n, r, 3)
    save("bed_forest_day_02", x, loud=-32, peak=-4, loop=True, use="aspen slope, forest edge by day", hpf=25)

def bed_night():
    r = rng("bed_night"); n = ns(90); g = gusts(n, r, .012, .07, .2)
    x = unit(layers(n, AIR, g, r, (1.2, 1., 1.))) + .16 * unit(layers(n, CONIF, g, r, (1, 1.4, 2)))
    x += .8 * insects(n, r, 5, 3300, 5200, "night") + 3.4 * sing(n, [("owl", 1, 120, -.6, 1.2), ("frog", 2, 45, .7, 5), ("frog", 3, 70, .2, 4), ("peep", 4, 90, -.3, .8)], r)
    x += .04 * scatter(n, leafpool(r), 2.5, r) + .3 * sprinkle(n, creak, 3, r, (25, 70)) + .5 * sprinkle(n, lambda q: twig(q, 1.4), 2, r, (35, 80))
    save("bed_forest_night_01", x, loud=-37, peak=-4, loop=True, use="forest by night", hpf=25)

def bed_meadow():
    r = rng("bed_meadow"); n = ns(76); g = gusts(n, r, .02, .14, .28)
    x = .8 * unit(layers(n, AIR, g, r, (1.4, 1., 1.))) + .45 * unit(layers(n, GRASS, g, r, (1, 1.4, 2.2))) + .30 * unit(insects(n, r, 11, 3600, 9500)) + .035 * scatter(n, leafpool(r, 48, 1.), 14, r)
    for t0 in r.uniform(0, n, 6):
        w = flyby(r)
        for c in (0, 1): add(x[:, c], w[:, c], t0, 1.4, True)
    x += 2.6 * sing(n, [("trill", 21, 90, -.7, 2.4), ("warble", 22, 120, .6, 2.4), ("peep", 23, 70, .1, 2)], r)
    save("bed_meadow_insects_01", x, loud=-32, peak=-4, loop=True, use="meadow, warm day", hpf=25)

def bed_dawn():
    r = rng("bed_dawn"); n = ns(88); g = gusts(n, r, .012, .07, .18)
    cast = [(k, 40 + i, float(np.exp(r.uniform(np.log(25), np.log(170)))), r.uniform(-1, 1), q) for i, (k, q) in enumerate([("whistle", 7), ("warble", 9), ("trill", 6), ("dove", 4), ("whistle", 6), ("warble", 8), ("peep", 9), ("trill", 6), ("whistle", 8), ("rasp", 1.5), ("dove", 4), ("warble", 9), ("peep", 7), ("trill", 5)])]
    x = .8 * unit(layers(n, AIR, g, r, (1.2, 1.))) + .12 * unit(layers(n, BROAD, g, r, (1, 1.4, 2))) + 2.6 * sing(n, cast, r, -7) + .04 * scatter(n, leafpool(r), 5, r)
    save("bed_dawn_chorus_01", x, loud=-30, peak=-4, loop=True, use="first light, 04:30-07:00", hpf=25)

def bed_lake():
    r = rng("bed_lake"); n = ns(80); g = gusts(n, r, .015, .1, .24)
    x = unit(layers(n, AIR, g, r, (1.3, 1., 1.))) * .8 + .7 * unit(waves(n, r, 3.6)) + .10 * unit(layers(n, CONIF, g, r, (1, 1.5, 2)))
    x += 2. * sing(n, [("whistle", 61, 150, .8, 1.2), ("rasp", 62, 170, -.7, .8), ("dove", 63, 160, .2, 1)], r)
    save("bed_lake_shore_01", x, loud=-32, peak=-4, loop=True, use="lake shore, light air", hpf=25)

def bed_wind():
    r = rng("bed_wind"); n = ns(72); g = gusts(n, r, .03, .22, .33, .6)
    x = unit(layers(n, [(20, -3), (45, 0), (110, -3), (300, -7), (700, -10), (1500, -15), (4000, -24), (9000, -38), (20000, -60)], g, r, (1.9, 1.7, 2., 2.4), .3, .2))
    for i in range(4):          # flow around edges: wide soft resonances that follow the speed, never a whistle
        f0 = r.uniform(240, 700); nz = noise2(n, [(f0 * .35, -30), (f0 * .7, -5), (f0, 0), (f0 * 1.5, -5), (f0 * 3.2, -30)], r); x += .13 * nz * np.roll(g, ns(r.uniform(0, 9)), 0) ** 3
    save("bed_high_wind_01", x, loud=-27, peak=-3, loop=True, use="ridge, storm", hpf=25)

def bed_winter():
    r = rng("bed_winter"); n = ns(80); g = gusts(n, r, .01, .06, .18)
    x = unit(layers(n, [(20, 0), (60, -1), (150, -8), (500, -18), (1500, -27), (5000, -42), (16000, -66)], g, r, (1.2, 1.))) + .07 * unit(layers(n, CONIF, g, r, (1, 1.5, 2)))
    soft_snow = lambda q: sum((np.pad(burst(.25, [(60, -10), (250, 0), (900, -6), (3000, -20), (9000, -44)], q, .03, .2), (ns(a), ns(.6 - a))) * b for a, b in zip(q.uniform(0, .5, 5), q.uniform(.3, 1, 5))))
    x += .5 * sprinkle(n, soft_snow, 4, r, (10, 35)) + .25 * sprinkle(n, creak, 1, r, (40, 80)) + .5 * sprinkle(n, lambda q: twig(q, 1.6), 1, r, (50, 90)) + 1. * sing(n, [("peep", 81, 110, .5, .8)], r)
    save("bed_winter_silence_01", x, loud=-42, peak=-6, loop=True, use="snow cover, no wind", hpf=25)

def beds():
    print("-- beds")
    for f in (bed_day, bed_day2, bed_night, bed_meadow, bed_dawn, bed_lake, bed_wind, bed_winter): robust(f)

# ---------- water
def waves(n, r, period, size=1.):
    """small lake waves on pebbles: swell, turn over, wash up, run back through stones"""
    out = np.zeros((n, 2)); k = int(round(n / SR / period)); at = (np.arange(k) + r.uniform(-.25, .25, k)) / k * n
    for t0 in at:
        a = r.lognormal(-.1, .28); d = r.uniform(1.8, 2.8); m = ns(d + 2.4); t = tt(m); pan = r.uniform(-.7, .7); c0 = r.uniform(.8, 1.1)
        up = np.where(t < c0, np.exp(-((t - c0) / .38) ** 2), .45 * np.exp(-((t - c0) / .30) ** 2) + .55 * np.exp(-np.maximum(t - c0, 0) / (.40 * d)))
        w = noise2(m, [(60, -12), (200, -3), (500, 0), (1500, -3), (4000, -8), (9000, -17), (20000, -36)], r, .3) * (up * np.exp(.3 * slow(m, 4, 30, r)))[:, None] * .5
        back = np.exp(-((t - 1.8 - .25 * d) / .7) ** 2); w += .16 * back[:, None] * noise2(m, [(300, -20), (1200, -5), (3000, 0), (7000, -4), (16000, -18)], r)
        bub = scatter(m, [bubble(np.exp(r.normal(np.log(520), .55)), r) for _ in range(24)], (up * 130 + back * 60), r, wrap=False); w += .30 * bub
        peb = scatter(m, [stone(r, r.uniform(.5, 1.3)) for _ in range(12)], back * 9, r, wrap=False); w += .05 * peb
        glop = bubble(r.uniform(130, 260), r, 38); 
        for c in (0, 1): add(w[:, c], glop, ns(c0 + r.uniform(-.2, .1)), .16)
        w *= fadeout(m, .3)[:, None]; th = (pan + 1) * np.pi / 4
        add(out[:, 0], w[:, 0], t0, a * np.cos(th) * 1.4, True); add(out[:, 1], w[:, 1], t0, a * np.sin(th) * 1.4, True)
    e = np.exp(.35 * np.stack([slow(n, .2, 2.5, r), slow(n, .2, 2.5, r)], 1)); pool = [bubble(np.clip(np.exp(r.normal(np.log(560), .5)), 180, 3000), r) for _ in range(60)]
    lap = unit(noise2(n, [(80, -14), (250, -2), (600, 0), (1800, -8), (5000, -17), (16000, -36)], r, .2) * e) + .9 * unit(scatter(n, pool, 45, r))
    return unit(out) + .30 * lap

def flow(n, r, low=1., mid=1., hiss=1., bub=1., spots=10, fmid=(260, 1500), bmed=750, brate=260):
    """running water: rumble of the mass, stones that each make their own turbulent pour, spray, bubbles"""
    e = lambda lo, hi, d: np.exp(d * slow(n, lo, hi, r))
    x = low * noise2(n, [(25, -14), (60, -3), (130, 0), (300, -5), (800, -16), (3000, -40)], r) * np.stack([e(.3, 5, .28)] * 2, 1)
    for i in range(spots):
        f = np.exp(r.uniform(np.log(fmid[0]), np.log(fmid[1]))); s = noise(n, [(f / 6, -30), (f / 2, -7), (f, 0), (f * 2.2, -6), (f * 6, -22), (22000, -50)], r) * e(.8, 9, .30) * e(10, 45, .22) * e(.05, .4, .15)
        th = r.uniform(0, np.pi / 2); d = r.integers(0, 40); g = mid * r.uniform(.5, 1) * 1.6 / np.sqrt(spots) * (500 / f) ** .35
        x[:, 0] += g * s * np.cos(th); x[:, 1] += g * np.roll(s, d) * np.sin(th)
    x += hiss * .42 * noise2(n, [(400, -26), (1200, -9), (3000, 0), (6000, -3), (11000, -11), (20000, -26)], r, .1) * np.stack([e(1, 14, .22), e(1, 14, .22)], 1)
    pool = [bubble(np.clip(np.exp(r.normal(np.log(bmed), .62)), 140, 6500), r) for _ in range(110)]
    pool = [p * (len(p) / 1500) ** .35 for p in pool]
    return unit(x) + bub * .55 * unit(scatter(n, pool, brate * e(.5, 8, .5), r, gain=lambda k: r.lognormal(0, .8, k)))

def water():
    print("-- water")
    r = rng("riv_near"); n = ns(60); x = flow(n, r, .62, 1.05, 1.35, .6, 14, (300, 1900))
    save("water_river_near_01", x, loud=-23, peak=-3, loop=True, use="at the bank of the river, up to 8 m", radius=(6, 60), hpf=28)
    r = rng("riv_far"); n = ns(60); x = place(air(flow(n, r, .8, 1., .7, .15, 18, (220, 900)), 90, .5, True), "forest", -3, circular=True)
    save("water_river_far_01", x, loud=-32, peak=-6, loop=True, use="river behind the trees, 40-200 m", radius=(40, 260), hpf=28)
    r = rng("riffle"); n = ns(56); x = flow(n, r, .45, 1., 1.6, .8, 22, (450, 2600), 1100, 420)
    save("water_riffle_01", x, loud=-23, peak=-3, loop=True, use="shallow fast water over gravel, the ford", radius=(5, 70), hpf=28)
    for i in (1, 2):
        r = rng(f"stream{i}"); n = ns(52); x = flow(n, r, .18, .7, .5, 1.9, 7, (380, 1900), 780, 75)
        trick = np.zeros((n, 2))
        for k in range(5):      # thin pours into small pools: bubbles in irregular strings around one size
            f = r.uniform(420, 1500); pool = [bubble(f * r.uniform(.72, 1.4), r) for _ in range(26)]; e = np.exp(1.0 * slow(n, 1.2, 7, r)); s = scatter(n, pool, 16 * e, r, stereo=False); th = r.uniform(.2, 1.37); trick += np.stack([s * np.cos(th), np.roll(s, 12) * np.sin(th)], 1)
        x = place(x + .8 * unit(trick), "forest", -15, circular=True)
        save(f"water_stream_forest_{i:02d}", x, loud=-26, peak=-3, loop=True, use="small stream in the forest", radius=(3, 35), hpf=35)
    r = rng("waves"); n = ns(66); save("water_waves_shore_01", waves(n, r, 3.2), loud=-27, peak=-3, loop=True, use="small waves on pebbles", radius=(5, 60), hpf=30)
    r = rng("waves2"); n = ns(66); x = waves(n, r, 2.5, 1.5) + .12 * unit(flow(n, r, 1, 1, .5, .2)); save("water_waves_shore_02", x, loud=-24, peak=-3, loop=True, use="lake shore in wind", radius=(6, 90), hpf=30)
    for i in range(1, 9):
        r = rng(f"drip{i}"); x = np.zeros(ns(.5)); add(x, drop(r, r.uniform(1., 2.2)), 0, 1)
        if r.random() < .6: add(x, drop(r, r.uniform(.7, 1.2)), ns(r.uniform(.05, .16)), .35)
        save(f"water_drip_{i:02d}", place(x, "forest", -27, .4, mono=True), loud=-30, peak=-3, use="single drip into water", radius=(1, 18), hpf=80)

# ---------- rain, thunder, ice
def leafdrop(r, size=1.):
    """drop on a leaf: tap, then the leaf blade as a very damped plate"""
    f = r.uniform(380, 2600) / size; x = modes(.03, f * np.array([1, 1.7, 2.6]), r.uniform(.004, .011, 3), [1, .6, .35], r, .0003)
    add(x, burst(.006, [(500, -12), (2500, 0), (7000, -3), (18000, -14)], r, .0001, .003), 0, .8); return x
def hooddrop(r, f=(260, 900)):
    q = r.uniform(*f); x = modes(.045, q * np.array([1, 1.6, 2.3]), r.uniform(.008, .018, 3), [1, .5, .3], r, .0005); add(x, burst(.008, [(300, -10), (1200, 0), (3500, -5), (12000, -24)], r, .0002, .005), 0, .9); return x

def rain():
    print("-- rain")
    heavy = lambda r, a: (lambda k: pareto(k, r, a, 8.))
    var = lambda n, r, d=.09: np.stack([np.exp(d * slow(n, .03, .6, r)), np.exp(d * slow(n, .03, .6, r))], 1)
    WASH = [(40, -26), (200, -14), (700, -4), (2000, 0), (5000, -1), (9000, -5), (15000, -12), (23000, -24)]
    r = rng("rainleaf"); n = ns(54)
    x = .75 * noise2(n, WASH, r, .08) * var(n, r) + 1. * unit(scatter(n, [leafdrop(r) for _ in range(90)], 700, r, heavy(r, 2.3))) + .30 * unit(scatter(n, [leafdrop(r, 1.9) for _ in range(40)], 9, r, heavy(r, 2.6)))
    save("rain_leaves_01", x, loud=-27, peak=-3, loop=True, use="steady rain on leaves and ferns", hpf=40)
    r = rng("rainleaf2"); n = ns(50)
    x = .35 * noise2(n, WASH, r, .08) * var(n, r) + unit(scatter(n, [leafdrop(r) for _ in range(90)], 130, r, heavy(r, 2.2))) + .5 * unit(scatter(n, [leafdrop(r, 1.9) for _ in range(40)], 6, r, heavy(r, 2.6)))
    save("rain_light_01", x, loud=-33, peak=-3, loop=True, use="light rain, also drip from the canopy after rain", hpf=40)
    r = rng("rainwater"); n = ns(54); pool = [drop(r, r.uniform(.55, 1.2)) for _ in range(120)]
    x = .55 * noise2(n, [(100, -34), (600, -15), (1800, -5), (4500, -1), (9000, 0), (14000, 0), (20000, -7)], r, .06) * var(n, r) + unit(scatter(n, pool, 520, r, heavy(r, 2.3)))
    save("rain_water_01", x, loud=-28, peak=-3, loop=True, use="rain on the lake and river", hpf=60)
    r = rng("rainhood"); n = ns(48)
    x = .30 * noise2(n, WASH, r, .1) * var(n, r) + unit(scatter(n, [hooddrop(r) for _ in range(80)], 75, r, heavy(r, 2.5), width=1.)) + .4 * unit(scatter(n, [leafdrop(r) for _ in range(50)], 300, r))
    save("rain_hood_01", x, loud=-28, peak=-3, loop=True, use="drops on the hood of the hunter, 2D", hpf=50)
    r = rng("raintent"); n = ns(48)
    x = .22 * noise2(n, [(60, -12), (200, 0), (700, -4), (2000, -10), (6000, -22), (16000, -44)], r, .3) * var(n, r) + unit(scatter(n, [hooddrop(r, (140, 480)) for _ in range(80)], 170, r, heavy(r, 2.6)))
    save("rain_tent_01", place(x, "tent", -12, circular=True), loud=-28, peak=-3, loop=True, use="inside the tent", hpf=50)
    r = rng("rainheavy"); n = ns(58)
    x = 1.15 * noise2(n, [(40, -17), (150, -9), (500, -3), (1500, 0), (4000, -1), (8000, -4), (14000, -11), (23000, -24)], r, .08) * var(n, r, .16) + .8 * unit(scatter(n, [leafdrop(r, 1.2) for _ in range(90)], 2600, r, heavy(r, 2.4))) + .32 * unit(scatter(n, [drop(r, 1.6) for _ in range(60)], 160, r, heavy(r, 2.4)))
    x += .25 * noise2(n, [(30, -6), (90, 0), (300, -8), (1200, -30)], r) * var(n, r, .3)
    save("rain_heavy_01", x, loud=-21, peak=-2, loop=True, use="downpour in a storm", hpf=35)

def thunder(r, dist, length=4500, dur=12.):
    """Ribner-Roy: a tortuous channel, every piece sends an N wave, sound arrives in order of distance"""
    n = ns(dur); out = np.zeros((n, 2)); P = [np.array([dist, r.uniform(-.2, .2) * dist, 0.])]; d = np.array([0, 0, 1.])
    L = 0
    while L < length:
        s = r.uniform(4, 22); d = d + r.normal(0, .55, 3) + [0, 0, .12]; d /= np.linalg.norm(d)
        if P[-1][2] > 1900: d[2] = r.normal(0, .15); d[1] += .15
        P.append(P[-1] + d * s); L += s
    P = np.array(P); m = (P[1:] + P[:-1]) / 2; v = P[1:] - P[:-1]; s = np.linalg.norm(v, axis=1); R = np.linalg.norm(m - [0, 0, 1.7], axis=1); rank = np.argsort(np.argsort(R)) / len(R)
    cosv = np.abs((m * v).sum(1) / R / s); amp = s * (1 - cosv ** 2 * .85) / R * r.lognormal(0, .5, len(R)) * (1 - rank) ** .8; t = (R - R.min()) / 340
    order = np.argsort(R); groups = np.array_split(order, 14); pan = np.clip(np.arctan2(m[:, 1], np.abs(m[:, 0])) * 1.1, -1, 1)
    for g in groups:
        y = np.zeros((n, 2))
        for i in g:
            T = (.0016 + .0009 * min(dist / 500, 3)) * (1 + R[i] / 1500) * r.uniform(.6, 1.7) * (s[i] / 10) ** .3; k = max(int(T * SR), 6); N = np.linspace(1, -1, k); th = (pan[i] + 1) * np.pi / 4
            add(y[:, 0], N, t[i] * SR + max(0, pan[i]) * 25, amp[i] * np.cos(th)); add(y[:, 1], N, t[i] * SR + max(0, -pan[i]) * 25, amp[i] * np.sin(th))
        out += air(y, R[g].mean() * .8, .03 if dist < 1000 else .12)
    return out

def storm():
    print("-- thunder, ice")
    for i in range(1, 5):
        r = rng(f"thn{i}"); d = [160, 260, 420, 330][i - 1]; x = unit(eq(thunder(r, d, dur=11), [(200, 0), (800, 2), (3000, 7), (9000, 7)])); 
        body = conv(x, ir("lake", 60 + i))[:len(x)]; t = tt(len(x))[:, None]
        x = x * 1.0 + .42 * unit(body)
        x += .30 * noise2(len(x), [(22, -4), (45, 0), (90, -3), (250, -14), (900, -34)], r) * (np.exp(-t / 2.3) * np.clip(t / .15, 0, 1) * np.exp(.7 * slow(len(x), .7, 6, r))[:, None])
        x = soft(x / np.abs(x).max() * 2.6, 1.); x = x * fadeout(len(x), .4)[:, None]
        save(f"thunder_near_{i:02d}", x, loud=-16, peak=-.8, use=f"strike at about {d} m, start {d/340:.1f} s after the flash", hpf=22)
        r = rng(f"thf{i}"); d = [3500, 5200, 7500, 4300][i - 1]; x = unit(thunder(r, d, 6000, 15)); x = unit(x) + .9 * unit(conv(x, ir("lake", 70 + i))[:len(x)])
        t = tt(len(x))[:, None]; x += .5 * noise2(len(x), [(22, -4), (45, 0), (90, -5), (250, -20), (900, -44)], r) * (np.exp(-t / 4.) * np.clip(t / 1.2, 0, 1) * np.exp(.8 * slow(len(x), .4, 4, r))[:, None])
        x = x * (np.clip(t / .5, .15, 1)) * fadeout(len(x), .45)[:, None]
        save(f"thunder_far_{i:02d}", x, loud=-25, peak=-3, use=f"thunder {d/1000:.1f} km away", gain=-4, hpf=22)
    for i in range(1, 7):
        r = rng(f"ice{i}"); n = ns(3.2); x = np.zeros(n)
        def pew(q):     # flexural wave in the ice sheet: high frequencies arrive first
            m = ns(q.uniform(.35, .9)); t = tt(m) + .012; dd = q.uniform(60, 400); f = np.clip(dd * dd * .0009 / t ** 2 * .02 + q.uniform(110, 240) + 26 / t ** .9, 60, 9000); ph = 2 * np.pi * np.cumsum(f) / SR + .35 * slow(m, 20, 300, q)
            return (np.sin(ph) + .25 * np.sin(1.48 * ph)) * np.exp(-tt(m) / q.uniform(.05, .16)) * np.clip(tt(m) / .002, 0, 1) * (1 + .4 * slow(m, 20, 200, q))
        for k in range(r.integers(1, 4)):
            t0 = r.uniform(0, 1.2) if k else 0; add(x, pew(r), ns(t0), r.uniform(.4, 1)); add(x, twig(r, 1.8), ns(t0), .35)
        add(x, thud(r, r.uniform(48, 75), .35, .9), 0, .8)
        if i % 2 == 0:
            ck = creak(r, 1.6)
        w = place(x, "lake", -7, seed=80 + i)[:ns(6)]
        if i % 2 == 0: c = place(ck, "lake", -20, seed=80 + i); w[ns(.5):] += .9 * c[:len(w) - ns(.5)]
        w = w; save(f"ice_creak_{i:02d}", w * fadeout(len(w), .4)[:, None], loud=-27, peak=-3, use="ice of the lake works, winter; also when the hunter steps on ice", radius=(10, 400), hpf=28)

def irs():
    """wet-only impulse responses for a convolution reverb"""
    print("-- impulse responses")
    for k, u in (("forest", "closed forest"), ("meadow", "open meadow, answer of the forest edge"), ("lake", "lake basin, mountain echo up to 6 s"), ("tent", "inside the tent")):
        save(f"ir_{k}_01", ir(k, 0), peak=-1, use=f"impulse response, wet only: {u}. For ConvolutionReverb, not for playing", hpf=30, keep=True)

if __name__ == "__main__":
    w = sys.argv[1:] or ["beds", "wind", "water", "rain", "storm", "irs"]
    if "beds" in w: beds()
    if "wind" in w: [robust(wind, k, s) for k in ("broad", "conifer", "grass") for s in (1, 2, 3)]
    if "water" in w: robust(water)
    if "rain" in w: robust(rain)
    if "storm" in w: robust(storm)
    if "irs" in w: irs()
