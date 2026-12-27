"""Camp fire, tent, journal and interface: paper, pencil, leather, soft wood. No electronic beeps."""
from dsp import *
from reg import snd
from ambience import bands_noise, loop, LEN
from weapon import cloth, knock, comp, slide
from steps import burst, contact, decay, thud


@loop("bed_fire", 58, ref=1.5, peaks=True)
def _(rng, i):
    """Flames flutter low, resin cracks: big ones rare, small ones many (power law)."""
    n = N(LEN)
    x = bands_noise(n, rng, [(40, -2), (110, 0), (300, -8), (1000, -18), (4000, -30), (12000, -40)], lo=40, depth=0.55, mod=(0.3, 14), slope=0.7) * 0.05
    x += bands_noise(n, rng, [(500, -30), (2500, -4), (6000, 0), (12000, -8)], depth=0.5, mod=(0.2, 20), slope=0.7) * 0.012
    wave = np.clip(0.6 + 0.5 * slow(n, rng, 0.35, True), 0.1, 1.6)
    for t0 in poisson_times(rng, 16, LEN):
        a = min(rng.pareto(1.35) * 0.07, 1.0) * wave[int(t0 * FS) % n]
        f = np.exp(rng.uniform(np.log(700), np.log(5200)))
        k = click(rng.uniform(0.15, 1.1), rng, 500, 14000)
        k = norm(k) + 0.5 * np.pad(modes(min(len(k), N(0.02)), [f, f * 1.7], [0.003, 0.002], [1, 0.6], rng), (0, max(0, len(k) - N(0.02))))[:len(k)]
        put(x, k, t0 * FS, a, True)
        if a > 0.45:                                          # a loud crack throws sparks
            for _ in range(int(rng.integers(3, 9))):
                put(x, norm(click(0.2, rng, 2000, 15000)), (t0 + rng.exponential(0.06)) * FS, a * rng.uniform(0.05, 0.25), True)
    return x


@snd("fire_log", n=4, group="Ambience", spl=70, verb=0.2)
def _(rng, i):
    n = N(1.8)
    x = modes(n, rng.uniform(170, 240) * np.array([1, 1.8, 2.7, 4.3]), [0.04, 0.03, 0.02, 0.01], [1, 0.8, 0.6, 0.4], rng) * 0.8
    x += norm(crunch(n, rng, 60, decay(0.02, 0.5), 900, 9000, (0.0003, 0.002), 1.5)) * 0.6
    x += burst(n, rng, [(60, 0), (300, 0), (1500, -12), (6000, -20)], 0.03, 0.05, 0.4, 0.12)
    return fade(x, 0, 0.5)


@snd("tent_zip", n=3, group="Ambience", spl=62, verb=0.1)
def _(rng, i):
    n = N(rng.uniform(0.9, 1.3))
    r = curve(n, [(0, 60), (0.3, 190), (0.8, 260), (1, 90)]) * (1 + 0.05 * slow(n, rng, 8))
    p = np.flatnonzero(np.diff(np.floor(np.cumsum(r) / FS)) > 0)
    y = np.zeros(n)
    y[p] = rng.lognormal(0, 0.3, len(p))
    x = fir(y, [(200, -24), (900, -8), (2500, 0), (5000, -1), (9000, -8), (16000, -20)])
    return fade(norm(x) * curve(n, [(0, 0.2), (0.3, 1), (0.9, 0.9), (1, 0.2)]) + 0.10 * cloth(rng, n / FS, 1)[:n], 0.01, 0.05)


@snd("match_light", n=3, group="Ambience", spl=56, verb=0.1)
def _(rng, i):
    n = N(1.6)
    t = np.arange(n) / FS
    x = slide(rng, 1.6, 1800, 7000, [(0, 0), (0.05, 1), (0.12, 0), (1, 0)], 200) * 0.6
    x += noise(n, rng, [(150, -8), (700, -2), (3000, 0), (9000, -6)]) * (np.exp(-(t - 0.17) / 0.16) * (t > 0.17) * (1 - np.exp(-(t - 0.17) / 0.02)) * (1 + 0.5 * slow(n, rng, 35)) + 0.05 * (t > 0.2) * np.exp(-t / 0.9))
    return fade(x, 0.001, 0.5)


@snd("mug_set", n=3, group="Ambience", spl=58, verb=0.1)
def _(rng, i):
    """Enamel mug on a stump."""
    return fade(comp(0.6, [(0, modes(N(0.5), rng.uniform(1150, 1350) * np.array([1, 1.02, 2.1, 3.3, 4.9]), [0.05, 0.05, 0.03, 0.02, 0.01], [0.6, 0.5, 0.5, 0.35, 0.2], rng), 0.5), (0, modes(N(0.2), [190, 340, 610], [0.02, 0.014, 0.009], [1, 0.7, 0.5], rng), 0.8)]), 0, 0.2)


def paper(rng, sec, shape, lo=500):
    n = N(sec)
    e = np.clip(curve(n, shape), 0, None) * np.clip(1 + 0.5 * slow(n, rng, 38), 0, 3)
    x = noise(n, rng, [(100, -24), (lo, -6), (1800, 0), (5000, -3), (11000, -10)]) * e
    return norm(x) + 0.5 * norm(crunch(n, rng, 420, lambda s: np.interp(s, np.arange(n) / FS, e / e.max()), 900, 6000, (0.0004, 0.002)))


@snd("page_turn", n=6, group="Interface", spl=54, var=1, verb=0)
def _(rng, i): return fade(paper(rng, rng.uniform(0.42, 0.62), [(0, 0), (0.15, 0.5), (0.4, 0.25), (0.72, 1), (0.85, 0.5), (1, 0)]), 0.01, 0.08)


@snd("book_open", n=2, group="Interface", spl=56, var=1, verb=0)
def _(rng, i): return fade(comp(0.8, [(0, norm(cloth(rng, 0.3, 1, 250, 2500, 4)), 0.35), (0.12, modes(N(0.15), [130, 240, 410], [0.02, 0.014, 0.01], [1, 0.7, 0.4], rng), 0.5), (0.18, paper(rng, 0.5, [(0, 0), (0.3, 0.7), (0.6, 1), (1, 0)]), 0.45)]), 0.01, 0.1)


@snd("book_close", n=2, group="Interface", spl=58, var=1, verb=0)
def _(rng, i): return fade(comp(0.5, [(0, paper(rng, 0.2, [(0, 0), (0.6, 1), (1, 0.2)]), 0.4), (0.16, thud(N(0.3), rng, 95, 0.03, 0.8, 0.6), 0.9), (0.16, norm(burst(N(0.3), rng, [(100, 0), (900, -4), (4000, -14)], 0, 0.002, 0.03)), 0.5)]), 0.01, 0.1)


@snd("pencil", n=5, group="Interface", spl=46, var=1.5, verb=0)
def _(rng, i):
    n = N(rng.uniform(0.5, 0.9))
    e = np.clip(np.sin(2 * np.pi * np.cumsum(rng.uniform(5, 8) * (1 + 0.3 * slow(n, rng, 4))) / FS), 0, 1) ** 0.6
    return fade(noise(n, rng, [(200, -18), (1200, -4), (3200, 0), (7000, -8), (14000, -24)]) * e * np.clip(1 + 0.4 * slow(n, rng, 120), 0, 3), 0.01, 0.08)


@snd("ui_move", n=4, group="Interface", spl=42, var=0.5, verb=0)
def _(rng, i): return fade(comp(0.08, [(0, norm(click(0.7, rng, 900, 5000)), 0.6), (0, modes(N(0.05), [620, 1150], [0.005, 0.003], [1, 0.5], rng), 0.5)]), 0, 0.02)


@snd("ui_select", n=3, group="Interface", spl=50, var=0.5, verb=0)
def _(rng, i): return fade(comp(0.18, [(0, modes(N(0.12), [330, 610, 1180], [0.014, 0.009, 0.005], [1, 0.7, 0.4], rng), 0.9), (0.001, norm(click(0.5, rng, 1200, 8000)), 0.35)]), 0, 0.04)


@snd("ui_back", n=3, group="Interface", spl=48, var=0.5, verb=0)
def _(rng, i): return fade(comp(0.18, [(0, modes(N(0.12), [250, 455, 860], [0.014, 0.009, 0.005], [1, 0.7, 0.4], rng), 0.9), (0.001, norm(click(0.6, rng, 800, 5000)), 0.25)]), 0, 0.04)


@snd("trophy_stamp", n=2, group="Interface", spl=62, var=0.5, verb=0)
def _(rng, i): return fade(comp(0.6, [(0, thud(N(0.4), rng, 105, 0.04, 0.8, 0.5), 1), (0, norm(burst(N(0.3), rng, [(100, 0), (900, -3), (5000, -12)], 0, 0.001, 0.02)), 0.6), (0.17, paper(rng, 0.25, [(0, 0), (0.4, 1), (1, 0)]), 0.15)]), 0, 0.15)
