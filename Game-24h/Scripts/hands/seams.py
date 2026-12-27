"""Seams of the glove: curves on the surface (mm). SEAMS[name] = (n,3) points every 0.5 mm.
height(p) = relief of the welted seams and their stitches, to be added along the normal."""
import numpy as np, torch
import rig, sdf
from scipy.interpolate import splprep, splev
from scipy.ndimage import gaussian_filter1d

ZS = 0.20      # finger seams lie on the plane z = ZS * radius of the bone frame (a little towards the back)


def T(x): return torch.tensor(np.asarray(x), dtype=torch.float32, device=sdf.DEV)


def project(P, n=12):
    p = T(P)
    for _ in range(n):
        f = sdf.hand(p); p = p - (f * .9)[:, None] * sdf.grad(sdf.hand, p)
    return p.cpu().numpy().astype(float)


def resample(P, step=.5, smooth=0.0):
    P = np.asarray(P, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; n = max(int(d[-1] / step), 4)
    s = np.linspace(0, d[-1], n); Q = np.stack([np.interp(s, d, P[:, k]) for k in range(3)], 1)
    if smooth: Q = np.concatenate([Q[:1], gaussian_filter1d(Q, smooth / step, axis=0, mode="nearest")[1:-1], Q[-1:]])
    return Q


def spline(P, step=1.0):
    P = np.asarray(P, float); tck, _ = splprep(P.T, s=0, k=min(3, len(P) - 1)); return np.stack(splev(np.linspace(0, 1, 160), tck), 1)


def finger_side(n, side, x_from):
    """points along one side of a finger, base -> tip"""
    out = []; thumb = n == "thumb"
    f = rig.THUMB if thumb else rig.FINGERS[n]
    for i in ((2, 3) if thumb else (1, 2, 3)):
        b = rig.IDX[f"{n}_0{i}"]; L = rig.LEN[b]; R, H = rig.R0[b], rig.H0[b]
        r = f["r"][i - 1] if not thumb else f["r"][i - 1]
        x0 = x_from if i == (2 if thumb else 1) else 1.0; x1 = L - 1 if i < 3 else L - f["r"][3] * .9
        x = np.arange(x0, x1, 2.0); q = np.stack([x, np.full_like(x, side * r), np.full_like(x, ZS * r)], 1)
        out.append(q @ R.T + H)
    return np.concatenate(out)


def tip_arc(n):
    f = rig.THUMB if n == "thumb" else rig.FINGERS[n]; b = rig.IDX[n + "_03"]; r = f["r"][3]; L = rig.LEN[b]
    a = np.linspace(80, -80, 21) * rig.D
    q = np.stack([L - r * .9 + r * np.cos(a), r * np.sin(a), np.full_like(a, ZS * r)], 1)
    return q @ rig.R0[b].T + rig.H0[b]


def loc(n, *q): return np.array(q, float) @ rig.R0[rig.IDX[n]].T + rig.H0[rig.IDX[n]]


def build():
    S = {}
    # one long seam: wrist (little finger side) - round every finger - back of the hand - wrist
    P = [spline([(-60, -31, -4), (-20, -31, -5), (15, -33, -6), (45, -44, -6), (72, -51, -4), tuple(loc("pinky_01", 8, -11, 2))])]
    order = ["pinky", "ring", "middle", "index"]
    for k, n in enumerate(order):
        x0 = 20 if k else 12
        P += [finger_side(n, -1, x0), tip_arc(n)[::-1], finger_side(n, 1, 20 if n != "index" else 8)[::-1]]
        if n != "index":                                         # the fork between two fingers
            a, b = finger_side(n, 1, 20)[0], finger_side(order[k + 1], -1, 20)[0]
            m = (loc(n + "_01", 15, 0, 1) + loc(order[k + 1] + "_01", 15, 0, 1)) / 2
            t = np.linspace(0, 1, 9)[1:-1, None]; P.append((1 - t) ** 2 * a + 2 * t * (1 - t) * (2 * m - (a + b) / 2) + t * t * b)
    P.append(spline([tuple(loc("index_01", 6, 12, 3)), (88, 40, 6), (70, 34, 13), (48, 20, 18), (22, 8, 20), (-2, 2, 22), (-60, 0, 24)]))
    S["main"] = np.concatenate(P)
    # thumb: from the web along the side that faces the index finger, over the tip, back along the outer side to the wrist
    a = spline([(77, 37, 11), (69, 43, 5), tuple(loc("thumb_02", 2, -13, 3))])
    b = spline([tuple(loc("thumb_02", 2, 13, 3)), tuple(loc("thumb_01", 28, 15, 3)), tuple(loc("thumb_01", 4, 15, 2)), (4, 31, -4), (-20, 31, -4), (-60, 32, -4)])
    S["thumb"] = np.concatenate([a, finger_side("thumb", -1, 6), tip_arc("thumb")[::-1], finger_side("thumb", 1, 6)[::-1], b])
    # palm side: round the root of the thumb
    S["palm"] = spline([(69.5, 43.5, 3), (74, 36, -12), (66, 16, -26), (48, 7, -30), (22, 6, -32), (0, 9, -28), (-60, 9, -28)])
    for k in S:
        Q = resample(project(resample(S[k], 1.0)), .5, 2.2); Q = resample(project(Q), .5, .8); S[k] = project(Q, 4)
    return S


_S = None


def seams():
    global _S
    if _S is None: _S = build()
    return _S


def coords(p, name, chunk=60000):
    """distance to the seam, arc length, side (+1/-1, by surface normal)"""
    Q = T(seams()[name]); tg = torch.gradient(Q, dim=0)[0]; tg = tg / tg.norm(dim=1, keepdim=True)
    D, S, G = [], [], []
    if hasattr(torch, "SHIM"):
        from scipy.spatial import cKDTree
        near = lambda c, t=cKDTree(np.asarray(Q)): T(t.query(np.asarray(c))[1]).long()
    else: near = lambda c: torch.cdist(c, Q).argmin(1)
    for c in p.split(chunk):
        j = near(c); v = c - Q[j]; al = (v * tg[j]).sum(1).clamp(-.6, .6)
        D.append((v - al[:, None] * tg[j]).norm(dim=1)); S.append(j * .5 + al)
        G.append((v * torch.linalg.cross(tg[j], sdf.grad(sdf.hand, Q)[j] if False else NQ(name)[j], dim=1)).sum(1).sign())
    return torch.cat(D), torch.cat(S), torch.cat(G)


_NQ = {}


def NQ(name):
    if name not in _NQ: _NQ[name] = sdf.grad(sdf.hand, T(seams()[name]))
    return _NQ[name]


def relief(p, stitches=True):
    """(height mm, stitch mask, groove mask)"""
    h = torch.zeros(len(p), device=p.device); st = h.clone(); gr = h.clone()
    for n in ("main", "thumb", "palm"):
        d, s, g = coords(p, n); e = d * g
        weld = .75 * torch.exp(-((e - .75) / .75) ** 2) + .75 * torch.exp(-((e + .75) / .75) ** 2)   # two leather edges
        cut = torch.exp(-(e / .28) ** 2)
        valley = .45 * torch.exp(-((d - 2.4) / .9) ** 2)                                           # leather pulled in beside the seam
        hh = weld - .7 * cut - valley
        h = torch.where(d < 6, h + hh, h); gr = torch.maximum(gr, cut + valley)
        if stitches:
            t = ((s / 3.0) % 1 - .5).abs() * 3.0                                                   # 3 mm pitch, 2.1 mm thread
            r2 = ((e - 1.55) / .36) ** 2 + (t.sub(.72).clamp(min=0) / .36) ** 2
            k = (1 - r2).clamp(min=0).sqrt(); st = torch.maximum(st, k); h = h + .32 * k
    # hem of the glove at the wrist: a rolled edge, a stitched line and small gathers running into the hand
    x = p[:, 0]; a = torch.atan2(p[:, 2] + 2, p[:, 1]) * 30
    rag = 1.2 * torch.sin(a * .21 + 1.) + .7 * torch.sin(a * .47)
    xx = x - rag * .5
    h = h + 2.0 * torch.exp(-((xx + 17) / 2.0) ** 2) + 1.2 * torch.exp(-((xx + 22) / 1.9) ** 2) - 1.0 * torch.exp(-((xx + 11.5) / 1.4) ** 2)
    fade = torch.exp(-((x + 9) / 14) ** 2) * torch.sigmoid((x + 11) / .7)
    h = h + fade * (.75 * torch.sin(a * .95 + 1.5 * torch.sin(a * .13) + x * .05))
    return h, st.clamp(0, 1), gr.clamp(0, 1)
