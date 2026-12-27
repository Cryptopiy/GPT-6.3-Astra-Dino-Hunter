"""Turned parts: profiles with rounded corners revolved about the X axis. Everything returns dicts of arrays
(P, N, T tangent, W wear 0..1, F triangles, S slot index per triangle)."""
import numpy as np

import parts as R

B = R.B


def rounded(points, seg=4):
    """points: (x, r, fillet[, wear]) -> smooth polyline with normals. The outline runs so that the material is on the right side
    (outer surfaces: increasing x). Consecutive flat pieces meet in arcs, so one normal per vertex is enough."""
    P = np.array([p[:2] for p in points], float)
    f = [p[2] if len(p) > 2 else 0.0 for p in points]
    out, nor, wear = [], [], []

    def left(d):
        return np.array([-d[1], d[0]])
    n = len(P)
    for i in range(n):
        if i == 0 or i == n - 1:
            d = P[1] - P[0] if i == 0 else P[-1] - P[-2]
            d /= np.linalg.norm(d)
            out.append(P[i]), nor.append(left(d)), wear.append(0.0)
            continue
        a, b = P[i] - P[i - 1], P[i + 1] - P[i]
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        a, b = a / la, b / lb
        cr = a[0] * b[1] - a[1] * b[0]
        ang = np.arctan2(cr, a @ b)
        if abs(ang) < 1e-3:
            out.append(P[i]), nor.append(left(a)), wear.append(0.0)
            continue
        if f[i] <= 0:
            m = left(a) + left(b)
            if abs(ang) > 0.5:       # really sharp: two vertices
                out += [P[i], P[i]]
                nor += [left(a), left(b)]
                wear += [0.5, 0.5]
            else:
                out.append(P[i]), nor.append(m / np.linalg.norm(m)), wear.append(0.0)
            continue
        t = min(f[i] * np.tan(abs(ang) / 2), 0.48 * la, 0.48 * lb)
        r = t / np.tan(abs(ang) / 2)
        c = P[i] - a * t + left(a) * r * np.sign(ang)
        k = max(2, int(np.ceil(seg * abs(ang) / (np.pi / 2))))
        for j in range(k + 1):
            w = ang * j / k
            nn = left(a)
            nn = np.array([nn[0] * np.cos(w) - nn[1] * np.sin(w), nn[0] * np.sin(w) + nn[1] * np.cos(w)])
            out.append(c - nn * r * np.sign(ang)), nor.append(nn), wear.append(1.0 if ang < 0 and r < 0.3 else 0.0)
    return np.array(out), np.array(nor), np.array(wear)


def revolve(points, z=B, seg=128, y=0.0, corner=4, maxlen=2.0, axis_tan=False, radius=None):
    """Revolve about the X axis through (y, z). The left normal of the outline points outward (outer surface: x increasing)."""
    Q, N, W = rounded(points, corner)
    q, n, w = [Q[0]], [N[0]], [W[0]]
    for i in range(1, len(Q)):
        L = np.linalg.norm(Q[i] - Q[i - 1])
        ts = list(np.arange(1, max(1, int(np.ceil(L / maxlen))) + 1) / max(1, int(np.ceil(L / maxlen))))
        if L > 0.1 and W[i - 1] + W[i] > 0:           # the wear of an edge must not fade over the whole neighbouring surface
            ts = sorted(set(ts + [0.03 / L, 1 - 0.03 / L]))
        for t in ts:
            q.append(Q[i - 1] * (1 - t) + Q[i] * t)
            m = N[i - 1] * (1 - t) + N[i] * t
            n.append(m / max(np.linalg.norm(m), 1e-9)), w.append(W[i] if t == 1 else 0.0 if L > 0.1 else W[i - 1] * (1 - t) + W[i] * t)
    Q, N, W = np.array(q), np.array(n), np.array(w)
    M, th = len(Q), np.linspace(0, 2 * np.pi, seg + 1)
    s, c = np.sin(th), np.cos(th)
    r = np.repeat(Q[:, 1:2], seg + 1, 1)
    X = np.repeat(Q[:, 0:1], seg + 1, 1)
    if radius is not None:
        r = radius(X, np.tile(th, (M, 1)), r)
    P = np.stack([X, y + r * s, z + r * c], -1)
    Nn = np.stack([np.repeat(N[:, 0:1], seg + 1, 1), N[:, 1:2] * s, N[:, 1:2] * c], -1)
    if axis_tan:
        Tn = np.stack([np.repeat(N[:, 1:2], seg + 1, 1), -N[:, 0:1] * s, -N[:, 0:1] * c], -1)
    else:
        Tn = np.stack([np.zeros((M, seg + 1)), np.tile(c, (M, 1)), np.tile(-s, (M, 1))], -1)
    i, j = np.meshgrid(np.arange(M - 1), np.arange(seg), indexing="ij")
    a = (i * (seg + 1) + j).ravel()
    F = np.concatenate([np.stack([a, a + 1, a + seg + 2], 1), np.stack([a, a + seg + 2, a + seg + 1], 1)])
    m = dict(P=P.reshape(-1, 3), N=Nn.reshape(-1, 3), T=Tn.reshape(-1, 3), W=np.repeat(W, seg + 1), F=F)
    m["U"] = np.stack([X.ravel(), (np.tile(th, (M, 1)) * np.maximum(r, 0.05)).ravel()], 1)
    if radius is not None:
        smooth(m, M, seg)
    return clean(m)


def smooth(m, M, seg):
    """Normals from the positions of a modulated tube, oriented like the profile normals."""
    P = m["P"].reshape(M, seg + 1, 3)
    du = np.gradient(P, axis=0)
    Q = np.concatenate([P[:, -2:-1], P, P[:, 1:2]], 1)
    dv = (Q[:, 2:] - Q[:, :-2])
    n = np.cross(du, dv).reshape(-1, 3)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    sg = np.sign((n * m["N"]).sum(1, keepdims=True))
    m["N"] = n * np.where(sg == 0, 1, sg)


def clean(m):
    """Drop triangles without area and give every triangle the winding of Unreal: numeric cross product against the normal."""
    P, F = m["P"], m["F"]
    c = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    ok = np.linalg.norm(c, axis=1) > 1e-9
    F, c = F[ok], c[ok]
    n = m["N"][F].sum(1)
    flip = (c * n).sum(1) > 0
    F[flip] = F[flip][:, ::-1]
    m["F"] = F
    return m


# ---------------------------------------------------------------- barrel
def barrel():
    r = R.BARREL_R
    xs = [29, 30.5, 32, 34, 36, 38, 40, 42, 46, 52, 60, 70, 80]
    ch = 0.69
    pts = [(R.BREECH + 0.05, 1.34, 0.0), (26.24, 1.34, 0.02), (26.24, r(26.3) - 0.03, 0.03), (26.30, r(26.3), 0.04)] + [(x, r(x), 6.0) for x in xs]
    pts += [(R.MUZZLE - 0.06, r(84.0), 0.12), (R.MUZZLE - 0.02, 0.70, 0.10), (R.MUZZLE - 0.13, 0.49, 0.03), (R.MUZZLE - 0.2, 0.4765, 0.0)]
    a = revolve(pts, seg=144, corner=5)
    breech = revolve([(R.BREECH + 0.22, ch, 0.03), (R.BREECH + 0.05, ch + 0.13, 0.03), (R.BREECH + 0.05, 1.34, 0.0)], seg=96)
    chamber = revolve([(R.BREECH + 6.4, 0.5, 0), (R.BREECH + 5.4, 0.53, 0), (R.BREECH + 4.9, 0.66, 0), (R.BREECH + 0.22, ch, 0.0)], seg=72, maxlen=5)

    def rifling(x, th, rr):
        k = (th * 6 / (2 * np.pi) + x / 5.0) % 1.0
        s = np.clip((np.abs(k - 0.5) - 0.23) / 0.03, 0, 1)
        return rr + 0.016 * s
    bore = revolve([(R.MUZZLE - 0.2, 0.4765, 0), (R.MUZZLE - 9.0, 0.4765, 0)], seg=144, maxlen=0.7, radius=rifling)
    rest = revolve([(R.MUZZLE - 9.0, 0.48, 0), (R.BREECH + 6.4, 0.5, 0)], seg=32, maxlen=20)
    return [a, breech, chamber, bore, rest]


# ---------------------------------------------------------------- scope
def scope_tube():
    z, x0, x1 = R.SCOPE_Z, R.SC0, R.SC1
    # brass ring lies in a groove at x0+2.0 .. x0+2.16
    g0, g1 = x0 + 2.0, x0 + 2.17
    rear = [(x0 + 0.62, 1.74, 0), (x0 + 0.42, 1.78, 0.03), (x0 + 0.10, 1.90, 0.04), (x0, 1.98, 0.05), (x0, 2.14, 0.10), (x0 + 0.24, 2.2, 0.3),
            (g0, 2.215, 0.012), (g0, 2.18, 0.0)]
    rear2 = [(g1, 2.18, 0.0), (g1, 2.215, 0.012), (x0 + 4.6, 2.21, 3.0), (x0 + 6.4, 1.96, 2.5), (x0 + 6.55, 1.94, 0.03), (x0 + 6.55, 1.80, 0.02), (x0 + 6.62, 1.80, 0.0)]
    mid = [(10.22, 1.80, 0.0), (10.30, 1.80, 0.02), (10.30, 1.84, 0.04), (10.62, 1.84, 0.05), (10.95, 1.5, 0.25), (24.55, 1.5, 2.0), (28.7, 2.36, 2.2), (28.95, 2.385, 0.6),
           (29.16, 2.39, 0.02), (29.18, 2.36, 0.015), (29.24, 2.36, 0.015), (29.26, 2.40, 0.02), (29.62, 2.41, 0.02), (29.64, 2.375, 0.015), (29.72, 2.375, 0.015), (29.74, 2.43, 0.03),
           (x1 - 0.05, 2.46, 0.08), (x1, 2.40, 0.05), (x1, 2.29, 0.05), (x1 - 0.12, 2.24, 0.05), (x1 - 1.45, 2.14, 0.02), (x1 - 1.5, 2.10, 0.0)]
    outer = [revolve(q, z=z, seg=144, corner=4, maxlen=3.0) for q in (rear, rear2, mid)]
    brass = revolve([(g0, 2.175, 0), (g0, 2.222, 0.018), (g1, 2.222, 0.018), (g1, 2.175, 0)], z=z, seg=160)
    # inside, seen through the lenses: steps and thread-like baffles
    inner = [(x1 - 1.5, 2.12, 0)]
    for k in range(7):
        a = x1 - 2.0 - k * 0.42
        rr = 2.08 - k * 0.085
        inner += [(a, rr, 0), (a - 0.02, rr - 0.10, 0), (a - 0.12, rr - 0.10, 0), (a - 0.14, rr - 0.02, 0)]
    inner += [(24.4, 1.34, 0), (18.0, 1.32, 0), (17.98, 0.55, 0), (17.9, 0.55, 0), (17.88, 1.32, 0), (10.9, 1.32, 0), (8.4, 1.62, 0), (5.6, 1.70, 0), (5.58, 1.45, 0), (5.5, 1.45, 0),
              (5.48, 1.70, 0), (x0 + 0.62, 1.74, 0)]
    ins = revolve(inner, z=z, seg=96, maxlen=3)
    return outer, brass, ins


def lens(x, radius, curve, z, bulge):
    """Outer glass surface. bulge -1: faces the butt, +1: faces the muzzle."""
    n = 22
    pts = [(x + bulge * (np.sqrt(max(curve ** 2 - r ** 2, 0)) - np.sqrt(curve ** 2 - radius ** 2)), max(r, 1e-4)) for r in np.linspace(0, radius, n)]
    if bulge > 0:
        pts = pts[::-1]
        pts = [(a, b) for a, b in pts]
    m = revolve([(a, b, 0) for a, b in pts], z=z, seg=96, maxlen=9)
    c = np.array([x + bulge * -curve, 0, z])
    m["N"] = (m["P"] - c)
    m["N"] /= np.linalg.norm(m["N"], axis=1, keepdims=True)
    return clean(m)


# ---------------------------------------------------------------- ammunition, origin at the base, axis X, z = 0
def cartridge_case(fired=False):
    r0, neck, shoulder, L = 0.676, 0.5135, 5.05, 6.55
    mouth = 0.478 if fired else 0.4775
    pts = [(0.03, 0.0001, 0), (0.03, 0.262, 0.0), (0.0, 0.285, 0.01), (0.0, 0.655, 0.02), (0.025, r0, 0.02), (0.125, r0, 0.015), (0.15, 0.605, 0.02), (0.235, 0.605, 0.03), (0.29, 0.6745, 0.03),
           (shoulder - 0.05, 0.652, 0.10), (shoulder + 0.42, neck + 0.003, 0.10), (L - 0.02, neck, 0.012), (L, neck - 0.012, 0.01), (L, mouth + 0.004, 0.006), (L - 0.03, mouth, 0.0)]
    # the profile starts on the flat base: its outside normal must look to -X
    o = [revolve(pts[1:], z=0, seg=96, corner=4, maxlen=0.6)]
    primer = revolve([(0.045, 0.0001, 0), (0.045 if not fired else 0.045, 0.05, 0), (0.012, 0.20, 0.03), (0.012, 0.232, 0.03), (0.03, 0.25, 0.0), (0.05, 0.262, 0)] if fired else
                     [(0.012, 0.0001, 0), (0.012, 0.225, 0.03), (0.035, 0.25, 0), (0.05, 0.262, 0)], z=0, seg=64)
    if fired:
        o.append(revolve([(L - 0.03, mouth, 0), (shoulder + 0.4, mouth, 0), (shoulder - 0.05, 0.60, 0.05), (0.6, 0.55, 0.1), (0.45, 0.0001, 0)], z=0, seg=64, maxlen=1.5))
    return o, primer


def bullet_outline(base):
    og = [(base + 0.0, 0.40, 0.02), (base + 0.09, 0.4765, 0.03), (base + 1.25, 0.4765, 0.4)]
    xs = np.linspace(1.3, 2.62, 12)
    for x in xs[1:]:
        t = (x - 1.3) / 1.6
        og.append((base + x, 0.4765 * np.sqrt(max(1 - t ** 2.0, 0)) ** 1.05, 0.0))
    return og


def bullet(base=0.0, whole=True):
    og = bullet_outline(base)
    if not whole:
        og = [(base + 1.14, 0.4765, 0), (base + 1.25, 0.4765, 0.4)] + og[3:]
    jacket = revolve(([(base, 0.0001, 0)] if whole else []) + og, z=0, seg=96, maxlen=0.5)
    x0, r0 = og[-1][:2]
    tip = revolve([(x0 - 0.01, r0 - 0.004, 0), (x0 + 0.10, r0 - 0.045, 0.1), (x0 + 0.22, r0 - 0.125, 0.12), (x0 + 0.265, 0.0001, 0)], z=0, seg=64)
    return jacket, tip
