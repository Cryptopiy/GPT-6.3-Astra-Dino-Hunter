"""Wind, rain, water, thunder, insects, frogs, winter. Loops are computed on a circle: the end is the beginning, there is no seam."""
from dsp import *
from reg import snd

LEN = 36.0


def loop(name, spl, n=1, air=None, peaks=False, **kw):
    """air: final spectrum change; rare peaks are rounded so that the whole loop may be louder."""
    kw.setdefault("verb", 0.0)
    kw.setdefault("var", 0.0)
    reg_ = snd(name, n=n, spl=spl, kind="loop", **kw)

    def deco(fn):
        def g(rng, i):
            x = fn(rng, i)
            if air:
                x = eq(x, air)
            if peaks:
                return x
            s = np.percentile(np.abs(x), 99) * 2.6
            return np.tanh(x / s) * s
        g.__module__ = fn.__module__
        reg_(g)
        return fn
    return deco


SOFT = [(100, 0), (3500, 0), (7000, -5), (11000, -13), (16000, -24), (22000, -36)]     # tiny impacts are never brighter than this


def bands_noise(n, rng, pts, lo=60, hi=15000, per_oct=1.5, depth=0.35, slope=1.2, mod=(0.05, 12), common=0.6, faster_up=0.0):
    """Noise split into bands; every band lives with its own 1/f envelope plus a common one: the statistics of real
    textures (log-normal envelopes, neighbouring bands correlated), not the dead evenness of filtered noise."""
    k = max(3, int(np.log2(hi / lo) * per_oct))
    ed = np.geomspace(lo, hi, k + 1)
    spec = np.fft.rfft(noise(n, rng, pts))
    f = np.fft.rfftfreq(n, 1 / FS)
    com = fractal(n, rng, mod[0], mod[1], slope)
    prev = fractal(n, rng, mod[0], mod[1], slope)
    out = np.zeros(n)
    lf = np.log2(np.maximum(f, 1))
    c = np.log2(ed)
    for i in range(k + 1):
        w = np.clip(1 - np.abs(lf - c[i]) / (c[1] - c[0]), 0, 1)
        if i == 0:
            w = np.where(lf < c[0], 1, w)
        if i == k:
            w = np.where(lf > c[k], 1, w)
        prev = 0.6 * prev + 0.8 * fractal(n, rng, mod[0], mod[1] * (1 + i / k), slope)
        m = common * com + (1 - common ** 2) ** 0.5 * prev
        out += np.fft.irfft(spec * w, n) * np.exp(np.clip(depth * (1 + faster_up * i / k) * m, -2.5, 1.6))
    return out / out.std()


# ---------- wind

@loop("bed_wind_conifer_lo", 46)
def _(rng, i):
    """Needles shed vortices (f = 0.2 v/d): a soft broad band around 500-1500 Hz that breathes."""
    return bands_noise(N(LEN), rng, [(40, -20), (120, -9), (350, -1), (700, 0), (1400, -3), (3000, -11), (7000, -23), (16000, -42)], depth=0.30)


@loop("bed_wind_conifer_hi", 62)
def _(rng, i):
    return bands_noise(N(LEN), rng, [(40, -10), (120, -3), (400, 0), (1000, 0), (2200, -4), (4500, -11), (9000, -21), (18000, -38)], depth=0.42, mod=(0.05, 9), faster_up=0.4)


def flutter(rng, rate, dry):
    """Quaking aspen: every leaf slaps its neighbours on a flat stalk, 3-6 times a second, in short trains."""
    n = N(LEN)
    kernels = []
    for _ in range(48):
        f = np.exp(rng.uniform(np.log(1700), np.log(7600)))
        m = N(rng.uniform(0.003, 0.009))
        t = np.arange(m) / FS
        d = rng.uniform(0.0005, 0.0018)
        kernels.append((np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) + 0.8 * rng.normal(size=m)) * np.exp(-t / d) * (1 - np.exp(-t / 0.0002)))
    env = np.exp(0.45 * fractal(n, rng, 0.05, 3, 1.3))
    env /= env.max()
    per = np.zeros((48, n))
    trains = rng.poisson(rate * LEN)
    st = rng.uniform(0, LEN, trains)
    st = st[rng.uniform(size=trains) < env[(st * FS).astype(int)]]
    k = rng.integers(0, 48, len(st))
    for j in range(8):                                        # slaps of one train
        tt = st + j / rng.uniform(9, 16, len(st)) + rng.normal(size=len(st)) * 0.012
        g = rng.lognormal(-0.5, 0.6, len(st)) * np.exp(-0.5 * ((j - 3) / 2.2) ** 2)
        np.add.at(per, (k, (tt * FS).astype(int) % n), g)
    out = np.zeros(n)
    for q in range(48):
        out += np.fft.irfft(np.fft.rfft(per[q]) * np.fft.rfft(kernels[q], n), n)
    bedn = bands_noise(n, rng, [(100, -28), (500, -14), (1500, -5), (3500, 0), (7000, -5), (14000, -20)], depth=0.5)
    return out / out.std() * dry + bedn * (1 - dry) * env / env.std() ** 0.0 * 1.4


loop("bed_wind_aspen_lo", 46, air=SOFT)(lambda rng, i: flutter(rng, 160, 0.85))
loop("bed_wind_aspen_hi", 64, air=SOFT)(lambda rng, i: flutter(rng, 900, 0.6))


@loop("bed_wind_bare", 52)
def _(rng, i):
    """Leafless twigs and dead reeds: thinner, with a few wandering whistles."""
    n = N(LEN)
    x = bands_noise(n, rng, [(60, -12), (250, -2), (700, 0), (1800, -5), (4000, -13), (12000, -32)], depth=0.5)
    t = np.arange(n) / FS
    for _ in range(5):
        f = rng.uniform(420, 1100) * np.exp(0.12 * slow(n, rng, 0.35, True))
        ph = np.cumsum(f)
        ph *= np.round(ph[-1] / FS) * FS / ph[-1]
        a = np.exp(np.clip(1.1 * slow(n, rng, 0.3, True) - 1.2, -6, 1.2))
        x += 0.35 * np.sin(2 * np.pi * ph / FS + 1.5 * slow(n, rng, 25, True)) * a
    return x


@loop("bed_wind_grass", 48)
def _(rng, i): return bands_noise(N(LEN), rng, [(100, -30), (500, -15), (1500, -5), (4000, 0), (8000, -4), (15000, -16)], depth=0.55, mod=(0.05, 7), slope=1.0)


@loop("bed_wind_open", 56)
def _(rng, i):
    """Buffeting around the ears and over open ground."""
    n = N(LEN)
    x = bands_noise(n, rng, [(20, 0), (60, 0), (160, -6), (500, -15), (1500, -26), (6000, -48)], lo=25, hi=2500, depth=0.75, mod=(0.08, 5), slope=0.8)
    return x


# ---------- rain

def drops(n, rng, rate, make, count=64, spread=0.9):
    """Dense rain: many drop sounds of a few dozen kinds, placed by convolution."""
    out = np.zeros(n)
    each = rate * n / FS / count
    for _ in range(count):
        k = make()
        imp = np.zeros(n)
        m = rng.poisson(each)
        np.add.at(imp, rng.integers(0, n, m), rng.lognormal(0, spread, m) * rng.choice([-1, 1], m))
        out += np.fft.irfft(np.fft.rfft(imp) * np.fft.rfft(k, n), n)
    return out / (out.std() + 1e-12)


def tick(rng, f0, f1, d0, d1, nz=1.0):
    f = np.exp(rng.uniform(np.log(f0), np.log(f1)))
    d = rng.uniform(d0, d1)
    t = np.arange(N(d * 8)) / FS
    return (np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) + nz * rng.normal(size=len(t))) * np.exp(-t / d) * (1 - np.exp(-t / 0.0001)) * rng.lognormal(0, 0.5)


def bub(rng, r0, r1, rise=0.1):
    r = np.exp(rng.uniform(np.log(r0), np.log(r1)))
    f, d = 3.26 / r, 0.13 / r + 0.0072 * r ** -1.5
    t = np.arange(min(N(6.5 / d), N(0.3))) / FS
    x = np.sin(2 * np.pi * f * t * (1 + rise * d * rng.uniform(0, 1.2) * t)) * np.exp(-d * t) * (r / r1) ** 0.8
    x[:8] *= np.linspace(0, 1, 8)
    return x


@loop("bed_rain_leaves", 58, air=SOFT)
def _(rng, i):
    n = N(LEN)
    x = drops(n, rng, 1500, lambda: tick(rng, 900, 6500, 0.0004, 0.003)) * 0.8
    x += drops(n, rng, 60, lambda: tick(rng, 350, 1300, 0.002, 0.007, 0.5), 32, 1.0) * 0.45      # big drops from the crown on broad leaves
    x += bands_noise(n, rng, [(100, -24), (600, -8), (2500, 0), (7000, -2), (14000, -10)], depth=0.12) * 0.55
    return x * np.exp(0.10 * fractal(n, rng, 0.05, 1.5, 1))


@loop("bed_rain_ground", 54, air=SOFT)
def _(rng, i):
    n = N(LEN)
    x = drops(n, rng, 1800, lambda: tick(rng, 300, 2600, 0.0008, 0.004, 1.5)) * 0.8
    x += bands_noise(n, rng, [(80, -14), (400, -3), (1500, 0), (5000, -6), (13000, -18)], depth=0.12) * 0.6
    x += drops(n, rng, 45, lambda: bub(rng, 0.0008, 0.0028), 32, 0.8) * 0.35                     # puddles
    return x


@loop("bed_rain_water", 58)
def _(rng, i):
    """Drops on the lake: the ringing bubble peak at 13-15 kHz of small drops and lower plinks of large ones."""
    n = N(LEN)
    x = drops(n, rng, 2600, lambda: bub(rng, 0.00021, 0.00034, 0.02)) * 0.5
    x += drops(n, rng, 420, lambda: bub(rng, 0.0004, 0.0024)) * 0.85
    x += bands_noise(n, rng, [(100, -26), (800, -8), (4000, -1), (9000, 0), (15000, -4)], depth=0.12) * 0.45
    return x


@loop("bed_rain_tent", 66, air=SOFT)
def _(rng, i):
    """Wet canvas is a drum: dull knocks of 150-600 Hz with a crisp edge."""
    n = N(LEN)
    x = drops(n, rng, 420, lambda: tick(rng, 130, 520, 0.006, 0.018, 0.35) + 0) * 0.9
    x += drops(n, rng, 420, lambda: tick(rng, 1500, 7000, 0.0003, 0.0012)) * 0.45
    x += bands_noise(n, rng, [(60, -10), (250, 0), (900, -8), (4000, -14), (12000, -28)], depth=0.18) * 0.35
    return x


@loop("bed_rain_far", 60)
def _(rng, i):
    """Rain on a square kilometre of forest."""
    return bands_noise(N(LEN), rng, [(60, -18), (300, -5), (900, 0), (2500, -2), (6000, -9), (14000, -26)], depth=0.16, mod=(0.05, 3))


@loop("bed_drip", 50, air=SOFT)
def _(rng, i):
    """After rain: the wood drips."""
    n = N(LEN)
    x = np.zeros(n)
    for t0 in poisson_times(rng, 5.5, LEN):
        k = tick(rng, 500, 3800, 0.001, 0.006, 0.8) if rng.uniform() < 0.8 else bub(rng, 0.0008, 0.0026) * 2.5
        put(x, k, t0 * FS, rng.lognormal(-0.3, 0.8), True)
    return x + drops(n, rng, 90, lambda: tick(rng, 1500, 6000, 0.0004, 0.002), 32) * 0.02


@loop("bed_snow", 34, air=SOFT)
def _(rng, i):
    """Snowfall is almost nothing: a very fine ticking hush."""
    n = N(LEN)
    return drops(n, rng, 260, lambda: tick(rng, 4000, 11000, 0.0002, 0.0008), 32) * 0.35 + bands_noise(n, rng, [(100, -12), (400, 0), (1200, -6), (5000, -14), (12000, -24)], depth=0.2)


# ---------- water

@loop("bed_river_near", 72, ref=4)
def _(rng, i):
    n = N(LEN)
    x = bubbles(n, rng, 520, 0.0011, 0.013, 1.55)
    x = x / x.std() * 0.62
    y = bubbles(n, rng, 600, 0.0005, 0.0016, 1.6)
    x += y / y.std() * 0.22
    x += bands_noise(n, rng, [(50, -12), (150, -4), (450, 0), (1200, -3), (3500, -8), (9000, -18), (16000, -32)], depth=0.28, mod=(0.1, 14), slope=0.9) * 0.62
    return x


@loop("bed_river_far", 70, ref=10)
def _(rng, i): return bands_noise(N(LEN), rng, [(50, -8), (150, -1), (400, 0), (900, -4), (2000, -13), (5000, -30), (12000, -55)], depth=0.18, mod=(0.05, 4))


@loop("bed_stream", 60, ref=1.5)
def _(rng, i):
    """A brook between stones: single bubbles can be heard, two or three falls with their own pitch."""
    n = N(LEN)
    x = np.zeros(n)
    for k in range(4):
        c = 0.0016 * 2 ** rng.uniform(0, 1.6)
        e = np.exp(0.5 * fractal(n, rng, 0.2, 5, 0.8))
        e /= e.max()
        b = bubbles(n, rng, 170, c * 0.55, c * 1.9, 1.3, dens=lambda s: e[np.minimum((s * FS).astype(int), n - 1)])
        x += b / b.std() * rng.uniform(0.5, 1)
    x += bands_noise(n, rng, [(100, -24), (400, -8), (1200, -2), (3000, 0), (8000, -8), (15000, -22)], depth=0.35, mod=(0.1, 16), slope=0.8) * 0.36
    return x


@loop("bed_lake_lap", 52, ref=2)
def _(rng, i):
    """Small waves on pebbles: every 2-3 s a wash, glugs between the stones."""
    n = N(LEN)
    x = np.zeros(n)
    k = 14
    per = LEN / k
    t = 0.0
    for j in range(k):
        t0 = j * per + rng.normal() * 0.35
        m = N(2.6)
        s = np.arange(m) / FS
        a = rng.uniform(0.35, 1)
        r = rng.uniform(0.35, 0.8)
        e = (1 - np.exp(-(s / r) ** 2)) * np.exp(-np.maximum(s - r, 0) / rng.uniform(0.3, 0.7))
        w = noise(m, rng, [(80, -14), (300, -3), (900, 0), (2600, -3), (7000, -9), (14000, -22)]) * e * np.clip(1 + 0.4 * slow(m, rng, 18), 0, 3) * 0.22
        w += norm(bubbles(m, rng, 60, 0.0018, 0.010, 1.4, circ=False, dens=lambda q: np.interp(q, s, e))) * 0.55
        w += norm(bubbles(m, rng, 190, 0.0004, 0.0016, 1.6, circ=False, dens=lambda q: np.interp(q - 0.25, s, e))) * 0.16
        put(x, fade(w, 0.02, 0.4), t0 * FS, a, True)
    x += bands_noise(n, rng, [(100, -10), (400, 0), (1500, -8), (6000, -22)], depth=0.4) * 0.012
    return x


@loop("bed_waves", 66, ref=4)
def _(rng, i):
    """Storm on the lake: short steep waves break on the shore."""
    n = N(LEN)
    x = bands_noise(n, rng, [(50, -6), (200, 0), (700, -2), (2500, -8), (8000, -20)], depth=0.3, mod=(0.1, 6)) * 0.12
    for j in range(16):
        m = N(3.0)
        s = np.arange(m) / FS
        r = rng.uniform(0.25, 0.5)
        e = (1 - np.exp(-(s / r) ** 3)) * np.exp(-np.maximum(s - r, 0) / rng.uniform(0.4, 0.8))
        w = noise(m, rng, [(50, -4), (180, 0), (800, -2), (3000, -7), (9000, -18)]) * e * np.clip(1 + 0.4 * slow(m, rng, 14), 0, 3) * 0.4
        w += norm(bubbles(m, rng, 260, 0.0010, 0.014, 1.5, circ=False, dens=lambda q: np.interp(q, s, e))) * 0.5
        put(x, fade(w, 0.02, 0.5), (j * LEN / 16 + rng.normal() * 0.4) * FS, rng.uniform(0.4, 1), True)
    return x


@snd("fish_jump", n=5, spl=70, var=3, verb=0.3)
def _(rng, i):
    from steps import contact
    return fade(contact(N(1.0), rng, "shallowwater", 0.01, 0.8, 1.2, 0.05), 0.002, 0.3)


# ---------- thunder

def thunder(rng, dist, sec):
    """Lightning channel as a crooked line of thousands of short sources. Every piece sends an N-wave; what we hear is the
    order in which they arrive (Few 1969; Ribner and Roy 1982). Near: cracks and claps. Far: only the low rolling remains."""
    n = N(sec)
    pos, src = np.array([0.0, 0.0, 0.0]), []
    step = 7.0
    d = np.array([0.0, 0.0, 1.0])
    tops = []
    for k in range(int(rng.uniform(650, 900))):              # up to the cloud, then sideways inside it
        up = 1.0 if pos[2] < 2600 else -0.02
        d = 0.75 * d + 0.55 * rng.normal(size=3) + np.array([0, 0, 0.22 * up])
        d /= np.linalg.norm(d)
        q = pos + d * step
        q[2] = max(q[2], 3.0)
        src.append((0.5 * (pos + q), d.copy(), 1.0))
        pos = q
        if rng.uniform() < 0.02 and k > 20:
            tops.append((pos.copy(), rng.uniform(0.25, 0.6)))
    for p, g in tops:                                         # branches
        dd = rng.normal(size=3)
        for _ in range(int(rng.uniform(20, 70))):
            dd = 0.8 * dd + 0.5 * rng.normal(size=3) + np.array([0, 0, -0.1])
            dd /= np.linalg.norm(dd)
            q = p + dd * step
            q[2] = max(q[2], 3.0)
            src.append((0.5 * (p + q), dd.copy(), g))
            p = q
    P = np.array([s[0] for s in src])
    D = np.array([s[1] for s in src])
    G = np.array([s[2] for s in src])
    L = np.array([dist, 0, 1.7])
    v = L - P
    r = np.linalg.norm(v, axis=1)
    cosb = np.abs((v * D).sum(1)) / r
    amp = G / r * (0.08 + np.exp(-(cosb / 0.35) ** 2))        # a stick radiates sideways
    t = r / C
    t -= t.min()
    out = np.zeros(n)
    ed = np.quantile(r, np.linspace(0, 1, 9))
    ed[-1] += 1
    for a, b in zip(ed[:-1], ed[1:]):
        s = (r >= a) & (r < b)
        rm = r[s].mean()
        w = 0.0030 * (rm / 300) ** 0.4                       # the wave gets longer on its way
        m = N(w * 1.0)
        nw = np.interp(np.arange(m + 8), [0, 2, m, m + 7], [0, 1, -1, 0])
        l = np.zeros(n)
        at = (t[s] * FS).astype(int) + 60
        ok = at < n
        np.add.at(l, at[ok], amp[s][ok] * rng.uniform(0.5, 1.5, ok.sum()))
        l = signal.fftconvolve(l, nw)[:n]
        out += through_air(l, rm * 1.0, 0.35)
    out /= np.abs(out).max()
    k = np.clip(np.log2(2400 / dist), 0, 4)                  # the nearer, the more tearing and crackling
    out = norm(fir(out, [(20, 0), (150, 0), (500, 2.2 * k), (1500, 4.5 * k), (5000, 5.0 * k), (12000, 3.0 * k)]))
    # Mountains and wood answer.
    ir = np.zeros(N(6))
    ir[0] = 1
    for at, sp, f, g in [(0.12, 0.25, 700, 0.35), (1.0, 0.7, 380, 0.45), (2.4, 1.1, 240, 0.38)]:
        ir += slope_echo(rng, 6, at, sp, f * (1 + 0.4 * k), g * 3.2 / (1 + 0.45 * k)).mean(1)
    return signal.fftconvolve(out, ir)[:n]


@snd("thunder_near", n=4, spl=155, kind="one", var=1, ref=60, verb=0.15)
def _(rng, i):
    x = thunder(rng, [90, 160, 240, 330][i], 11)
    x = sat(x, 2.4)
    return fade(x, 0, 3)


@snd("thunder_mid", n=4, spl=155, kind="one", var=1, ref=60, verb=0.1)
def _(rng, i): return fade(sat(thunder(rng, [800, 1150, 1500, 1900][i], 15), 1.6), 0.005, 4)


@snd("thunder_far", n=4, spl=155, kind="one", var=1, ref=60, verb=0.0)
def _(rng, i): return fade(sat(lp(thunder(rng, [2800, 3600, 4400, 6000][i], 18), 260, 1), 1.4), 0.3, 6)


# ---------- insects and frogs

def tree_cricket(rng, n, f, rate, duty=0.6):
    """Continuous trill: pure tone, 40-60 wing strokes per second."""
    p = np.cumsum(rate * (1 + 0.01 * slow(n, rng, 0.5, True)))
    p *= np.round(p[-1] / FS) * FS / p[-1] / FS
    e = np.clip(np.sin(2 * np.pi * p) + duty - 0.5, 0, 1) ** 0.8
    q = np.cumsum(f * (1 + 0.002 * slow(n, rng, 1, True)))
    q *= np.round(q[-1] / FS) * FS / q[-1] / FS
    return e * np.sin(2 * np.pi * q)


@loop("bed_crickets", 46, ref=3)
def _(rng, i):
    """Warm night: a field of crickets, chirpers and trillers at many distances."""
    n = N(LEN)
    x = np.zeros(n)
    for k in range(9):
        f = rng.uniform(2700, 3500)
        g = rng.uniform(0.05, 0.5) ** 1.3
        e = np.clip(0.6 + 0.8 * slow(n, rng, 0.08, True), 0, 1)
        x += g * e * tree_cricket(rng, n, f, rng.uniform(36, 48))
    for k in range(16):                                       # chirps of 3-4 pulses, 2-3 per second
        f = rng.uniform(4100, 5000)
        g = rng.uniform(0.05, 1.0) ** 1.6
        per = rng.uniform(0.35, 0.6)
        cnt = int(LEN / per)
        per = LEN / cnt
        off = rng.uniform(0, per)
        sil = slow(n, rng, 0.05, True)
        np_ = int(rng.integers(2, 5))
        m = N(0.013)
        t = np.arange(m) / FS
        pul = np.sin(np.pi * t / t[-1]) ** 1.3 * np.sin(2 * np.pi * f * t * (1 - 1.2 * t))
        for j in range(cnt):
            at = off + j * per + rng.normal() * 0.012
            if sil[int(at * FS) % n] < -0.4:
                continue
            for q in range(np_):
                put(x, pul, (at + q * 0.022) * FS, g * (0.6 + 0.4 * q / np_), True)
    return x + noise(n, rng, [(2000, -40), (3000, 0), (5500, 0), (9000, -30)]) * 0.012


@loop("bed_meadow_day", 44, ref=3)
def _(rng, i):
    """Grasshoppers: dry buzzes of 5-14 kHz noise pulses."""
    n = N(LEN)
    x = np.zeros(n)
    for k in range(14):
        fc = rng.uniform(5500, 11500)
        g = rng.uniform(0.08, 1.0) ** 1.5
        rate = rng.uniform(18, 60)
        c = noise(n, rng, [(fc * 0.5, -40), (fc * 0.85, 0), (fc * 1.2, 0), (min(fc * 1.8, 21000), -34)])
        p = np.cumsum(rate * (1 + 0.04 * slow(n, rng, 2, True))) / FS
        e = np.exp(-(p % 1) / 0.25)
        gate = np.zeros(n)
        t = rng.uniform(0, 3)
        while t < LEN:
            d = rng.uniform(0.6, 2.8)
            m = N(d)
            put(gate, np.minimum(1, np.linspace(0, 4, m)) * np.minimum(1, np.linspace(8, 0, m)), t * FS, 1, True)
            t += d + rng.exponential(2.5) + 0.4
        x += c * e * np.clip(gate, 0, 1) * g
    return x


@snd("fly_pass", n=6, spl=48, var=3, verb=0)
def _(rng, i):
    """A bumblebee or a big fly goes past: wing beat 130-230 Hz with Doppler bend."""
    sec = rng.uniform(1.6, 3.0)
    n = N(sec)
    t = np.linspace(-1, 1, n)
    f = rng.uniform(130, 230) * (1 - 0.035 * np.tanh(t * 5)) * (1 + 0.012 * slow(n, rng, 9))
    ph = np.cumsum(f) / FS
    x = lp(signal.sawtooth(2 * np.pi * ph, 0.3), 1900, 1) * (1 + 0.2 * slow(n, rng, 30)) + 0.12 * bp(rng.normal(size=n), 400, 3000)
    return x * (1 / (1 + (t * 5) ** 2)) * adsr(n, 0.3, 0.4)


def frog(rng, kind):
    if kind == 0:                                             # rising "wreep"
        n = N(rng.uniform(0.35, 0.55))
        t = np.linspace(0, 1, n)
        r = np.interp(t, [0, 1], [48, 82])
        p = np.cumsum(r) / FS
        e = np.exp(-(p % 1) / 0.35)
        f = np.interp(t, [0, 1], [1500, 2700]) * rng.uniform(0.95, 1.05)
        ph = 2 * np.pi * np.cumsum(f) / FS
        return (np.sin(ph) + 0.35 * np.sin(2 * ph)) * e * adsr(n, 0.05, 0.06)
    n = N(rng.uniform(0.16, 0.32))                            # low pulsed croak
    r = rng.uniform(38, 55)
    p = np.arange(n) / FS * r
    k = p.astype(int)
    g = np.exp(-(p % 1) / 0.2) * (0.8 + 0.3 * rng.normal(size=k[-1] + 2)[k])
    x = tvfilt(hp(g, 60) + 0.25 * g * rng.normal(size=n), formant_resp([520 * rng.uniform(0.92, 1.1), 1250, 2300], [70, 120, 200], [0, -4, -10], 0.1))
    return x * adsr(n, 0.02, 0.05)


@loop("bed_frogs", 58, ref=3)
def _(rng, i):
    """Spring night at still water: groups answer each other in waves."""
    n = N(LEN)
    x = np.zeros(n)
    wave = slow(n, rng, 0.09, True)
    for k in range(18):
        kind = 0 if k % 3 else 1
        g = rng.uniform(0.05, 1) ** 1.7
        per = rng.uniform(0.7, 1.6)
        t = rng.uniform(0, per)
        c = [norm(frog(rng, kind)) for _ in range(3)]
        while t < LEN:
            if wave[int(t * FS) % n] > rng.uniform(-1.6, 0.6):
                put(x, c[int(rng.integers(0, 3))], t * FS, g * rng.uniform(0.7, 1), True)
            t += per * rng.uniform(0.85, 1.25)
    return x


@snd("frog_solo", n=6, spl=66, var=3, verb=0.3)
def _(rng, i): return np.concatenate([np.r_[norm(frog(rng, i % 2)), np.zeros(N(rng.uniform(0.2, 0.5)))] for _ in range(int(rng.integers(1, 4)))])


# ---------- wood, ice, quiet

@snd("tree_creak", n=8, spl=62, var=3, verb=0.7)
def _(rng, i):
    """Two trunks rub in the wind: stick-slip through a long wooden body."""
    sec = rng.uniform(0.9, 2.8)
    n = N(sec)
    r = np.clip(curve(n, [(0, rng.uniform(12, 30)), (0.4, rng.uniform(50, 120)), (0.7, rng.uniform(30, 90)), (1, rng.uniform(8, 25))]) * (1 + 0.16 * slow(n, rng, 12)), 4, 300)
    k = np.floor(np.cumsum(r) / FS)
    p = np.flatnonzero(np.diff(k) > 0)
    y = np.zeros(n)
    y[p] = rng.lognormal(0, 0.45, len(p))
    b = rng.uniform(260, 460)
    h = modes(N(0.12), b * np.array([1, 1.62, 2.41, 3.3, 4.7, 6.5]), [0.016, 0.012, 0.009, 0.006, 0.004, 0.003], [1, 0.9, 1, 0.7, 0.5, 0.3], rng)
    return fade(signal.fftconvolve(y, h)[:n] * curve(n, [(0, 0), (0.25, 1), (0.7, 0.8), (1, 0)]), 0.02, 0.15)


@snd("ice_crack", n=6, spl=96, var=3, ref=2, verb=0.8)
def _(rng, i):
    """A crack runs through lake ice. High frequencies travel faster in a plate, so the far part arrives as a falling chirp."""
    n = N(rng.uniform(1.6, 2.6))
    x = np.zeros(n)
    t = np.arange(n) / FS
    for k in range(int(rng.integers(2, 6))):
        a = rng.uniform(0, 0.7) * (k > 0)
        tt = np.maximum(t - a, 1e-4)
        K = rng.uniform(5, 26)
        f = np.minimum((K / tt) ** 2 / 14 + rng.uniform(140, 260), 9000)
        ph = 2 * np.pi * np.cumsum(f * (t > a)) / FS
        x += np.sin(ph) * np.exp(-tt / rng.uniform(0.10, 0.3)) * (t > a) * rng.uniform(0.3, 1)
        put(x, norm(click(0.6, rng, 900, 12000)), a * FS, 0.5)
    return fade(x + 0.25 * modes(n, [62, 95, 143], [0.3, 0.2, 0.12], [1, 0.7, 0.5], rng), 0.0005, 0.5)


@snd("ice_boom", n=4, spl=100, var=3, ref=5, verb=0.9)
def _(rng, i):
    """The whole sheet settles: whale-like low glides."""
    n = N(rng.uniform(2.5, 4.0))
    x = np.zeros(n)
    t = np.arange(n) / FS
    for k in range(3):
        a = rng.uniform(0, 0.8)
        f = rng.uniform(70, 130) + rng.uniform(200, 700) * np.exp(-np.maximum(t - a, 0) / rng.uniform(0.08, 0.3))
        x += np.sin(2 * np.pi * np.cumsum(f * (1 + 0.02 * slow(n, rng, 8)) * (t > a)) / FS) * np.exp(-np.maximum(t - a, 0) / rng.uniform(0.4, 0.9)) * (t > a) * (1 - np.exp(-np.maximum(t - a, 0) / 0.01))
    return fade(x + 0.15 * lp(rng.normal(size=n), 300) * np.exp(-t / 0.5), 0.01, 1)


@snd("snow_slump", n=5, spl=62, var=3, verb=0.3)
def _(rng, i):
    """A load of snow slides from a branch."""
    from steps import burst, thud, decay
    n = N(1.4)
    x = burst(n, rng, [(100, -8), (400, 0), (1500, -3), (5000, -10), (12000, -24)], 0.02, 0.16, 0.18, 0.5)
    return fade(x + 0.9 * np.r_[np.zeros(N(0.55)), thud(n - N(0.55), rng, 70, 0.05)] + np.r_[np.zeros(N(0.5)), burst(n - N(0.5), rng, [(80, 0), (400, 0), (1800, -8), (7000, -22)], 0, 0.02, 0.10, 0.9)], 0.05, 0.3)


@snd("cone_fall", n=5, spl=60, var=3, verb=0.3)
def _(rng, i):
    from steps import contact
    n = N(1.0)
    x = np.zeros(n)
    t = 0.0
    for k in range(int(rng.integers(1, 4))):
        put(x, modes(N(0.08), rng.uniform(500, 900) * np.array([1, 1.9, 3.2]), [0.008, 0.005, 0.003], [1, 0.7, 0.4], rng), t * FS, 0.6)
        t += rng.uniform(0.12, 0.3)
    return fade(x + contact(n, rng, "soil", min(t, 0.7), 0.6, 0.5, 0.03), 0, 0.2)


def wide(n, rng, pts, depth, mod=(0.03, 2)):
    a, b, c = (bands_noise(n, rng, pts, depth=depth, mod=mod) for _ in range(3))
    return np.stack([a * 0.8 + c * 0.6, b * 0.8 + c * 0.6], 1)


@snd("bed_air_forest", n=1, spl=27, kind="loop", var=0, verb=0)
def _(rng, i): return wide(N(LEN), rng, [(30, -4), (120, 0), (400, -6), (1200, -14), (4000, -26), (12000, -46)], 0.2)


@snd("bed_air_winter", n=1, spl=22, kind="loop", var=0, verb=0)
def _(rng, i): return wide(N(LEN), rng, [(30, 0), (90, 0), (300, -12), (1000, -26), (4000, -44), (12000, -60)], 0.25)


@snd("bed_menu", n=1, spl=44, kind="loop", var=0, verb=0, group="Music")
def _(rng, i):
    """Menu: evening air, far river, and a horn far away that is more place than melody."""
    from voices import crest, parts
    n = N(64)
    x = wide(n, rng, [(30, -6), (120, 0), (400, -5), (1200, -13), (4000, -26), (12000, -46)], 0.25) * 0.05
    x += wide(n, rng, [(50, -10), (200, 0), (500, -2), (1500, -14), (6000, -36)], 0.2) * 0.05
    from weapon import place_ir
    h = place_ir("valley", 7)
    M = parts(2.7)
    for at, a, b, g in ((6, 1, 2, 1), (24.5, 2, 1, 0.6), (31, 1, 1, 0.8), (49, 2, 3, 0.5)):
        y = crest(rng, 3.4, [(0, M[a] * 0.95), (0.35, M[a]), (0.6, M[b] * 0.99), (1, M[b] * 0.94)], [(0, 0), (0.3, 0.8), (0.7, 1), (1, 0)], 2.7, 0.2, air=0.05)
        y = through_air(y, 900, 0.5)
        for c in range(2):
            w = signal.fftconvolve(y, h[:, c])
            put(x[:, c], w / 6, at * FS, g * 0.9, True)
    return x
