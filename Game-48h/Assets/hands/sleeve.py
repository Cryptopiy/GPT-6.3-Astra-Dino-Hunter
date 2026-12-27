"""Sleeve of waxed cotton with cuff, tab and snap button (right arm; the left one is mirrored later).
    python Assets/hands/sleeve.py  ->  Assets/build/hands/sleeve.npz

Coordinates of the cloth: s = way along the arm from the wrist in cm, phi = angle from the back of the hand (0) toward the thumb side (90 degrees)."""
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import meshing as M  # noqa: E402
import rig as RG  # noqa: E402
import shell  # noqa: E402
from rig import BUILD, IDX  # noqa: E402

NU = 160
S0, S1 = 5.2, 54.0          # the cloth starts under the cuff
CUFF = (1.7, 7.0)           # front and back edge of the cuff
SEAM_PHI = np.radians(104)
TAB_PHI = (np.radians(-14), np.radians(106))
SNAP = (np.radians(86), 0.5 * (CUFF[0] + CUFF[1]))
R_CUFF = 4.52
ELL = (1.08, 0.94)          # the cuff is a little flat


class Axis:
    def __init__(self, rig):
        w, e, u = (rig.G0[IDX[n]][:3, 3] for n in ("hand", "lowerarm", "upperarm"))
        a, b = (e - w) / np.linalg.norm(e - w), (u - e) / np.linalg.norm(u - e)
        t = np.linspace(-1.5, 62, 1300)
        L = np.linalg.norm(e - w)
        p = np.where(t[:, None] < L, w + a * t[:, None], e + b * (t[:, None] - L))
        p = gaussian_filter1d(p, 3.2 / (t[1] - t[0]), axis=0, mode="nearest")
        self.t, self.p = t, p
        T = np.gradient(p, axis=0)
        self.T = T / np.linalg.norm(T, axis=1, keepdims=True)
        self.L = L

    def at(self, s):
        s = np.asarray(s, float)
        f = lambda A: np.stack([np.interp(s, self.t, A[:, k]) for k in range(3)], -1)
        c, T = f(self.p), f(self.T)
        T /= np.linalg.norm(T, axis=-1, keepdims=True)
        Z = np.array([0, 0, 1.0]) - T * T[..., 2:3]
        Z /= np.linalg.norm(Z, axis=-1, keepdims=True)
        R = np.cross(Z, T)                                     # toward the thumb side
        return c, T, Z, R

    def place(self, s, phi, r):
        c, T, Z, R = self.at(s)
        return c + (Z * np.cos(phi)[..., None] + R * np.sin(phi)[..., None]) * np.asarray(r)[..., None]


def arm_radius(rig, ax):
    """Radius of the bare arm (with the glove cuff) as a table over s and phi."""
    P, q, _, W = rig.skin()
    P = P[P[:, 0] < 1]
    _, i = cKDTree(ax.p).query(P)
    s = ax.t[i]
    c, T, Z, R = ax.at(s)
    d = P - c
    phi = np.arctan2((d * R).sum(1), (d * Z).sum(1))
    r = np.linalg.norm(d, axis=1)
    sg, pg = np.linspace(0, 56, 113), np.linspace(-np.pi, np.pi, 49)[:-1]
    A, B = np.meshgrid(sg, pg, indexing="ij")
    tr = cKDTree(np.stack([s / 1.0, np.cos(phi) * 3, np.sin(phi) * 3], 1))
    dd, j = tr.query(np.stack([A.ravel(), np.cos(B.ravel()) * 3, np.sin(B.ravel()) * 3], 1), k=6)
    w = 1 / (dd + 0.1)
    tab = ((r[j] * w).sum(1) / w.sum(1)).reshape(A.shape)
    tab[:16] = np.maximum(tab[:16], 3.3)
    return sg, pg, tab


def sleeve_r(s):
    """Radius of the relaxed cloth."""
    return np.interp(s, [0, 5, 9, 15, 24, 30, 40, 54, 60], [4.15, 4.22, 4.85, 5.35, 5.95, 6.3, 6.5, 7.0, 7.2])


def cloth_r(s, phi):
    """The cloth starts flat under the cuff and becomes round behind it."""
    e = 1 / np.sqrt((np.cos(phi) / ELL[1]) ** 2 + (np.sin(phi) / ELL[0]) ** 2)
    k = np.clip((13 - s) / 5.5, 0, 1)
    return sleeve_r(s) * (1 + (e - 1) * k)


def cloth(rig, ax, seed=5):
    """Coarse grid first (large folds), then two refinements (small wrinkles)."""
    import torch
    from scipy.interpolate import RegularGridInterpolator
    nu = NU // 4
    s = [S0]
    while s[-1] < S1:
        s.append(s[-1] + np.interp(s[-1], [0, 24, 32, 54], [0.86, 0.92, 1.6, 2.6]))
    s = np.array(s)
    phi = -np.pi + 2 * np.pi * np.arange(nu) / nu
    A, B = np.meshgrid(s, phi, indexing="ij")
    nv = len(s)
    i = np.arange(nv - 1)[:, None] * nu + np.arange(nu)[None]
    j = np.arange(nv - 1)[:, None] * nu + (np.arange(nu)[None] + 1) % nu
    q = np.stack([i, j, j + nu, i + nu], -1).reshape(-1, 4)
    par = np.stack([A.ravel(), np.cos(B.ravel()), np.sin(B.ravel())], 1)
    sg, pg, tab_ = arm_radius(rig, ax)
    rarm = RegularGridInterpolator((sg, np.r_[pg, np.pi]), np.concatenate([tab_, tab_[:, :1]], 1), bounds_error=False, fill_value=None)
    dev = RG.DEV
    F = lambda a: torch.as_tensor(np.asarray(a), dtype=torch.float32, device=dev)
    X = None
    rng = np.random.default_rng(seed)
    for level in range(3):
        sv, pv = par[:, 0], np.arctan2(par[:, 2], par[:, 1])
        P = ax.place(sv, pv, cloth_r(sv, pv))                    # rest state without growth
        n1, n2 = shell.fbm(P, 8.0, seed + 6, 2), shell.fbm(P, 5.0, seed + 7, 2)
        k = (1.0, 1.10, 1.18)[level]
        ga = k * np.interp(sv, [5, 7.0, 9.5, 18, 27, 34, 54], [0.0, 0.02, 0.10, 0.13, 0.20, 0.13, 0.07]) * np.clip(1 + 0.9 * n1, 0.05, 2)
        gc = k * np.interp(sv, [5, 7, 9, 54], [0.0, 0.01, 0.05, 0.05]) * np.clip(1 + 0.9 * n2, 0, 2)
        seam = np.exp(-((((pv - SEAM_PHI + np.pi) % (2 * np.pi)) - np.pi) * cloth_r(sv, pv) / 0.6) ** 2)
        ga = ga * (1 - 0.35 * seam)
        T = ax.at(sv)[1]

        def scale(p):
            e = P[p[:, 0]] - P[p[:, 1]]
            e /= np.linalg.norm(e, axis=1, keepdims=True) + 1e-9
            c = (e * T[p[:, 0]]).sum(1) ** 2
            return 1 + 0.5 * (ga[p[:, 0]] + ga[p[:, 1]]) * c + 0.5 * (gc[p[:, 0]] + gc[p[:, 1]]) * (1 - c)
        if level == 0:                                        # the forearm turned inside the sleeve: a twist that dies away toward the elbow
            tw = np.radians(34) * np.exp(-((sv - 8) / 11.0) ** 2) * np.clip((sv - 5.2) / 2, 0, 1) - np.radians(16) * np.exp(-((sv - 30) / 8.0) ** 2)
            X = ax.place(sv, pv + tw, cloth_r(sv, pv + tw) + 0.35 * n2 * np.clip((sv - 7) / 2, 0, 1))
        c, Tt, _, _ = ax.at(sv)
        rmin = np.minimum(rarm(np.stack([np.clip(sv, 0, 56), pv], 1)) + 0.30, cloth_r(sv, pv) - 0.05)
        near = np.interp(sv, [5, 7.0, 9.5], [1.0, 1.0, 0.0])
        rmin = np.maximum(rmin, near * (cloth_r(sv, pv) - 0.12))
        rmax = cloth_r(sv, pv) * np.interp(sv, [5, 7.2, 11, 54], [1.0, 1.0, 1.20, 1.26])
        tc, tT, tlo, thi = F(c), F(Tt), F(rmin), F(rmax)

        def contact(Y):
            d = Y - tc
            a = (d * tT).sum(1, keepdim=True)
            r = d - tT * a
            l = torch.sqrt((r * r).sum(1) + 1e-9)
            t = torch.where(l < tlo, tlo, torch.where(l > thi, thi + (l - thi) * 0.85, l))
            return tc + tT * a * 0.9995 + r / l[:, None] * t[:, None]
        pin = (sv < S0 + 1.0) | (sv > S1 - 1.0)
        X = shell.relax(X, q, lambda p: scale(p) * np.linalg.norm(P[p[:, 0]] - P[p[:, 1]], axis=1) / np.maximum(np.linalg.norm(X[p[:, 0]] - X[p[:, 1]], axis=1), 1e-6), contact, it=(2500, 1500, 1400)[level], k_shear=0.6, k_bend=(0.9, 0.8, 0.9)[level],
                        noise=(0.12, 0.03, 0.02)[level], seed=seed, pin=pin, gravity=(0, 0, (-0.0006, -0.0002, -0.0001)[level]), damp=0.95, dev=dev, say=f"sleeve {level}")
        if level < 2:
            X, q, par = M.refine(X, q, par)
    X = M.blur(X, M.adjacency(len(X), q), 2, 0.4, 1 - pin.astype(float))
    return X, q, sv, pv, s


def wobble(P):
    """Worn cuff: no perfect ring any more. P: points of the ring with radius 4.8."""
    return shell.fbm(P, 5.5, 31, 2) * 0.17 + shell.fbm(P, 2.6, 34, 2) * 0.07


def cuff(ax):
    """Band with thickness: closed profile from the inside, around the front lip, over the outside, around the back edge down to the cloth."""
    f, b = CUFF
    th = 0.20
    prof = [(b - 0.6, -th - 0.10), (f + 2.5, -th - 0.04), (f + 0.6, -th - 0.02)]
    prof += [(f + 0.13 - 0.13 * np.sin(a), -th / 2 - (th / 2 + 0.03) * np.cos(a)) for a in np.linspace(0, np.pi, 7)]
    x = np.r_[np.linspace(f + 0.28, b - 0.25, 26)]
    prof += [(v, 0.03) for v in x]
    prof += [(b - 0.10 + 0.10 * np.sin(a), 0.03 - 0.13 * (1 - np.cos(a))) for a in np.linspace(0.3, np.pi * 0.62, 4)] + [(b - 0.05, -0.30)]
    prof = np.array(prof)
    n = 180
    phi = -np.pi + 2 * np.pi * np.arange(n) / n
    A, B = np.meshgrid(np.arange(len(prof)), phi, indexing="ij")
    s, off = prof[A.ravel().astype(int), 0], prof[A.ravel().astype(int), 1]
    pv = B.ravel()
    P0 = ax.place(s, pv, np.full(len(s), 4.8))
    wob = wobble(P0) + shell.fbm(P0, 1.7, 32, 2) * 0.035
    # seams pull the cloth in, the field between them stands up a little
    d = np.minimum(np.abs(s - (f + 0.42)), np.abs(s - (b - 0.42)))
    puff = 0.035 * np.exp(-((np.minimum(s - f, b - s) - 1.3) / 0.8) ** 2) - 0.035 * np.exp(-(d / 0.09) ** 2)
    pucker = 0.022 * np.sin(pv * 5.0 / 0.42 + 3 * shell.fbm(P0, 2.0, 33, 1)) * np.exp(-(d / 0.35) ** 2)
    r = R_CUFF + off + (wob + (puff + pucker) * (off > 0))
    e = 1 / np.sqrt((np.cos(pv) / ELL[1]) ** 2 + (np.sin(pv) / ELL[0]) ** 2)
    P = ax.place(s + 0.06 * shell.fbm(P0, 3.0, 35, 2), pv, r * e)
    k = len(prof)
    i = np.arange(k - 1)[:, None] * n + np.arange(n)[None]
    j = np.arange(k - 1)[:, None] * n + (np.arange(n)[None] + 1) % n
    q = np.stack([i, j, j + n, i + n], -1).reshape(-1, 4)
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))]
    return P, q, s, pv, n, k, arc, wob, e


def tab(ax):
    """Overlapping end of the cuff with rounded corners, 2 mm of cloth, lies on the cuff."""
    nu, nv = 56, 30
    f, b = CUFF[0] - 0.05, CUFF[1] + 0.10
    U, V = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij")
    ph0, ph1 = TAB_PHI
    R = 4.8
    Lc = (ph1 - ph0) * R
    # rounded far corners: squash the rows toward the middle near the end
    x = U * Lc
    rc = 0.95
    e = np.clip((x - (Lc - rc)) / rc, 0, 1)
    half = 0.5 * (b - f) - rc + rc * np.sqrt(np.clip(1 - e * e * 0.985, 0, 1))
    y = (V - 0.5) * 2 * half
    s, phi = 0.5 * (f + b) + y, ph0 + x / R
    edge = np.minimum(np.minimum(half - np.abs(y), Lc - x), 0.6)
    P0 = ax.place(s.ravel(), phi.ravel(), np.full(s.size, R)).reshape(*s.shape, 3)
    wob_c = wobble(ax.place(s.ravel(), phi.ravel(), np.full(s.size, 4.8))).reshape(s.shape)
    d = np.abs(edge - 0.42)
    lift = np.clip(x / 2.2, 0, 1) ** 1.5
    h = 0.03 + 0.20 * lift + wob_c + 0.02 * shell.fbm(P0.reshape(-1, 3), 1.6, 41, 2).reshape(s.shape)
    h += 0.035 * np.exp(-((edge - 1.1) / 0.6) ** 2) * (edge < 0.59) - 0.03 * np.exp(-(d / 0.08) ** 2)
    dsnap = np.hypot((phi - SNAP[0]) * R, s - SNAP[1])
    h -= 0.05 * np.exp(-(dsnap / 0.8) ** 2)
    ell = 1 / np.sqrt((np.cos(phi) / ELL[1]) ** 2 + (np.sin(phi) / ELL[0]) ** 2)
    top = ax.place(s.ravel(), phi.ravel(), ((R_CUFF + h) * ell).ravel()).reshape(nu, nv, 3)
    # skirt: rounded edge going down to the cuff around the three free sides
    idx = np.arange(nu * nv).reshape(nu, nv)
    loop = np.r_[idx[:, 0], idx[-1, 1:], idx[::-1, -1][1:]]
    Pt = [top.reshape(-1, 3)]
    c, T, Z, Rr = ax.at(s.ravel()[loop])
    out = Pt[0][loop] - c
    out -= T * (out * T).sum(1, keepdims=True)
    out /= np.linalg.norm(out, axis=1, keepdims=True)
    cen = Pt[0][idx[int(nu * 0.55), nv // 2]]
    side = Pt[0][loop] - Pt[0][np.r_[idx[:, 1], idx[-2, 1:], idx[::-1, -2][1:]]]
    side -= out * (side * out).sum(1, keepdims=True)
    side /= np.linalg.norm(side, axis=1, keepdims=True) + 1e-9
    rings = [idx.size + np.arange(len(loop)) * 1 + k * len(loop) for k in range(3)]
    Pt += [Pt[0][loop] + side * 0.07 - out * 0.04, Pt[0][loop] + side * 0.09 - out * 0.13, Pt[0][loop] + side * 0.02 - out * 0.30]
    q = [np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], -1).reshape(-1, 4)]
    prev = loop
    for r in rings:
        q.append(np.stack([prev[1:], prev[:-1], r[:-1], r[1:]], 1))
        prev = r
    uvc = np.stack([x, y - (y.min())], -1).reshape(-1, 2)
    dirs = uvc[loop] - uvc[np.r_[idx[:, 1], idx[-2, 1:], idx[::-1, -2][1:]]]
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True) + 1e-9
    uv = np.concatenate([uvc, uvc[loop] + dirs * 0.08, uvc[loop] + dirs * 0.18, uvc[loop] + dirs * 0.36])
    ed = np.concatenate([edge.ravel(), np.zeros(3 * len(loop))])
    return np.concatenate(Pt), np.concatenate(q), uv, ed, Lc, dsnap


def snap(ax):
    prof = np.array([(0, .175), (.15, .172), (.28, .160), (.39, .135), (.46, .10), (.50, .085), (.545, .092), (.585, .085), (.61, .055), (.615, .01), (.60, -.05)])
    n = 40
    a = 2 * np.pi * np.arange(n) / n
    phi, s = SNAP
    ell = 1 / np.sqrt((np.cos(phi) / ELL[1]) ** 2 + (np.sin(phi) / ELL[0]) ** 2)
    P0 = ax.place(np.array([s]), np.array([phi]), np.array([1.0]))
    wob = wobble(ax.place(np.array([s]), np.array([phi]), np.array([4.8])))[0]
    o = ax.place(np.array([s]), np.array([phi]), np.array([(R_CUFF + 0.03 + 0.20 + wob - 0.045) * ell]))[0]
    c, T, Z, R = (v[0] for v in ax.at(np.array([s])))
    # outward normal of the ellipse
    e = 1e-3
    pp = ax.place(np.array([s, s]), np.array([phi - e, phi + e]), np.array([1 / np.sqrt((np.cos(p) / ELL[1]) ** 2 + (np.sin(p) / ELL[0]) ** 2) * 5.2 for p in (phi - e, phi + e)]))
    t = pp[1] - pp[0]
    t /= np.linalg.norm(t)
    N = np.cross(t, T)
    N *= np.sign(N @ (o - c))
    B = np.cross(N, T)
    V = [o + N * prof[0, 1]]
    uv = [(0.5, 0.5)]
    for r, h in prof[1:]:
        V += list(o + np.outer(np.cos(a) * r, T) + np.outer(np.sin(a) * r, B) + N * h)
        k = r / 0.62 * 0.47 if h > 0 else 0.49
        uv += list(np.stack([0.5 + np.cos(a) * k, 0.5 + np.sin(a) * k], 1))
    t = [(0, 1 + (i + 1) % n, 1 + i) for i in range(n)]
    for k in range(len(prof) - 2):
        b = 1 + k * n
        for i in range(n):
            j = (i + 1) % n
            t += [(b + i, b + j, b + n + i), (b + j, b + n + j, b + n + i)]
    V, t = np.array(V), np.array(t)
    nn = np.cross(V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]]).sum(0)
    if nn @ N < 0:
        t = t[:, ::-1]
    return V, t, np.array(uv)


def weights(ax, P, s, rigid=None):
    """Bones by the way along the arm."""
    W = np.zeros((len(P), len(RG.BONES)))
    d = lambda n: {"hand": 0.0, "lowerarm_twist_01": 9.1, "lowerarm_twist_02": 18.2, "lowerarm": ax.L}[n]
    L = ax.L
    kn = [("lowerarm_twist_01", 5.0), ("lowerarm_twist_02", 15.0), ("lowerarm", 22.0)]
    x = np.clip(s, 0, 60)
    w1 = np.clip((15 - x) / 10, 0, 1)
    w3 = np.clip((x - 15) / 7, 0, 1)
    w2 = 1 - w1 - w3
    up = np.clip((x - (L - 5.5)) / 11, 0, 1)
    up = up * up * (3 - 2 * up)
    W[:, IDX["lowerarm_twist_01"]] = w1 * (1 - up)
    W[:, IDX["lowerarm_twist_02"]] = w2 * (1 - up)
    W[:, IDX["lowerarm"]] = w3 * (1 - up)
    u2 = np.clip((x - L - 4) / 10, 0, 1)
    u3 = np.clip((x - L - 14) / 9, 0, 1)
    W[:, IDX["upperarm_twist_02"]] = up * (1 - u2)
    W[:, IDX["upperarm_twist_01"]] = up * u2 * (1 - u3)
    W[:, IDX["upperarm"]] = up * u3
    return W


def main():
    rig = RG.Rig("r")
    ax = Axis(rig)
    X, q, sv, pv, sl = cloth(rig, ax)
    print("cloth", len(X), len(q))
    # UV layout in cm, then scaled into 0..1. Cloth: forearm at full density, upper arm at 45 %
    dens = lambda s: np.where(s < 30, s, 30 + (s - 30) * 0.45)
    circ = 36.0
    corner = lambda q_, arr: arr[q_]
    u = (pv + np.pi) / (2 * np.pi)
    qu = u[q].copy()
    wrap = (qu.max(1) - qu.min(1)) > 0.5
    qu[wrap] = np.where(qu[wrap] < 0.5, qu[wrap] + 1, qu[wrap])
    quv = np.stack([qu * circ, dens(sv)[q] - dens(S0)], -1)
    H1 = dens(S1 + 1) - dens(S0)
    P2, q2, s2, ph2, n, k, arc, _, _ = cuff(ax)
    ring = np.arange(len(P2)) // n
    cu = (ph2 + np.pi) / (2 * np.pi)
    qu = cu[q2].copy()
    wrap = (qu.max(1) - qu.min(1)) > 0.5
    qu[wrap] = np.where(qu[wrap] < 0.5, qu[wrap] + 1, qu[wrap])
    quv2 = np.stack([qu * 33.0, arc[ring][q2] + H1 + 0.5], -1)
    P3, q3, uv3, ed3, Lc, _ = tab(ax)
    # the tab lies beside the cuff in the layout
    quv3 = uv3[q3]
    quv3 = np.stack([quv3[..., 1] + 37.2, quv3[..., 0] + 1.0], -1)
    size = max(37.2 + 7.0, H1 + 0.5 + arc[-1]) * 1.005
    print("layout cm", 37.2 + 7.0, H1 + 0.5 + arc[-1], "texels per cm", 4096 / size)
    # one quad mesh with part ids
    P = np.concatenate([X, P2, P3])
    Q = np.concatenate([q, q2 + len(X), q3 + len(X) + len(P2)])
    UV = np.concatenate([quv, quv2, quv3]) / size
    part = np.r_[np.zeros(len(q)), np.ones(len(q2)), np.full(len(q3), 2)].astype(int)
    W = np.concatenate([weights(ax, X, sv), weights(ax, P2, np.full(len(P2), 3.0)), weights(ax, P3, np.full(len(P3), 3.0))])
    # outward winding
    for i in range(3):
        m = part == i
        t = M.tris(Q[m])
        c = P[np.unique(t)]
        nr = np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]])
        cc = P[t].mean(1)
        cax = ax.p[cKDTree(ax.p).query(cc)[1]]
        big = np.linalg.norm(cc - cax, axis=1) > (4.7 if i else 0)
        if ((nr * (cc - cax)).sum(1)[big]).sum() < 0:
            Q[m], UV[m] = Q[m][:, ::-1], UV[m][:, ::-1]
            print("part", i, "turned")
    Vs, ts, uvs = snap(ax)
    Ws = weights(ax, Vs, np.full(len(Vs), 3.0))
    sphi = np.stack([np.concatenate([sv, s2, np.full(len(P3), 4.0)]), np.concatenate([pv, ph2, np.zeros(len(P3))])], 1)
    np.savez(BUILD / "sleeve.npz", P=P.astype(np.float32), q=Q, uv=UV.astype(np.float32), part=part, W=W.astype(np.float32), sphi=sphi, size=size, H1=H1, snap_v=Vs, snap_t=ts, snap_uv=uvs, snap_W=Ws, tab_edge=ed3, cuff_arc=arc, Lc=Lc,
             axis_p=ax.p, axis_t=ax.t)


if __name__ == "__main__":
    main()
