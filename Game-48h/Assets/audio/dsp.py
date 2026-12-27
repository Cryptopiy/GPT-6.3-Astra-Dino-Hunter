"""Building blocks of all synthesized sounds. 48 kHz, float64, mono arrays of shape (n,), stereo (n, 2)."""
import hashlib

import numpy as np
from scipy import signal

FS = 48000
C = 343.0


def rng_for(*key):
    """Same name, same sound on every machine."""
    return np.random.default_rng(int.from_bytes(hashlib.sha256("|".join(map(str, key)).encode()).digest()[:8], "little"))


def N(sec):
    return int(round(sec * FS))


def T(sec):
    return np.arange(N(sec)) / FS


def db(x):
    return 10 ** (np.asarray(x) / 20)


def todb(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-12))


# ---------- curves and envelopes

def curve(n, pts):
    """Smooth (monotone cubic) curve through (time 0..1, value) points."""
    from scipy.interpolate import PchipInterpolator
    x, y = zip(*pts)
    return PchipInterpolator(x, y)(np.linspace(x[0], x[-1], n)) if len(pts) > 1 else np.full(n, y[0])


def adsr(n, a, r, shape=1.0):
    """Raised-cosine attack and release (seconds)."""
    e = np.ones(n)
    na, nr = min(n // 2, N(a)), min(n // 2, N(r))
    if na:
        e[:na] = (0.5 - 0.5 * np.cos(np.pi * np.arange(na) / na)) ** shape
    if nr:
        e[-nr:] *= (0.5 + 0.5 * np.cos(np.pi * np.arange(nr) / nr)) ** shape
    return e


def fade(x, a=0.002, r=0.01):
    e = adsr(len(x), a, r)
    return x * (e if x.ndim == 1 else e[:, None])


def slow(n, rng, hz, circ=False):
    """Random smooth curve, unit variance, energy below hz. circ: it closes on itself."""
    m = n if circ else int(n * 1.0) + 4 * int(FS / max(hz, 1e-3))
    k = np.fft.rfftfreq(m, 1 / FS)
    top = max(3, int(np.searchsorted(k, hz * 3)))
    sp = np.zeros(len(k), complex)
    f = k[1:top]
    sp[1:top] = (rng.normal(size=len(f)) + 1j * rng.normal(size=len(f))) * np.exp(-0.5 * (f / hz) ** 2)
    x = np.fft.irfft(sp, m)[:n]
    return x / (x.std() + 1e-12)


def fractal(n, rng, lo, hi, slope=1.0, circ=True):
    """Random envelope with a 1/f^slope power spectrum between lo and hi Hz, unit variance: real wind, water and crowds move like this."""
    m = n if circ else signal.next_fast_len(n + N(0.5))
    k = np.fft.rfftfreq(m, 1 / FS)
    a = np.zeros(len(k))
    b = (k >= lo) & (k <= hi)
    if b.sum() < 2:
        b = np.zeros(len(k), bool)
        b[1:4] = True
    a[b] = k[b] ** (-slope / 2)
    x = np.fft.irfft(a * (rng.normal(size=len(k)) + 1j * rng.normal(size=len(k))), m)[:n]
    return x / (x.std() + 1e-12)


# ---------- noise and filters

def shape_db(f, pts):
    """Interpolates (Hz, dB) points on a logarithmic frequency axis."""
    fr, g = zip(*pts)
    return np.interp(np.log(np.maximum(f, 1.0)), np.log(fr), g)


def noise(n, rng, pts=None, circ=True):
    """Gaussian noise with the given spectrum ((Hz, dB) points). It is circular: the end joins the start."""
    k = np.fft.rfftfreq(n, 1 / FS)
    sp = rng.normal(size=len(k)) + 1j * rng.normal(size=len(k))
    sp[0] = 0
    if pts is not None:
        sp *= db(shape_db(k, pts))
    x = np.fft.irfft(sp, n)
    return x / (x.std() + 1e-12)


def eq(x, pts):
    """Zero-phase spectrum change, circular for loops, padded otherwise by the caller."""
    n = len(x)
    k = np.fft.rfftfreq(n, 1 / FS)
    g = db(shape_db(k, pts))
    if x.ndim == 2:
        g = g[:, None]
    return np.fft.irfft(np.fft.rfft(x, axis=0) * g, n, axis=0)


def minphase_fir(pts, taps=1024):
    """Causal filter from (Hz, dB) points: no pre-ringing before transients."""
    n = taps * 8
    k = np.fft.rfftfreq(n, 1 / FS)
    lm = shape_db(k, pts) * np.log(10) / 20
    cep = np.fft.irfft(lm, n)
    w = np.zeros(n)
    w[0] = 1
    w[1:n // 2] = 2
    w[n // 2] = 1
    h = np.fft.irfft(np.exp(np.fft.rfft(cep * w)), n)[:taps]
    h[-taps // 4:] *= np.linspace(1, 0, taps // 4) ** 2
    return h


def fir(x, pts, taps=1024):
    return signal.fftconvolve(x, minphase_fir(pts, taps))[:len(x)]


def lp(x, f, order=2):
    return signal.sosfilt(signal.butter(order, min(f, FS * 0.49), "low", fs=FS, output="sos"), x, axis=0)


def hp(x, f, order=2):
    return signal.sosfilt(signal.butter(order, f, "high", fs=FS, output="sos"), x, axis=0)


def bp(x, f0, f1, order=2):
    return signal.sosfilt(signal.butter(order, [f0, min(f1, FS * 0.49)], "band", fs=FS, output="sos"), x, axis=0)


def tvfilt(x, resp, hop=256, win=1024, nfft=4096):
    """Time-varying filter. resp(times_sec, freqs) -> complex (frames, bins). Causal if the response is."""
    n = len(x)
    pad = np.concatenate([np.zeros(win), x, np.zeros(win * 2)])
    w = signal.get_window("hann", win)
    starts = np.arange(0, len(pad) - win, hop)
    fr = np.lib.stride_tricks.sliding_window_view(pad, win)[starts] * w
    f = np.fft.rfftfreq(nfft, 1 / FS)
    out = np.zeros(len(pad) + nfft)
    norm = 0.5 * win / hop
    for i in range(0, len(starts), 512):
        s = starts[i:i + 512]
        H = resp((s + win / 2 - win) / FS, f)
        y = np.fft.irfft(np.fft.rfft(fr[i:i + 512], nfft, axis=1) * H, nfft, axis=1)
        for j, a in enumerate(s):
            out[a:a + nfft] += y[j] * wsyn(win, nfft)
    return out[win:win + n] / norm


_WS = {}


def wsyn(win, nfft):
    # Analysis window only: the synthesis side keeps the ringing of the filter, tapered at the far end.
    k = (win, nfft)
    if k not in _WS:
        w = np.ones(nfft)
        m = nfft // 4
        w[-m:] = 0.5 + 0.5 * np.cos(np.pi * np.arange(m) / m)
        _WS[k] = w
    return _WS[k]


def formant_resp(F, B, G=None, low=0.25, leak=0.02):
    """Resonances of a vocal tract in parallel. F, B: numbers or functions of time; G: dB per resonance (default: -2.5 dB steps).
    low: what passes below the first resonance (throat and nose walls), leak: broadband rest."""
    G = db([-2.5 * k for k in range(len(F))] if G is None else G)

    def r(t, f):
        s = 2j * np.pi * f[None, :]
        H = np.full((len(t), len(f)), leak, complex)
        for k in range(len(F)):
            fk = np.broadcast_to(np.asarray(F[k](t) if callable(F[k]) else F[k], float), t.shape)[:, None]
            bk = np.broadcast_to(np.asarray(B[k](t) if callable(B[k]) else B[k], float), t.shape)[:, None]
            w0, b = 2 * np.pi * fk, 2 * np.pi * bk
            H = H + G[k] * (-1) ** k * b * s / (s ** 2 + b * s + w0 ** 2)
            if k == 0 and low:
                H = H + low * w0 ** 2 / (s ** 2 + 1.4 * w0 * s + w0 ** 2)
            if k == len(F) - 1:                  # the endless row of higher resonances, smoothed
                H = H + 0.5 * G[k] * s / (s + 1.2 * w0) * 3 * w0 / (s + 3 * w0)
        return H
    return r


def tube(length_m, count, bw0=0.09, rng=None, spread=0.07):
    """Resonances of a vocal tract closed at the folds and open at the mouth: (2n-1)c/4L."""
    F, B = [], []
    for i in range(count):
        f = (2 * i + 1) * 350.0 / (4 * length_m)
        if rng is not None:
            f *= 1 + rng.normal() * spread
        F.append(f)
        B.append(30 * (0.5 / length_m) ** 0.5 + bw0 * f)
    return F, B


# ---------- objects

def modes(n, freqs, decays, amps, rng=None, phase=None):
    """Sum of damped sines; decays = time to 1/e."""
    t = np.arange(n) / FS
    out = np.zeros(n)
    for i, (f, d, a) in enumerate(zip(freqs, decays, amps)):
        if f > FS * 0.46:
            continue
        m = min(n, int(d * 9 * FS) + 1)
        ph = phase if phase is not None else (rng.uniform(0, 2 * np.pi) if rng is not None else 0)
        out[:m] += a * np.exp(-t[:m] / d) * np.sin(2 * np.pi * f * t[:m] + ph)
    return out


def click(ms, rng, lo=800, hi=12000):
    n = N(max(ms, 0.2) * 6 / 1000)
    x = rng.normal(size=n) * np.exp(-np.arange(n) / FS / (ms / 1000))
    return bp(np.concatenate([x, np.zeros(200)]), lo, hi, 1)


def put(out, x, at, gain=1.0, circ=False):
    """Adds x to out at sample 'at'."""
    n = len(out)
    at = int(at)
    if circ:
        at %= n
        while len(x):
            m = min(len(x), n - at)
            out[at:at + m] += x[:m] * gain
            x = x[m:]
            at = 0
        return out
    a0 = max(0, -at)
    m = min(len(x), n - at)
    if m > a0:
        out[at + a0:at + m] += x[a0:m] * gain
    return out


def pan(x, p):
    """Constant power, p -1..1."""
    a = (p + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)], 1) * 1.0


def poisson_times(rng, rate, sec, dens=None):
    """Event times; dens: function 0..1 of time (thinning)."""
    k = rng.poisson(rate * sec)
    t = np.sort(rng.uniform(0, sec, k))
    if dens is not None:
        t = t[rng.uniform(size=len(t)) < dens(t)]
    return t


def bubbles(n, rng, rate, rmin, rmax, power=1.8, amp=1.0, rise=0.1, circ=True, dens=None, depth_damp=1.0):
    """Air bubbles in water (Minnaert resonance f = 3.26/r, van den Doel's damping): the voice of every stream."""
    sec = n / FS
    ts = poisson_times(rng, rate, sec, dens)
    out = np.zeros(n)
    u = rng.uniform(size=len(ts))
    a, b = rmin ** (1 - power), rmax ** (1 - power)
    r = (a + (b - a) * u) ** (1 / (1 - power))
    for t0, ri in zip(ts, r):
        f = 3.26 / ri
        d = (0.13 / ri + 0.0072 * ri ** -1.5) * depth_damp
        m = min(int(6.5 / d * FS), n, FS)
        t = np.arange(m) / FS
        sig = rise * d * rng.uniform(0, 1.6) * (rng.uniform() < 0.6)
        x = np.sin(2 * np.pi * f * t * (1 + sig * t)) * np.exp(-d * t)
        at = min(16, m)
        x[:at] *= np.linspace(0, 1, at)
        put(out, x, t0 * FS, amp * (ri / rmax) ** 1.2 * rng.uniform(0.15, 1) ** 1.8, circ)
    return out


def crunch(n, rng, rate, env, fmin, fmax, dec=(0.0008, 0.006), power=2.2, partials=2, circ=False):
    """Many small breaking or knocking events (leaves, gravel, ice, snow grains). env(t in seconds) 0..1 is the density and force."""
    sec = n / FS
    ts = poisson_times(rng, rate, sec, env)
    out = np.zeros(n)
    for t0 in ts:
        f = np.exp(rng.uniform(np.log(fmin), np.log(fmax)))
        d = rng.uniform(*dec) * (fmax / f) ** 0.25
        m = min(n, int(d * 7 * FS) + 8)
        t = np.arange(m) / FS
        x = np.zeros(m)
        for k in range(partials):
            x += np.sin(2 * np.pi * f * (1 + k * rng.uniform(0.35, 0.9)) * t + rng.uniform(0, 6.28)) * np.exp(-t / d * (1 + k * 0.6))
        x += rng.normal(size=m) * np.exp(-t / d * 2.5) * 0.7
        put(out, x, t0 * FS, rng.pareto(power) * 0.35 * (0.3 + 0.7 * float(env(np.array([t0]))[0])), circ)
    return out


def sat(x, drive):
    """Soft saturation as in flesh, air near a muzzle or a recorder; keeps the peak at 1."""
    p = np.abs(x).max() + 1e-12
    return np.tanh(x / p * drive) / np.tanh(drive)


def norm(x, peak=1.0):
    return x / (np.abs(x).max() + 1e-12) * peak


# ---------- air

def air_alpha(f, temp_c=12.0, rh=70.0):
    """Absorption in dB per metre, ISO 9613-1."""
    TK = temp_c + 273.15
    T0, T01 = 293.15, 273.16
    psat = 10 ** (-6.8346 * (T01 / TK) ** 1.261 + 4.6151)
    h = rh * psat
    frO = 24 + 4.04e4 * h * (0.02 + h) / (0.391 + h)
    frN = (TK / T0) ** -0.5 * (9 + 280 * h * np.exp(-4.170 * ((TK / T0) ** (-1 / 3) - 1)))
    f = np.asarray(f, float)
    return 8.686 * f ** 2 * (1.84e-11 * (TK / T0) ** 0.5 + (TK / T0) ** -2.5 * (
        0.01275 * np.exp(-2239.1 / TK) / (frO + f ** 2 / frO) + 0.1068 * np.exp(-3352.0 / TK) / (frN + f ** 2 / frN)))


def through_air(x, metres, extra_forest=0.0):
    """Air absorption, turbulence losses and (optional) scattering by a wood, minimum phase."""
    fr = np.geomspace(20, 24000, 60)
    g = -air_alpha(fr) * metres - metres * extra_forest * 0.06 * np.clip(np.log2(fr / 500), 0, 6) ** 1.2
    return fir(x, list(zip(fr, np.maximum(g, -110))), 2048)


# ---------- places

def scatter_ir(rng, sec, count, dist, power, hpf, forest, density_exp=2.0):
    """Echoes from many scatterers (trunks, rocks) spread around: arrival time from the distance, strength from the
    double spreading loss, air and foliage losses growing with the path. Returns stereo."""
    n = N(sec)
    out = np.zeros((n, 2))
    r = dist[0] + (dist[1] - dist[0]) * rng.uniform(size=count) ** (1 / density_exp)
    az = rng.uniform(-np.pi, np.pi, count)
    size = rng.lognormal(0, 0.5, count)
    amp = size / r ** power * rng.choice([-1, 1], count)
    path = 2 * r * (1 + rng.uniform(-0.05, 0.4, count))
    at = (path / C * FS).astype(int)
    p = np.sin(az)
    edges = np.geomspace(max(4, path.min() * 0.99), path.max() * 1.01, 14)
    for a, b in zip(edges[:-1], edges[1:]):
        s = (path >= a) & (path < b) & (at < n - 1)
        if not s.any():
            continue
        l = np.zeros((n, 2))
        np.add.at(l[:, 0], at[s], amp[s] * np.cos((p[s] + 1) * np.pi / 4))
        np.add.at(l[:, 1], at[s], amp[s] * np.sin((p[s] + 1) * np.pi / 4))
        for c in range(2):
            out[:, c] += through_air(l[:, c], (a * b) ** 0.5, forest)
    return hp(out, hpf, 1)


def slope_echo(rng, sec, at, spread, lpf, gain, width=0.8, attack=0.12):
    """Echo of a wooded mountain side: thousands of reflections smeared over 'spread' seconds."""
    n = N(sec)
    out = np.zeros((n, 2))
    m = N(spread * 6)
    t = np.arange(m) / FS
    e = np.where(t < spread * attack, t / (spread * attack), np.exp(-(t - spread * attack) / spread))
    lump = np.exp(0.55 * fractal(m, rng, 1.5, 30, 1.0))
    p = rng.uniform(-width, width)
    for c in range(2):
        x = rng.normal(size=m) * 0.75 + rng.normal(size=m) * 0.25
        x = lp(lp(x, lpf, 2), lpf * 1.8, 1) * e * lump
        g = np.cos((p + 1) * np.pi / 4) if c == 0 else np.sin((p + 1) * np.pi / 4)
        put(out[:, c], x, at * FS, gain * (0.35 + 0.65 * g) / (spread * FS) ** 0.5)
    return out


# ---------- measuring

_K = None


def kweight(x):
    global _K
    if _K is None:
        _K = np.array([[1.53512485958697, -2.69169618940638, 1.19839281085285, 1, -1.69065929318241, 0.73248077421585],
                       [1, -2, 1, 1, -1.99004745483398, 0.99007225036621]])
    return signal.sosfilt(_K, x, axis=0)


def loud(x, win=0.4, hop=0.05):
    """(max over windows, gated mean) of the K-weighted level in LUFS-like dB."""
    y = kweight(x if x.ndim == 2 else x[:, None]) ** 2
    e = y.sum(1)
    w = min(N(win), len(e))
    c = np.concatenate([[0], np.cumsum(e)])
    # Short sounds are measured as if followed by silence.
    s = np.arange(0, max(1, len(e) - w + 1), max(1, N(hop)))
    m = (c[s + w] - c[s]) / N(win) if w < N(win) else (c[s + w] - c[s]) / w
    L = -0.691 + 10 * np.log10(m + 1e-12)
    g = m[L > -70]
    if len(g):
        thr = -0.691 + 10 * np.log10(g.mean()) - 10
        g2 = m[L > thr]
        mean = -0.691 + 10 * np.log10(g2.mean())
    else:
        mean = -120.0
    return float(L.max()), float(mean)


# ---------- voices

def folds(rng, f0, jitter=0.012, shimmer=0.08, sub=0.0, chaos=0.0, oq=0.62, sharp=1.0):
    """Vocal folds or a syrinx: pulses of air. f0, sub, chaos: arrays or numbers.
    sub: every second pulse is weaker and late (subharmonics); chaos: irregular vibration (growl). Returns (pressure, opening)."""
    n = len(f0)
    m = float(np.mean(f0))
    sub, chaos = np.broadcast_to(sub, n), np.broadcast_to(chaos, n)
    f = f0 * (1 + jitter * slow(n, rng, min(m * 0.4, 400)) + jitter * 0.8 * slow(n, rng, 6))
    f = f * np.clip(1 + 0.42 * chaos * slow(n, rng, m * 0.45), 0.25, 2.5)
    ph = np.cumsum(f) / FS + rng.uniform()
    k = ph.astype(int)
    p = ph - k
    odd = k % 2
    p = np.clip(p - 0.13 * sub * odd, 0, 1)
    a = 1 + shimmer * rng.normal(size=k[-1] + 2)[k] - 0.55 * sub * odd
    a = a * np.exp(0.55 * chaos * rng.normal(size=k[-1] + 2)[k])
    o = np.clip(oq * (1 + 0.12 * chaos * rng.normal(size=k[-1] + 2)[k]), 0.2, 0.95)
    q = p / o
    open_ = np.where(q < 1, 6.75 * q ** 2 * (1 - q), 0)            # flow, peak 1
    d = np.where(q < 1, 2 * q - 3 * q ** 2, 0)                     # its derivative: the closing edge makes the overtones
    if sharp != 1.0:                                               # soft folds: rounder pulse
        d = sharp * d + (1 - sharp) * (open_ - 0.55 * oq) * 0.8
    return d * a, open_ * np.abs(a)


def animal(rng, sec, f0, amp, tract, jitter=0.012, shimmer=0.08, sub=0.0, chaos=0.0, oq=0.62, sharp=1.0, air=0.15,
           air_pts=((60, -20), (300, -4), (1200, 0), (5000, -8), (14000, -26)), flutter=0.10, fl_hz=11, G=None, low=0.25, mouth=None, leak=0.055):
    """A phrase. f0 and amp: curves [(time 0..1, value)...]; tract: (F, B); air: turbulent breath mixed in, partly gated by the folds;
    mouth: curve 0..1, opening moves the resonances up and makes the sound brighter."""
    n = N(sec)
    f = np.exp(curve(n, [(t, np.log(v)) for t, v in f0]))
    e = np.clip(curve(n, amp), 0, None)
    e = e * np.clip(1 + flutter * slow(n, rng, fl_hz) + 0.5 * flutter * slow(n, rng, 3), 0.05, 3)
    c = curve(n, chaos) if isinstance(chaos, (list, tuple)) else np.full(n, chaos)
    s = curve(n, sub) if isinstance(sub, (list, tuple)) else np.full(n, sub)
    g, op = folds(rng, f, jitter, shimmer, np.clip(s, 0, 1), np.clip(c, 0, 1), oq, sharp)
    br = noise(n, rng, air_pts)
    air = curve(n, air) if isinstance(air, (list, tuple)) else np.full(n, air)
    src = g / (np.abs(g).max() + 1e-9) * e ** 1.15 + br * 0.33 * air * (0.35 + 0.65 * op) * np.sqrt(e)
    F, B = tract
    if mouth is not None:
        T1 = np.linspace(0, sec, 200)
        M = np.interp(T1, np.array([t for t, _ in mouth]) * sec, [v for _, v in mouth])
        F = [(lambda q, f=f, k=k: f * np.interp(q, T1, 0.82 + 0.36 * M / (1 + 0.35 * k))) for k, f in enumerate(F)]
        y = tvfilt(src, formant_resp(F, B, G, low, leak))
        # Closed lips let only the low part through.
        dull = fir(y, [(40, 0), (350, 0), (900, -8), (2500, -20), (8000, -40)])
        m = np.interp(np.arange(n) / FS, T1, M)
        y = y * m + dull * (1 - m)
    else:
        y = tvfilt(src, formant_resp(F, B, G, low, leak))
    return y
