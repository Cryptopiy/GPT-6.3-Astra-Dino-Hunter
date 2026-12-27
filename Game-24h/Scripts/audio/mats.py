"""Small physical building blocks shared by several groups: clicks, debris, splashes, cloth, leaves, twigs."""
from core import *

def friedlander(T, dur, b=1.0):
    t = tt(ns(dur)); x = (1 - t / T) * np.exp(-b * t / T); x[0] *= .5; return x

def metal(r, lo=1400, hi=11000, k=18, t60=.045, body=.35, contact=.8, seed=None, dur=.16, det=.01):
    """hit between damped steel parts in a wooden stock. seed fixes the part, r varies the hit"""
    p = rng(seed) if seed else r
    f = np.exp(p.uniform(np.log(lo), np.log(hi), k)) * (1 + det * r.standard_normal(k))
    T = t60 * (f / 3000) ** -.55 * p.uniform(.5, 1.5, k); a = p.uniform(.2, 1, k) * r.uniform(.5, 1.3, k) * (f / 3000) ** -.45
    x = modes(dur, f, T, a / np.sqrt(k), r, .00012)
    fb = p.uniform(190, 900, 6); x += modes(dur, fb, p.uniform(.018, .042, 6), .42 * body * p.uniform(.4, 1, 6), r, .0006)
    c = burst(.006, [(300, -10), (2000, 0), (7000, 2), (16000, -6)], r, .00008, .0035); add(x, c, 0, contact * .5)
    return x

def slide(dur, r, pts=((400, -14), (1500, -4), (3500, 0), (7000, -4), (15000, -16)), rough=90, env=None):
    """friction of machined parts: noise with stick-slip roughness"""
    n = ns(dur); e = np.sin(np.pi * np.linspace(0, 1, n)) ** .7 if env is None else env
    am = np.exp(.55 * slow(n, 8, rough, r)); return noise(n, list(pts), r) * e * am

def twig(r, size=1.0):
    """dry wood breaking: a few fibre cracks and a body knock"""
    n = ns(.12 + .1 * size); x = np.zeros(n)
    k = r.integers(2, 6); at = np.sort(r.exponential(.006 * size + .003, k)); at -= at[0]
    for t0 in at:
        fr = r.uniform(700, 3800, 7) / size ** .6
        g = modes(.05, fr, r.uniform(.004, .016, 7) * size ** .4, r.uniform(.3, 1, 7), r) * .5 + burst(.05, [(300, -12), (1500, 0), (5000, 0), (12000, -8), (20000, -20)], r, .0001, .009)
        add(x, g, ns(t0), r.uniform(.3, 1))
    add(x, modes(.1, r.uniform(160, 600, 4) / size ** .7, r.uniform(.02, .05, 4), r.uniform(.2, .6, 4), r, .001), 0, .5 * size)
    return x

def leafcrumb(r, dry=.6):
    """one tiny contact inside leaf litter"""
    c = r.uniform(900, 7500) if r.random() < .3 + dry * .7 else r.uniform(300, 1800)
    d = r.uniform(.0015, .010) * (1.5 - dry * .6)
    return burst(d * 2.2, [(c / 5, -26), (c / 1.8, -4), (c, 0), (c * 2, -5), (c * 5, -24)], r, r.uniform(.0001, .0012), d)

def stone(r, size=1.0, wet=.3):
    """two pebbles touch. size 1 = 3 cm. Hard, short, no ring because the pebble lies in others"""
    f0 = r.uniform(2300, 5200) / size; f = f0 * np.array([1, 1.51, 1.93, 2.42, 3.1]) * r.uniform(.94, 1.06, 5)
    x = modes(.03 + .02 * size, f, r.uniform(.003, .010, 5) * size ** .5, r.uniform(.2, 1, 5), r, .00006)
    add(x, burst(.004, [(800, -14), (3000, 0), (9000, -2), (18000, -12)], r, .00005, .002), 0, .8)
    return x * .5

def clod(r):
    """crumb of soil"""
    c = r.uniform(180, 1300); d = r.uniform(.004, .016)
    return burst(d * 2, [(40, -14), (c / 2, -3), (c, 0), (c * 2.5, -9), (c * 8, -34)], r, .0008, d)

def drop(r, big=1.0):
    """drop into water: tiny slap, then usually a bubble"""
    f = np.exp(r.uniform(np.log(900), np.log(6500))) / big; b = bubble(f, r)
    x = np.zeros(len(b) + ns(.012)); add(x, burst(.003, [(1000, -14), (5000, 0), (16000, -6)], r, .0001, .0015), 0, r.uniform(.05, .3))
    if r.random() < .8: add(x, b, ns(r.uniform(.001, .010)), r.uniform(.3, 1))
    return x

def splash(r, dur=.7, size=1.0, bright=1.0, bub=1.0):
    """body of water thrown: slap, sheet noise, bubble cloud, falling drops. size 1 = a boot"""
    n = ns(dur + .5); T = dur
    x = noise(n, [(60, -16), (250 / size ** .5, -4), (900 / size ** .3, 0), (3500, -5 + 2 * bright), (9000, -13 + 4 * bright), (20000, -34)], r)
    x *= np.exp(.35 * slow(n, 10, 120, r))
    k = int(150 * bub * size ** .5); at = r.gamma(1.6, T * .16, k); y = np.zeros(n)
    for t0 in at:
        f = np.exp(r.normal(np.log(1000 / size ** .45), .6)); add(y, bubble(np.clip(f, 90, 7000), r), ns(t0), r.uniform(.1, 1) * (f / 1000) ** -.4)
    m = int(80 * size); z = np.zeros(n)
    for t0 in r.gamma(4, T * .16, m): add(z, drop(r), ns(t0 + .05), r.uniform(.05, .6))
    return (unit(x[:n]) * .55 * (perc(n, .010 * size ** .5, T * .5) + .35 * perc(n, .05 * size ** .5, T * 1.3)) * 1.4 + y * .22 + z * .20) * fadeout(n, .3)

def cloth(r, dur=.35, stiff=.5, strokes=2):
    """waxed cotton moving on itself"""
    n = ns(dur); x = np.zeros(n)
    for _ in range(strokes):
        d = dur * r.uniform(.35, .75); m = ns(d); c = r.uniform(900, 2400) * (1 + stiff)
        e = np.sin(np.pi * np.linspace(0, 1, m) ** r.uniform(.6, 1.5)) ** 1.5 * np.exp(.7 * slow(m, 6, 60, r))
        add(x, noise(m, [(120, -20), (c / 3, -5), (c, 0), (c * 2.4, -7), (c * 7, -28)], r) * e, r.integers(0, max(n - m, 1)), r.uniform(.4, 1))
    k = r.poisson(40 * stiff * dur * 4)
    for t0 in r.integers(0, n, k): add(x, burst(.004, [(800, -10), (3000, 0), (9000, -8), (20000, -25)], r, .0002, .003), t0, r.exponential(.35))
    return x * fadeout(n)

def thud(r, f=70, d=.12, soil=.5):
    """soft heavy contact with the ground"""
    n = ns(d * 3); t = tt(n); fr = f * (1 + .7 * np.exp(-t / (d * .16)))
    x = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-6.9 * t / (d * 1.6)) * np.clip(t / .003, 0, 1)
    y = noise(n, [(25, -8), (f, 0), (f * 3, -5), (f * 10, -24), (6000, -60)], r) * perc(n, .003, d)
    return (x * (1 - soil * .5) + y * soil * .6) * fadeout(n)
