"""Shared DSP for the Dino Hunter sound synthesis. Everything is made from numpy/scipy, no samples.
Rule for loops: every stage is circular (FFT noise, wrapped grains, circular convolution), so a loop has no seam at all."""
import zlib, json, os
from pathlib import Path
import numpy as np
from scipy import signal, fft as sfft
from scipy.interpolate import PchipInterpolator
import soundfile as sf

SR = 48000
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Source_Assets" / "audio"

def rng(name): return np.random.default_rng(zlib.crc32(str(name).encode()))
def ns(sec): return int(round(sec * SR))
def db(x): return 10 ** (np.asarray(x, float) / 20)
def todb(x): return 20 * np.log10(np.maximum(np.abs(x), 1e-12))
def tt(n): return np.arange(n) / SR
def rms(x): return float(np.sqrt(np.mean(np.square(x)) + 1e-30))
def unit(x): return x / (rms(x) + 1e-15)
def peak1(x): return x / (np.max(np.abs(x)) + 1e-15)

def robust(fn, *a):
    """the shared PC runs out of memory for moments: do the same item again instead of losing the whole part"""
    import time
    for i in range(60):
        try: return fn(*a)
        except MemoryError: pass
        time.sleep(10)
    return fn(*a)

# ---------- curves
def curve(n, pts):
    """smooth curve through (seconds, value) points"""
    t, v = zip(*pts)
    t = np.array(t, float); v = np.array(v, float)
    x = np.clip(tt(n), t[0], t[-1])
    return np.interp(x, t, v) if len(t) < 3 else PchipInterpolator(t, v)(x)

def slow(n, lo, hi, r, slope=0.0):
    """periodic slow random curve, mean 0, std 1, energy between lo and hi Hz"""
    f = np.fft.rfftfreq(n, 1 / SR)
    m = int(np.searchsorted(f, hi * 3)) + 2
    X = np.zeros(len(f), np.complex64)
    g = 1 / (1 + (f[:m] / hi) ** 6) * (f[:m] / (f[:m] + lo + 1e-9)) ** 2
    g[1:] *= (f[1:m]) ** (slope / 6.02 / 1.0) if slope else 1
    X[:m] = g * (r.standard_normal(m) + 1j * r.standard_normal(m)); X[0] = 0
    x = sfft.irfft(X, n)
    return x.astype(float) / (x.std() + 1e-15)

def perc(n, a, d, curvep=1.0):
    """attack a, exponential 60 dB decay time d (seconds)"""
    t = tt(n)
    e = np.exp(-6.9 * (np.maximum(t - a, 0) / d) ** curvep)
    return e * np.clip(t / max(a, 1e-5), 0, 1) ** 1.5

# ---------- spectra
def gains(f, pts):
    """dB curve through (hz, dB) points on a log frequency axis, as linear gain"""
    pts = list(pts); h1, d1 = pts[-1]
    if h1 < 15000: pts.append((24000, d1 - 14 * np.log2(24000 / h1)))       # nothing stays flat above the last point
    h, d = zip(*pts)
    return db(np.interp(np.log2(np.maximum(f, 1)), np.log2(h), d))

def noise(n, pts, r):
    """periodic gaussian noise with the given spectrum (dB per Hz), rms 1"""
    f = np.fft.rfftfreq(n, 1 / SR)
    X = (r.standard_normal(len(f)) + 1j * r.standard_normal(len(f))) * gains(f, pts)
    X[0] = 0
    return unit(sfft.irfft(X, n))

def cnoise(r, g):
    """gaussian spectrum with gain g, single precision to keep long beds small in memory"""
    X = np.empty(len(g), np.complex64); X.real = r.standard_normal(len(g), np.float32) * g; X.imag = r.standard_normal(len(g), np.float32) * g; return X

def noise2(n, pts, r, corr=0.2, lowcorr=250):
    """stereo noise, correlated in the bass like a real spaced pair"""
    f = np.fft.rfftfreq(n, 1 / SR); g = gains(f, pts)
    A, B, C = [cnoise(r, g) for _ in range(3)]
    c = corr + (0.9 - corr) / (1 + (f / lowcorr) ** 2)
    p, q = np.sqrt(c).astype(np.float32), np.sqrt(1 - c).astype(np.float32); del c, g
    L = p * C + q * A; R = p * C + q * B; del A, B, C
    L[0] = R[0] = 0
    x = np.stack([sfft.irfft(L, n), sfft.irfft(R, n)], 1)
    return x / rms(x)

def minphase(mag):
    """complex min phase spectrum for rfft magnitudes (even length)"""
    n = 2 * (len(mag) - 1)
    c = sfft.irfft(np.log(np.maximum(mag, 1e-7)), n)
    w = np.zeros(n); w[0] = 1; w[1:n // 2] = 2; w[n // 2] = 1
    return np.exp(sfft.rfft(c * w))

def eq(x, pts, circular=False, nfft=8192):
    """min phase filter by a dB curve"""
    f = np.fft.rfftfreq(nfft, 1 / SR)
    h = sfft.irfft(minphase(gains(f, pts)), nfft)
    h[nfft // 2:] *= np.linspace(1, 0, nfft - nfft // 2)
    return conv(x, h, circular)[:len(x)]

def conv(x, h, circular=False):
    """full convolution (or circular over len(x)); x may be stereo, h may be stereo"""
    if h.ndim == 2 or x.ndim == 2:
        X = x if x.ndim == 2 else np.stack([x, x], 1)
        H = h if h.ndim == 2 else np.stack([h, h], 1)
        return np.stack([conv(X[:, i], H[:, i], circular) for i in (0, 1)], 1)
    if circular:
        n = len(x)
        if len(h) > n:
            h = np.pad(h, (0, -len(h) % n)).reshape(-1, n).sum(0)
        return sfft.irfft(sfft.rfft(x) * sfft.rfft(h, n), n)
    return signal.oaconvolve(x, h) if len(h) * 4 < len(x) else signal.fftconvolve(x, h)

def sos(x, kind, fc, order=2, circular=False):
    s = signal.butter(order, fc, kind, fs=SR, output="sos")
    if circular:
        k = min(len(x), SR)
        return signal.sosfilt(s, np.concatenate([x[-k:], x]), axis=0)[k:]
    return signal.sosfilt(s, x, axis=0)
def hp(x, fc, o=2, c=False): return sos(x, "highpass", fc, o, c)
def lp(x, fc, o=2, c=False): return sos(x, "lowpass", fc, o, c)
def bp(x, lo, hi, o=2, c=False): return sos(x, "bandpass", (lo, hi), o, c)

def air(x, metres, foliage=0.0, circular=False):
    """air absorption (15 C, 70 %) plus excess loss in vegetation (0 open .. 1 dense)"""
    f = np.array([20, 125, 250, 500, 1000, 2000, 4000, 8000, 16000, 24000.])
    a = np.array([0, .0004, .001, .0022, .0045, .009, .026, .09, .28, .45]) * metres
    b = np.array([0, .01, .015, .03, .045, .06, .08, .12, .18, .22]) * min(metres, 200) * foliage
    return eq(x, list(zip(f, -np.minimum(a + b, 90))), circular)

def tvfilt(x, mags, win=2048):
    """time varying zero phase filter: mags = array(frames, win/2+1) spread evenly over x"""
    hop = win // 4; n = len(x)
    w = np.sqrt(signal.windows.hann(win, False))
    p = np.pad(x, (win, win)); out = np.zeros(len(p))
    k = np.arange(0, len(p) - win, hop)
    fr = np.lib.stride_tricks.sliding_window_view(p, win)[k] * w
    pos = np.clip((k + win / 2 - win) / n, 0, 1) * (len(mags) - 1)
    i = np.minimum(pos.astype(int), len(mags) - 2) if len(mags) > 1 else np.zeros(len(k), int)
    a = (pos - i)[:, None]
    M = mags[i] * (1 - a) + mags[np.minimum(i + 1, len(mags) - 1)] * a
    y = sfft.irfft(sfft.rfft(fr) * M, win) * w
    for j, s in enumerate(k): out[s:s + win] += y[j]
    return out[win:win + n] / 2

# ---------- grains
def add(buf, g, at, gain=1.0, wrap=False):
    n = len(buf); at = int(at)
    if wrap:
        at %= n
        while len(g):
            m = min(len(g), n - at); buf[at:at + m] += g[:m] * gain; g = g[m:]; at = 0
    else:
        if at < 0: g = g[-at:]; at = 0
        m = min(len(g), n - at)
        if m > 0: buf[at:at + m] += g[:m] * gain
    return buf

def times(n, rate, r):
    """random event positions; rate = events per second, number or curve of length n"""
    if np.isscalar(rate): return np.sort(r.integers(0, n, r.poisson(rate * n / SR)))
    c = np.cumsum(np.maximum(rate, 0)); k = r.poisson(c[-1] / SR)
    return np.sort(np.searchsorted(c, r.random(k) * c[-1]))

def scatter(n, pool, rate, r, gain=None, stereo=True, wrap=True, width=1.0):
    """random grains from a pool. gain(k) gives k linear gains. Stereo by level and time difference."""
    at = times(n, rate, r); k = len(at)
    g = r.lognormal(0, .6, k) if gain is None else gain(k)
    which = r.integers(0, len(pool), k); sg = r.choice([-1, 1], k)
    if not stereo:
        out = np.zeros(n); g = g * sg
        for i in range(len(pool)): _scat(out, pool[i], at[which == i], g[which == i], wrap)
        return out
    pan = r.uniform(-1, 1, k) * width; th = (pan + 1) * np.pi / 4
    itd = (pan * 28).astype(int)
    out = np.zeros((n, 2))
    for ch, gg, dl in ((0, np.cos(th), np.maximum(itd, 0)), (1, np.sin(th), np.maximum(-itd, 0))):
        o = np.zeros(n)
        for i in range(len(pool)):
            m = which == i; _scat(o, pool[i], at[m] + dl[m], (g * gg * sg)[m], wrap)
        out[:, ch] = o
    return out

def _scat(out, grain, at, g, wrap):
    n = len(out)
    if len(at) * 1.0 > 1500:   # dense: impulse train and convolution
        imp = np.zeros(n + (0 if wrap else 1))
        np.add.at(imp, at % n if wrap else np.minimum(at, n), g)
        y = signal.oaconvolve(imp, grain)
        out += y[:n]
        if wrap: out[:len(y) - n] += y[n:]
        return
    for a, b in zip(at, g): add(out, grain, a, b, wrap)

def modes(dur, f, t60, a, r=None, attack=0.0):
    """sum of decaying sines; arrays f, t60, a"""
    n = ns(dur); t = tt(n)[:, None]
    f, t60, a = [np.atleast_1d(np.asarray(v, float)) for v in (f, t60, a)]
    ph = r.uniform(0, 2 * np.pi, len(f)) if r is not None else np.zeros(len(f))
    x = (np.sin(2 * np.pi * f * t + ph) * np.exp(-6.9 * t / t60) * a * (f < 22000)).sum(1)
    k = max(int(attack * SR), 2); x[:k] *= np.linspace(0, 1, k)
    e = min(64, n // 4); x[-e:] *= np.linspace(1, 0, e)
    return x

def burst(dur, pts, r, a=0.0003, d=None, p=1.0):
    n = ns(dur); return noise(n, pts, r) * perc(n, a, d or dur, p) * fadeout(n)

def fadeout(n, part=.15):
    k = max(int(n * part), 1); e = np.ones(n); e[-k:] = .5 + .5 * np.cos(np.linspace(0, np.pi, k)); return e

def bubble(f0, r, damp=None, rise=None):
    """Minnaert bubble: damped sine that rises as the bubble nears the surface"""
    d = damp or (0.13 * f0 + 0.0072 * f0 ** 1.5) * r.uniform(.6, 1.6)
    n = min(ns(7 / d), ns(.15)); t = tt(n)
    xi = (rise if rise is not None else r.uniform(0, .12)) * d
    x = np.sin(2 * np.pi * f0 * (t + xi * t * t / 2)) * np.exp(-d * t)
    k = max(int(SR / f0 * .5), 4); k = min(k, n // 2); x[:k] *= np.linspace(0, 1, k) ** 1.5
    return x

def pareto(k, r, alpha=2.0, cap=12.0): return np.minimum((1 - r.random(k)) ** (-1 / alpha), cap)

# ---------- voices
def tract(formants, f, floor=-60, tilt=0.0):
    """magnitude of parallel formants [(hz, bandwidth, dB), ...]"""
    H = np.zeros(len(f)) + db(floor)
    for fc, bw, g in formants:
        H = H + db(g) * (bw / 2 * fc) / np.sqrt((f - fc) ** 2 * (f + fc) ** 2 / (4) + (bw * f / 2) ** 2 + 1e-9)
    return H * np.maximum(f / 1000, .02) ** (tilt / 6.02)

def voice(n, f0, amp, env_fn, r, corner=400., slope=12., jitter=.01, shimmer=.06, sub=0., breath=.05, bmod=.6,
          frames=60, nfft=8192, wander=.0, bnoise=None):
    """Pulse voice: every glottal pulse is its own min phase impulse response, so periods differ as in real folds.
    f0, amp, corner, sub, jitter, breath: numbers or curves of length n. env_fn(u, f) -> tract magnitude at relative time u."""
    ar = lambda v: np.broadcast_to(np.asarray(v, float), (n,))
    f0, amp, corner, sub, jitter, breath = map(ar, (f0, amp, corner, sub, jitter, breath))
    f = np.fft.rfftfreq(nfft, 1 / SR)
    us = np.linspace(0, 1, frames)
    M = np.array([env_fn(u, f) for u in us])
    spec = []
    for j, u in enumerate(us):
        c = corner[min(int(u * (n - 1)), n - 1)]
        s = f / (f + 12) / (1 + (f / c) ** 2) ** (slope / 12.04)
        spec.append(minphase(np.maximum(M[j] * s, 1e-6)))
    spec = np.array(spec)
    out = np.zeros(n + nfft); pul = np.zeros(n)
    t, i = r.uniform(0, .5) / max(f0[0], 5), 0
    w2 = 2j * np.pi * f
    tail = np.ones(nfft); tail[nfft * 3 // 4:] = np.linspace(1, 0, nfft - nfft * 3 // 4)
    walk = 0.
    while t * SR < n - 1:
        k = int(t * SR); a = amp[k]
        if a > 1e-4:
            u = k / (n - 1) * (frames - 1); j = min(int(u), frames - 2); v = u - j
            S = spec[j] * (1 - v) + spec[j + 1] * v
            g = a * max(0, 1 + shimmer * r.standard_normal()) * (1 - sub[k] * (i & 1))
            g /= np.sqrt(max(f0[k], 1))
            out[k:k + nfft] += sfft.irfft(S * np.exp(-w2 * (t - k / SR)), nfft) * tail * g
            pul[k] = 1
        walk = .97 * walk + wander * r.standard_normal()
        T = 1 / max(f0[k] * (1 + walk), 3)
        t += T * max(.4, 1 + jitter[k] * r.standard_normal() + .12 * sub[k] * (1 if i & 1 else -1)); i += 1
    out = out[:n]; ref = rms(out[amp > .3 * amp.max()]) if (amp > .3 * amp.max()).any() else 1
    out = out / (ref + 1e-12)
    if np.max(breath) > 0:
        ff = np.fft.rfftfreq(2048, 1 / SR)
        B = np.array([(bnoise or env_fn)(u, ff) for u in us])
        x = tvfilt(r.standard_normal(n), B)
        ph = np.cumsum(f0) / SR
        x = unit(x) * breath * (1 - bmod + bmod * (.5 + .5 * np.cos(2 * np.pi * ph)) ** 2 * 1.6)
        out = out + x * amp ** .7
    return out

def tone(n, f0, amps, r, jit=0.0):
    """additive: harmonics k with amplitude curves amps[k] (numbers or curves); for whistles and strings"""
    f = f0 * (1 + jit * slow(n, 3, 60, r)) if jit else f0
    ph = 2 * np.pi * np.cumsum(np.broadcast_to(f, (n,))) / SR + r.uniform(0, 6.28)
    x = np.zeros(n)
    for k, a in enumerate(amps, 1):
        x += np.sin(k * ph + (0 if k == 1 else r.uniform(0, 6.28))) * a * (np.asarray(f0) * k < 21000)
    return x

# ---------- places
def make_ir(kind, seed=0):
    """stereo impulse responses without the direct sound (wet only), energy about 1 for a 1 m source"""
    r = rng(f"ir{kind}{seed}")
    L = {"forest": 2.6, "trees": 3.4, "meadow": 1.8, "lake": 8.0, "tent": .35, "hall": 3.2}[kind]; n = ns(L); t = tt(n)
    out = np.zeros((n, 2))
    if kind == "forest":
        # trunks: arrivals from 6 ms, denser with t^2 then dying; trunks scatter highs, canopy eats them later
        k = 2600; at = r.gamma(1.6, .16, k) + .006
        for ch in (0, 1):
            tau = at + r.uniform(-.0006, .0006, k) * (1 if ch else -1)
            g = r.standard_normal(k) * np.exp(-tau * 3.4) / (1 + 14 * tau)
            x = np.zeros(n); i = (tau * SR).astype(int); m = i < n; np.add.at(x, i[m], g[m])
            a = eq(x, [(40, -30), (150, -14), (400, -5), (1000, 0), (2500, -1), (5000, -7), (10000, -17), (20000, -34)])
            b = lp(a, 1100, 1); mix = np.clip(t / .5, 0, 1); a = a * (1 - mix) + b * mix * 1.2
            d = noise(n, [(40, -10), (150, -2), (500, 0), (1500, -5), (4000, -18), (12000, -45)], r) * np.exp(-t * 4.6) * np.clip(t / .12, 0, 1) ** 1.5
            out[:, ch] = a / rms(a) + .8 * d / rms(d)
    elif kind == "trees":
        # answer of a closed forest to a very loud source: it is loudest at once and only falls, highs first. No build-up, that would smear the blast
        k = 7000; at = .0025 + (L - .01) * r.random(k); g = r.standard_normal(k) * r.lognormal(0, .5, k); lump = np.exp(.16 * slow(n, 1.5, 9, r))
        early = [(r.uniform(.004, .06), r.uniform(.5, 1.) * r.choice([-1, 1])) for _ in range(7)]        # the nearest trunks, single
        for ch in (0, 1):
            i = ((at + r.uniform(-.0006, .0006, k) * (1 if ch else -1)) * SR).astype(int); x = np.zeros(n); np.add.at(x, i.clip(0, n - 1), g); o = 0
            for lo, hi, tau, a in ((35, 180, .40, .8), (180, 500, .40, 1.), (500, 1400, .34, 1.), (1400, 3600, .23, .75), (3600, 9000, .12, .42)): y = bp(x, lo, hi, 1); o = o + a * y / rms(y) * np.exp(-t / tau)
            for a, b in early: add(o, lp(np.eye(1, 200)[0], 3500, 1) * SR / 3500 * 1.5, ns(a + (.0004 if ch else 0)), b)
            out[:, ch] = o * lump
    elif kind == "meadow":
        k = 700; at = .10 + r.gamma(2.2, .19, k)     # far forest edge, soft
        for ch in (0, 1):
            tau = at + r.uniform(-.002, .002, k)
            x = np.zeros(n); i = (tau * SR).astype(int); m = i < n; np.add.at(x, i[m], (r.standard_normal(k) * np.exp(-tau * 3))[m])
            a = eq(x, [(40, -22), (150, -8), (500, 0), (1500, -3), (3000, -11), (8000, -34), (20000, -60)])
            e = np.zeros(n)
            for dl, g in ((.0021, .5), (.013, .12), (.031, .10), (.058, .08), (.094, .07)):
                e[int((dl + r.uniform(0, .0008)) * SR)] += g * r.choice([-1, 1])
            out[:, ch] = a / rms(a) * .35 + lp(e, 4000, 1) / rms(e) * .65
    elif kind == "lake":
        # slopes of two mountains answer one after another, each answer smeared by the face of the slope. Three places in the basin, and no two seeds
        # have the same distances, widths or strengths: repeated shots must not show a fixed pattern. (s, width s, strength, low-pass Hz)
        faces = [[(.55, .10, .5, 3200), (1.25, .22, 1., 2200), (1.9, .30, .5, 1700), (2.75, .42, .62, 1300), (3.9, .6, .3, 950), (5.2, .7, .15, 700)],
                 [(.36, .08, .55, 3600), (.92, .16, .4, 2600), (1.72, .34, 1., 1900), (3.25, .5, .5, 1200), (4.5, .7, .28, 850)],
                 [(.78, .13, .75, 2900), (1.02, .20, .45, 2300), (2.3, .36, .9, 1500), (2.95, .40, .35, 1250), (4.25, .6, .36, 900), (5.6, .7, .14, 700)]][int(seed) % 3]
        q0 = rng(f"faces{seed}"); st = q0.uniform(.88, 1.14)
        faces = [(a * st * q0.uniform(.86, 1.16), w * q0.uniform(.65, 1.45), g * db(q0.uniform(-3.5, 3)), fc * q0.uniform(.8, 1.2), db(q0.uniform(-3, 3))) for a, w, g, fc in faces]
        for ch in (0, 1):
            x = np.zeros(n)
            for at, w, g, fc, pan in faces:
                m = ns(w * 4); e = tt(m) / w; e = e ** 1.2 * np.exp(-e * 1.6)
                q = noise(m, [(30, -8), (120, -1), (400, 0), (1000, -3), (3000, -14), (12000, -40)], r) * e * (1 + .6 * slow(m, 4, 25, r)).clip(0)
                q = lp(q, fc, 1); add(x, q / rms(q), ns(at + r.uniform(-.02, .02)), g * (pan if ch else 1 / pan) / np.sqrt(m / SR))
            d = noise(n, [(30, 0), (200, 0), (600, -5), (2000, -22), (9000, -60)], r) * np.exp(-t * .95) * np.clip(t / .8, 0, 1) ** 2
            out[:, ch] = x / rms(x) + .45 * d / rms(d)
    elif kind == "tent":
        for ch in (0, 1):
            out[:, ch] = noise(n, [(60, -20), (200, -4), (500, 0), (2000, -5), (6000, -16), (20000, -40)], r) * np.exp(-t * 28)
    elif kind == "hall":
        for ch in (0, 1):
            x = 0
            for lo, hi, t60 in ((30, 150, 2.6), (150, 500, 2.6), (500, 1500, 2.2), (1500, 4000, 1.6), (4000, 12000, .9)):
                x = x + bp(r.standard_normal(n), lo, hi, 1) * np.exp(-6.9 * t / t60)
            out[:, ch] = x * np.clip(t / .03, 0, 1)
    out *= fadeout(n, .2)[:, None]
    return out / np.sqrt((out ** 2).sum() / 2)

_IR = {}
def ir(kind, seed=0):
    if (kind, seed) not in _IR: _IR[kind, seed] = make_ir(kind, seed)
    return _IR[kind, seed]

def place(x, kind, wet_db, tail=None, circular=False, seed=0, mono=False):
    """dry + room. Output is longer by the tail"""
    h = ir(kind, seed)
    if mono: h = h[:, 0]
    if circular: return (x if (mono or x.ndim == 2) else np.stack([x, x], 1)) + db(wet_db) * conv(x, h, True)
    if tail: h = h[:ns(tail)] * (fadeout(ns(tail), .4) if mono else fadeout(ns(tail), .4)[:, None])
    w = conv(x, h) * db(wet_db); d = x if (mono or x.ndim == 2) else np.stack([x, x], 1)
    w[:len(x)] += d
    return w

def ground(x, dist=6., hs=1.5, hr=1.6, g=.45):
    """ground reflection between a source at height hs and the ear"""
    dl = (np.hypot(dist, hs + hr) - np.hypot(dist, hs - hr)) / 343
    y = np.pad(x, (0, ns(dl) + 64)); add(y, lp(x, 2500, 1), ns(dl), g); return y

# ---------- level and files
def lufs(x):
    """integrated loudness, ITU 1770 with gates; short files use one block"""
    x = x if x.ndim == 2 else x[:, None]
    y = signal.lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, .73248077421585], x, axis=0)
    y = signal.lfilter([1, -2, 1], [1, -1.99004745483398, .99007225036621], y, axis=0)
    b = ns(.4); h = b // 4
    if len(y) < b: y = np.pad(y, ((0, b - len(y)), (0, 0)))
    c = np.concatenate([np.zeros((1, y.shape[1])), np.cumsum(y ** 2, 0)])
    i = np.arange(0, len(y) - b + 1, h); p = ((c[i + b] - c[i]) / b).sum(1)
    if x.shape[1] == 1: p = p * 1.0
    l = -.691 + 10 * np.log10(p + 1e-15); k = l > -70
    if not k.any(): return -99.
    g = -.691 + 10 * np.log10(p[k].mean()) - 10; k &= l > g
    return float(-.691 + 10 * np.log10(p[k].mean()))

def soft(x, drive=1.0):
    return np.tanh(x * drive) / np.tanh(drive)

def limit(x, ceil):
    """look-ahead peak limiter, gentle"""
    a = np.abs(x) if x.ndim == 1 else np.abs(x).max(1)
    if a.max() <= ceil: return x
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    w = ns(.004); g = np.minimum(1, ceil / np.maximum(maximum_filter1d(a, 2 * w + 1, mode="wrap"), 1e-9))
    g = uniform_filter1d(uniform_filter1d(g, w, mode="wrap"), w, mode="wrap")
    return x * (g if x.ndim == 1 else g[:, None])

def trim(x, thr=-66, tail=.03):
    a = np.abs(x) if x.ndim == 1 else np.abs(x).max(1)
    k = np.nonzero(a > a.max() * db(thr))[0]
    return x[max(k[0] - 48, 0):min(k[-1] + ns(tail), len(x))]

def save(name, x, loud=None, peak=-1.5, loop=False, use="", gain=0.0, radius=None, hpf=18, keep=False):
    """write Source_Assets/audio/<group>/<name>.wav; loud = LUFS target, peak = ceiling dBFS (without loud: peak target).
    gain = mix level in dB the game should start with; radius = (full volume m, silent m)"""
    x = np.asarray(x, float)
    if loop: x = hp(x - x.mean(0), hpf, 2, True)
    else:
        z = ((0, ns(.25)),) + ((0, 0),) * (x.ndim - 1); x = hp(np.pad(x, z), hpf, 2)       # let the filter settle, so no offset is cut in
        x = x[:-ns(.25)] if keep else trim(x)
    if not loop:
        k = min(ns(.0004), len(x) // 8); e = min(ns(.02), len(x) // 6)
        w = np.ones(len(x)); w[:k] = np.linspace(0, 1, k); w[-e:] = .5 + .5 * np.cos(np.linspace(0, np.pi, e))
        x = x * (w if x.ndim == 1 else w[:, None])
    if loud is None: x = x / np.abs(x).max() * db(peak)
    else:
        over = float(todb(np.abs(x).max())) + loud - lufs(x) - peak         # how much the limiter would have to take
        if over > 4: loud -= over - 4; gain = round(gain + over - 4, 1)     # at most about 4 dB, the rest goes to the mix gain
        for _ in range(3): x = limit(x * db(loud - lufs(x)), db(peak))
    r = rng(name); d = (r.random(x.shape) - r.random(x.shape)) / 32768
    y = np.clip(np.round((x + d) * 32767), -32768, 32767).astype(np.int16)
    g = name.split("_")[0]; p = OUT / g; p.mkdir(parents=True, exist_ok=True)
    sf.write(p / f"{name}.wav", y, SR, subtype="PCM_16")
    meta = dict(name=name, file=f"{g}/{name}.wav", group=g, loop=loop, ch=x.ndim, sec=round(len(x) / SR, 3), lufs=round(lufs(x), 1),
                peak=round(float(todb(np.abs(x).max())), 1), use=use, gain_db=gain, radius_m=radius)
    q = ROOT / "Work" / "audio" / "meta"; q.mkdir(parents=True, exist_ok=True)
    (q / f"{name}.json").write_text(json.dumps(meta), encoding="utf8")
    print(f"{name:44s} {meta['sec']:7.2f}s {meta['lufs']:6.1f} LUFS peak {meta['peak']:5.1f}", flush=True)
    return x
