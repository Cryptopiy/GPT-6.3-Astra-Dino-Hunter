"""Birds by syllable grammars: every species has its syllables (frequency curves with harmonics and rasp), its order and its rhythm.
One file is one song or call; the runtime lets single birds sit in trees and sing series."""
from dsp import *
from reg import snd


def syl(rng, ms, f, a=((0, 0), (0.15, 1), (0.7, 0.8), (1, 0)), harm=(1, 0.10, 0.03), rasp=0.0, rasp_hz=110, trem=0.0, trem_hz=60, noise_=0.0):
    """f: Hz curve [(0..1, Hz)...]. rasp: frequency modulation that makes buzz; trem: amplitude beats."""
    n = N(ms / 1000)
    fr = np.exp(curve(n, [(t, np.log(v)) for t, v in f])) * (1 + 0.004 * slow(n, rng, 40))
    t = np.arange(n) / FS
    if rasp:
        fr = fr * (1 + rasp * np.sin(2 * np.pi * rasp_hz * (1 + 0.05 * slow(n, rng, 20)) * t))
    ph = 2 * np.pi * np.cumsum(fr) / FS
    e = np.clip(curve(n, a), 0, None)
    x = sum(h * np.sin((k + 1) * ph) for k, h in enumerate(harm)) * e
    if trem:
        x *= 1 - trem * (0.5 + 0.5 * np.sin(2 * np.pi * trem_hz * t))
    if noise_:
        x += noise_ * e * bp(rng.normal(size=n), fr.mean() * 0.6, fr.mean() * 1.7)
    return x * (1 + 0.06 * slow(n, rng, 60))


def seq(items):
    """[(array, gain, gap ms)...]"""
    tot = sum(len(x) + N(g / 1000) for x, _, g in items) + N(0.05)
    out = np.zeros(tot)
    at = 0
    for x, v, g in items:
        put(out, x, at, v)
        at += len(x) + N(g / 1000)
    return out


def u(rng, a, b): return rng.uniform(a, b)


def B(name, n, spl): return snd("bird_" + name, n=n, group="Ambience", spl=spl, var=2.0, verb=0.8)


@B("thrush", 10, 88)
def _(rng, i):
    """Hermit-thrush kind: a held flute note, then a spiral of two voices."""
    f = u(rng, 1900, 3600)
    out = [(syl(rng, u(rng, 280, 420), [(0, f), (0.5, f * 1.005), (1, f)], ((0, 0), (0.1, 0.7), (0.8, 1), (1, 0.2)), (1, 0.03)), 0.9, 25)]
    g = f * [1.5, 1.33, 1.25, 1.2][i % 4]
    for k in range(int(rng.integers(4, 8))):
        m = g * u(rng, 0.8, 1.35)
        d = u(rng, 45, 95)
        a = syl(rng, d, [(0, m * 1.15), (0.5, m), (1, m * u(rng, 0.8, 1.25))], harm=(1, 0.05))
        b = syl(rng, d, [(0, m * 1.4), (0.5, m * 1.52), (1, m * 1.3)], harm=(0.4, 0.02))
        out.append((a + b, u(rng, 0.4, 0.85) * (1 - 0.07 * k), u(rng, 8, 30)))
    return seq(out)


@B("warbler", 10, 86)
def _(rng, i):
    """Willow-warbler kind: a falling, softening cascade."""
    f = u(rng, 5000, 5900)
    k = int(rng.integers(11, 17))
    out = []
    for j in range(k):
        q = j / k
        m = f * (1 - 0.48 * q)
        s = 1.35 - 0.2 * q
        out.append((syl(rng, 62 + 45 * q, [(0, m * s), (0.4, m), (1, m * (0.93 if j % 2 else 1.1))], harm=(1, 0.05)), (0.4 + 0.6 * min(1, j / 4)) * (1 - 0.45 * q), 38 + 30 * q))
    return seq(out)


@B("chickadee", 8, 80)
def _(rng, i):
    if i % 2 == 0:                                             # fee-bee
        f = u(rng, 3600, 4000)
        return seq([(syl(rng, 380, [(0, f), (1, f * 0.985)], ((0, 0), (0.12, 1), (0.85, 0.8), (1, 0)), (1, 0.03)), 1, 110), (syl(rng, 430, [(0, f * 0.86), (1, f * 0.845)], ((0, 0), (0.1, 0.9), (0.45, 0.7), (0.5, 0.45), (0.6, 0.9), (1, 0)), (1, 0.03)), 0.9, 0)])
    out = [(syl(rng, 60, [(0, 6600), (0.3, 7600), (1, 5200)]), 0.6, 35), (syl(rng, 55, [(0, 5600), (0.4, 6500), (1, 4600)]), 0.6, 40)]
    for _ in range(int(rng.integers(2, 6))):                   # dee-dee: dense harmonics
        n = N(0.15)
        t = np.arange(n) / FS
        b = u(rng, 395, 420)
        x = sum(np.exp(-0.5 * ((h * b - 3700) / 800) ** 2) * np.sin(2 * np.pi * h * b * t * (1 - 0.05 * t) + h) for h in range(5, 16))
        out.append((x / 3 * adsr(n, 0.015, 0.03), 0.8, u(rng, 20, 35)))
    return seq(out)


@B("wren", 8, 90)
def _(rng, i):
    """Long, fast and loud for so small a bird: trills of different syllables."""
    out = []
    for p in range(int(rng.integers(5, 9))):
        f = u(rng, 3600, 6400)
        kind = int(rng.integers(0, 4))
        r = int(rng.integers(3, 12)) if kind else 1
        d = u(rng, 26, 60)
        for _ in range(r):
            c = {0: [(0, f), (0.5, f * 1.2), (1, f * 0.85)], 1: [(0, f * 1.35), (1, f * 0.8)], 2: [(0, f * 0.85), (1, f * 1.25)], 3: [(0, f * 1.1), (0.3, f * 0.8), (0.7, f * 1.25), (1, f)]}[kind]
            out.append((syl(rng, d if kind else 120, c), u(rng, 0.6, 1), d * u(rng, 0.35, 0.6)))
        out[-1] = (out[-1][0], out[-1][1], u(rng, 20, 60))
    return seq(out)


@B("robin", 10, 85)
def _(rng, i):
    """Rich rolling phrases, up and down, 2-3 kHz: 'cheerily, cheer up'."""
    out = []
    for p in range(int(rng.integers(3, 6))):
        f = u(rng, 2000, 2900)
        for k in range(int(rng.integers(2, 4))):
            m = f * u(rng, 0.85, 1.2)
            up = rng.uniform() < 0.5
            out.append((syl(rng, u(rng, 110, 200), [(0, m), (0.3, m * (1.18 if up else 0.85)), (0.65, m * (0.9 if up else 1.15)), (1, m * 1.02)], harm=(1, 0.12, 0.04), trem=0.15, trem_hz=u(rng, 60, 110)), u(rng, 0.6, 1), u(rng, 12, 40)))
        out[-1] = (out[-1][0], out[-1][1], u(rng, 220, 420))
    return seq(out)


@B("sparrow", 8, 84)
def _(rng, i):
    """White-throated kind: pure whistles, then wavering triplets."""
    f = u(rng, 3000, 3600)
    out = [(syl(rng, 430, [(0, f * 0.8), (1, f * 0.8)], ((0, 0), (0.1, 0.8), (0.9, 1), (1, 0)), (1, 0.02)), 0.8, 70), (syl(rng, 460, [(0, f), (1, f)], ((0, 0), (0.1, 1), (0.9, 1), (1, 0)), (1, 0.02)), 1, 70)]
    for _ in range(int(rng.integers(2, 4))):
        out.append((syl(rng, 520, [(0, f * 0.99), (1, f * 0.985)], ((0, 0), (0.08, 1), (0.28, 0.9), (0.34, 0.2), (0.4, 0.95), (0.62, 0.9), (0.68, 0.2), (0.74, 0.9), (0.93, 0.8), (1, 0)), (1, 0.02)), 0.9, 60))
    return seq(out)


@B("junco", 6, 80)
def _(rng, i):
    """Even dry trill."""
    f, r = u(rng, 3800, 5000), u(rng, 11, 19)
    d = 600 / r
    k = int(1.5 * r)
    return seq([(syl(rng, d, [(0, f * 1.3), (0.5, f), (1, f * 1.12)], harm=(1, 0.08)), min(1, 0.4 + j * 0.12) * (1 - 0.3 * j / k), 400 / r) for j in range(k)])


@B("crossbill", 6, 82)
def _(rng, i):
    out = []
    for _ in range(int(rng.integers(3, 8))):
        f = u(rng, 2700, 3300)
        out.append((syl(rng, u(rng, 38, 55), [(0, f * 1.3), (0.35, f * 1.45), (1, f * 0.75)], ((0, 0), (0.12, 1), (1, 0)), (1, 0.25, 0.12)), u(rng, 0.7, 1), u(rng, 140, 230)))
    return seq(out)


@B("jay", 7, 95)
def _(rng, i):
    """Harsh scolding of the forest guard: noise with harmonics."""
    out = []
    for _ in range(int(rng.integers(1, 4))):
        f = u(rng, 950, 1250)
        s = u(rng, 0.22, 0.38)
        x = animal(rng, s, [(0, f * 0.95), (0.3, f * 1.1), (1, f * 0.85)], [(0, 0), (0.06, 1), (0.8, 0.9), (1, 0)], ([1900, 3300, 5200], [500, 700, 1100]), 0.02, 0.2, 0.3, 0.55, oq=0.4, air=0.6, G=[0, 0, -8], low=0.0, flutter=0.2, fl_hz=60)
        out.append((norm(x), u(rng, 0.8, 1), u(rng, 120, 300)))
    return seq(out)


@B("cuckoo", 5, 90)
def _(rng, i):
    """Two hollow notes, a falling third."""
    f = u(rng, 660, 720)
    out = []
    for k in range(int(rng.integers(3, 8))):
        out.append((syl(rng, 150, [(0, f * 0.95), (0.3, f * 1.02), (1, f)], ((0, 0), (0.2, 1), (0.6, 0.7), (1, 0)), (1, 0.07, 0.03)), 1, 210))
        out.append((syl(rng, 260, [(0, f * 0.80), (0.2, f * 0.82), (1, f * 0.79)], ((0, 0), (0.12, 0.9), (0.5, 0.6), (1, 0)), (1, 0.06, 0.02)), 0.9, 640))
    return seq(out)


@B("dove", 5, 82)
def _(rng, i):
    f = u(rng, 440, 500)
    x = [(syl(rng, 260, [(0, f * 0.95), (0.5, f), (1, f * 0.96)], ((0, 0), (0.3, 0.8), (1, 0)), (1, 0.05), trem=0.3, trem_hz=24), 0.7, 110), (syl(rng, 620, [(0, f * 1.02), (0.25, f * 1.1), (1, f * 0.92)], ((0, 0), (0.15, 1), (0.7, 0.8), (1, 0)), (1, 0.05), trem=0.25, trem_hz=22), 1, 140),
         (syl(rng, 280, [(0, f), (1, f * 0.94)], ((0, 0), (0.3, 0.7), (1, 0)), (1, 0.04), trem=0.3, trem_hz=24), 0.7, 0)]
    return seq(x)


@B("loon", 6, 100)
def _(rng, i):
    """Diver on the lake: long wail with register breaks, or the shaking laugh."""
    if i % 3 == 2:
        n = N(1.3)
        t = np.linspace(0, 1, n)
        f = np.interp(t, [0, 0.2, 0.7, 1], [900, 1250, 1300, 950]) * (1 + 0.13 * signal.sawtooth(2 * np.pi * np.cumsum(np.full(n, 13.0)) / FS, 0.5))
        ph = 2 * np.pi * np.cumsum(f) / FS
        return (np.sin(ph) + 0.12 * np.sin(2 * ph) + 0.06 * np.sin(3 * ph)) * adsr(n, 0.12, 0.25) * (0.8 + 0.2 * np.sin(2 * np.pi * 13 * t * 1.3))
    f = u(rng, 620, 740)
    s = [(0, f * 0.97), (0.16, f), (0.24, f * 1.36), (0.66, f * 1.35), (0.74, f * (1.62 if i % 3 else 1.02)), (0.94, f * (1.6 if i % 3 else 1.0)), (1, f * 0.98)]
    return syl(rng, u(rng, 1700, 2500), s, ((0, 0), (0.08, 0.7), (0.3, 1), (0.8, 0.8), (1, 0)), (1, 0.10, 0.05, 0.02))


@B("goose", 6, 100)
def _(rng, i):
    from voices import honk
    x = np.zeros(N(5))
    for t in np.cumsum(rng.exponential(0.22, 18)):
        if t < 4.5:
            put(x, honk(rng, rng.choice([330, 390, 440, 480]) * u(rng, 0.95, 1.05), u(rng, 0.2, 0.32), 0.08), t * FS, u(rng, 0.2, 1))
    return fade(x, 0.05, 0.4)


@B("raven", 8, 98)
def _(rng, i):
    """Deep 'kraa' and wooden 'tok'."""
    if i % 4 == 3:
        from voices import rattle
        return rattle(rng, int(rng.integers(3, 6)), 5.5, u(rng, 850, 1050))
    out = []
    for _ in range(int(rng.integers(1, 4))):
        f = u(rng, 420, 520)
        x = animal(rng, u(rng, 0.28, 0.42), [(0, f * 0.9), (0.2, f * 1.08), (1, f * 0.82)], [(0, 0), (0.08, 1), (0.7, 0.85), (1, 0)], ([1150, 1650, 2900, 4300], [260, 300, 500, 800]), 0.025, 0.2, [(0, 0.4), (1, 0.6)], 0.22, oq=0.42, air=0.3, G=[0, -1, -9, -16], low=0.05, flutter=0.15, fl_hz=40)
        out.append((norm(x), u(rng, 0.8, 1), u(rng, 180, 420)))
    return seq(out)


@B("owl", 6, 92)
def _(rng, i):
    """Great horned rhythm: hoo-hoo-hoooo hoo-hoo; the smaller one trills."""
    if i == 5:
        f = u(rng, 640, 720)
        return syl(rng, 1900, [(0, f * 0.95), (0.5, f), (1, f * 0.9)], ((0, 0), (0.3, 0.8), (0.8, 1), (1, 0)), (1, 0.05), trem=0.75, trem_hz=13)
    f = u(rng, 290, 370)
    h = lambda ms, v, g: (syl(rng, ms, [(0, f * 0.93), (0.25, f * 1.01), (0.8, f), (1, f * 0.93)], ((0, 0), (0.25, 1), (0.75, 0.85), (1, 0)), (1, 0.09, 0.035), noise_=0.05), v, g)
    return seq([h(180, 0.6, 60), h(130, 0.55, 230), h(430, 1, 330), h(300, 0.85, 230), h(330, 0.8, 0)][(0 if i % 2 == 0 else 2):])


@B("woodpecker", 6, 98)
def _(rng, i):
    """Drum roll on a dry trunk: 15-20 strokes a second, slightly speeding up and fading."""
    b = u(rng, 420, 900)
    r = u(rng, 14, 20)
    k = int(u(rng, 0.8, 1.6) * r)
    h = modes(N(0.09), b * np.array([1, 1.55, 2.3, 3.4, 5.1]), [0.014, 0.010, 0.007, 0.004, 0.003], [1, 0.9, 0.7, 0.5, 0.3], rng)
    put(h, norm(click(0.4, rng, 1200, 9000)), 0, 0.7)
    x = np.zeros(N(k / r + 0.3))
    t = 0.0
    for j in range(k):
        put(x, h, t * FS, min(1, 0.55 + j * 0.12) * (1 - 0.6 * (j / k) ** 2) * u(rng, 0.9, 1.05))
        t += 1 / (r * (0.92 + 0.22 * j / k)) * u(rng, 0.98, 1.02)
    return x


@B("eagle", 5, 95)
def _(rng, i):
    """Large hawk: hoarse falling scream."""
    f = u(rng, 2500, 3000)
    return norm(syl(rng, u(rng, 900, 1500), [(0, f * 0.85), (0.12, f * 1.1), (0.4, f), (1, f * 0.62)], ((0, 0), (0.08, 1), (0.5, 0.8), (1, 0)), (1, 0.45, 0.2, 0.08), rasp=0.03, rasp_hz=75, noise_=0.35))


@B("flush", 6, 84)
def _(rng, i):
    """A bird breaks out of the bush: wing claps 9-14 a second."""
    sec = u(rng, 1.0, 1.8)
    n = N(sec)
    x = np.zeros(n)
    r = u(rng, 9, 14)
    t = 0.01
    while t < sec - 0.12:
        m = N(0.07)
        e = np.exp(-0.5 * ((np.arange(m) / FS - 0.018) / 0.010) ** 2)
        put(x, noise(m, rng, [(80, -6), (250, 0), (900, -4), (3000, -10), (9000, -24)]) * e, t * FS, np.exp(-t / (sec * 0.45)))
        t += 1 / r * u(rng, 0.93, 1.07)
    return fade(x + 0.2 * norm(crunch(n, rng, 300, lambda s: np.exp(-s / 0.15), 1500, 7000)), 0.002, 0.3)
