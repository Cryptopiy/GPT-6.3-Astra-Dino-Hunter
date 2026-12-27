"""Rifle of about .375 calibre: shot, echoes, mechanism, cloth, bullet impacts, breath and heart of the hunter."""
from dsp import *
from reg import snd


# ---------- the shot

def blast(n, t0=0.0011, b=0.9, rise=0.00003):
    """Friedlander wave of the muzzle blast."""
    t = np.arange(n) / FS
    x = np.where(t < rise, t / rise, (1 - (t - rise) / t0) * np.exp(-b * (t - rise) / t0))
    return x


def shot_dry(rng, sec=1.6, body=1.0):
    n = N(sec)
    t = np.arange(n) / FS
    x = np.zeros(n)
    b = blast(N(0.03), 0.0013 * rng.uniform(0.94, 1.06))
    put(x, b, 0, 1.0)
    # Reflection from the ground under a standing hunter, then from his own body and the near bushes.
    put(x, lp(b, 5200, 1), N(0.0088 + rng.uniform(-0.0004, 0.0004)), 0.55)
    for _ in range(14):
        put(x, lp(b, rng.uniform(1500, 5000), 1), N(rng.uniform(0.004, 0.05)), rng.normal() * 0.13)
    # Turbulent gas jet: short hiss that starts bright and gets dull.
    jet = noise(n, rng, [(60, -8), (400, 0), (2500, 1), (9000, -4), (20000, -14)])
    x += jet * (0.75 * np.exp(-t / 0.0065) + 0.24 * np.exp(-t / 0.032))
    x += lp(noise(n, rng, [(40, 0), (300, 0), (1200, -14), (6000, -40)]), 1500) * 0.62 * body * np.exp(-t / 0.085) * np.clip(1 + 0.45 * slow(n, rng, 40), 0, 3) * (1 - np.exp(-t / 0.002))
    # Pressure in the chest: a falling low tone.
    f = 44 + 78 * np.exp(-t / 0.035)
    x += 0.62 * body * np.sin(2 * np.pi * np.cumsum(f * (1 + 0.10 * slow(n, rng, 18))) / FS + 0.6) * np.exp(-t / 0.052) * (1 - np.exp(-t / 0.0016))
    return x


def mech_ring(n, rng, at=0.012):
    """Spring, firing pin and steel of the action."""
    x = np.zeros(n)
    m = modes(N(0.4), [742, 1630, 2712, 3890, 5210, 7480], [0.05, 0.04, 0.055, 0.035, 0.02, 0.012], [0.5, 0.7, 1, 0.8, 0.5, 0.35], rng)
    put(x, m, N(at), 1.0)
    put(x, m, N(at + 0.028 + rng.uniform(0, 0.004)), 0.5)
    return x


_IR = {}


def place_ir(kind, seed=0, sec=None):
    """Impulse responses of the reserve. Used for the baked tails and for the convolution reverb of the game."""
    key = (kind, seed, sec)
    if key in _IR:
        return _IR[key]
    r = rng_for("ir", kind, seed)
    if kind == "forest":
        s = sec or 3.2
        h = scatter_ir(r, s, 9000, (3, 330), 1.75, 170, 0.4, 2.0) * 18
        h += slope_echo(r, s, 0.35, 0.42, 520, 0.05) + slope_echo(r, s, 0.9, 0.55, 300, 0.02)
    elif kind == "valley":
        s = sec or 7.5
        h = scatter_ir(r, s, 2600, (12, 520), 1.7, 140, 0.35, 2.0) * 9
        # Wooded sides of the valley, then the peaks.
        for at, sp, f, g in [(0.62, 0.22, 1900, 0.10), (1.35, 0.34, 1400, 0.095), (2.2, 0.5, 950, 0.075), (3.3, 0.7, 640, 0.05), (4.7, 0.8, 420, 0.028)]:
            h += slope_echo(r, s, at * r.uniform(0.9, 1.1), sp, f, g)
    elif kind == "lake":
        s = sec or 7.0
        h = scatter_ir(r, s, 900, (8, 480), 1.7, 160, 0.3, 2.0) * 6 + slope_echo(r, s, 0.3, 0.9, 700, 0.022)
        # Smooth water keeps the sound: a clear slap from the wall of trees on the far shore, then the mountains.
        h += slope_echo(r, s, 1.9 * r.uniform(0.92, 1.08), 0.10, 2600, 0.13, attack=0.04)
        h += slope_echo(r, s, 2.35 * r.uniform(0.95, 1.05), 0.3, 1500, 0.10)
        h += slope_echo(r, s, 3.6 * r.uniform(0.95, 1.05), 0.75, 700, 0.06) + slope_echo(r, s, 5.0, 0.7, 420, 0.03)
    elif kind == "camp":
        s = sec or 1.6
        h = scatter_ir(r, s, 3000, (3, 90), 1.7, 180, 1.0, 2.0) * 10
    e = np.ones(N(s))
    k = N(min(1.2, s * 0.35))
    e[-k:] = 0.5 + 0.5 * np.cos(np.pi * np.arange(k) / k)
    _IR[key] = h * e[:, None]
    return _IR[key]


def conv_st(x, h):
    return np.stack([signal.fftconvolve(x, h[:, c]) for c in range(2)], 1)


@snd("shot", n=4, group="Weapon", spl=157, var=0.6, verb=0.0, ref=1.5)
def shot(rng, i):
    n = N(1.3)
    d = shot_dry(rng, 1.3)
    d = sat(d, 5.5)                          # a real recording of such a shot is always driven into saturation
    d += mech_ring(n, rng) * 0.035
    st = np.stack([d, d], 1)
    near = conv_st(shot_dry(rng, 0.42), scatter_ir(rng, 0.9, 1500, (1.5, 60), 1.4, 120, 1.0))[:n]
    st += near / np.abs(near).max() * 0.30
    st = np.tanh(st * 1.5) / np.tanh(1.5)
    return fade(st, 0, 0.25)


def tail(rng, kind, i):
    h = place_ir(kind, 100 + i)
    x = hp(conv_st(shot_dry(rng, 0.5, 0.6), h), 55)
    n = len(x)
    e = np.ones(n)
    k = N(0.03)
    e[:k] = np.linspace(0, 1, k) ** 2        # the direct sound is in "shot"
    return fade(x * e[:, None], 0, 0.5)


@snd("shot_tail_forest", n=3, group="Weapon", spl=128, kind="tail", var=0.5, verb=0)
def tf(rng, i): return tail(rng, "forest", i)


@snd("shot_tail_valley", n=3, group="Weapon", spl=128, kind="tail", var=0.5, verb=0)
def tv(rng, i): return tail(rng, "valley", i)


@snd("shot_tail_lake", n=3, group="Weapon", spl=127, kind="tail", var=0.5, verb=0)
def tl(rng, i): return tail(rng, "lake", i)


@snd("shot_mid", n=3, group="Weapon", spl=157, var=0.8, verb=0.6)
def shot_mid(rng, i):
    """150-450 m: the sharp edge is gone, the wood answers at once."""
    d = through_air(shot_dry(rng, 1.4, 1.3), 260, 0.35)
    w = conv_st(d, scatter_ir(rng, 1.8, 3000, (4, 180), 1.6, 110, 1.0)).mean(1)
    n = N(2.6)
    x = np.zeros(n)
    put(x, norm(d), 0, 1)
    put(x, norm(w), 0, 0.5)
    return fade(sat(x, 1.6), 0, 0.6)


@snd("shot_far", n=3, group="Weapon", spl=157, var=1, verb=0.8)
def shot_far(rng, i):
    """Over 450 m: a dull double thump that rolls."""
    d = through_air(shot_dry(rng, 1.4, 1.8), 900, 0.4)
    n = N(4.0)
    x = np.zeros(n)
    for _ in range(18):                      # paths bent by wind and temperature arrive smeared
        put(x, d, N(abs(rng.normal()) * 0.035), rng.uniform(0.2, 1))
    w = slope_echo(rng, 4.0, 0.03, 0.35, 420, 1).mean(1)
    x = norm(lp(x, 900, 1)) + norm(signal.fftconvolve(w, norm(d))[:n]) * 0.55
    return fade(x, 0, 1.0)


# ---------- mechanism

def steel(n, rng, base, k=9, dec=0.03, bright=1.0):
    """A struck steel part: inharmonic plate and bar modes, high ones die first."""
    f = base * np.cumprod(np.concatenate([[1], rng.uniform(1.18, 1.55, k - 1)]))
    d = dec * (base / f) ** 0.7 * rng.uniform(0.6, 1.4, k)
    a = rng.uniform(0.4, 1, k) * (f / base) ** (-0.5 / bright)
    return modes(n, f, d, a, rng)


def knock(rng, base, dec, force=1.0, noise_ms=0.5, wood=0.5):
    """Metal on metal through a walnut stock: contact click, ring, short wooden thud."""
    n = N(0.30)
    x = steel(n, rng, base, 9, dec) * 0.5
    c = click(noise_ms, rng, 1500, 14000)
    put(x, norm(c), 0, 0.9 * force)
    x += wood * modes(n, [185, 330, 560, 910], [0.02, 0.016, 0.011, 0.007], [1, 0.8, 0.6, 0.4], rng) * 0.45
    return x


def slide(rng, sec, lo, hi, shape, rough=60, tone=None):
    """Oiled steel sliding: noise whose colour follows the speed, with fine chatter."""
    n = N(sec)
    v = curve(n, shape)
    ch = 0.6 + 0.4 * np.clip(slow(n, rng, rough), -1.5, 2)
    a = noise(n, rng, [(200, -12), (lo, 0), (hi, 0), (16000, -16)])
    b = noise(n, rng, [(200, -30), (hi, 0), (hi * 2, 0), (20000, -10)])
    x = (a * v + 0.6 * b * v ** 2.2) * ch
    if tone:
        x += 0.25 * v * np.sin(2 * np.pi * np.cumsum(tone * (0.9 + 0.2 * v)) / FS) * ch
    return x


def comp(sec, parts):
    x = np.zeros(N(sec))
    for at, s, g in parts:
        put(x, s, N(at), g)
    return x


@snd("bolt_up", n=5, group="Weapon", spl=72, verb=0.15)
def bolt_up(rng, i):
    return fade(comp(0.32, [(0.0, slide(rng, 0.07, 1200, 4200, [(0, 0), (0.5, 1), (1, 0.3)]), 0.12),
                            (0.055, knock(rng, 1180, 0.022, 0.7, 0.4), 0.7), (0.085, knock(rng, 1720, 0.016, 0.5, 0.3, 0.3), 0.45)]), 0.001, 0.08)


@snd("bolt_back", n=5, group="Weapon", spl=74, verb=0.15)
def bolt_back(rng, i):
    return fade(comp(0.42, [(0.0, slide(rng, 0.15, 900, 3400, [(0, 0), (0.25, 0.7), (0.8, 1), (1, 0.1)], 90, 640), 0.33),
                            (0.135, knock(rng, 860, 0.030, 1, 0.5, 0.8), 1.0), (0.150, steel(N(0.2), rng, 2400, 6, 0.02), 0.18)]), 0.002, 0.1)


@snd("bolt_forward", n=5, group="Weapon", spl=74, verb=0.15)
def bolt_forward(rng, i):
    return fade(comp(0.45, [(0.0, slide(rng, 0.17, 1000, 3800, [(0, 0), (0.2, 0.8), (0.55, 0.6), (0.9, 1), (1, 0)], 80, 720), 0.33),
                            (0.045, knock(rng, 1500, 0.012, 0.5, 0.4, 0.3), 0.35),    # the round leaves the magazine
                            (0.165, knock(rng, 980, 0.026, 1, 0.5, 0.7), 0.95)]), 0.002, 0.1)


@snd("bolt_down", n=5, group="Weapon", spl=73, verb=0.15)
def bolt_down(rng, i):
    return fade(comp(0.34, [(0.0, slide(rng, 0.06, 1300, 4200, [(0, 0), (0.6, 1), (1, 0.2)]), 0.14),
                            (0.05, knock(rng, 760, 0.020, 1, 0.6, 1.0), 1.0), (0.062, knock(rng, 2050, 0.012, 0.6, 0.3, 0.2), 0.4)]), 0.001, 0.08)


def brass(rng, sec, base=3150, dec=0.11):
    """Empty case: a thin brass tube rings with a pair of close modes, which beat."""
    b = base * rng.uniform(0.94, 1.06)
    f = b * np.array([1, 1.013, 1.52, 1.55, 2.31, 2.36, 3.17, 3.9, 4.4])
    a = np.array([1, 0.8, 0.5, 0.45, 0.6, 0.5, 0.4, 0.35, 0.25]) * rng.uniform(0.3, 1.2, 9)      # each blow excites other modes
    return modes(N(sec), f, dec * np.array([1, 0.9, 0.6, 0.6, 0.45, 0.4, 0.3, 0.2, 0.15]), a, rng)


@snd("case_eject", n=5, group="Weapon", spl=66, verb=0.1)
def case_eject(rng, i):
    return fade(comp(0.35, [(0, knock(rng, 2100, 0.01, 1, 0.3, 0.1), 0.6), (0.004, brass(rng, 0.3, 3150, 0.05), 0.4)]), 0, 0.1)


@snd("case_soil", n=6, group="Weapon", spl=52, verb=0.1)
def case_soil(rng, i):
    p = []
    t, g = 0.0, 1.0
    for _ in range(int(rng.integers(2, 4))):
        th = modes(N(0.1), [240, 410, 700], [0.012, 0.009, 0.006], [1, 0.7, 0.4], rng) + 0.5 * lp(click(1.5, rng, 300, 5000), 4000)[:N(0.1)].sum() * 0
        p += [(t, th, g), (t, norm(click(2.0, rng, 700, 6000)), g * 0.6), (t, brass(rng, 0.12, 3150, 0.012), g * 0.18)]
        t += 0.11 * g + rng.uniform(0.01, 0.05)
        g *= rng.uniform(0.3, 0.5)
    return fade(comp(0.6, p), 0, 0.1)


@snd("case_stone", n=6, group="Weapon", spl=66, verb=0.2)
def case_stone(rng, i):
    p, t, g = [], 0.0, 1.0
    for _ in range(int(rng.integers(4, 7))):
        p += [(t, brass(rng, 0.5, 3150 * rng.uniform(0.97, 1.03), 0.045), g * 0.6), (t, norm(click(0.4, rng, 2500, 15000)), g * 0.5)]
        t += max(0.02, 0.19 * g ** 0.7 * rng.uniform(0.8, 1.2))
        g *= rng.uniform(0.45, 0.7)
    return fade(comp(1.1, p), 0, 0.3)


@snd("round_insert", n=6, group="Weapon", spl=66, verb=0.1)
def round_insert(rng, i):
    return fade(comp(0.45, [(0, slide(rng, 0.13, 1400, 4200, [(0, 0.1), (0.7, 0.8), (1, 0.2)], 120), 0.22), (0.02, knock(rng, 2300, 0.008, 0.4, 0.3, 0.2), 0.3),
                            (0.125, knock(rng, 1240, 0.018, 0.9, 0.5, 0.6), 0.9), (0.150, steel(N(0.2), rng, 520, 5, 0.03), 0.12)]), 0.002, 0.1)


@snd("dry_click", n=4, group="Weapon", spl=68, verb=0.1)
def dry_click(rng, i):
    return fade(comp(0.3, [(0, knock(rng, 1850, 0.014, 0.5, 0.2, 0.2), 0.25), (0.006, knock(rng, 1320, 0.020, 1, 0.3, 0.6), 1.0)]), 0, 0.1)


@snd("safety_on", n=4, group="Weapon", spl=58, verb=0.1)
def safety_on(rng, i): return fade(comp(0.2, [(0, knock(rng, 2650, 0.007, 0.6, 0.25, 0.25), 0.6), (0.022, knock(rng, 1900, 0.010, 0.9, 0.3, 0.4), 1)]), 0, 0.06)


@snd("safety_off", n=4, group="Weapon", spl=58, verb=0.1)
def safety_off(rng, i): return fade(comp(0.2, [(0, knock(rng, 1980, 0.008, 0.8, 0.25, 0.4), 1), (0.016, knock(rng, 2900, 0.006, 0.6, 0.2, 0.2), 0.5)]), 0, 0.06)


@snd("scope_click", n=6, group="Weapon", spl=52, verb=0.05)
def scope_click(rng, i): return fade(comp(0.1, [(0, knock(rng, 3300, 0.004, 0.8, 0.15, 0.12), 1), (0.007, knock(rng, 4100, 0.003, 0.5, 0.12, 0.05), 0.35)]), 0, 0.03)


# ---------- cloth, leather, sling

def cloth(rng, sec, force, lo=350, hi=4500, folds=14):
    """Rubbing cotton: noise gated by many small folds."""
    n = N(sec)
    x = noise(n, rng, [(100, -20), (lo, -3), (1100, 0), (hi, -7), (12000, -24)])
    e = np.zeros(n)
    for _ in range(folds):
        c, w = rng.uniform(0.05, 0.9) * sec, rng.uniform(0.015, 0.09)
        e += rng.uniform(0.2, 1) * np.exp(-0.5 * ((T(sec)[:n] - c) / w) ** 2)
    e *= 1 + 0.35 * np.clip(slow(n, rng, 45), -2, 2)
    return x * e * force


@snd("cloth_move", n=8, group="Weapon", spl=48, var=2.5, verb=0)
def cloth_move(rng, i): return fade(cloth(rng, rng.uniform(0.35, 0.6), 1), 0.02, 0.1)


@snd("leather_creak", n=6, group="Weapon", spl=48, var=2.5, verb=0)
def leather_creak(rng, i):
    """Stick-slip: irregular pulses in a small resonant strap."""
    sec = rng.uniform(0.25, 0.5)
    n = N(sec)
    r = curve(n, [(0, rng.uniform(60, 110)), (0.5, rng.uniform(120, 240)), (1, rng.uniform(70, 130))]) * (1 + 0.12 * slow(n, rng, 30))
    k = np.floor(np.cumsum(r) / FS)
    p = np.flatnonzero(np.diff(k) > 0)
    x = np.zeros(n)
    x[p] = rng.lognormal(0, 0.5, len(p))
    x = fir(x, [(100, -20), (480, -4), (900, 0), (1500, -8), (2300, -1), (3500, -10), (9000, -30)])
    return fade(x * curve(n, [(0, 0), (0.3, 1), (0.8, 0.7), (1, 0)]) + cloth(rng, sec, 0.06, 500, 3500) * x.std(), 0.01, 0.08)


@snd("sling", n=6, group="Weapon", spl=50, var=2.5, verb=0)
def sling(rng, i):
    x = leather_creak(rng, i)
    y = np.zeros(max(len(x), N(0.5)))
    put(y, norm(x), 0, 0.5)
    for _ in range(int(rng.integers(1, 4))):
        put(y, knock(rng, rng.uniform(2300, 3600), 0.02, 0.3, 0.2, 0.05), N(rng.uniform(0.03, 0.3)), rng.uniform(0.1, 0.5))
    return fade(y, 0, 0.1)


@snd("rifle_raise", n=5, group="Weapon", spl=52, var=2, verb=0)
def rifle_raise(rng, i):
    x = cloth(rng, 0.45, 1.0, 300, 3800, 9)
    x = norm(x)
    put(x, norm(leather_creak(rng, i)), N(0.05), 0.25)
    put(x, modes(N(0.1), [150, 260, 420], [0.018, 0.013, 0.01], [1, 0.7, 0.4], rng), N(0.30), 0.6)   # butt meets the shoulder
    put(x, knock(rng, 2700, 0.012, 0.2, 0.2, 0.1), N(rng.uniform(0.1, 0.25)), 0.15)
    return fade(x, 0.02, 0.12)


@snd("rifle_lower", n=5, group="Weapon", spl=50, var=2, verb=0)
def rifle_lower(rng, i):
    x = norm(cloth(rng, 0.5, 1.0, 280, 3300, 8))
    put(x, knock(rng, 2500, 0.012, 0.2, 0.2, 0.2), N(rng.uniform(0.2, 0.35)), 0.2)
    return fade(x, 0.03, 0.15)


# ---------- the bullet

@snd("bullet_pass", n=4, group="Weapon", spl=118, verb=0.4)
def bullet_pass(rng, i):
    """N-wave of the supersonic bullet and its wake."""
    n = N(0.5)
    x = np.zeros(n)
    m = N(0.00035)
    put(x, np.linspace(1, -1, m), 10, 1)
    t = np.arange(n) / FS
    x += noise(n, rng, [(500, -20), (3000, 0), (14000, -4)]) * 0.12 * np.exp(-t / 0.03)
    return fade(x, 0, 0.2)


@snd("impact_soil", n=5, group="Weapon", spl=104, verb=0.5)
def impact_soil(rng, i):
    n = N(0.9)
    t = np.arange(n) / FS
    x = modes(n, [68, 118, 190], [0.045, 0.03, 0.02], [1, 0.8, 0.5], rng) * 0.9
    x += noise(n, rng, [(80, 0), (900, -3), (5000, -14)]) * np.exp(-t / 0.018) * 0.8
    x += norm(crunch(n, rng, 420, lambda s: np.exp(-s / 0.2) * (s > 0.06), 500, 5000)) * 0.16   # clods fall back
    return fade(x, 0, 0.2)


@snd("impact_wood", n=5, group="Weapon", spl=108, verb=0.7)
def impact_wood(rng, i):
    n = N(0.7)
    b = rng.uniform(170, 260)
    x = modes(n, b * np.array([1, 1.9, 2.7, 4.2, 6.1, 9]), [0.04, 0.03, 0.02, 0.012, 0.008, 0.004], [1, 0.9, 0.7, 0.6, 0.5, 0.4], rng)
    put(x, norm(click(1.2, rng, 700, 14000)), 0, 1.6)
    x += norm(crunch(n, rng, 260, lambda s: np.exp(-s / 0.05), 900, 7000)) * 0.35     # splinters
    return fade(x, 0, 0.2)


@snd("impact_stone", n=5, group="Weapon", spl=112, verb=0.8)
def impact_stone(rng, i):
    n = N(1.5)
    t = np.arange(n) / FS
    x = np.zeros(n)
    put(x, norm(click(0.8, rng, 1200, 18000)), 0, 1.5)
    x += modes(n, rng.uniform(900, 7000, 8), rng.uniform(0.004, 0.012, 8), rng.uniform(0.3, 1, 8), rng) * 0.5
    if i % 2 == 0:                           # ricochet: tumbling fragment, falling pitch
        f = rng.uniform(2600, 3900) * np.exp(-t / rng.uniform(0.6, 1.1)) + 500
        w = 1 + 0.6 * np.sin(2 * np.pi * np.cumsum(38 + 25 * np.exp(-t / 0.3)) / FS)
        ph = 2 * np.pi * np.cumsum(f * (1 + 0.03 * slow(n, rng, 90))) / FS
        x += (0.7 * np.sin(ph) + 0.3 * np.sin(2 * ph) + 0.8 * bp(rng.normal(size=n), 1800, 5200)) * w * 0.16 * np.exp(-t / 0.42) * (1 - np.exp(-t / 0.02))
    x += norm(crunch(n, rng, 60, lambda s: np.exp(-s / 0.3) * (s > 0.1), 1500, 7000)) * 0.18
    return fade(x, 0, 0.4)


@snd("impact_water", n=5, group="Weapon", spl=100, verb=0.5)
def impact_water(rng, i):
    n = N(1.3)
    t = np.arange(n) / FS
    x = noise(n, rng, [(100, -6), (700, 0), (4000, -2), (14000, -12)]) * (np.exp(-t / 0.012) + 0.25 * np.exp(-t / 0.16) * (1 - np.exp(-t / 0.02)))
    f = 160 + 330 * np.clip(t / 0.16, 0, 1) ** 2
    x += 0.45 * np.sin(2 * np.pi * np.cumsum(f * (1 + 0.12 * slow(n, rng, 50))) / FS) * np.exp(-((t - 0.11) / 0.045) ** 2)   # the cavity closes
    x += norm(bubbles(n, rng, 1500, 0.0003, 0.004, 2.2, circ=False, dens=lambda s: np.exp(-s / 0.3) * (s > 0.08))) * 0.5
    return fade(x, 0, 0.4)


def flesh(rng, sec, low):
    n = N(sec)
    t = np.arange(n) / FS
    x = np.sin(2 * np.pi * np.cumsum(low * (1 + 1.6 * np.exp(-t / 0.012)) * (1 + 0.14 * slow(n, rng, 35))) / FS) * np.exp(-t / 0.032)
    x += 0.45 * noise(n, rng, [(low * 0.6, -4), (low, 0), (low * 3, -3), (low * 8, -18), (9000, -46)]) * np.exp(-t / 0.045)
    x += modes(n, [low * 2.3, low * 3.7, low * 5.1], [0.025, 0.015, 0.01], [0.6, 0.45, 0.3], rng)
    x += noise(n, rng, [(100, 0), (800, -2), (3000, -12), (9000, -30)]) * np.exp(-t / 0.011) * 0.9
    return x


@snd("impact_flesh", n=6, group="Weapon", spl=106, verb=0.6)
def impact_flesh(rng, i):
    """The dull 'whop' that a hunter hears back after a hit."""
    x = flesh(rng, 0.5, rng.uniform(72, 98))
    return fade(sat(x, 1.8), 0, 0.2)


@snd("impact_bone", n=5, group="Weapon", spl=108, verb=0.6)
def impact_bone(rng, i):
    x = flesh(rng, 0.5, 105)
    put(x, modes(N(0.1), [820, 1370, 2240, 3300], [0.011, 0.008, 0.005, 0.003], [1, 0.9, 0.6, 0.4], rng), N(0.0015), 0.9)
    put(x, norm(click(0.8, rng, 1500, 9000)), N(0.001), 0.9)
    return fade(sat(x, 1.8), 0, 0.2)


@snd("impact_armor", n=5, group="Weapon", spl=110, verb=0.7)
def impact_armor(rng, i):
    """Bone plate of the ankylosaur: hard knock, no ring of metal, the whole body answers."""
    x = flesh(rng, 0.8, 84) * 0.6
    b = rng.uniform(430, 560)
    put(x, modes(N(0.2), b * np.array([1, 1.58, 2.35, 3.4, 5.2]), [0.026, 0.02, 0.013, 0.008, 0.004], [1, 1, 0.8, 0.6, 0.5], rng), 0, 1.0)
    put(x, norm(click(0.6, rng, 1800, 14000)), 0, 1.2)
    n = len(x)
    x += norm(crunch(n, rng, 90, lambda s: np.exp(-s / 0.08) * (s > 0.03), 1200, 6000)) * 0.14
    return fade(sat(x, 1.7), 0, 0.25)


# ---------- the hunter

def breath(rng, sec, shape, form, bright=0.0, voice=0.0):
    n = N(sec)
    t = np.arange(n) / FS
    e = np.clip(curve(n, shape), 0, None)
    x = noise(n, rng, [(80, -26), (300, -8), (1000, 0), (4000, -3), (9000, -12), (18000, -30)]) * (1 + 0.18 * slow(n, rng, 28))
    F = [(lambda q, f=f: np.interp(q / sec, [0, 0.5, 1], [f * 0.94, f, f * 0.92])) for f in form]
    y = tvfilt(x, formant_resp(F, [f * 0.16 + 60 for f in form]))
    y = norm(hp(y, 160)) * (0.7 + 0.3 * e) * e
    y += norm(x) * e ** 2 * 0.25 * db(bright)
    if voice:
        ph = 2 * np.pi * np.cumsum(108 * (1 + 0.03 * slow(n, rng, 6))) / FS
        y += voice * e ** 1.5 * lp(signal.sawtooth(ph), 420, 2)
    return y


@snd("breath_in", n=6, group="Weapon", spl=50, var=1.5, verb=0)
def breath_in(rng, i): return fade(breath(rng, rng.uniform(0.9, 1.15), [(0, 0), (0.3, 0.7), (0.7, 1), (0.93, 0.5), (1, 0)], [520, 1650, 2700, 3900], 3), 0.05, 0.08)


@snd("breath_out", n=6, group="Weapon", spl=50, var=1.5, verb=0)
def breath_out(rng, i): return fade(breath(rng, rng.uniform(1.2, 1.6), [(0, 0), (0.12, 1), (0.45, 0.55), (0.8, 0.2), (1, 0)], [640, 1250, 2500, 3500], -2), 0.02, 0.2)


@snd("breath_run", n=8, group="Weapon", spl=56, var=2, verb=0)
def breath_run(rng, i):
    a = breath(rng, 0.42, [(0, 0), (0.4, 1), (0.85, 0.7), (1, 0)], [560, 1700, 2800, 3900], 3)
    b = breath(rng, 0.5, [(0, 0), (0.12, 1), (0.5, 0.5), (1, 0)], [700, 1200, 2500, 3400], 0, 0.05)
    return fade(comp(1.05, [(0, a, 0.7), (0.47, b, 1)]), 0.02, 0.1)


@snd("hurt", n=5, group="Weapon", spl=70, var=1, verb=0.2)
def hurt(rng, i):
    """Blow: air pressed out of the chest with a short groan."""
    sec = rng.uniform(0.5, 0.75)
    n = N(sec)
    e = curve(n, [(0, 0), (0.06, 1), (0.35, 0.6), (1, 0)])
    f0 = curve(n, [(0, rng.uniform(125, 150)), (0.15, rng.uniform(165, 190)), (1, rng.uniform(85, 100))]) * (1 + 0.025 * slow(n, rng, 25))
    ph = np.cumsum(f0) / FS
    p = ph % 1
    g = np.where(p < 0.6, 2 * p / 0.6 - 3 * (p / 0.6) ** 2, 0) * (1 + 0.25 * rng.normal(size=int(ph[-1]) + 2))[ph.astype(int)]
    x = g * e + noise(n, rng, [(200, -10), (2000, 0), (8000, -10)]) * 0.25 * e
    y = tvfilt(x, formant_resp([620, 1080, 2450, 3400], [90, 110, 160, 220]))
    return fade(y, 0.004, 0.1)


@snd("heartbeat", n=4, group="Weapon", spl=52, var=0.8, verb=0)
def heartbeat(rng, i):
    """Two valve sounds as heard inside the head."""
    x = np.zeros(N(0.6))
    def thump(f, d):
        t = T(0.2)
        return np.sin(2 * np.pi * np.cumsum(f * (1 + 0.8 * np.exp(-t / 0.012))) / FS) * np.exp(-t / d) * (1 - np.exp(-t / 0.004)) + 0.12 * modes(len(t), [f * 3.1, f * 4.7], [d * 0.4, d * 0.3], [1, 0.6], rng)
    put(x, thump(rng.uniform(46, 52), 0.045), 0, 1.0)
    put(x, thump(rng.uniform(60, 68), 0.032), N(0.27 + rng.uniform(-0.01, 0.01)), 0.62)
    return fade(lp(x, 420), 0.002, 0.15)


@snd("ear_ring", n=1, group="Weapon", spl=40, kind="tail", var=0, verb=0)
def ear_ring(rng, i):
    """After a shot without ear protection: a faint narrow band near 5.9 kHz."""
    n = N(5)
    t = np.arange(n) / FS
    x = np.stack([np.sin(2 * np.pi * f * t + 0.6 * np.cumsum(slow(n, rng, 3)) / FS * 6) for f in (5870, 5930)], 1)
    x += 0.5 * np.stack([norm(bp(rng.normal(size=n), 5300, 6500)) for _ in range(2)], 1)
    return x * (np.exp(-t / 1.3) * (1 - np.exp(-t / 0.15)))[:, None] * adsr(n, 0.02, 1)[:, None]
