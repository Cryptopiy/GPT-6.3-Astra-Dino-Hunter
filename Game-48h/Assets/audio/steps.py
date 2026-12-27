"""Feet of the hunter and of the animals, brushing, falls, water, horns and tail club."""
from dsp import *
from reg import snd

HUNTER = ["forestfloor", "mud", "grass", "gravel", "rock", "moss", "sand", "snow", "wood", "shallowwater", "deepwater", "ice"]


def thud(n, rng, f, dec, drop=1.2, hard=0.3):
    """Mass meets soil: a falling low tone with the damping of earth."""
    t = np.arange(n) / FS
    fr = f * (1 + drop * np.exp(-t / (dec * 0.25))) * (1 + 0.13 * slow(n, rng, f * 0.45))
    x = np.sin(2 * np.pi * np.cumsum(fr) / FS) * np.exp(-t / (dec * 0.8)) * (1 - np.exp(-t / 0.0015)) * 0.75
    x += 0.5 * noise(n, rng, [(f * 0.5, -6), (f, 0), (f * 2.5, -2), (f * 6, -14), (f * 20, -36)]) * np.exp(-t / dec) * (1 - np.exp(-t / 0.002))
    x += hard * lp(noise(n, rng, [(50, 0), (400, -3), (1500, -20)]), 900) * np.exp(-t / (dec * 0.45)) * (1 - np.exp(-t / 0.001))
    return x


def burst(n, rng, pts, at, rise, fall, gain=1.0, flutter=0.3, hz=60):
    t = np.arange(n) / FS - at
    e = np.where(t < 0, 0, (1 - np.exp(-np.maximum(t, 0) / rise)) * np.exp(-np.maximum(t, 0) / fall))
    return noise(n, rng, pts) * e * gain * np.clip(1 + flutter * slow(n, rng, hz), 0, 3)


def bump(at, w):
    return lambda s: np.exp(-0.5 * ((np.asarray(s) - at) / w) ** 2)


def decay(at, d):
    return lambda s: np.where(np.asarray(s) < at, 0, np.exp(-(np.asarray(s) - at) / d))


def contact(n, rng, surf, at, force, size=1.0, len_s=0.05, wet=0.0):
    """One part of the foot (heel, ball, toe-off scrape) on a surface. size: 1 human, grows with the foot."""
    x = np.zeros(n)
    s = size ** 0.5
    if surf in ("forestfloor", "soil"):
        x += burst(n, rng, [(60, -10), (250, 0), (900, -5), (4000, -15), (12000, -30)], at, 0.003, 0.03 * s, 0.5 * force)
        x += norm(crunch(n, rng, 900, bump(at + 0.02 * s, len_s * 0.5), 900, 7500, (0.0006, 0.004))) * 0.40 * force
        x += norm(crunch(n, rng, 160, bump(at + 0.03 * s, len_s * 0.7), 350, 1800, (0.002, 0.008))) * 0.28 * force
    elif surf == "moss":
        x += burst(n, rng, [(60, -4), (180, 0), (600, -8), (2500, -22), (8000, -40)], at, 0.008, 0.05 * s, 0.7 * force)
        x += norm(crunch(n, rng, 260, bump(at + 0.03, len_s * 0.6), 700, 4000, (0.001, 0.004))) * 0.10 * force
    elif surf == "grass":
        x += burst(n, rng, [(80, -10), (300, -3), (1800, 0), (5000, -5), (11000, -18)], at, 0.012, len_s * 0.9, 0.35 * force, 0.5, 70)
        x += norm(crunch(n, rng, 1300, bump(at + 0.02, len_s * 0.6), 1800, 9000, (0.0004, 0.002))) * 0.20 * force
        x += burst(n, rng, [(60, 0), (220, 0), (700, -14)], at, 0.004, 0.03 * s, 0.35 * force)
    elif surf == "mud":
        t = np.arange(n) / FS
        x += burst(n, rng, [(60, -4), (200, 0), (700, -4), (2500, -12), (8000, -24)], at, 0.004, 0.035 * s, 0.6 * force, 0.6, 45)
        # Slip and squeeze: narrow band of noise that slides, broken by small bubbles.
        d = len_s * 1.6
        fc = np.interp(t, [at, at + d], [rng.uniform(300, 480) / s, rng.uniform(700, 1300) / s])
        e = bump(at + d * 0.5, d * 0.28)(t)
        car = np.sin(2 * np.pi * np.cumsum(fc) / FS + 2.5 * slow(n, rng, 120))
        x += car * e * np.clip(1 + 0.9 * slow(n, rng, 38), 0, 3) * 0.22 * force
        x += norm(bubbles(n, rng, 240, 0.0012 * s, 0.007 * s, 1.5, circ=False, dens=bump(at + d * 0.6, d * 0.4))) * 0.34 * force
    elif surf == "gravel":
        x += norm(crunch(n, rng, 950, bump(at + 0.015, len_s * 0.45), 1100 / s ** 0.6, 7800, (0.0008, 0.0045), 1.9, 3)) * 0.75 * force
        x += norm(crunch(n, rng, 220, decay(at, len_s * 1.1), 1600, 7000, (0.0008, 0.004), 1.9, 3)) * 0.22 * force
        x += burst(n, rng, [(80, -6), (300, 0), (1200, -4), (6000, -12)], at, 0.002, 0.02 * s, 0.4 * force)
    elif surf == "sand":
        x += burst(n, rng, [(80, -8), (300, -2), (1500, 0), (5000, -4), (12000, -14)], at, 0.010, len_s * 0.8, 0.5 * force, 0.35, 160)
        x += burst(n, rng, [(60, 0), (250, 0), (700, -14)], at, 0.004, 0.028 * s, 0.4 * force)
    elif surf == "snow":
        # Compressed snow: thousands of breaking bonds per second give the dry creak near 400-1200 Hz.
        t = np.arange(n) / FS
        d = len_s * 1.9
        e = bump(at + d * 0.5, d * 0.27)
        rate = np.interp(t, [at, at + d], [rng.uniform(170, 230), rng.uniform(290, 380)]) / s
        k = np.floor(np.cumsum(rate * (1 + 0.22 * slow(n, rng, 60))) / FS)
        p = np.flatnonzero(np.diff(k) > 0)
        y = np.zeros(n)
        y[p] = rng.lognormal(0, 0.7, len(p)) * e(p / FS)
        x += norm(fir(y, [(100, -26), (350, -6), (650, 0), (1100, -2), (2600, -10), (6000, -16), (12000, -30)])) * 0.75 * force
        x += norm(crunch(n, rng, 2600, e, 900, 8000, (0.0004, 0.0018), 2.6, 1)) * 0.42 * force
        x += burst(n, rng, [(60, -4), (200, 0), (700, -8), (3000, -24)], at, 0.012, 0.05 * s, 0.22 * force)
    elif surf in ("rock", "ice"):
        x += norm(np.concatenate([np.zeros(int(at * FS)), modes(n - int(at * FS), rng.uniform(190, 420) * np.array([1, 1.7, 2.6, 4.1]), [0.012, 0.009, 0.006, 0.004], [1, 0.8, 0.6, 0.4], rng)])) * 0.45 * force
        x += burst(n, rng, [(100, -4), (500, 0), (2500, -4), (9000, -14)], at, 0.0008, 0.010, 0.55 * force)
        x += norm(crunch(n, rng, 380, bump(at + 0.02, len_s * 0.6), 2200, 9500, (0.0004, 0.002))) * (0.16 if surf == "rock" else 0.10) * force
        if surf == "ice":                     # the plate answers with a descending chirp (dispersion)
            m = N(0.12)
            t = np.arange(m) / FS
            f = 700 + 5200 * np.exp(-t / 0.012)
            put(x, np.sin(2 * np.pi * np.cumsum(f) / FS) * np.exp(-t / 0.035) * np.minimum(1, t / 0.001), at * FS, 0.06 * force)
    elif surf == "wood":
        b = rng.uniform(120, 190)
        x += norm(np.concatenate([np.zeros(int(at * FS)), modes(n - int(at * FS), b * np.array([1, 1.8, 2.7, 4.4, 6.3]), [0.05, 0.035, 0.022, 0.012, 0.007], [1, 0.9, 0.7, 0.5, 0.3], rng)])) * 0.8 * force
        x += burst(n, rng, [(100, -4), (800, 0), (4000, -8)], at, 0.0008, 0.008, 0.5 * force)
    elif surf in ("shallowwater", "water"):
        x += burst(n, rng, [(100, -8), (500, 0), (2200, -2), (7000, -8), (15000, -20)], at, 0.012 * s, len_s * 1.6, 0.42 * force, 0.8, 35)
        x += norm(bubbles(n, rng, 420, 0.0007 * s ** 0.5, 0.006 * s, 1.7, circ=False, dens=bump(at + 0.09 * s, 0.07 * s))) * 0.75 * force
        x += norm(bubbles(n, rng, 230, 0.0004, 0.0016, 1.8, circ=False, dens=decay(at + 0.12, 0.17 * s))) * 0.22 * force   # drops fall back
    elif surf == "deepwater":
        x += burst(n, rng, [(80, -4), (300, 0), (1300, -5), (5000, -16)], at, 0.05, 0.16, 0.4 * force, 0.7, 14)
        x += norm(bubbles(n, rng, 160, 0.0015, 0.011, 1.5, circ=False, dens=bump(at + 0.16, 0.12))) * 0.8 * force
    return x


def hunter(surf, gait):
    par = {"slow": (0.62, 0.17, 0.35, 0.085), "walk": (0.55, 0.105, 0.62, 0.055), "run": (0.48, 0.035, 1.0, 0.040)}[gait]

    def f(rng, i):
        sec, gap, force, ln = par
        if surf in ("shallowwater", "deepwater"):
            sec += 0.45
        n = N(sec)
        gap *= rng.uniform(0.85, 1.15)
        h, b = rng.uniform(0.85, 1), rng.uniform(0.55, 0.85)
        ln *= rng.uniform(0.85, 1.2)
        x = contact(n, rng, surf, 0.012, h * force ** 0.5, 1, ln) + contact(n, rng, surf, 0.012 + gap, b * force ** 0.5, 1, ln * 0.9)
        if gait != "slow":
            x += thud(n, rng, rng.uniform(62, 78), 0.028, 0.8, 0.2) * {"walk": 0.35, "run": 0.8}[gait] * (0.4 if "water" in surf else 1)
        if gait == "run":
            x += 0.5 * contact(n, rng, surf, 0.012 + gap + 0.09, 0.4, 1, ln)
        if surf == "forestfloor" and i % 4 == 3:            # now and then a dry twig
            put(x, twig(rng, 0.7), N(0.012 + gap * 0.6), {"slow": 0.25, "walk": 0.45, "run": 0.7}[gait] * np.abs(x).max())
        return fade(x, 0.002, 0.12)
    return f


def twig(rng, size=1.0):
    n = N(0.12)
    x = np.zeros(n)
    for k in range(int(rng.integers(1, 4))):
        a = N(rng.uniform(0, 0.02) * k)
        put(x, norm(click(0.5, rng, 1400, 12000)), a, rng.uniform(0.5, 1))
        put(x, modes(N(0.06), rng.uniform(900, 1700) / size * np.array([1, 1.9, 3.1]), [0.006, 0.004, 0.003], [1, 0.7, 0.4], rng), a, 0.6)
    return norm(x)


_lvl = {"slow": 44, "walk": 53, "run": 63}
_srf = {"forestfloor": 0, "mud": -1, "grass": -3, "gravel": 6, "rock": -1, "moss": -8, "sand": -4, "snow": 2, "wood": 3, "shallowwater": 6, "deepwater": 4, "ice": 0}
for _s in HUNTER:
    for _g in ("slow", "walk", "run"):
        snd(f"step_{_s}_{_g}", n=8 if _s in ("forestfloor", "grass", "mud") else 6, group="Steps", spl=_lvl[_g] + _srf[_s], var=2.0, verb=0.25)(hunter(_s, _g))


# ---------- animals

ANIMAL = {80: dict(size=0.7, f=78, dec=0.024, low=0.22, sec=0.5, spl=52, ln=0.045, n=7),
          450: dict(size=1.6, f=62, dec=0.040, low=0.5, sec=0.7, spl=70, ln=0.06, n=7),
          3000: dict(size=3.5, f=45, dec=0.068, low=1.05, sec=1.1, spl=84, ln=0.10, n=7),
          8000: dict(size=6.0, f=34, dec=0.100, low=1.6, sec=1.6, spl=94, ln=0.14, n=8)}


def tread(mass, surf):
    a = ANIMAL[mass]

    def f(rng, i):
        n = N(a["sec"] + (0.5 if surf == "water" else 0))
        x = np.zeros(n)
        k = 3 if mass >= 3000 else 2
        at = 0.015
        for j in range(k):                                   # toes and pad roll onto the ground
            x += contact(n, rng, surf, at, rng.uniform(0.5, 1) * (0.8 ** j), a["size"], a["ln"] * rng.uniform(0.8, 1.2))
            at += a["ln"] * rng.uniform(0.35, 0.7)
        soft = {"soil": 1, "mud": 0.8, "grass": 1, "gravel": 0.85, "water": 0.65, "snow": 0.75}[surf]
        f0 = a["f"] * rng.uniform(0.92, 1.1)
        y = thud(n, rng, f0, a["dec"], 0.9, 0.35) * a["low"] * soft
        if mass >= 3000:
            # The ground carries the blow: slow surface wave after the impact, and harmonics that small speakers can play.
            y += thud(n, rng, f0 * 2.02, a["dec"] * 0.6, 0.6, 0.0) * a["low"] * 0.45 * soft
            t = np.arange(n) / FS
            y += np.sin(2 * np.pi * f0 * 0.62 * t + 1) * np.exp(-((t - 0.16) / 0.12) ** 2) * a["low"] * 0.35 * soft
            y = sat(y, 1.6) * np.abs(y).max()
            x += norm(crunch(n, rng, 70, decay(0.12, 0.25), 500, 4000, (0.001, 0.006))) * 0.09        # crumbs settle
            if surf == "soil" and i % 3 == 0:
                put(x, twig(rng, 2.2), N(rng.uniform(0.03, 0.12)), 0.7)
        if mass == 80:                                        # claws
            for _ in range(2):
                put(x, norm(click(0.5, rng, 1800, 9000)), N(rng.uniform(0.005, 0.03)), 0.12)
        x += y
        if surf == "mud" and mass >= 450:                    # the foot comes out with a suck
            m = N(0.28)
            t = np.arange(m) / FS
            fr = (260 + 900 * (t / 0.28) ** 2) / a["size"] ** 0.35
            s = np.sin(2 * np.pi * np.cumsum(fr) / FS + 3 * slow(m, rng, 90)) * np.sin(np.pi * t / 0.28) ** 2 * np.clip(1 + 0.8 * slow(m, rng, 40), 0, 3)
            put(x, s, n - m - N(0.05), 0.13)
        return fade(x, 0.002, 0.3 if mass >= 3000 else 0.15)
    return f


_as = {"soil": 0, "mud": 0, "grass": -3, "gravel": 4, "water": 7, "snow": -2}
for _m in ANIMAL:
    for _s in _as:
        snd(f"tread_{_m}_{_s}", n=ANIMAL[_m]["n"], group="Steps", spl=ANIMAL[_m]["spl"] + _as[_s], var=1.8, ref={80: 1, 450: 1, 3000: 1.5, 8000: 2}[_m], verb=0.6)(tread(_m, _s))


def bodyfall(mass):
    a = {100: (0.9, 74, 0.04, 1), 450: (1.3, 56, 0.06, 1.6), 3000: (2.2, 41, 0.10, 3), 8000: (3.2, 33, 0.15, 5)}[mass]

    def f(rng, i):
        sec, f0, dec, size = a
        n = N(sec)
        x = np.zeros(n)
        at, g = 0.03, 1.0
        for j in range(4 if mass > 1000 else 3):              # knees, chest and flank, head, tail
            y = np.zeros(n)
            put(y, thud(n, rng, f0 * rng.uniform(0.9, 1.35), dec * rng.uniform(0.7, 1.1), 0.8, 0.5), at * FS, 1)
            x += y * g * (0.55 if j == 0 else 1)
            x += contact(n, rng, "soil", at, g * 0.9, size, 0.09 * size ** 0.5)
            put(x, norm(burst(N(0.5), rng, [(80, -4), (300, 0), (1000, -8), (4000, -24)], 0, 0.01, 0.08)), at * FS, 0.25 * g)
            at += rng.uniform(0.12, 0.28) * size ** 0.45
            g *= rng.uniform(0.45, 0.8)
        x += norm(crunch(n, rng, 300, decay(0.05, sec * 0.22), 400, 5000, (0.001, 0.006))) * 0.22
        if mass >= 450:                                       # air leaves the lungs
            t = np.arange(n) / FS
            e = np.exp(-((t - at * 0.62) / (0.12 * size ** 0.4)) ** 2)
            x += fir(noise(n, rng), [(80, -8), (260 / size ** 0.3, 0), (900, -8), (3000, -22), (9000, -40)]) * e * 0.25
        return fade(sat(x, 1.8), 0.004, sec * 0.3)
    return f


for _m, _l in ((100, 78), (450, 90), (3000, 101), (8000, 108)):
    snd(f"bodyfall_{_m}", n=4, group="Steps", spl=_l, var=1, ref=2, verb=0.8)(bodyfall(_m))


# ---------- pushing through plants

def brush(rng, sec, pts, folds, lo, hi, rate, tick):
    n = N(sec)
    e = np.zeros(n)
    t = np.arange(n) / FS
    for _ in range(folds):
        e += rng.uniform(0.3, 1) * np.exp(-0.5 * ((t - rng.uniform(0.15, 0.8) * sec) / rng.uniform(0.03, 0.11)) ** 2)
    e *= np.clip(1 + 0.4 * slow(n, rng, 40), 0, 3)
    x = noise(n, rng, pts) * e
    ee = e / e.max()
    x = norm(x) + norm(crunch(n, rng, rate, lambda s: np.interp(s, t, ee), lo, hi, (0.0004, 0.0025))) * tick
    return fade(x, 0.02, 0.12)


@snd("brush_fern", n=8, group="Steps", spl=54, var=2.5, verb=0.1)
def brush_fern(rng, i): return brush(rng, rng.uniform(0.5, 0.8), [(150, -22), (700, -7), (2600, 0), (6500, -4), (14000, -18)], 5, 1500, 8000, 900, 0.5)


@snd("brush_grass", n=8, group="Steps", spl=50, var=2.5, verb=0.1)
def brush_grass(rng, i): return brush(rng, rng.uniform(0.45, 0.75), [(200, -26), (1200, -8), (4200, 0), (9000, -4), (16000, -16)], 7, 2500, 10000, 1400, 0.35)


@snd("brush_branch", n=8, group="Steps", spl=60, var=2.5, verb=0.2)
def brush_branch(rng, i):
    x = brush(rng, 0.8, [(150, -14), (600, -3), (1800, 0), (5000, -6), (12000, -18)], 4, 900, 7000, 500, 0.7)
    for _ in range(int(rng.integers(1, 4))):
        put(x, twig(rng, 1.2), N(rng.uniform(0.05, 0.6)), rng.uniform(0.3, 0.9))
    return fade(x, 0.01, 0.1)


@snd("foliage_big", n=8, group="Steps", spl=80, var=2, ref=2, verb=0.6)
def foliage_big(rng, i):
    """Several tons walk through young trees."""
    x = brush(rng, rng.uniform(1.6, 2.4), [(90, -10), (400, -2), (1500, 0), (5000, -6), (12000, -18)], 9, 500, 6000, 700, 0.5)
    for _ in range(int(rng.integers(2, 6))):
        put(x, twig(rng, rng.uniform(1.5, 3.5)), N(rng.uniform(0.1, 1.4)), rng.uniform(0.4, 1.2))
    return fade(x, 0.04, 0.4)


@snd("branch_break", n=6, group="Steps", spl=88, var=2, verb=0.9)
def branch_break(rng, i):
    n = N(0.9)
    x = np.zeros(n)
    t = 0.0
    for k in range(int(rng.integers(5, 12))):                 # fibres go one after another, the last crack is the loudest
        put(x, twig(rng, rng.uniform(2, 4)), t * FS, 0.15 + 0.35 * rng.uniform())
        t += rng.exponential(0.022)
    put(x, norm(click(1.6, rng, 500, 11000)), t * FS, 1.4)
    put(x, modes(N(0.3), rng.uniform(210, 340) * np.array([1, 1.8, 2.9, 4.4]), [0.03, 0.02, 0.012, 0.007], [1, 0.9, 0.7, 0.5], rng), t * FS, 0.9)
    x += norm(crunch(n, rng, 180, decay(t, 0.12), 700, 6000)) * 0.2
    return fade(x, 0.001, 0.25)


@snd("tree_fall", n=2, group="Steps", spl=104, var=1, ref=3, verb=0.9)
def tree_fall(rng, i):
    n = N(5.5)
    x = np.zeros(n)
    t = 0.05
    while t < 1.9:
        put(x, twig(rng, rng.uniform(3, 7)), t * FS, rng.uniform(0.15, 0.6) * (0.4 + t / 2))
        t += rng.exponential(0.09 * (1.2 - t / 2.2))
    r = curve(n, [(0, 20), (0.3, 55), (0.36, 0), (1, 0)])
    p = np.flatnonzero(np.diff(np.floor(np.cumsum(np.maximum(r, 0) * (1 + 0.3 * slow(n, rng, 12))) / FS)) > 0)
    y = np.zeros(n)
    y[p] = rng.lognormal(0, 0.6, len(p))
    x += norm(fir(y, [(80, -20), (300, 0), (700, -4), (1600, -12), (6000, -30)])) * 0.35
    tt = np.arange(n) / FS
    x += norm(noise(n, rng, [(100, -8), (600, 0), (3000, -3), (9000, -14)]) * np.interp(tt, [1.6, 2.6, 2.95, 3.6, 5.5], [0, 0.6, 1, 0.2, 0]) * np.clip(1 + 0.3 * slow(n, rng, 20), 0, 3)) * 0.6
    y = np.zeros(n)
    put(y, thud(N(2), rng, 38, 0.2, 0.8, 0.6), N(2.9), 1.3)
    put(y, thud(N(1.5), rng, 52, 0.12, 0.8, 0.6), N(3.22), 0.6)
    x += y + norm(crunch(n, rng, 260, decay(2.9, 0.5), 400, 5000)) * 0.4
    return fade(x, 0.02, 1.2)


@snd("ground_scrape", n=6, group="Steps", spl=76, var=1.5, ref=1.5, verb=0.4)
def ground_scrape(rng, i):
    """A hoof-like nail digs the ground before a charge."""
    n = N(0.9)
    t = np.arange(n) / FS
    e = np.interp(t, [0, 0.05, 0.4, 0.55, 0.9], [0, 0.7, 1, 0.15, 0])
    x = noise(n, rng, [(60, -4), (220, 0), (900, -3), (3500, -12), (9000, -26)]) * e * np.clip(1 + 0.6 * slow(n, rng, 32), 0, 3) * 0.4
    x += norm(crunch(n, rng, 700, lambda s: np.interp(s, t, e), 400, 5000, (0.001, 0.006))) * 0.6
    x += norm(crunch(n, rng, 240, decay(0.45, 0.13), 500, 5000)) * 0.3
    x += thud(n, rng, 48, 0.06) * 0.6
    return fade(x, 0.004, 0.2)


@snd("water_wade", n=8, group="Steps", spl=82, var=1.5, ref=2, verb=0.4)
def water_wade(rng, i):
    """A heavy leg moves through knee-deep water: wash, hollow gulps, drops."""
    n = N(1.8)
    x = burst(n, rng, [(80, -6), (350, 0), (1500, -3), (6000, -10), (14000, -24)], 0.02, 0.16, 0.32, 0.4, 0.7, 14)
    x += norm(bubbles(n, rng, 380, 0.0012, 0.018, 1.45, circ=False, dens=bump(0.38, 0.22))) * 0.9
    x += norm(bubbles(n, rng, 300, 0.0004, 0.002, 1.8, circ=False, dens=decay(0.45, 0.4))) * 0.22
    return fade(x, 0.03, 0.5)


@snd("swim_stroke", n=6, group="Steps", spl=58, var=2, verb=0.1)
def swim_stroke(rng, i): return fade(contact(N(1.3), rng, "deepwater", 0.03, 1, 1, 0.2) + 0.5 * contact(N(1.3), rng, "shallowwater", 0.25, 0.6, 1, 0.1), 0.03, 0.4)


@snd("water_enter", n=4, group="Steps", spl=78, var=1, verb=0.3)
def water_enter(rng, i):
    n = N(1.9)
    x = contact(n, rng, "shallowwater", 0.01, 1, 3, 0.16) + 0.8 * contact(n, rng, "deepwater", 0.08, 1, 2, 0.2) + 0.7 * thud(n, rng, 70, 0.07)
    return fade(x, 0.002, 0.6)


@snd("land_soft", n=5, group="Steps", spl=62, var=1.5, verb=0.2)
def land_soft(rng, i):
    n = N(0.6)
    return fade(contact(n, rng, "soil", 0.01, 1, 1.3, 0.06) + thud(n, rng, 60, 0.05) * 0.9 + 0.5 * contact(n, rng, "soil", 0.05, 0.7, 1.2, 0.05), 0.002, 0.15)


@snd("fall_body", n=4, group="Steps", spl=74, var=1, verb=0.3)
def fall_body(rng, i): return bodyfall(100)(rng, i)


# ---------- horns, heads and the club

@snd("horn_wood", n=6, group="Animals", spl=92, var=2, verb=0.8)
def horn_wood(rng, i):
    """Horn on a living trunk: hollow knock, scrape over bark."""
    n = N(1.1)
    b = rng.uniform(140, 230)
    x = modes(n, b * np.array([1, 1.75, 2.6, 3.9, 5.8]), [0.055, 0.04, 0.028, 0.015, 0.008], [1, 0.9, 0.8, 0.6, 0.4], rng)
    put(x, norm(click(1.3, rng, 500, 6000)), 0, 0.9)
    t = np.arange(n) / FS
    e = np.interp(t, [0, 0.08, 0.15, 0.6, 0.8, 1.1], [0, 0, 0.8, 1, 0, 0]) * (0.4 + 0.6 * rng.uniform())
    x += noise(n, rng, [(150, -10), (500, 0), (1500, -3), (5000, -14)]) * e * np.clip(1 + 0.9 * slow(n, rng, 50), 0, 4) * 0.16
    x += norm(crunch(n, rng, 280, lambda s: np.interp(s, t, e), 500, 4000, (0.001, 0.005))) * 0.35
    return fade(x, 0, 0.3)


def bone_clack(rng, base, n):
    x = modes(n, base * np.array([1, 1.62, 2.44, 3.7, 5.3, 7.2]), [0.022, 0.016, 0.011, 0.007, 0.004, 0.003], [1, 0.95, 0.75, 0.6, 0.45, 0.3], rng)
    put(x, norm(click(0.6, rng, 1200, 10000)), 0, 0.8)
    return x


@snd("horn_clash", n=6, group="Animals", spl=100, var=1.5, verb=0.9)
def horn_clash(rng, i):
    n = N(0.8)
    x = np.zeros(n)
    t = 0
    for k in range(int(rng.integers(1, 4))):
        put(x, bone_clack(rng, rng.uniform(300, 420), N(0.3)), t * FS, 0.9 ** k * rng.uniform(0.5, 1))
        t += rng.uniform(0.03, 0.14)
    return fade(x + 0.5 * thud(n, rng, 62, 0.05), 0, 0.2)


@snd("headclash", n=6, group="Animals", spl=99, var=1.5, verb=0.9)
def headclash(rng, i):
    """Two pachycephalosaurs: thick domes meet, one dry knock with a deep body blow."""
    n = N(0.6)
    return fade(bone_clack(rng, rng.uniform(560, 760), n) + 0.4 * thud(n, rng, 85, 0.04) + 0.3 * norm(burst(n, rng, [(100, 0), (600, -4), (2500, -16)], 0, 0.002, 0.03)), 0, 0.2)


@snd("club_swing", n=5, group="Animals", spl=78, var=1.5, ref=2, verb=0.4)
def club_swing(rng, i):
    """50 kg of bone cut the air: a deep moving whoosh."""
    n = N(0.8)
    t = np.arange(n) / FS
    v = np.exp(-0.5 * ((t - 0.36) / 0.105) ** 2)
    z = noise(n, rng, [(60, 0), (3000, 0)])
    x = tvfilt(z, formant_resp([lambda q: 90 + 330 * np.exp(-0.5 * ((q - 0.36) / 0.12) ** 2)], [lambda q: 130 + 0 * q]))
    return fade(norm(x) * v ** 1.6 + 0.12 * norm(hp(z, 900)) * v ** 4, 0.05, 0.2)


@snd("club_hit", n=5, group="Animals", spl=108, var=1, ref=1.5, verb=0.9)
def club_hit(rng, i):
    n = N(1.0)
    x = thud(n, rng, 52, 0.10, 1.4, 0.7) * 1.2 + bone_clack(rng, rng.uniform(240, 330), n) * 0.8
    x += contact(n, rng, "soil", 0.005, 0.7, 3, 0.09)
    return fade(sat(x, 2), 0, 0.3)


@snd("club_wood", n=5, group="Animals", spl=110, var=1, ref=1.5, verb=1)
def club_wood(rng, i):
    n = N(1.6)
    b = rng.uniform(95, 140)
    x = modes(n, b * np.array([1, 1.7, 2.6, 3.8, 5.5, 8]), [0.10, 0.07, 0.045, 0.026, 0.014, 0.008], [1, 1, 0.8, 0.7, 0.5, 0.4], rng)
    put(x, norm(click(2, rng, 400, 9000)), 0, 1.2)
    x += norm(crunch(n, rng, 240, decay(0.02, 0.12), 600, 6000)) * 0.4 + thud(n, rng, 50, 0.09) * 0.7
    x += norm(brush(rng, 1.6, [(200, -10), (1500, 0), (6000, -5), (14000, -18)], 6, 1500, 8000, 500, 0.4)) * 0.18   # needles rain down
    return fade(sat(x, 1.6), 0, 0.5)


@snd("jaw_clap", n=6, group="Animals", spl=90, var=1.5, verb=0.8)
def jaw_clap(rng, i):
    """1.2 m jaws shut: a hollow clop of bone and wet lips."""
    n = N(0.5)
    x = modes(n, rng.uniform(175, 230) * np.array([1, 1.9, 3.1, 4.6]), [0.030, 0.020, 0.012, 0.007], [1, 0.9, 0.6, 0.4], rng)
    x += burst(n, rng, [(100, -3), (500, 0), (2000, -6), (7000, -18)], 0, 0.0008, 0.012, 0.8)
    x += norm(bubbles(n, rng, 160, 0.001, 0.006, 1.6, circ=False, dens=decay(0.01, 0.06))) * 0.18
    x += 0.7 * thud(n, rng, 70, 0.035)
    return fade(sat(x, 1.5), 0, 0.15)
