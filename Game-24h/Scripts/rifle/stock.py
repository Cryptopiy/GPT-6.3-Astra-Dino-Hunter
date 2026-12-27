"""Walnut stock as one parametric surface S(a,b): a runs along the rifle, b = arc length around the section from the top edge.
Checkering is cut as real pyramids. Silhouette points were traced from Style/08 (camsolve.py) in millimetres."""
import numpy as np
from math import pi
from kit import *
import metal as mt

# top edge: x, z, half width of the opening at the top (0 = closed)
TOP = np.array([(-343, -16.5, 0), (-300, -16.9, 0), (-240, -17.2, 0), (-190, -17.3, 0), (-160, -17.4, 0), (-150, -17.7, 0), (-144, -19.4, 0), (-137, -23.2, 0), (-128, -27.4, 0), (-118, -29.0, 0), (-108, -27.6, 0),
                (-97, -23.7, 0), (-88, -20.0, 0), (-80.0, -16.8, 0)])
# lower line: same count of a-stations is not needed, both are functions of a
BOT = np.array([(-343, -324, -137.5), (-300, -291, -131.6), (-250, -243, -120.4), (-205, -200, -109.6), (-175, -171.5, -103.0), (-161.5, -160.0, -101.2), (-158.5, -157.5, -101.6), (-150, -150.5, -103.0), (-130, -131.5, -105.8), (-110, -112.5, -108.6), (-101.5, -103.0, -110.0), (-99.0, -99.0, -109.8),
                (-94.5, -95.8, -104.0), (-89, -91.5, -95.5), (-81, -83.5, -84.0), (-71, -73.0, -75.2), (-60, -61.0, -69.6), (-47, -47.5, -66.9), (-30, -30, -66.2), (0, 0, -66.0), (60, 60, -64.2), (125, 125, -61.0), (185, 185, -56.4), (250, 250, -49.4), (320, 320, -41.6), (390, 390, -34.8), (434, 434, -31.4), (456, 456, -29.8)])
CAP = (-160.0, -100.2)      # a-range where the section ends on the grip cap
W = np.array([(-343, 22.0), (-280, 21.6), (-220, 21.2), (-175, 20.4), (-150, 19.8), (-130, 19.0), (-110, 18.8), (-92, 19.8), (-70, 22.2), (-45, 24.2), (-10, 25.3), (60, 25.6), (130, 25.4), (190, 24.6), (260, 23.0), (340, 21.0), (400, 19.4), (434, 18.6), (456, 18.2)])
NET = {  # control polygons (y / W, depth fraction); first y and last y are replaced by the opening half widths
 -343: [(0, 0), (.40, -.004), (.70, .06), (.90, .33), (1.05, .62), (1.02, .90), (.62, 1.0), (0, 1.0)],
 -190: [(0, 0), (.42, -.004), (.74, .06), (.93, .33), (1.05, .60), (1.02, .88), (.60, 1.0), (0, 1.0)],
 -150: [(0, 0), (.46, -.004), (.80, .07), (.98, .33), (1.05, .58), (1.00, .84), (.72, 1.0), (0, 1.0)],
 -118: [(0, 0), (.58, -.004), (.98, .10), (1.05, .36), (1.02, .62), (.98, .84), (.94, .96), (0, 1.0)],
 -96: [(0, 0), (.62, .0), (1.00, .12), (1.05, .36), (1.02, .60), (.96, .82), (.78, .96), (0, 1.0)],
 -80: [(0, 0), (.66, .01), (1.02, .10), (1.05, .35), (1.03, .62), (.92, .90), (.55, 1.0), (0, 1.0)],
 -55: [(0, 0), (.90, -.01), (1.05, .10), (1.03, .36), (1.02, .66), (.95, .95), (.55, 1.0), (0, 1.0)],
 0: [(0, 0), (.95, -.01), (1.05, .06), (1.01, .36), (1.00, .68), (.97, .97), (.66, 1.0), (0, 1.0)],
 130: [(0, 0), (.95, -.01), (1.05, .06), (1.01, .36), (1.00, .68), (.98, .97), (.68, 1.0), (0, 1.0)],
 200: [(0, 0), (.95, -.01), (1.05, .07), (1.02, .36), (1.00, .68), (.90, .98), (.48, 1.0), (0, 1.0)],
 280: [(0, 0), (.94, -.01), (1.05, .10), (1.03, .40), (.98, .72), (.80, .98), (.42, 1.0), (0, 1.0)],
 456: [(0, 0), (.94, -.01), (1.05, .12), (1.03, .42), (.96, .74), (.76, .98), (.42, 1.0), (0, 1.0)]}
GRIP = [(-24, -15.5), (-55, -17.0), (-88, -26.5), (-122, -44), (-141, -63), (-149.5, -87), (-107.5, -98.5), (-99, -86), (-84, -70), (-68, -60.5), (-46, -54.5), (-76, -54.0), (-56, -38.5)]
GRIP_SOFT = [(0, 5), (6, 9)]     # index ranges that are smooth curves
FORE = [(172, -11.5), (386, -7.5), (362, -16.5), (390, -24.5), (275, -36.5), (150, -51.0), (184, -31.5), (155, -21.5)]
SPLIT = 60.0


def pchip(x, y, q):
    x = np.asarray(x, float); y = np.asarray(y, float); q = np.asarray(q, float); h = np.diff(x); d = np.diff(y, axis=0) / (h[:, None] if y.ndim > 1 else h)
    hh = h[:, None] if y.ndim > 1 else h; w1 = 2 * hh[1:] + hh[:-1]; w2 = hh[1:] + 2 * hh[:-1]; s = d[:-1] * d[1:] > 0
    m = np.zeros_like(y); den = w1 / np.where(s, d[:-1], 1) + w2 / np.where(s, d[1:], 1); m[1:-1] = np.where(s, (w1 + w2) / np.where(s, den, 1), 0); m[0] = d[0]; m[-1] = d[-1]
    i = np.clip(np.searchsorted(x, q, side="right") - 1, 0, len(x) - 2); t = (q - x[i]) / h[i]; H = h[i]
    if y.ndim > 1: t = t[..., None]; H = H[..., None]
    return (2 * t ** 3 - 3 * t ** 2 + 1) * y[i] + (t ** 3 - 2 * t ** 2 + t) * H * m[i] + (-2 * t ** 3 + 3 * t ** 2) * y[i + 1] + (t ** 3 - t ** 2) * H * m[i + 1]


def cr(x, y, q):
    """C1 cubic through keys (Catmull-Rom tangents, uneven keys)."""
    x = np.asarray(x, float); y = np.asarray(y, float); m = np.gradient(y, x, axis=0); i = np.clip(np.searchsorted(x, q, side="right") - 1, 0, len(x) - 2); H = (x[i + 1] - x[i]); t = (q - x[i]) / H
    if y.ndim > 1: t = t[..., None]; H = H[..., None]
    return (2 * t ** 3 - 3 * t ** 2 + 1) * y[i] + (t ** 3 - 2 * t ** 2 + t) * H * m[i] + (-2 * t ** 3 + 3 * t ** 2) * y[i + 1] + (t ** 3 - t ** 2) * H * m[i + 1]


def bspline_basis(n, k, u):
    """clamped cubic B-spline basis matrix"""
    kn = np.r_[[0] * k, np.linspace(0, 1, n - k + 1), [1] * k]; B = np.zeros((len(u), n + k)); uu = np.minimum(u, 1 - 1e-9)
    for i in range(n + k): B[:, i] = (kn[i] <= uu) & (uu < kn[min(i + 1, n + k)] if i + 1 < len(kn) else True)
    for p in range(1, k + 1):
        for i in range(n + k - p):
            a = kn[i + p] - kn[i]; b = kn[i + p + 1] - kn[i + 1]
            B[:, i] = (0 if a == 0 else (uu - kn[i]) / a * B[:, i]) + (0 if b == 0 else (kn[i + p + 1] - uu) / b * B[:, i + 1])
    return B[:, :n]


RIM = np.array([(-97, -23.7), (-88, -20.0), (-80., -16.8), (-72, -13.7), (-64, -10.9), (-54, -8.2), (-42, -6.1), (-22, -4.6), (5, -4.0), (200, -3.0), (456, -1.2)])
BAR = np.array([(204, 15.0), (226, 14.8), (248, 13.9), (275, 12.9), (330, 12.05), (430, 11.1), (560, 10.1)])


def top_edge(a):
    """z of the wood edge, half opening"""
    a = np.asarray(a, float)
    z = np.where(a <= -80, cr(TOP[:, 0], TOP[:, 1], np.minimum(a, -80)), 0)
    zz = cr(RIM[:, 0], RIM[:, 1], a); z = np.where(a > -80, zz, z)
    Rc = np.where(a < 200, 16.8, np.interp(a, BAR[:, 0], BAR[:, 1]) + .75); Rc = np.where((a > 196) & (a <= 206), 16.8 + (np.interp(206, BAR[:, 0], BAR[:, 1]) + .75 - 16.8) * np.clip((a - 203) / 2, 0, 1), Rc)
    y = np.where(a > -80, np.sqrt(np.maximum(Rc ** 2 - z ** 2, 0)), 0); return z, y, Rc


class Stock:
    def __init__(s, nt=1600, ns=260):
        a = np.unique(np.concatenate([np.linspace(-343, 456, nt), -80 + 24 * np.linspace(0, 1, 80) ** 2.4, np.linspace(-161, -156, 40), np.linspace(-104, -98, 40), 456 - 18 * np.linspace(0, 1, 60) ** 3, np.linspace(202, 206, 9)])); s.a = a; n = len(a)
        zt, yi, Rc = top_edge(a); xt = a.copy(); xt = np.where(a < -200, np.interp(a, [-343, -200], [-343, -200]), a)
        b = np.stack([pchip(BOT[:, 0], BOT[:, 1], a), pchip(BOT[:, 0], BOT[:, 2], a)], 1)
        w = cr(W[:, 0], W[:, 1], a); k = sorted(NET); net = pchip(np.array(k, float), np.array([NET[i] for i in k], float).reshape(len(k), -1), a).reshape(n, 8, 2)
        # grip cap opening, plate openings in the belly
        c = (CAP[0] + CAP[1]) / 2; h = (CAP[1] - CAP[0]) / 2; q = np.clip(1 - ((a - c) / h) ** 2, 0, 1) ** .5; yb = 16.6 * q * (1 - .10 * (a - c) / h); s.capw = yb.copy()
        g = lambda x0, x1, r, hw: hw * np.sqrt(np.clip(1 - np.clip((x0 + r - a) / r, 0, 1) ** 2, 0, 1)) * np.sqrt(np.clip(1 - np.clip((a - x1 + r) / r, 0, 1) ** 2, 0, 1)) * ((a > x0) & (a < x1))
        s.hole = np.maximum(g(-43.2, 66, 6, 6.2), g(63.6, 183.6, 4.5, 10.9)); s.hole = np.where((a > 60) & (a < 63.6), 6.2, s.hole); 
        y = net[:, :, 0] * w[:, None]; f = net[:, :, 1]
        f = f + 0
        y[:, 7] = yb; y[:, 6] = np.maximum(y[:, 6], yb + 1.2 * np.minimum(1, yb / 6)); y[:, 0] = yi; y[:, 1] = 1.2 * np.logaddexp(y[:, 1] / 1.2, (yi + 1.2) / 1.2)
        q2 = q * q; cw = (q2 * q2 * (3 - 2 * q2))[:, None]; y[:, 5:7] = y[:, 5:7] * (1 - cw) + cw * np.stack([np.maximum(yb + .9, .93 * w), yb + .35], 1); f[:, 6] = f[:, 6] * (1 - cw[:, 0]) + cw[:, 0] * .965
        T = np.stack([xt, 0 * a, zt], 1); B = np.stack([b[:, 0], 0 * a, b[:, 1]], 1)
        C = T[:, None] + f[..., None] * (B - T)[:, None]; C[:, :, 1] = -y       # right side: y < 0
        P = np.einsum("sk,nkd->nsd", bspline_basis(8, 3, np.linspace(0, 1, ns)), C)
        m = np.abs(P[:, :, 1]).max(1); sc = (w / m)[:, None]; blend = np.linspace(0, 1, ns); e = np.minimum(1, np.minimum(blend, 1 - blend) * 5)
        P[:, :, 1] *= 1 + (sc - 1) * e ** 1
        # openings for the guard plate and the floorplate: cut the section where it reaches the half width of the hole
        u = np.linspace(0, 1, ns)
        for i in np.where(s.hole > 0)[0]:
            Y = -P[i, :, 1]; j = ns - 1
            while Y[j] < s.hole[i]: j -= 1
            t = j + (Y[j] - s.hole[i]) / max(Y[j] - Y[j + 1], 1e-9) if j < ns - 1 else ns - 1; P[i] = np.stack([np.interp(u * t, np.arange(ns), P[i, :, k]) for k in range(3)], 1)
        # comb nose: scooped hollow with a crisp rear edge
        x, z = P[:, :, 0], P[:, :, 2]; u = (z + 17.0) / -37.0; xe = -146.5 - 8.5 * np.sin(np.clip(u, 0, 1) * pi * .82) + 3 * u; d = x - xe
        amp = 5.0 * np.clip(1.15 - u, 0, 1) ** 1.2 * np.clip(u * 5 + .35, 0, 1); ed = 1 / (1 + np.exp(-d / 1.05)); sc_ = amp * ed * np.exp(-np.maximum(d, 0) / 13.0) - .55 * amp * .4 * np.exp(-((d + 3.5) / 3.6) ** 2)
        P[:, :, 1] = -np.maximum(np.abs(P[:, :, 1]) - sc_ * np.clip(np.abs(P[:, :, 1]) / 6, 0, 1), 0) 
        # front end: closes onto the barrel channel
        tip = np.clip((a - 438.0) / 18.0, 0, 1); sc = (1 - tip ** 2.3) ** (1 / 2.3)
        z0, y0, R0 = zt, yi, Rc; ang0 = np.arctan2(z0, -y0); th = ang0[:, None] + (2 * pi - pi / 2 - (ang0 % (2 * pi)))[:, None] * np.linspace(0, 1, ns)[None]
        ch = np.stack([a[:, None] * np.ones(ns), R0[:, None] * np.cos(th), R0[:, None] * np.sin(th)], 2); P = np.where((tip > 0)[:, None, None], ch + (P - ch) * sc[:, None, None], P)
        s.P = P; L = np.concatenate([np.zeros((n, 1)), np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=2), 1)], 1); s.L = L; s.bmax = L[:, -1]
        fr = cr(np.array([-343, -200, -130, -80, -40, 60, 200, 456.]), np.array([.40, .40, .38, .38, .40, .42, .42, .40]), a); j = np.argmin(np.abs(P[:, :, 2] - (zt + (b[:, 1] - zt) * fr)[:, None]), 1); s.b0 = L[np.arange(n), j]; ker = np.hanning(41); ker /= ker.sum(); s.b0 = np.interp(np.arange(n), np.arange(n), np.convolve(np.pad(s.b0, 20, mode='edge'), ker, 'valid'))
        du = np.gradient(P, a, axis=0); dv = np.gradient(P, axis=1); N = np.cross(dv, du); N /= np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-12)
        N[:, :, :] = np.where(((N[:, :, 1:2] > 0) & (np.abs(P[:, :, 1:2]) > 8)), N, N); s.N = N
        s.zt, s.yi, s.Rc = zt, yi, Rc; s.B = B; s.w = w

    def zb(s, x): return np.interp(x, s.B[:, 0], s.B[:, 2])

    def look(s, a, b, what="P"):
        """bilinear lookup in (a, arc length b)"""
        a = np.asarray(a, float); b = np.asarray(b, float); i = np.clip(np.searchsorted(s.a, a, side="right") - 1, 0, len(s.a) - 2); t = np.clip((a - s.a[i]) / (s.a[i + 1] - s.a[i]), 0, 1); A = getattr(s, what); mix = lambda q: q[i] * (1 - t) + q[i + 1] * t; bb0 = mix(s.b0); bm = mix(s.bmax); f = np.where(b < 0, b / np.maximum(bb0, 1e-6), b / np.maximum(bm - bb0, 1e-6))
        out = 0
        for j, w in ((i, 1 - t), (i + 1, t)):
            bb = s.b0[j] + np.where(f < 0, f * s.b0[j], f * (s.bmax[j] - s.b0[j])); r = np.zeros((len(a), 3)); L = s.L[j]; k = np.clip((L <= bb[:, None]).sum(1) - 1, 0, L.shape[1] - 2); l0 = L[np.arange(len(a)), k]; l1 = L[np.arange(len(a)), k + 1]; q = np.clip((bb - l0) / np.maximum(l1 - l0, 1e-9), 0, 1)[:, None]
            out = out + (A[j, k] * (1 - q) + A[j, k + 1] * q) * w[:, None]
        if what == "N": out = out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)
        return out

    def nor(s, a, b, h=1.0):
        """normal from differences over 2 mm (free of table noise)"""
        a = np.asarray(a, float); b = np.asarray(b, float); lim = lambda q, x: np.interp(x, s.a, q); am, ap = np.maximum(a - h, s.a[0]), np.minimum(a + h, s.a[-1] - .3)
        cl = lambda x, y: np.clip(y, -lim(s.b0, x) + 1e-4, lim(s.bmax - s.b0, x) - 1e-4); f = np.where(b < 0, b / lim(s.b0, a), b / lim(s.bmax - s.b0, a)); g = lambda x: f * np.where(b < 0, lim(s.b0, x), lim(s.bmax - s.b0, x))
        du = s.look(ap, cl(ap, b)) - s.look(am, cl(am, b)); dv = s.look(a, cl(a, b + h)) - s.look(a, cl(a, b - h)); N = np.cross(dv, du); return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)

    def tilt_uv(s, P, t): return np.stack([P[:, 0], P[:, 1] * np.sin(t) + P[:, 2] * np.cos(t)], 1)

    def inv(s, q, t):
        """point of the oblique side projection (see tilt_uv) -> (a,b)"""
        sub = s.P[::6, ::4]; I = np.repeat(s.a[::6], sub.shape[1]); J = (s.L[::6, ::4] - s.b0[::6, None]).ravel(); F = s.tilt_uv(sub.reshape(-1, 3), t); ok = sub.reshape(-1, 3)[:, 1] < -4; F, I, J = F[ok], I[ok], J[ok]; x = np.zeros((len(q), 2))
        for i in range(0, len(q), 400): k = np.argmin(((q[i:i + 400, None] - F[None]) ** 2).sum(2), 1); x[i:i + 400] = np.stack([I[k], J[k]], 1)
        f = lambda x: s.tilt_uv(s.look(x[:, 0], x[:, 1]), t)
        for _ in range(9):
            e = f(x) - q; h = .25; ja = (f(x + [h, 0]) - f(x - [h, 0])) / (2 * h); jb = (f(x + [0, h]) - f(x - [0, h])) / (2 * h); d = ja[:, 0] * jb[:, 1] - ja[:, 1] * jb[:, 0]; d = np.where(np.abs(d) < .05, .05 * np.sign(d + 1e-12), d); x = x - np.clip(np.stack([(e[:, 0] * jb[:, 1] - e[:, 1] * jb[:, 0]) / d, (ja[:, 0] * e[:, 1] - ja[:, 1] * e[:, 0]) / d], 1), -2, 2)
        er = np.linalg.norm(f(x) - q, axis=1); print("  inverse projection: worst", er.max().round(3), "mm"); return x

    def from_xz(s, pts):
        """side projection -> (a,b) on the right side, outermost layer"""
        out = []
        X = s.P[:, :, 0]; Z = s.P[:, :, 2]
        for x, z in pts:
            d = (X - x) ** 2 + (Z - z) ** 2; i, j = np.unravel_index(np.argmin(d), d.shape); out.append((s.a[i], s.L[i, j] - s.b0[i]))
        return np.array(out)


def panel_poly(s, pts, soft=()):
    """traced outline -> dense polygon in (a,b)"""
    pts = [np.array(p, float) for p in pts]; n = len(pts); out = []; used = {}
    for a, b in soft: used.update({i: (a, b) for i in range(a, b)})
    i = 0
    while i < n:
        if i in used: a, b = used[i]; c = spline(np.array(pts[a:b + 1]), step=2.6); out += list(c[:-1]); i = b
        else: p, q = pts[i], pts[(i + 1) % n]; k = max(1, int(np.linalg.norm(q - p) / 3.2)); out += [p + (q - p) * j / k for j in range(k)]; i += 1
    return s.from_xz(out)


def inset(p, d):
    """clean inward offset of a ccw polygon with sharp tips: true mitres, folded pieces removed"""
    a = np.roll(p, 1, 0); b = np.roll(p, -1, 0); e0 = p - a; e1 = b - p; e0 /= np.linalg.norm(e0, axis=1, keepdims=True); e1 /= np.linalg.norm(e1, axis=1, keepdims=True); n0 = np.stack([-e0[:, 1], e0[:, 0]], 1); n1 = np.stack([-e1[:, 1], e1[:, 0]], 1)
    m = n0 + n1; m /= np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9); q = p + m * (d / np.maximum((m * n0).sum(1), .1))[:, None]; q = q[inside(p, q) & (dist_poly(p, q) > d * .985)]
    keep = [0]
    for i in range(1, len(q)):
        if np.linalg.norm(q[i] - q[keep[-1]]) > .15: keep.append(i)
    return q[keep]


def smooth_loop(p, corners, it=2):
    keep = np.zeros(len(p), bool)
    for c in corners: keep[np.argmin(np.linalg.norm(p - c, axis=1))] = True
    for _ in range(it): q = .25 * np.roll(p, 1, 0) + .5 * p + .25 * np.roll(p, -1, 0); p = np.where(keep[:, None], p, q)
    return p


PATH, RA, RB_ = mt.stem()
def carve(X, gap=.75):
    """half-round recess in the right side of the wood for the closed bolt handle"""
    X = np.array(X, float); d = np.array([0, .72, -.694]); i = np.where((np.abs(X[:, 0] + 4.5) < 8) & (X[:, 1] < -6) & (X[:, 2] > -30))[0]
    fine = resample(PATH, 200); rr = np.interp(np.linspace(0, 1, 200), np.linspace(0, 1, 26), np.maximum(RA, RB_)) + gap
    for k in i:
        w = fine - X[k]; along = w @ d; perp2 = (w ** 2).sum(1) - along ** 2; h2 = rr ** 2 - perp2; ok = h2 > 0
        if ok.any(): t = (along[ok] + np.sqrt(h2[ok])).max(); X[k] += d * max(t, 0)
        q = np.hypot(X[k, 1], X[k, 2])
        if q < 16.8 and X[k, 2] < 0: X[k, 1:] *= 16.8 / q
    return X


PITCH, DEEP = 1.72, .55


def build(M, s, axis_ang=(38., 5.)):
    M.set(mat="wood", bone="rifle", part="stock", smooth=60, tag=0)
    loops = []
    for pts, soft in ((GRIP, GRIP_SOFT), (FORE, ())):
        p = panel_poly(s, pts, soft); c = s.from_xz(pts); p = smooth_loop(p, c, 6); loops.append(ccw(p))
    a0, a1 = s.a[0], s.a[-1]
    st = [a0]
    def step(a):
        if a < -170: return 7.0
        if a < -118: return 2.1
        if a < -52: return 2.6
        if a < 436: return 6.5
        return max(.5, 3.2 * (1 - ((a - 436) / 20.2) ** 2))
    while st[-1] < a1 - .3: st.append(min(a1, st[-1] + step(st[-1])))
    st = np.array(st); fixed = np.r_[np.arange(-11.5, 4.5, .9), -80, -79.9, -79.6, -79, -78, -76.8, -75.2, CAP[0], CAP[0] + .3, CAP[0] + 1.2, CAP[0] + 3, CAP[1] - 3, CAP[1] - 1.2, CAP[1] - .3, CAP[1], 200.5, 203, 205, -43.2, -42.9, -42, -40, 60.05, 63.6, 64, 65, 183.6, 183.2, 182, 181, SPLIT]
    st = np.unique(np.concatenate([st[np.abs(st[:, None] - fixed[None]).min(1) > .5], fixed])); bt = -np.interp(st, s.a, s.b0); bm = np.interp(st, s.a, s.bmax - s.b0)
    top = np.stack([st, bt], 1); bot = np.stack([st, bm], 1)[::-1]
    nb = 20; f = np.linspace(0, 1, nb); f = f + .055 * np.sin(2 * pi * f) * -1     # denser at the upper and lower edges
    e0 = np.stack([np.full(nb - 2, a1), bt[-1] + f[1:-1] * (bm[-1] - bt[-1])], 1); e1 = np.stack([np.full(nb - 2, a0), bt[0] + f[1:-1][::-1] * (bm[0] - bt[0])], 1)
    outer = np.concatenate([top, e0, bot, e1]); pts = np.stack([np.repeat(st[1:-1], nb - 2), (bt[1:-1, None] + (bm - bt)[1:-1, None] * f[None, 1:-1]).ravel()], 1)
    vdeep = .62; keepout = [offset(l, -.9) for l in loops]
    m = np.ones(len(pts), bool)
    for l, k in zip(loops, keepout): m &= ~inside(k, pts) & (dist_poly(k, pts) > .3)
    pts = pts[m]
    hx = np.stack(np.meshgrid(np.arange(-11.5, 4.5, .9), np.arange(.8, 26, .9)), -1).reshape(-1, 2); hx[:, 1] += np.interp(hx[:, 0], st, bt); hx = hx[~inside(keepout[0], hx) & (dist_poly(keepout[0], hx) > .6)]; m = (np.abs(pts[:, 0] + 3.5) > 8.4) | (pts[:, 1] > np.interp(pts[:, 0], st, bt) + 26); pts = np.concatenate([pts[m], hx])
    # plain surface
    edge = [np.stack([np.full(nb, SPLIT), (lambda t, m: t + f * (m - t))(np.interp(SPLIT, st, bt), np.interp(SPLIT, st, bm))], 1)]
    P, T, _ = cdt([outer] + loops, np.concatenate([pts] + keepout), edges_extra=edge)
    S = s.look(P[:, 0], P[:, 1]); N = s.nor(P[:, 0], P[:, 1])
    ce = P[T].mean(1)[:, 0]; M.stock_uv = []
    def both(S, T, UV, N=None, part="stock", grp=0, **k):
        Sr, Nr = carve(S), None if N is None else N.copy(); c = np.linalg.norm(Sr - S, axis=1) > 1e-5
        if N is not None and c.any():
            h = .3; a, b = UV[c, 0], UV[c, 1]; f = lambda a, b: carve(s.look(a, np.maximum(b, -np.interp(a, s.a, s.b0) + 1e-3))); n = np.cross(f(a, b + h) - f(a, b - h), f(a + h, b) - f(a - h, b)); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9); Nr[c] = np.where(((n * N[c]).sum(1) < -.2)[:, None], -n, n)
        M.add(Sr, T, UV, N=Nr, part=part, side=-1, **k); mi = np.array([1, -1, 1]); M.add(S * mi, T[:, ::-1], UV * [1, -1], N=None if N is None else N * mi, part=part, side=1, **k)
    # orientation check
    t = T[len(T) // 2]; g = np.cross(S[t[1]] - S[t[0]], S[t[2]] - S[t[0]]) @ N[t[0]]
    fl = g < 0
    TT = T[:, ::-1] if fl else T
    both(S, TT[ce < SPLIT], P, N, chart="A"); both(S, TT[ce >= SPLIT], P, N, chart="B")
    # panels: V border then pyramids
    for l, ang, nm, tl in zip(loops, axis_ang, ("grip", "fore"), (np.radians(20.), np.radians(-4.))):
        lp = s.tilt_uv(s.look(l[:, 0], l[:, 1]), tl); lp = ccw(lp)
        def orient(X, T, q): f = np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]); m = (f * s.nor(q[T[:, 0], 0], q[T[:, 0], 1])).sum(1) < 0; return np.where(m[:, None], T[:, ::-1], T)
        rail = [(0, 0), (.42, .42), (.78, .07), (1.2, .07), (1.7, DEEP)]; L = [lp] + [inset(lp, o_) for o_, _ in rail[1:]]; Bq, Bt, Bz = [], [], []; nb_ = 0      # groove, raised rail, groove
        for (o0, z0), (o1, z1), A0, A1 in zip(rail[:-1], rail[1:], L[:-1], L[1:]):
            Q, Tq, _ = cdt([A0, A1]); used = np.unique(Tq); mp = -np.ones(len(Q), int); mp[used] = np.arange(len(used)); Q = Q[used]; Bz.append(np.where(dist_poly(A0, Q) < dist_poly(A1, Q), z0, z1)); Bq.append(Q); Bt.append(mp[Tq] + nb_); nb_ += len(Q)
        Bq = np.concatenate(Bq); Bt = np.concatenate(Bt); Bz = np.concatenate(Bz); qa = s.inv(Bq, tl); lo = Bz == 0; k_ = np.argmin(((Bq[lo][:, None] - s.tilt_uv(s.look(l[:, 0], l[:, 1]), tl)[None]) ** 2).sum(2), 1); qa[lo] = l[k_]
        X = s.look(qa[:, 0], qa[:, 1]) - s.nor(qa[:, 0], qa[:, 1]) * Bz[:, None]; both(X, orient(X, Bt, qa), qa, part="chkborder", smooth=50, chart="C" + nm, tag=0); i1p = L[-1]
        th = [np.radians(ang + 22.), np.radians(ang - 22.)]; nn = [np.array([-np.sin(t), np.cos(t)]) for t in th]; dd = [np.array([np.cos(t), np.sin(t)]) for t in th]; c = i1p.mean(0); segs = []
        for k in (0, 1):
            pr = (i1p - c) @ nn[k]; pl = (i1p - c) @ dd[k]
            for j in range(int(np.floor(pr.min() / PITCH)), int(np.ceil(pr.max() / PITCH)) + 1): segs.append(np.array([c + nn[k] * j * PITCH + dd[k] * (pl.min() - 1), c + nn[k] * j * PITCH + dd[k] * (pl.max() + 1)]))
        def hp(p): return np.maximum(*[np.abs((((p - c) @ m) / PITCH) % 1 - .5) * 2 for m in nn])
        A = np.linalg.inv(np.stack(nn)); rg = int(np.ceil(np.ptp(i1p, axis=0).max() / PITCH)) + 3; I, J = np.meshgrid(np.arange(-rg, rg) + .5, np.arange(-rg, rg) + .5); cs = c + np.stack([I.ravel(), J.ravel()], 1) * PITCH @ A.T; ip = ccw(i1p); ctr = cs[inside(ip, cs) & (dist_poly(ip, cs) > .3)]
        Q, Tq, _ = cdt([ip], ctr, edges_extra=segs, keep=lambda ce: inside(ip, ce)); used = np.unique(Tq); mp = -np.ones(len(Q), int); mp[used] = np.arange(len(used)); Q = Q[used]; Tq = mp[Tq]; db = dist_poly(ip, Q); qa = s.inv(Q, tl)
        d = np.where(db < .02, DEEP, .06 + (DEEP - .06) * hp(Q)); X = s.look(qa[:, 0], qa[:, 1]) - s.nor(qa[:, 0], qa[:, 1]) * d[:, None]
        both(X, orient(X, Tq, qa), qa, part="checker", smooth=14, chart="C" + nm, tag=1)
    s.loops = loops
    # inlet walls (dark wood) along the top edge and the belly openings
    M.set(part="inlet", dens=.45, tag=2)
    o = (s.a > -80) & (s.a < 455.9); ia = np.where(o)[0][::14]; aa = s.a[ia]; a0 = np.arctan2(s.zt[ia], -s.yi[ia]) % (2 * pi); Rc = s.Rc[ia]; full = 1.5 * pi
    def arc(m, lim, k):
        th = a0[m][:, None] + (np.minimum(lim, full - a0[m]))[:, None] * np.linspace(0, 1, k)[None]; G = np.stack([aa[m][:, None] * np.ones(k), Rc[m][:, None] * np.cos(th), Rc[m][:, None] * np.sin(th)], 2); G[:, 0, 1] = -s.yi[ia][m]; G[:, 0, 2] = s.zt[ia][m]; grid(M, carve(G.reshape(-1, 3)).reshape(G.shape), False); grid(M, G * [1, -1, 1], True)
    arc(aa <= 2.5, .16, 3); arc((aa >= 1.5) & (aa <= 206), .75, 6); arc(aa >= 205, 9., 12)
    o = (s.hole > 0) & (s.a > -43.3) & (s.a < 184); ia = np.where(o)[0][::8]; aa = s.a[ia]; zb = s.P[ia, -1, 2]; e = np.stack([aa, -s.hole[ia], zb], 1); G = np.stack([e, e + [0, 0, 7.0]], 1); grid(M, G, False); grid(M, G * [1, -1, 1], True)
    M.set(dens=1.0, tag=0)


def pad_and_cap(M, s):
    # rubber pad on the rear section
    M.set(mat="scope", bone="rifle", part="pad", smooth=45, tag=5)
    r = s.P[0]; r = resample(r, 60); half = np.concatenate([r, (r * [1, -1, 1])[1:-1][::-1]]); c = half.mean(0); up = r[0] - r[-1]; up /= np.linalg.norm(up); n = np.array([up[2], 0, -up[0]]); n = -n if n[0] > 0 else n     # outward (rear)
    L = []
    for d, sh in ((0, .6), (.05, .12), (.4, 0), (1.3, 0), (1.45, .35), (1.8, .35), (1.95, -.1), (5, -.15), (9, -.1), (12.2, .35), (14.2, 1.4), (15.5, 3.0), (16.2, 5.0)):
        q = half - c; l = np.linalg.norm(q, axis=1, keepdims=True); L.append(c + q * (1 - sh / l) + n * d)
    G = np.stack(L); G = np.concatenate([G, G[:, :1]], 1); grid(M, G, False)
    F = lambda u, v: c + np.outer(u, up) + np.outer(v, [0, 1, 0]); e = L[-1]; uv = np.stack([(e - c) @ up, e[:, 1]], 1); q = grid_points(uv[:, 0], uv[:, 1])
    P, T, _ = cdt([uv], q); X = F(P[:, 0], P[:, 1]); h = 16.2 - 1.6 * np.cos(np.clip(P[:, 0] / 62, -1, 1) * pi / 2) * np.clip(dist_poly(uv, P) / 8, 0, 1) + .5 * np.clip(dist_poly(uv, P) / 3, 0, 1); X = X + n * h[:, None]
    M.add(X, T if np.cross(X[T[0, 1]] - X[T[0, 0]], X[T[0, 2]] - X[T[0, 0]]) @ n > 0 else T[:, ::-1], P)
    M.pad = c + n * 16
    # grip cap
    M.set(part="gripcap", tag=6)
    o = s.capw > 0; i = np.where(o)[0]; i = i[np.unique(np.r_[np.arange(0, len(i), 5), 1, 2, 3, len(i) - 1, len(i) - 2, len(i) - 3])]; R_ = s.P[i, -1]; loop = np.concatenate([R_, (R_ * [1, -1, 1])[::-1]]); c = loop.mean(0); ax = R_[-1] - R_[0]; ax[1] = 0; ax /= np.linalg.norm(ax); n = np.array([ax[2], 0, -ax[0]]); n = -n if n[2] > 0 else n
    flat = np.stack([(loop - c) @ ax, loop[:, 1]], 1); flat = resample(np.concatenate([flat, flat[:1]]), 97)[:-1]; G = lambda u, v, w: c + np.multiply.outer(u, ax) + np.multiply.outer(v, [0, 1, 0]) + np.multiply.outer(w, n)
    L = []
    for d, sh in ((-1.0, .5), (.25, .35), (.35, .0), (.6, -.15), (1.8, -.1), (2.7, .35), (3.3, 1.3), (3.6, 2.6)):
        q = flat; l = np.linalg.norm(q, axis=1, keepdims=True); q = q * (1 - sh / l); L.append(G(q[:, 0], q[:, 1], np.full(len(q), d)))
    A = np.stack(L); A = np.concatenate([A, A[:, :1]], 1); t = np.cross(A[4, 1] - A[4, 0], A[5, 0] - A[4, 0]) @ (A[4, 0] - c); grid(M, A, t > 0)
    l = np.linalg.norm(flat, axis=1, keepdims=True); e = flat * (1 - 2.6 / l); q = np.stack(np.meshgrid(np.arange(-26, 27, 5.), np.arange(-13, 14, 4.)), -1).reshape(-1, 2); q = q[inside(e, q) & (dist_poly(e, q) > 1.5)]
    P, T, _ = cdt([e], q); X = G(P[:, 0], P[:, 1], 3.6 + .7 * np.clip(dist_poly(e, P) / 11, 0, 1) ** .7); M.add(X, T if np.cross(X[T[0, 1]] - X[T[0, 0]], X[T[0, 2]] - X[T[0, 0]]) @ n > 0 else T[:, ::-1], P)
    M.cap_c = c + n * 3.6
    # sling studs
    M.set(mat="metal", part="stud", tag=0, smooth=50)
    for x in (-283., 398.):
        z = s.zb(x); g = (s.zb(x + 4) - s.zb(x - 4)) / 8; nn = np.array([g, 0, -1.]); nn /= np.linalg.norm(nn); F = Frame((x, 0, z), nn, (0, 1, 0))
        revolve(M, fillet([(-1, 4.2), (.8, 4.2), (1.3, 2.4), (4.4, 2.2), (4.4, .01)], [0, .4, .5, 0, 0], seg=4), F, seg=18)
        o = fillet([(3.6, -3.1), (9.6, -3.1), (9.6, 3.1), (3.6, 3.1)], [.8, 3, 3, .8], True, seg=4); extrude(M, o, -1.6, 1.6, .5, lambda u, v, w: F(u, w, -np.asarray(v)), holes=[circle((6.8, 0), 1.35, 12)], hole_bevel=.3)


def grid_points(u, v, d=6.):
    q = np.stack(np.meshgrid(np.arange(u.min(), u.max(), d), np.arange(v.min(), v.max(), d)), -1).reshape(-1, 2); l = np.stack([u, v], 1); return q[inside(l, q) & (dist_poly(l, q) > 2.5)]
