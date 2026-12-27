"""Voices of the seven species. Each is built from the size of the animal: the length of the vocal tract gives the
resonances, the mass gives the pitch, and real folds never vibrate regularly. No movie roar."""
from dsp import *
from reg import snd

CALLS = ["contact", "alarm", "threat", "attack", "pain", "death", "breath", "sniff", "chew", "drink", "young"]


def join(rng, parts, gaps):
    """Phrases one after another; gaps in seconds (may be negative)."""
    at, out = 0.0, np.zeros(N(sum(len(p) for p in parts) / FS + sum(max(0, g) for g in gaps) + 0.2))
    for i, p in enumerate(parts):
        put(out, p, at * FS)
        at += len(p) / FS + (gaps[i] if i < len(gaps) else 0)
    return out[:N(at + 0.05)]


def jet(rng, sec, shape, pts, tract=None, flutter=0.0, fl_hz=25, wet=0.0, G=None, rough=0.18):
    """Breath through nostrils or an open throat. flutter: the soft nostril walls vibrate (snort); wet: drops of slime."""
    n = N(sec)
    e = np.clip(curve(n, shape), 0, None)
    x = noise(n, rng, pts) * np.clip(1 + rough * slow(n, rng, 35) + 0.10 * slow(n, rng, 7), 0, 3)
    if flutter:
        f = fl_hz * (1 + 0.16 * slow(n, rng, 9)) * (0.75 + 0.5 * e / e.max())
        p = np.cumsum(f) / FS
        g = np.clip(np.sin(2 * np.pi * p) + 0.35 * np.sin(4 * np.pi * p + 1), -0.4, 2) + 0.4
        k = p.astype(int)
        g = g * np.exp(0.35 * rng.normal(size=k[-1] + 2)[k])
        x = x * (1 - flutter + flutter * g)
        x += flutter * 0.55 * lp(g - g.mean(), 260) * 1.2
    if tract is not None:
        x = tvfilt(x, formant_resp(tract[0], tract[1], G, 0.5, 0.05))
    x = norm(x * e)
    if wet:
        x += wet * norm(bubbles(n, rng, 90, 0.0012, 0.006, 1.6, circ=False, dens=lambda s: np.interp(s, np.arange(n) / FS, e / e.max()))) * e / e.max()
    return x


def chews(rng, size, crisp, count, period, grind=0.5):
    """Molars or a beak in plants: bite, tear, grinding under closed lips."""
    n = N(count * period + 0.4)
    x = np.zeros(n)
    at = 0.03
    for k in range(count):
        m = N(period * 0.8)
        d = period * 0.8
        b = lambda s: np.exp(-0.5 * ((s - d * 0.33) / (d * 0.16)) ** 2)
        y = norm(crunch(m, rng, 420 * crisp, b, 500 / size ** 0.35, 5200 / size ** 0.2, (0.001, 0.006), 2.0)) * 0.8
        y += norm(noise(m, rng, [(80, -8), (300 / size ** 0.3, 0), (1200, -4), (4500, -14), (12000, -34)]) * b(np.arange(m) / FS) * np.clip(1 + 0.6 * slow(m, rng, 40), 0, 3)) * grind
        y += norm(bubbles(m, rng, 60, 0.0015, 0.007, 1.5, circ=False, dens=lambda s: b(s - 0.06))) * 0.25
        put(x, fir(y, [(60, 0), (500, 0), (1800, -5), (6000, -16), (14000, -34)]), at * FS, rng.uniform(0.6, 1))
        at += period * rng.uniform(0.88, 1.12)
    return fade(x, 0.01, 0.1)


def drinks(rng, size, count, period):
    n = N(count * period + 0.6)
    x = np.zeros(n)
    at = 0.05
    r = 0.0035 * size ** 0.45
    for k in range(count):
        m = N(period * 0.7)
        t = np.arange(m) / FS
        d = m / FS
        e = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.5
        s = noise(m, rng, [(100, -14), (500, -3), (1500, 0), (5000, -9), (12000, -26)]) * e * np.clip(1 + 0.9 * slow(m, rng, 30), 0, 3) * 0.10
        s += norm(bubbles(m, rng, 130, r * 0.25, r, 1.4, circ=False, dens=lambda q: np.interp(q, t, e))) * 0.6
        put(x, s, at * FS, rng.uniform(0.6, 1))
        if rng.uniform() < 0.7:                               # the gulp
            f = rng.uniform(120, 190) / size ** 0.3
            q = T(0.12)
            put(x, np.sin(2 * np.pi * np.cumsum(f * (1 + 0.9 * (q / 0.12) ** 2)) / FS) * np.sin(np.pi * q / 0.12) ** 2, (at + d * 0.95) * FS, 0.5)
        at += period * rng.uniform(0.85, 1.2)
    x += norm(bubbles(n, rng, 25, 0.0006, 0.002, 1.8, circ=False)) * 0.12
    return fade(x, 0.02, 0.2)


def breathe(rng, L, sec_in, sec_out, rattle=0.0, rat_hz=22, low=0.0, wet=0.05):
    """A calm breath of a big chest: in through the nose, pause, a warm long out."""
    tr = tube(L, 8, 0.16, rng)
    a = jet(rng, sec_in, [(0, 0), (0.25, 0.55), (0.7, 0.8), (0.92, 0.3), (1, 0)], [(40, -16), (160, -6), (500, 0), (1800, -5), (5000, -14), (12000, -30)], tr, wet=wet * 0.5)
    b = jet(rng, sec_out, [(0, 0), (0.10, 1), (0.35, 0.62), (0.75, 0.18), (1, 0)], [(30, -10), (120, 0), (400, -1), (1200, -8), (4000, -20), (12000, -40)], tr, rattle, rat_hz, wet)
    if low:                                                    # a trace of voice in the end of the breath
        g = animal(rng, sec_out * 0.7, [(0, low * 1.1), (1, low * 0.85)], [(0, 0), (0.15, 1), (0.5, 0.4), (1, 0)], tr, 0.03, 0.2, 0.2, 0.25, air=0.5)
        put(b, norm(g), 0, 0.35)
    return join(rng, [a * 0.5, b], [sec_in * 0.12])


def sniffs(rng, L, count, period, sharp=0.0):
    tr = tube(L, 7, 0.2, rng)
    p = [jet(rng, period * rng.uniform(0.55, 0.75), [(0, 0), (0.35, 0.7), (0.75, 1), (0.95, 0.2), (1, 0)], [(60, -20), (300, -5), (900, 0), (3000, -3 + sharp), (8000, -12 + sharp), (15000, -30)], tr) * rng.uniform(0.6, 1) for _ in range(count)]
    return join(rng, p, [period * rng.uniform(0.25, 0.45) for _ in p])


def u(rng, a, b):
    return rng.uniform(a, b)


def V(sp, call, n, spl, ref, var=1.5):
    return snd(f"call_{sp}_{call}", n=n, group="Animals", spl=spl, var=var, ref=ref, verb=1.0 if call in ("contact", "alarm", "threat", "attack", "pain", "death", "young") else 0.35)


# ---------------------------------------------------------------- Triceratops, 7 t: rhinoceros and bull, only bigger

TL = 1.55


def tri_huff(rng, sec=0.5, force=1.0):
    """Air thrown out of a huge nose. The nostril walls slap."""
    return jet(rng, sec, [(0, 0), (0.05, 1), (0.3, 0.75), (0.7, 0.3), (1, 0)], [(40, -4), (140, 0), (500, -1), (1600, -5), (5000, -12), (13000, -26)], tube(0.75, 6, 0.2, rng), 0.62, u(rng, 19, 27), 0.10, rough=0.3) * force


@V("triceratops", "contact", 8, 92, 2)
def _(rng, i):
    sec = u(rng, 1.8, 3.6)
    f = u(rng, 31, 42)
    x = animal(rng, sec, [(0, f * 0.86), (0.25, f * 1.08), (0.6, f), (1, f * 0.8)], [(0, 0), (0.18, 0.75), (0.45, 1), (0.75, 0.6), (1, 0)], tube(TL, 12, 0.10, rng), 0.022, 0.16,
               [(0, 0.2), (0.5, 0.05), (1, 0.5)], [(0, 0.12), (0.6, 0.05), (1, 0.3)], air=0.25, G=[-1.6 * k for k in range(12)], low=0.6, mouth=[(0, 0.05), (0.4, u(rng, 0.1, 0.35)), (1, 0.03)], flutter=0.16)
    t = np.arange(len(x)) / FS
    x = norm(x) + 0.35 * np.sin(2 * np.pi * np.cumsum(f * 0.5 * (1 + 0.04 * slow(len(x), rng, 3))) / FS) * np.sin(np.pi * t / t[-1]) ** 1.5     # infrasonic half pitch: felt
    if i % 3 == 0:
        x = join(rng, [x, 0.4 * jet(rng, 0.7, [(0, 0), (0.1, 1), (1, 0)], [(60, 0), (400, 0), (2000, -10), (9000, -30)], tube(TL, 6, 0.2, rng), 0.3, 21)], [-0.25])
    return x


@V("triceratops", "alarm", 8, 104, 1.5)
def _(rng, i):
    k = [1, 2, 1, 3, 2, 1, 2, 1][i]
    return join(rng, [tri_huff(rng, u(rng, 0.32, 0.6), u(rng, 0.75, 1)) for _ in range(k)], [u(rng, 0.16, 0.4) for _ in range(k)])


@V("triceratops", "threat", 7, 106, 2)
def _(rng, i):
    sec = u(rng, 1.4, 2.6)
    f = u(rng, 48, 60)
    g = animal(rng, sec, [(0, f * 0.8), (0.3, f * 1.12), (0.7, f), (1, f * 0.7)], [(0, 0), (0.12, 0.8), (0.5, 1), (0.85, 0.7), (1, 0)], tube(TL * 0.95, 12, 0.10, rng), 0.03, 0.2,
               [(0, 0.3), (0.4, 0.7), (1, 0.8)], [(0, 0.3), (0.5, 0.5), (1, 0.75)], air=0.55, G=[-1.4 * k for k in range(12)], low=0.5, mouth=[(0, 0.15), (0.5, 0.55), (1, 0.2)], flutter=0.2, fl_hz=14)
    return join(rng, [norm(g), tri_huff(rng, u(rng, 0.45, 0.7), 0.85)], [u(rng, -0.12, 0.05)])


@V("triceratops", "attack", 6, 112, 2)
def _(rng, i):
    sec = u(rng, 1.2, 2.0)
    f = u(rng, 66, 84)
    g = animal(rng, sec, [(0, f * 0.7), (0.18, f * 1.2), (0.55, f * 1.05), (1, f * 0.6)], [(0, 0), (0.08, 0.9), (0.4, 1), (0.8, 0.7), (1, 0)], tube(TL * 0.9, 12, 0.10, rng), 0.03, 0.2,
               [(0, 0.2), (0.4, 0.75), (1, 0.6)], [(0, 0.3), (0.35, 0.65), (1, 0.8)], oq=0.5, air=0.8, G=[-1.0 * k for k in range(12)], low=0.35, mouth=[(0, 0.3), (0.3, 1), (0.8, 0.8), (1, 0.3)], flutter=0.22, fl_hz=16)
    return join(rng, [tri_huff(rng, 0.3, 0.7), norm(sat(g, 1.6)), tri_huff(rng, 0.45, 0.7)], [-0.08, -0.1])


@V("triceratops", "pain", 6, 108, 2)
def _(rng, i):
    sec = u(rng, 0.8, 1.5)
    f = u(rng, 105, 145)
    g = animal(rng, sec, [(0, f * 0.7), (0.12, f * 1.25), (0.4, f * 1.1), (0.7, f * 0.85), (1, f * 0.5)], [(0, 0), (0.06, 1), (0.5, 0.85), (0.8, 0.45), (1, 0)], tube(TL * 0.9, 12, 0.10, rng), 0.03, 0.2,
               [(0, 0), (0.45, 0.3), (0.55, 0.9), (1, 0.7)], [(0, 0.15), (0.4, 0.35), (1, 0.6)], air=0.7, G=[-1.2 * k for k in range(12)], low=0.3, mouth=[(0, 0.4), (0.25, 1), (1, 0.35)], flutter=0.2)
    return norm(g)


@V("triceratops", "death", 4, 100, 2)
def _(rng, i):
    sec = u(rng, 2.6, 3.8)
    f = u(rng, 58, 74)
    g = animal(rng, sec, [(0, f), (0.1, f * 1.1), (0.45, f * 0.75), (1, f * 0.36)], [(0, 0), (0.05, 1), (0.3, 0.7), (0.65, 0.35), (1, 0)], tube(TL, 12, 0.10, rng), 0.04, 0.25,
               [(0, 0.2), (0.4, 0.6), (1, 0.9)], [(0, 0.2), (0.5, 0.5), (1, 0.8)], air=[(0, 0.5), (1, 2.2)], G=[-1.4 * k for k in range(12)], low=0.5, mouth=[(0, 0.6), (0.4, 0.5), (1, 0.2)], flutter=0.25)
    b = jet(rng, 2.2, [(0, 0), (0.12, 1), (0.5, 0.4), (1, 0)], [(40, 0), (300, 0), (1200, -8), (5000, -24)], tube(TL, 7, 0.2, rng), 0.35, 15, 0.1)
    return join(rng, [norm(g), 0.42 * b], [-0.5])


V("triceratops", "breath", 6, 78, 1.5)(lambda rng, i: breathe(rng, TL, u(rng, 1.1, 1.5), u(rng, 1.6, 2.4), 0.16, 17, 30))
V("triceratops", "sniff", 6, 74, 1.5)(lambda rng, i: sniffs(rng, 0.9, int(rng.integers(2, 5)), 0.5))
V("triceratops", "chew", 6, 72, 1.5)(lambda rng, i: chews(rng, 5, 1.2, int(rng.integers(3, 5)), u(rng, 0.62, 0.8), 0.7))
V("triceratops", "drink", 5, 72, 1.5)(lambda rng, i: drinks(rng, 5, int(rng.integers(2, 5)), u(rng, 0.8, 1.1)))


@V("triceratops", "young", 6, 88, 1)
def _(rng, i):
    sec = u(rng, 0.45, 0.95)
    f = u(rng, 125, 175)
    return animal(rng, sec, [(0, f * 0.85), (0.3, f * 1.15), (1, f * 0.75)], [(0, 0), (0.12, 1), (0.6, 0.7), (1, 0)], tube(0.62, 7, 0.10, rng), 0.02, 0.12, [(0, 0), (0.7, 0.1), (1, 0.6)], 0.08, air=0.35, low=0.4,
                  mouth=[(0, 0.1), (0.4, 0.6), (1, 0.1)])


# ---------------------------------------------------------------- Parasaurolophus: a horn of flesh and bone

def crest(rng, sec, f0, amp, L=2.7, bright=0.5, loss=0.86, rough=0.0, air=0.08, sub=0.0, buzz=0.45, half=True):
    """The folds feed a folded tube closed below and open at the nostrils: resonances at odd multiples of c/4L (32, 97, 162, 227 Hz
    for 2.7 m). When the pitch glides across a resonance the tone swells, as on a natural horn. Loud tones steepen on the way (brass)."""
    n = N(sec)
    f = np.exp(curve(n, [(t, np.log(v)) for t, v in f0]))
    e = np.clip(curve(n, amp), 0, None) * np.clip(1 + 0.07 * slow(n, rng, 7), 0, 2)
    vib = 1 + 0.006 * np.sin(2 * np.pi * np.cumsum(5.2 + slow(n, rng, 1)) / FS) * np.clip(np.linspace(-0.5, 1.5, n), 0, 1)
    g, op = folds(rng, f * vib, 0.007, 0.05, sub, rough, 0.7, buzz)
    x = g * e ** 1.2 + noise(n, rng, [(60, -12), (400, 0), (2500, -4), (9000, -18)]) * air * (0.3 + 0.7 * op) * np.sqrt(e)
    D = 2 * L / 350.0 * FS
    d = int(D) - 2
    k = np.array([0.02, 0.08, 0.80, 0.08, 0.02])              # wall losses grow with frequency
    a = np.zeros(d + 5)
    a[0] = 1
    a[d:d + 5] += loss * k * (1 if half else -1)
    y = signal.lfilter([1.0], a, np.concatenate([x, np.zeros(N(0.25))]))
    y = y / (np.abs(y).max() + 1e-9)
    # Nonlinear steepening: pressure crests travel faster.
    m = len(y)
    y = np.interp(np.arange(m) + bright * 26 * y, np.arange(m), y)
    y = np.gradient(y) * (16 + 14 * bright) + 0.30 * y                         # radiation from the nostrils favours the overtones
    # Soft throat and cheeks around the tube.
    return fade(fir(y, [(25, -8), (70, -1), (300, 2), (900, 2), (1500, -1), (3200, -10), (8000, -30)]), 0.004, 0.12)


def parts(L):
    return [(2 * k + 1) * 350 / (4 * L) for k in range(9)]


@V("parasaurolophus", "contact", 8, 100, 1.5)
def _(rng, i):
    L = u(rng, 2.45, 2.95)
    M = parts(L)
    sec = u(rng, 1.6, 3.2)
    form = [
        ([(0, M[1] * 0.93), (0.12, M[1]), (0.55, M[1] * 1.01), (0.7, M[2] * 0.96), (0.9, M[2]), (1, M[2] * 0.93)], [(0, 0), (0.15, 0.7), (0.5, 0.9), (0.62, 0.6), (0.78, 1), (1, 0)]),
        ([(0, M[2] * 0.92), (0.15, M[2]), (0.7, M[2] * 0.99), (1, M[1] * 1.15)], [(0, 0), (0.12, 0.9), (0.6, 1), (0.85, 0.5), (1, 0)]),
        ([(0, M[1] * 0.96), (0.2, M[1] * 1.02), (0.8, M[1]), (1, M[1] * 0.88)], [(0, 0), (0.25, 0.8), (0.6, 1), (1, 0)]),
        ([(0, M[2] * 0.95), (0.25, M[3] * 0.97), (0.55, M[3]), (0.75, M[2]), (1, M[2] * 0.9)], [(0, 0), (0.15, 0.7), (0.4, 1), (0.8, 0.7), (1, 0)]),
    ][i % 4]
    return crest(rng, sec, *form, L, u(rng, 0.25, 0.5), air=0.10, rough=0.02)


@V("parasaurolophus", "alarm", 7, 116, 1.5)
def _(rng, i):
    """Trumpeting: short rising blasts, bright and a little torn."""
    L = u(rng, 2.45, 2.9)
    M = parts(L)
    k = int(rng.integers(2, 5))
    p = []
    for j in range(k):
        a, b = M[2 if j == 0 else 3], M[int(rng.integers(3, 5))]
        s = u(rng, 0.34, 0.6) if j < k - 1 else u(rng, 0.8, 1.4)
        p.append(crest(rng, s, [(0, a * 0.93), (0.22, b * 0.99), (0.75, b * 1.01), (1, b * 0.88)], [(0, 0), (0.08, 0.9), (0.6, 1), (1, 0)], L, u(rng, 0.8, 1.2), rough=[0.05, 0.16, 0.1][j % 3], buzz=0.8, air=0.14) * u(rng, 0.8, 1))
    return join(rng, p, [u(rng, -0.12, 0.08) for _ in p])


@V("parasaurolophus", "threat", 5, 104, 1.5)
def _(rng, i):
    L = u(rng, 2.6, 2.95)
    M = parts(L)
    x = crest(rng, u(rng, 1.0, 1.7), [(0, M[1] * 0.9), (0.3, M[1]), (1, M[1] * 0.75)], [(0, 0), (0.1, 1), (0.6, 0.9), (1, 0)], L, 1.0, rough=0.35, sub=0.6, air=0.3, buzz=1.0)
    return join(rng, [norm(x), 0.6 * jet(rng, 0.45, [(0, 0), (0.08, 1), (1, 0)], [(80, 0), (600, 0), (2500, -8), (9000, -24)], tube(1.2, 6, 0.2, rng), 0.45, 26)], [-0.15])


@V("parasaurolophus", "attack", 4, 108, 1.5)
def _(rng, i):
    M = parts(2.7)
    return crest(rng, u(rng, 0.7, 1.1), [(0, M[2]), (0.2, M[3]), (1, M[1])], [(0, 0), (0.08, 1), (0.6, 0.9), (1, 0)], 2.7, 1.3, rough=0.4, sub=0.4, air=0.3, buzz=1.0)


@V("parasaurolophus", "pain", 6, 112, 1.5)
def _(rng, i):
    L = u(rng, 2.45, 2.9)
    M = parts(L)
    return crest(rng, u(rng, 0.7, 1.4), [(0, M[3]), (0.15, M[5] * 0.98), (0.5, M[4]), (0.8, M[3]), (1, M[2])], [(0, 0), (0.06, 1), (0.5, 0.8), (1, 0)], L, 1.2, rough=0.30, sub=0.35, air=0.28, buzz=0.9)


@V("parasaurolophus", "death", 4, 102, 1.5)
def _(rng, i):
    L = u(rng, 2.5, 2.9)
    M = parts(L)
    return crest(rng, u(rng, 2.6, 3.6), [(0, M[2]), (0.3, M[2] * 0.96), (0.5, M[1]), (0.8, M[1] * 0.85), (1, M[0] * 1.3)], [(0, 0), (0.05, 1), (0.3, 0.7), (0.6, 0.45), (1, 0)], L, 0.5, rough=0.2, sub=0.3, air=0.5)


V("parasaurolophus", "breath", 6, 76, 1.2)(lambda rng, i: breathe(rng, 2.0, u(rng, 0.9, 1.3), u(rng, 1.4, 2.0), 0.08, 20, 0))
V("parasaurolophus", "sniff", 5, 71, 1.2)(lambda rng, i: sniffs(rng, 1.4, int(rng.integers(2, 5)), 0.42))
V("parasaurolophus", "chew", 6, 70, 1.2)(lambda rng, i: chews(rng, 2.6, 1.5, int(rng.integers(3, 6)), u(rng, 0.48, 0.62), 0.6))
V("parasaurolophus", "drink", 5, 70, 1.2)(lambda rng, i: drinks(rng, 3, int(rng.integers(3, 6)), u(rng, 0.6, 0.85)))


@V("parasaurolophus", "young", 8, 94, 1)
def _(rng, i):
    """Short crest, 0.8-1.2 m of tube: higher, thinner, voice still breaks."""
    L = u(rng, 0.8, 1.2)
    M = parts(L)
    s = u(rng, 0.4, 1.0)
    a = [(0, M[1] * 0.9), (0.25, M[1] * 1.03), (0.6, M[1]), (0.75, M[2] * 0.98), (1, M[1] * 0.95)] if i % 2 else [(0, M[1] * 0.85), (0.4, M[1] * 1.04), (1, M[1] * 0.85)]
    return crest(rng, s, a, [(0, 0), (0.12, 0.9), (0.6, 1), (1, 0)], L, 0.35, loss=0.72, air=0.16, rough=0.04)


# ---------------------------------------------------------------- Tyrannosaurus: closed mouth, inflated throat

def boom(rng, sec, f, rattle=0.3, over=1.0):
    """One boom of crocodile and bittern kind. Nearly pure tone from an inflated gullet; skin and air sacs shiver at the end.
    Overtones are weak but let small loudspeakers hint at what the chest feels."""
    n = N(sec)
    t = np.linspace(0, 1, n)
    fr = f * curve(n, [(0, 0.80), (0.22, 1.05), (0.55, 1.0), (1, 0.72)]) * (1 + 0.012 * slow(n, rng, 5))
    e = np.clip(curve(n, [(0, 0), (0.14, 0.55), (0.32, 1), (0.6, 0.75), (1, 0)]), 0, 1)
    ph = 2 * np.pi * np.cumsum(fr) / FS
    x = np.zeros(n)
    for h, a in ((1, 1.0), (2, 0.42 * over), (3, 0.26 * over), (4, 0.15 * over), (5, 0.10 * over), (6, 0.06 * over), (7, 0.035 * over), (9, 0.02 * over)):
        x += a * np.sin(h * ph + rng.uniform(0, 6.28)) * e ** (1 + 0.28 * (h - 1)) * np.clip(1 + 0.12 * h ** 0.5 * slow(n, rng, 9), 0, 3)
    # Water dance: the back trembles, 17-23 Hz.
    tr = curve(n, [(0, 0), (0.35, 0.25), (0.8, 1), (1, 0.6)]) * rattle
    q = 2 * np.pi * np.cumsum(u(rng, 17, 22) * (1 + 0.06 * slow(n, rng, 4))) / FS
    x *= 1 - tr * 0.5 * (0.5 + 0.5 * np.sin(q)) ** 2
    pulses = np.clip(np.sin(q), 0, 1) ** 5
    x += rattle * 0.42 * tvfilt(noise(n, rng, [(60, 0), (900, -8), (4000, -26)]) * pulses * e, formant_resp(*tube(2.0, 9, 0.12, rng), low=0.4)) * 3
    x += 0.05 * noise(n, rng, [(40, 0), (180, 0), (500, -14), (3000, -40)]) * e
    return x


@V("trex", "contact", 7, 103, 3)
def _(rng, i):
    k = [2, 3, 1, 4, 2, 3, 1][i]
    f = u(rng, 33, 41)
    p = [boom(rng, u(rng, 1.1, 1.7), f * u(rng, 0.96, 1.04), 0.35, 1.5) * (0.7 + 0.3 * min(1, j / 1.5)) for j in range(k)]
    inhale = 0.10 * jet(rng, 0.9, [(0, 0), (0.6, 1), (1, 0)], [(80, -6), (300, 0), (1500, -8), (6000, -26)], tube(1.9, 7, 0.2, rng))
    return join(rng, [inhale] + p, [0.12] + [u(rng, 0.22, 0.5) for _ in p])


def croc_growl(rng, sec, rate, L, amp, chaos=0.3, air=0.5):
    """Slow separate pulses of heavy folds ringing in the throat: you can count them."""
    n = N(sec)
    f = rate * curve(n, [(0, 0.8), (0.3, 1.15), (0.7, 1), (1, 0.6)]) * (1 + 0.10 * chaos * slow(n, rng, 12) + 0.03 * slow(n, rng, 3))
    ph = np.cumsum(f) / FS
    k = ph.astype(int)
    p = ph - k
    g = np.exp(-p / 0.10) * (1 - np.exp(-p / 0.008)) * np.exp(0.35 * rng.normal(size=k[-1] + 2)[k])
    e = np.clip(curve(n, amp), 0, None)
    x = (hp(g, 20) * 0.7 + g * noise(n, rng, [(40, 0), (400, 0), (2500, -10), (9000, -28)]) * 0.55) * e + 0.10 * air * noise(n, rng, [(100, -4), (600, 0), (3000, -6), (10000, -20)]) * e
    return tvfilt(x, formant_resp(*tube(L, 14, 0.10, rng), G=[-1.5 * k for k in range(14)], low=0.7, leak=0.03))


def hiss(rng, sec, L=1.8, shape=((0, 0), (0.12, 0.8), (0.4, 1), (0.8, 0.5), (1, 0)), hi=0):
    return jet(rng, sec, list(shape), [(60, -16), (250, -6), (900, 0), (2600, -1 + hi), (6000, -7 + hi), (14000, -22 + hi)], tube(L, 9, 0.14, rng), 0.12, 24, 0.05, rough=0.22, G=[-0.9 * k for k in range(9)])


@V("trex", "threat", 6, 107, 3)
def _(rng, i):
    s = u(rng, 2.2, 3.6)
    g = norm(croc_growl(rng, s, u(rng, 23, 31), 1.95, [(0, 0), (0.2, 0.7), (0.6, 1), (0.9, 0.6), (1, 0)], 0.5))
    put(g, norm(boom(rng, s * 0.8, u(rng, 34, 40), 0.5)), N(s * 0.08), 0.5)
    return join(rng, [g, 0.35 * hiss(rng, u(rng, 0.9, 1.4))], [-0.5])


@V("trex", "alarm", 5, 100, 3)
def _(rng, i):
    """Surprise: a deep cough of air and a low hum."""
    a = jet(rng, 0.55, [(0, 0), (0.05, 1), (0.35, 0.5), (1, 0)], [(30, 0), (120, 0), (500, -4), (2000, -12), (8000, -30)], tube(1.95, 8, 0.16, rng), 0.35, 16, 0.06)
    return join(rng, [a, 0.8 * norm(boom(rng, u(rng, 0.9, 1.3), 40, 0.2))], [-0.1])


@V("trex", "attack", 6, 113, 3)
def _(rng, i):
    """Rush: explosive breath, torn low growl, jaws. Never a roar."""
    from steps import jaw_clap
    s = u(rng, 0.9, 1.5)
    g = norm(croc_growl(rng, s, u(rng, 38, 50), 1.8, [(0, 0), (0.06, 1), (0.6, 0.8), (1, 0)], 0.9, 1.4))
    h = hiss(rng, s, 1.7, [(0, 0), (0.05, 1), (0.5, 0.7), (1, 0)], 2)
    x = norm(sat(g + 0.45 * h, 1.7))
    return join(rng, [x, 0.75 * norm(jaw_clap(rng, i))], [-u(rng, 0.0, 0.2)])


@V("trex", "pain", 5, 108, 3)
def _(rng, i):
    s = u(rng, 0.8, 1.4)
    f = u(rng, 62, 82)
    g = animal(rng, s, [(0, f * 0.8), (0.12, f * 1.3), (0.5, f), (1, f * 0.55)], [(0, 0), (0.05, 1), (0.5, 0.8), (1, 0)], tube(1.85, 13, 0.10, rng), 0.03, 0.25, [(0, 0.4), (1, 0.9)], [(0, 0.4), (0.5, 0.7), (1, 0.8)],
               air=1.0, G=[-1.3 * k for k in range(13)], low=0.5, mouth=[(0, 0.2), (0.3, 0.75), (1, 0.2)], flutter=0.25, fl_hz=15)
    return join(rng, [norm(g), 0.4 * hiss(rng, 0.8)], [-0.3])


@V("trex", "death", 4, 103, 3)
def _(rng, i):
    s = u(rng, 3.4, 4.6)
    g = norm(croc_growl(rng, s, u(rng, 24, 30), 2.0, [(0, 0), (0.05, 1), (0.35, 0.6), (0.7, 0.3), (1, 0)], 0.9, 1.6))
    h = 0.4 * jet(rng, s * 0.9, [(0, 0), (0.1, 0.8), (0.5, 0.5), (1, 0)], [(40, 0), (250, 0), (1200, -8), (6000, -26)], tube(2.0, 8, 0.2, rng), 0.4, 13, 0.12)
    put(g, h, N(0.3), 1)
    put(g, norm(boom(rng, 1.6, 30, 0.6)), 0, 0.7)
    return g


V("trex", "breath", 7, 84, 2)(lambda rng, i: breathe(rng, 1.95, u(rng, 1.4, 1.9), u(rng, 2.0, 3.0), 0.22, 14, 24 if i % 2 else 0, 0.08))
V("trex", "sniff", 6, 80, 2)(lambda rng, i: sniffs(rng, 1.1, int(rng.integers(2, 5)), u(rng, 0.55, 0.75), 1))


@V("trex", "chew", 6, 82, 2)
def _(rng, i):
    """Tearing meat, cracking bone, wet gulp."""
    n = N(u(rng, 1.5, 2.3))
    x = np.zeros(n)
    t = np.arange(n) / FS
    e = np.interp(t, [0, 0.15, 0.6, 0.8, n / FS], [0, 0.5, 1, 0.1, 0]) * np.clip(1 + 0.8 * slow(n, rng, 16), 0, 3)
    x += norm(crunch(n, rng, 420, lambda s: np.clip(np.interp(s, t, e), 0, 1), 350, 3500, (0.001, 0.005))) * 0.5
    x += norm(noise(n, rng, [(80, -6), (350, 0), (1400, -5), (6000, -20)]) * e) * 0.45
    for _ in range(int(rng.integers(1, 4))):
        a = u(rng, 0.5, 1.3)
        put(x, modes(N(0.2), u(rng, 260, 420) * np.array([1, 1.7, 2.8, 4.4]), [0.012, 0.009, 0.006, 0.004], [1, 0.9, 0.7, 0.5], rng), a * FS, 0.5)
        put(x, norm(click(1.0, rng, 700, 7000)), a * FS, 0.7)
    x += norm(bubbles(n, rng, 80, 0.002, 0.010, 1.5, circ=False, dens=lambda s: np.exp(-0.5 * ((s - 1.1) / 0.3) ** 2))) * 0.45
    return fade(x, 0.01, 0.15)


V("trex", "drink", 5, 76, 2)(lambda rng, i: drinks(rng, 7, int(rng.integers(2, 4)), u(rng, 1.0, 1.4)))


@V("trex", "young", 5, 88, 1)
def _(rng, i):
    """Crocodile-like yelps, falling."""
    p = []
    for _ in range(int(rng.integers(2, 5))):
        f = u(rng, 280, 380)
        p.append(animal(rng, u(rng, 0.12, 0.2), [(0, f * 1.3), (0.2, f * 1.4), (1, f * 0.6)], [(0, 0), (0.12, 1), (1, 0)], tube(0.45, 6, 0.1, rng), 0.02, 0.1, 0.1, 0.12, air=0.4, low=0.4))
    return join(rng, p, [u(rng, 0.12, 0.3) for _ in p])


# ---------------------------------------------------------------- Deinonychus: raven, hawk and a cold hiss

DL = 0.30


def rattle(rng, count, rate, f):
    """Raven knocking: hollow clicks of the syrinx in a throat of 30 cm."""
    x = np.zeros(N(count / rate * 1.5 + 0.25))
    t = 0.01
    for k in range(count):
        ff = f * u(rng, 0.96, 1.05)
        c = modes(N(0.05), ff * np.array([1, 2.3, 3.7, 5.6]), [0.007, 0.004, 0.003, 0.002], [1, 0.55, 0.35, 0.2], rng)
        put(x, c, t * FS, 0.5 + 0.5 * np.sin(np.pi * (k + 0.7) / (count + 0.4)))
        put(x, norm(click(0.5, rng, 900, 8000)), t * FS, 0.35)
        t += (1 / rate) * u(rng, 0.86, 1.16)
    return x[:N(t + 0.08)]


def kraa(rng, sec, f, chaos, air=0.6, mouth=1.0, bend=1.15):
    return animal(rng, sec, [(0, f * 0.85), (0.15, f * bend), (0.6, f), (1, f * 0.7)], [(0, 0), (0.07, 1), (0.6, 0.85), (1, 0)], tube(DL, 7, 0.09, rng), 0.03, 0.2, [(0, 0.2), (0.5, 0.6), (1, 0.4)], [(0, chaos * 0.7), (0.4, chaos), (1, chaos)],
                  oq=0.5, air=air, G=[-0.8 * k for k in range(7)], low=0.15, mouth=[(0, 0.4 * mouth), (0.25, mouth), (1, 0.4 * mouth)], flutter=0.2, fl_hz=30, leak=0.05,
                  air_pts=[(100, -20), (700, -4), (2500, 0), (7000, -5), (14000, -18)])


@V("deinonychus", "contact", 8, 76, 1)
def _(rng, i):
    if i % 2 == 0:                                             # soft chirps with closed beak-like lips
        p = []
        for _ in range(int(rng.integers(1, 4))):
            f = u(rng, 520, 760)
            p.append(animal(rng, u(rng, 0.09, 0.17), [(0, f * 0.85), (0.35, f * 1.18), (1, f * 0.72)], [(0, 0), (0.3, 1), (1, 0)], tube(DL, 5, 0.12, rng), 0.012, 0.08, 0.15, 0.05, sharp=0.4, air=0.25, low=0.5, flutter=0.12, fl_hz=40))
        return join(rng, p, [u(rng, 0.09, 0.22) for _ in p])
    return rattle(rng, int(rng.integers(4, 9)), u(rng, 11, 17), u(rng, 900, 1350))


@V("deinonychus", "alarm", 7, 98, 1)
def _(rng, i):
    k = int(rng.integers(1, 4))
    return join(rng, [norm(kraa(rng, u(rng, 0.22, 0.4), u(rng, 330, 430), 0.45)) * u(rng, 0.8, 1) for _ in range(k)], [u(rng, 0.10, 0.24) for _ in range(k)])


@V("deinonychus", "threat", 7, 90, 1)
def _(rng, i):
    h = hiss(rng, u(rng, 0.9, 1.7), 0.34, [(0, 0), (0.15, 0.7), (0.5, 1), (0.85, 0.6), (1, 0)], 5)
    if i % 2:
        return join(rng, [0.8 * rattle(rng, int(rng.integers(6, 12)), u(rng, 17, 24), u(rng, 700, 1000)), h], [-0.05])
    g = norm(kraa(rng, 0.7, u(rng, 150, 200), 0.8, 1.0, 0.4, 1.05))
    return join(rng, [0.7 * g, h], [-0.35])


@V("deinonychus", "attack", 6, 103, 1)
def _(rng, i):
    """Hoarse hawk scream, two sources of the syrinx beat against each other."""
    s = u(rng, 0.5, 0.9)
    f = u(rng, 620, 820)
    a = norm(kraa(rng, s, f, 0.35, 0.8, 1.0, 1.35))
    b = norm(kraa(rng, s, f * u(rng, 1.31, 1.46), 0.5, 0.8, 1.0, 1.2))
    return a + 0.55 * b


@V("deinonychus", "pain", 6, 101, 1)
def _(rng, i): return norm(kraa(rng, u(rng, 0.3, 0.6), u(rng, 700, 950), 0.5, 0.9, 1, 1.45))


@V("deinonychus", "death", 4, 90, 1)
def _(rng, i): return join(rng, [norm(kraa(rng, 0.7, 420, 0.6, 1.2, 0.8, 1.2)), 0.35 * hiss(rng, 1.2, 0.34, [(0, 0), (0.1, 1), (1, 0)], 0), 0.15 * rattle(rng, 4, 7, 800)], [-0.2, -0.5])


V("deinonychus", "breath", 5, 58, 1)(lambda rng, i: breathe(rng, 0.36, 0.45, 0.6, 0.05, 30, 0, 0))
V("deinonychus", "sniff", 5, 56, 1)(lambda rng, i: sniffs(rng, 0.3, int(rng.integers(2, 6)), 0.2, 3))
V("deinonychus", "chew", 5, 64, 1)(lambda rng, i: chews(rng, 0.9, 0.9, int(rng.integers(3, 6)), 0.28, 0.6))
V("deinonychus", "drink", 4, 58, 1)(lambda rng, i: drinks(rng, 0.7, int(rng.integers(3, 6)), 0.45))


@V("deinonychus", "young", 5, 74, 1)
def _(rng, i):
    p = []
    for _ in range(int(rng.integers(2, 6))):
        f = u(rng, 1500, 2100)
        p.append(animal(rng, u(rng, 0.06, 0.1), [(0, f), (0.4, f * 1.25), (1, f * 0.8)], [(0, 0), (0.3, 1), (1, 0)], tube(0.13, 3, 0.12, rng), 0.01, 0.08, 0, 0.04, sharp=0.3, air=0.2, low=0.5))
    return join(rng, p, [u(rng, 0.07, 0.15) for _ in p])


# ---------------------------------------------------------------- Pachycephalosaurus, 420 kg: red deer bark, short grunts

PL = 0.52


def bark(rng, f, sec=0.26, chaos=0.4):
    return norm(animal(rng, sec, [(0, f * 0.8), (0.12, f * 1.3), (0.5, f), (1, f * 0.55)], [(0, 0), (0.07, 1), (0.35, 0.8), (1, 0)], tube(PL, 8, 0.10, rng), 0.03, 0.2, [(0, 0.1), (0.5, 0.6), (1, 0.6)], [(0, chaos * 0.6), (0.5, chaos), (1, chaos)],
                       oq=0.48, air=[(0, 1.0), (0.3, 0.5), (1, 1.4)], G=[-1.0 * k for k in range(8)], low=0.25, mouth=[(0, 0.4), (0.2, 1), (1, 0.4)], leak=0.04))


@V("pachycephalosaurus", "alarm", 8, 104, 1)
def _(rng, i):
    k = [1, 1, 2, 1, 3, 2, 1, 2][i]
    f = u(rng, 170, 230)
    return join(rng, [bark(rng, f * u(rng, 0.93, 1.07), u(rng, 0.2, 0.34)) * u(rng, 0.75, 1) for _ in range(k)], [u(rng, 0.22, 0.55) for _ in range(k)])


@V("pachycephalosaurus", "contact", 7, 80, 1)
def _(rng, i):
    f = u(rng, 78, 105)
    p = [animal(rng, u(rng, 0.13, 0.24), [(0, f), (0.4, f * 1.12), (1, f * 0.82)], [(0, 0), (0.2, 1), (1, 0)], tube(PL, 7, 0.12, rng), 0.03, 0.18, 0.25, 0.12, air=0.35, low=0.6, mouth=[(0, 0.1), (0.5, 0.35), (1, 0.05)]) for _ in range(int(rng.integers(1, 5)))]
    return join(rng, p, [u(rng, 0.1, 0.28) for _ in p])


@V("pachycephalosaurus", "threat", 6, 94, 1)
def _(rng, i):
    f = u(rng, 62, 82)
    g = animal(rng, u(rng, 0.8, 1.5), [(0, f * 0.8), (0.35, f * 1.25), (1, f * 0.8)], [(0, 0), (0.15, 0.9), (0.7, 1), (1, 0)], tube(PL, 9, 0.10, rng), 0.03, 0.22, [(0, 0.4), (1, 0.8)], [(0, 0.35), (1, 0.6)], air=0.5, G=[-1.1 * k for k in range(9)], low=0.4,
               mouth=[(0, 0.15), (0.6, 0.6), (1, 0.2)], flutter=0.2, fl_hz=16)
    return join(rng, [norm(g), 0.7 * jet(rng, 0.3, [(0, 0), (0.08, 1), (1, 0)], [(80, -4), (400, 0), (2000, -5), (9000, -20)], tube(0.4, 6, 0.2, rng), 0.5, 30)], [-0.05])


@V("pachycephalosaurus", "attack", 5, 101, 1)
def _(rng, i): return join(rng, [bark(rng, 150, 0.4, 0.7), 0.8 * bark(rng, 125, 0.35, 0.8)], [-0.08])


@V("pachycephalosaurus", "pain", 5, 103, 1)
def _(rng, i): return bark(rng, u(rng, 260, 340), u(rng, 0.4, 0.8), 0.5)


@V("pachycephalosaurus", "death", 4, 92, 1)
def _(rng, i):
    s = u(rng, 1.3, 2.0)
    return animal(rng, s, [(0, 190), (0.15, 210), (0.5, 120), (1, 55)], [(0, 0), (0.05, 1), (0.4, 0.6), (1, 0)], tube(PL, 8, 0.10, rng), 0.04, 0.25, [(0, 0.2), (1, 0.9)], [(0, 0.3), (1, 0.8)], air=[(0, 0.5), (1, 2.5)], G=[-1.2 * k for k in range(8)],
                  mouth=[(0, 0.8), (1, 0.2)], flutter=0.25)


V("pachycephalosaurus", "breath", 5, 66, 1)(lambda rng, i: breathe(rng, 0.6, u(rng, 0.6, 0.9), u(rng, 0.8, 1.2), 0.08, 24, 0))
V("pachycephalosaurus", "sniff", 5, 64, 1)(lambda rng, i: sniffs(rng, 0.45, int(rng.integers(2, 6)), 0.28, 2))
V("pachycephalosaurus", "chew", 6, 64, 1)(lambda rng, i: chews(rng, 1.4, 1.6, int(rng.integers(3, 7)), u(rng, 0.34, 0.44), 0.45))
V("pachycephalosaurus", "drink", 4, 62, 1)(lambda rng, i: drinks(rng, 1.4, int(rng.integers(3, 6)), 0.6))


@V("pachycephalosaurus", "young", 5, 82, 1)
def _(rng, i): return join(rng, [bark(rng, u(rng, 380, 480), 0.16, 0.12) for _ in range(int(rng.integers(1, 4)))], [0.2, 0.25, 0.2])


# ---------------------------------------------------------------- Ankylosaurus, 6 t: long winding nose, growl from a barrel

AL = 1.35


def nose(rng, sec, hz=17, amp=1.0):
    """Breath through looped nasal passages: many close resonances and a slow rattle."""
    return amp * jet(rng, sec, [(0, 0), (0.15, 0.9), (0.45, 1), (0.8, 0.4), (1, 0)], [(40, -4), (150, 0), (500, -2), (1500, -8), (5000, -18), (12000, -34)], tube(2.6, 14, 0.07, rng, 0.1), 0.55, hz, 0.12, rough=0.25, G=[-0.9 * k for k in range(14)])


@V("ankylosaurus", "contact", 7, 88, 2)
def _(rng, i):
    f = u(rng, 38, 50)
    g = animal(rng, u(rng, 0.9, 1.9), [(0, f * 0.9), (0.4, f * 1.1), (1, f * 0.8)], [(0, 0), (0.2, 0.9), (0.6, 1), (1, 0)], tube(AL, 11, 0.10, rng), 0.03, 0.2, [(0, 0.3), (1, 0.6)], [(0, 0.15), (1, 0.35)], air=0.4, low=0.7, G=[-1.7 * k for k in range(11)],
               mouth=[(0, 0.05), (0.5, 0.25), (1, 0.05)], flutter=0.2, fl_hz=9)
    return join(rng, [norm(g), nose(rng, u(rng, 0.7, 1.1), 16, 0.35)], [-0.3])


@V("ankylosaurus", "alarm", 6, 101, 1.5)
def _(rng, i): return join(rng, [nose(rng, u(rng, 0.35, 0.6), u(rng, 20, 26)) * u(rng, 0.8, 1) for _ in range(1 + i % 3)], [u(rng, 0.15, 0.35)] * 3)


@V("ankylosaurus", "threat", 7, 104, 2)
def _(rng, i):
    s = u(rng, 1.8, 3.2)
    g = croc_growl(rng, s, u(rng, 29, 38), AL, [(0, 0), (0.2, 0.8), (0.6, 1), (0.9, 0.7), (1, 0)], 0.55, 0.8)
    return join(rng, [norm(g), nose(rng, u(rng, 0.7, 1.0), 19, 0.55)], [-0.25])


@V("ankylosaurus", "attack", 5, 108, 2)
def _(rng, i):
    s = u(rng, 0.7, 1.2)
    f = u(rng, 58, 74)
    g = animal(rng, s, [(0, f * 0.8), (0.2, f * 1.2), (1, f * 0.7)], [(0, 0), (0.07, 1), (0.6, 0.9), (1, 0)], tube(AL, 12, 0.10, rng), 0.03, 0.22, 0.6, [(0, 0.5), (1, 0.8)], air=1.0, G=[-1.1 * k for k in range(12)], low=0.4, mouth=[(0, 0.3), (0.3, 0.8), (1, 0.3)], flutter=0.22, fl_hz=17)
    return join(rng, [norm(sat(g, 1.5)), nose(rng, 0.45, 25, 0.6)], [-0.12])


@V("ankylosaurus", "pain", 5, 106, 2)
def _(rng, i):
    f = u(rng, 90, 120)
    return norm(animal(rng, u(rng, 0.7, 1.3), [(0, f * 0.8), (0.15, f * 1.25), (0.6, f), (1, f * 0.5)], [(0, 0), (0.06, 1), (0.5, 0.8), (1, 0)], tube(AL, 12, 0.10, rng), 0.03, 0.22, [(0, 0.2), (1, 0.8)], [(0, 0.3), (1, 0.7)], air=0.9, G=[-1.2 * k for k in range(12)], low=0.35,
                       mouth=[(0, 0.4), (0.3, 0.9), (1, 0.3)], flutter=0.22))


@V("ankylosaurus", "death", 4, 98, 2)
def _(rng, i): return join(rng, [norm(croc_growl(rng, u(rng, 2.2, 3.2), 34, AL, [(0, 0), (0.05, 1), (0.4, 0.6), (1, 0)], 0.9, 1.5)), nose(rng, 2.2, 11, 0.4)], [-0.8])


V("ankylosaurus", "breath", 6, 80, 1.5)(lambda rng, i: join(rng, [nose(rng, u(rng, 1.0, 1.4), 13, 0.45), nose(rng, u(rng, 1.4, 2.1), 16, 1)], [0.15]))
V("ankylosaurus", "sniff", 5, 74, 1.5)(lambda rng, i: sniffs(rng, 1.6, int(rng.integers(3, 6)), 0.42))
V("ankylosaurus", "chew", 6, 71, 1.5)(lambda rng, i: chews(rng, 4, 1.1, int(rng.integers(3, 5)), u(rng, 0.6, 0.75), 0.75))
V("ankylosaurus", "drink", 4, 71, 1.5)(lambda rng, i: drinks(rng, 4.5, int(rng.integers(2, 4)), u(rng, 0.9, 1.2)))


@V("ankylosaurus", "young", 4, 84, 1)
def _(rng, i):
    f = u(rng, 120, 160)
    return animal(rng, u(rng, 0.4, 0.8), [(0, f * 0.9), (0.4, f * 1.1), (1, f * 0.7)], [(0, 0), (0.15, 1), (1, 0)], tube(0.6, 7, 0.10, rng), 0.03, 0.18, 0.3, 0.2, air=0.5, low=0.5, mouth=[(0, 0.1), (0.5, 0.4), (1, 0.1)])


# ---------------------------------------------------------------- Gallimimus, 450 kg: ostrich booms, goose cackles

GL = 0.95


def gboom(rng, sec, f):
    """Neck blown up like an ostrich's: hollow, almost pure."""
    n = N(sec)
    e = np.clip(curve(n, [(0, 0), (0.18, 0.8), (0.55, 1), (0.85, 0.5), (1, 0)]), 0, 1)
    ph = 2 * np.pi * np.cumsum(f * curve(n, [(0, 0.88), (0.3, 1.03), (0.8, 1), (1, 0.85)]) * (1 + 0.012 * slow(n, rng, 7))) / FS
    x = sum(a * np.sin(h * ph + h) * e ** (1 + 0.3 * h) for h, a in ((1, 1), (2, 0.32), (3, 0.16), (4, 0.07), (5, 0.03)))
    return x * np.clip(1 + 0.10 * slow(n, rng, 13), 0, 2) + 0.07 * bp(rng.normal(size=n), 120, 700) * e


def honk(rng, f, sec, chaos=0.12, crack=True):
    """Goose-like: the voice jumps up in the middle."""
    a = [(0, f * 0.8), (0.22, f), (0.34, f * 1.42), (0.7, f * 1.36), (1, f * 0.95)] if crack else [(0, f * 0.85), (0.3, f * 1.1), (1, f * 0.8)]
    return norm(animal(rng, sec, a, [(0, 0), (0.1, 0.8), (0.4, 1), (0.75, 0.7), (1, 0)], tube(0.42, 7, 0.09, rng), 0.018, 0.14, [(0, 0.35), (0.3, 0.1), (1, 0.3)], chaos, oq=0.45, air=0.35, G=[0, 1.5, 0, -3, -5, -8, -11], low=0.15,
                       mouth=[(0, 0.3), (0.4, 0.9), (1, 0.3)], leak=0.04))


@V("gallimimus", "contact", 8, 82, 1)
def _(rng, i):
    if i % 2 == 0:                                             # boo - boo - booooh
        f = u(rng, 98, 128)
        return join(rng, [gboom(rng, u(rng, 0.3, 0.42), f), gboom(rng, u(rng, 0.3, 0.42), f * 1.03), gboom(rng, u(rng, 0.9, 1.5), f * 0.95)][: 3 if i % 4 == 0 else 2], [0.12, 0.14])
    p = [honk(rng, u(rng, 170, 220), u(rng, 0.12, 0.2), 0.1, False) * u(rng, 0.5, 1) for _ in range(int(rng.integers(2, 6)))]
    return join(rng, p, [u(rng, 0.08, 0.2) for _ in p])


@V("gallimimus", "alarm", 8, 101, 1)
def _(rng, i):
    p = [honk(rng, u(rng, 270, 340), u(rng, 0.16, 0.30), 0.2) * u(rng, 0.7, 1) for _ in range(int(rng.integers(2, 6)))]
    return join(rng, p, [u(rng, 0.05, 0.16) for _ in p])


@V("gallimimus", "threat", 5, 88, 1)
def _(rng, i):
    return join(rng, [0.7 * norm(gboom(rng, 0.5, 90)), hiss(rng, u(rng, 0.7, 1.2), 0.6, hi=4)], [-0.15])


@V("gallimimus", "attack", 4, 97, 1)
def _(rng, i): return join(rng, [honk(rng, 230, 0.35, 0.6), 0.5 * hiss(rng, 0.5, 0.6, hi=4)], [-0.1])


@V("gallimimus", "pain", 6, 101, 1)
def _(rng, i): return honk(rng, u(rng, 420, 560), u(rng, 0.3, 0.6), 0.4)


@V("gallimimus", "death", 4, 90, 1)
def _(rng, i): return join(rng, [honk(rng, 300, 0.6, 0.5), 0.4 * jet(rng, 1.2, [(0, 0), (0.1, 1), (1, 0)], [(80, -4), (400, 0), (2000, -8), (9000, -26)], tube(GL, 7, 0.16, rng), 0.3, 18, 0.05)], [-0.2])


V("gallimimus", "breath", 5, 64, 1)(lambda rng, i: breathe(rng, GL, 0.5, 0.75, 0.05, 26, 0, 0.02))
V("gallimimus", "sniff", 4, 60, 1)(lambda rng, i: sniffs(rng, 0.6, int(rng.integers(2, 5)), 0.24, 2))
V("gallimimus", "chew", 6, 62, 1)(lambda rng, i: chews(rng, 1.0, 1.3, int(rng.integers(3, 7)), u(rng, 0.24, 0.34), 0.35))
V("gallimimus", "drink", 4, 62, 1)(lambda rng, i: drinks(rng, 1.2, int(rng.integers(2, 5)), 0.6))


@V("gallimimus", "young", 6, 82, 1)
def _(rng, i): return join(rng, [honk(rng, u(rng, 620, 820), u(rng, 0.08, 0.14), 0.05, False) * u(rng, 0.6, 1) for _ in range(int(rng.integers(2, 6)))], [u(rng, 0.06, 0.16) for _ in range(6)])


# ---------------------------------------------------------------- far up in the sky

@V("pterosaur", "contact", 6, 104, 1)
def _(rng, i):
    """Two or three thin falling cries between gull and crane, always heard from far away."""
    p = []
    f = u(rng, 780, 980)
    for j in range(int(rng.integers(2, 5))):
        p.append(norm(animal(rng, u(rng, 0.35, 0.8), [(0, f * 0.8), (0.18, f * 1.25), (0.5, f * 1.05), (1, f * 0.62)], [(0, 0), (0.1, 0.9), (0.45, 1), (1, 0)], tube(0.35, 5, 0.1, rng), 0.014, 0.12, 0.12, 0.10, sharp=0.6, air=0.4, low=0.3,
                             mouth=[(0, 0.5), (0.4, 1), (1, 0.4)], flutter=0.15, fl_hz=26)) * u(rng, 0.6, 1))
    return join(rng, p, [u(rng, 0.15, 0.6) for _ in p])
