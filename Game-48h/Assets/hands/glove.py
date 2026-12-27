"""Glove, step 2: the leather is relaxed as a shell with too much material (folds), then seams are pressed in.
    python Assets/hands/glove.py   ->  Assets/build/hands/glove.npz  (right hand: game mesh = level 1, dense mesh = level 2)"""
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import meshing as M  # noqa: E402
import rig as RG  # noqa: E402
import shell  # noqa: E402
from glove_base import CUFF_X, dorsal, part  # noqa: E402
from rig import BUILD, FINGERS, IDX  # noqa: E402

WRIST = -0.9       # x of the elastic gather


def polyline(P, step=0.03):
    """Resample to even steps; returns points, arc length, tangents."""
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    k = np.r_[True, np.diff(d) > 1e-6]
    n = max(int(d[-1] / step), 2)
    s = np.linspace(0, d[-1], n)
    Q = np.stack([np.interp(s, d[k], P[k, a]) for a in range(3)], 1)
    T = np.gradient(Q, axis=0)
    return Q, s, T / (np.linalg.norm(T, axis=1, keepdims=True) + 1e-12)


def smooth_line(P, sig, closed=False):
    from scipy.ndimage import gaussian_filter1d
    Q, s, _ = polyline(P, 0.05)
    return gaussian_filter1d(Q, sig / 0.05, axis=0, mode="wrap" if closed else "nearest")


def seam_lines(P, q, base_cut, s_dorsal):
    """Named seam curves lying on the surface P (dense). kind: 1 sewn edge with stitches, 2 gather, 3 hem, 4 faint crease line."""
    tree = cKDTree(P)
    N = M.vnormals(P, M.tris(q))

    def on(Q, it=2, sig=0.25, closed=False):
        for _ in range(it):
            d, i = tree.query(Q, k=6)
            w = 1 / (d + 0.02)
            w /= w.sum(1, keepdims=True)
            c, n = (P[i] * w[..., None]).sum(1), (N[i] * w[..., None]).sum(1)
            n /= np.linalg.norm(n, axis=1, keepdims=True)
            Q = Q - n * ((Q - c) * n).sum(1, keepdims=True)
            Q = smooth_line(Q, sig, closed)
        return Q
    L = {}
    c = base_cut[np.nonzero(base_cut[:, 0] > 0.6)[0][0]:]
    c = c[:np.nonzero(c[:, 0] > 1.2)[0][-1] + 1]
    L["contour"] = (on(smooth_line(c, 0.30), 2, 0.22), 1)

    def geo(way, sig):
        i = [int(tree.query(w)[1]) for w in way]
        return on(smooth_line(np.concatenate([np.linspace(P[a], P[b], 20) for a, b in zip(i[:-1], i[1:])]), sig), 4, sig)
    L["radial"] = (geo([(11.6, -3.9, -1.0), (10.0, -3.9, -0.5), (8.4, -3.7, 0.15), (6.5, -3.2, 0.7), (4.0, -2.7, 0.9), (1.5, -2.4, 0.8), (-1.0, -2.2, 0.8), (-4.0, -2.4, 1.0), (-7.0, -2.7, 1.0)], 0.6), 1)
    L["gusset"] = (geo([(7.7, -3.3, -2.2), (7.0, -2.2, -2.7), (5.6, -1.0, -3.0), (3.8, -0.3, -3.0), (2.0, -0.5, -2.8), (0.5, -1.3, -2.4), (-0.6, -2.4, -1.4)], 0.6), 1)
    L["ulnar"] = (geo([tuple(c[-1]), (0.2, 2.7, -0.3), (-1.5, 2.6, -0.2), (-4.0, 2.7, 0.0), (-7.1, 2.8, 0.2)], 0.5), 1)
    L["back"] = (geo([(8.4, -0.2, 1.6), (5.5, 0.0, 1.8), (2.4, 0.1, 1.8)], 0.8), 4)
    for n, x, k in (("gather", WRIST, 2), ("hem", CUFF_X + 0.75, 3)):
        a = np.linspace(0, 2 * np.pi, 400)
        ring = []
        near = np.nonzero(np.abs(P[:, 0] - x) < 0.35)[0]
        c = P[near, 1:].mean(0)
        ang = np.arctan2(P[near, 2] - c[1], P[near, 1] - c[0])
        r = np.linalg.norm(P[near, 1:] - c, axis=1)
        o = np.argsort(ang)
        rr = np.interp(a - np.pi, ang[o], r[o], period=2 * np.pi)
        ring = np.stack([np.full(400, x), c[0] + rr * np.cos(a - np.pi), c[1] + rr * np.sin(a - np.pi)], 1)
        L[n] = (on(ring, 2, 0.12, True), k)
    return L


def seam_field(lines, P, reach=0.6):
    """Per point: distance to the closest seam, arc length there, side (-1/1), kind, id."""
    pts, arc, tan, kind, ids = [], [], [], [], []
    for i, (n, (Q, k)) in enumerate(lines.items()):
        p, s, t = polyline(Q, 0.02)
        pts.append(p); arc.append(s + 100 * i); tan.append(t); kind.append(np.full(len(p), k)); ids.append(np.full(len(p), i))
    pts, arc, tan, kind, ids = map(np.concatenate, (pts, arc, tan, kind, ids))
    d, i = cKDTree(pts).query(P, distance_upper_bound=reach, workers=4)
    hit = np.isfinite(d)
    j = np.where(hit, i, 0)
    return np.where(hit, d, reach), arc[j], tan[j], np.where(hit, kind[j], 0), ids[j], pts[j]


def growth(rig, P, W, D, N, dist_seam):
    """Extra material along the finger (gu) and around it (gc), and how far the leather may stand off."""
    U = np.einsum("nk,kj->nj", W, rig.G0[:, :3, 0])
    U -= N * (U * N).sum(1, keepdims=True)
    U /= np.linalg.norm(U, axis=1, keepdims=True) + 1e-9
    s = np.clip((N * D).sum(1), -1, 1)                       # 1 back of the hand, -1 palm
    back, palm = np.clip(s, 0, 1), np.clip(-s, 0, 1)
    gu, gc = np.full(len(P), 0.008), np.full(len(P), 0.006)
    hi = np.full(len(P), 0.25)
    for f in (*FINGERS, "thumb"):
        for k in (1, 2, 3):
            b = f"{f}_0{k}"
            G = rig.G0[IDX[b]]
            x = (P - G[:3, 3]) @ G[:3, 0]
            prev = f"{f}_0{k - 1}" if k > 1 else (f"{f}_metacarpal" if f != "thumb" else "hand")
            w = np.clip(part(W, f + "_01", f + "_02", f + "_03") * 1.3, 0, 1) if k > 1 or f == "thumb" else np.clip(part(W, b, prev), 0, 1)
            e = np.exp(-(x / (0.55 if k > 1 else 0.9)) ** 2) * w
            gu += e * ({1: 0.02, 2: 0.14, 3: 0.09}[k] * back + {1: 0.10, 2: 0.17, 3: 0.14}[k] * palm + 0.04)
            gc += e * 0.02
            hi += e * 0.05
        # phalanges: shallow long wrinkles
        gu += part(W, f + "_01", f + "_02") * 0.012
        hi -= 0.05 * part(W, f + "_03")
    hand = part(W, "hand", "index_metacarpal", "middle_metacarpal", "ring_metacarpal", "pinky_metacarpal")
    hi += hand * (0.10 + 0.10 * palm)
    gu += hand * 0.010
    gc += hand * 0.022 * palm
    th = part(W, "thumb_01") * np.clip(1 - part(W, "thumb_02"), 0, 1)
    gu += th * 0.022
    gc += th * 0.022
    # elastic gather at the wrist and the flared cuff behind it
    x = P[:, 0]
    g = np.exp(-((x - WRIST) / 1.5) ** 2)
    line = np.exp(-((x - WRIST) / 0.16) ** 2)
    gc += 0.17 * g * (1 - line) - 0.05 * line
    hi += 0.22 * g * (1 - 0.95 * line)
    cuff = np.clip((WRIST - x - 0.6) / 2.0, 0, 1)
    gc += 0.05 * cuff
    gu += 0.05 * cuff
    hi += 0.22 * cuff
    lo = np.full(len(P), 0.11) + 0.05 * hand + 0.08 * cuff
    # a sewn edge is a little too short for the leather around it: it puckers
    e = np.exp(-(dist_seam / 0.12) ** 2)
    return U, gu * (1 - 0.7 * e) - 0.045 * e, gc * (1 - 0.5 * e), lo, np.maximum(hi, lo + 0.03)


def main():
    rig = RG.Rig("r")
    z = np.load(BUILD / "glove_base.npz")
    P, q, W, quv, cut = z["P"], z["q"], z["W"], z["quv"], z["cut"]
    # straight cuff border
    E, fe = M.edges(q)
    b = np.unique(E[np.bincount(fe.ravel()) == 1])
    A = M.adjacency(len(P), q)
    fix = np.zeros(len(P), bool)
    fix[b] = True
    P = P.copy()
    P[b, 0] = CUFF_X
    zone = np.clip((-4.0 - P[:, 0]) / 1.0, 0, 1) * ~fix
    P = M.blur(P, A, 60, 0.5, zone)
    P1, q1, W1, uv1 = M.refine(P, q, W, quv)
    P2, q2, W2, uv2 = M.refine(P1, q1, W1, uv1)
    print("dense", len(P2), "quads", len(q2), "game", len(q1))
    t2 = M.tris(q2)
    N = M.vnormals(P2, t2)
    A2 = M.adjacency(len(P2), q2)
    D = dorsal(rig, W2)
    lines = seam_lines(P2, q2, P[cut], None)
    d0 = seam_field(lines, P2, 0.8)[0]
    U, gu, gc, lo, hi = growth(rig, P2, W2, D, N, d0)
    n1 = shell.fbm(P2, 1.6, 3, 2)
    n2 = shell.fbm(P2, 0.9, 4, 2)
    gu, gc = gu * np.clip(1 + 1.1 * n1, 0, 2.2), gc * np.clip(1 + 0.9 * n2, 0, 2.2)
    fing = part(W2, *[f + k for f in FINGERS for k in ("_01", "_02", "_03")], "thumb_02", "thumb_03")
    kb = 0.30 + 0.75 * (1 - np.clip(fing, 0, 1))
    gu, gc = M.blur(gu, A2, 3), M.blur(gc, A2, 3)
    S = P2 + N * 0.0
    x0 = P2 + N * (0.5 * (lo + np.minimum(hi, lo + 0.1)))[:, None]

    def scale(p):
        e = P2[p[:, 0]] - P2[p[:, 1]]
        e /= np.linalg.norm(e, axis=1, keepdims=True) + 1e-9
        u = U[p[:, 0]] + U[p[:, 1]]
        u /= np.linalg.norm(u, axis=1, keepdims=True) + 1e-9
        c = (e * u).sum(1) ** 2
        return 1 + 0.5 * (gu[p[:, 0]] + gu[p[:, 1]]) * c + 0.5 * (gc[p[:, 0]] + gc[p[:, 1]]) * (1 - c)
    import torch
    dev = RG.DEV
    T = lambda a: torch.as_tensor(np.asarray(a), dtype=torch.float32, device=dev)
    tS, tN, tlo, thi = T(S), T(N), T(lo), T(hi)

    def contact(X):
        d = ((X - tS) * tN).sum(1)
        c = torch.where(d < tlo, tlo, torch.where(d > thi, thi + (d - thi) * 0.6, d))
        X = X + tN * (c - d)[:, None]
        # the leather sits on the hand and does not wander along it
        tang = (X - tS) - tN * c[:, None]
        return X - tang * 0.004
    pin = np.zeros(len(P2), bool)
    X = shell.relax(x0, q2, scale, contact, it=1600, k_shear=0.4, k_bend=kb, noise=0.012, pin=pin, dev=dev, say="glove")
    X = M.blur(X, A2, 1, 0.35)
    # the back of the hand is stretched and stays calmer than the rest
    calm = np.clip((N * D).sum(1), 0, 1) * (1 - np.clip(fing, 0, 1)) * np.clip((P2[:, 0] - 1.5) / 2.0, 0, 1)
    Y = M.blur(X, A2, 14, 0.5)
    X = X + (0.62 * M.blur(calm, A2, 5))[:, None] * (Y - X)
    off = ((X - P2) * N).sum(1)
    print("stand-off cm", np.percentile(off, [1, 25, 50, 75, 99]).round(3))
    # seams: two leather edges turned in, a groove between two soft beads
    lines2 = seam_lines(X, q2, X[np.unique(cKDTree(P2).query(P[cut])[1], return_index=True)[0]] if False else X[cKDTree(P2).query(P[cut])[1]], None)
    Nx = M.vnormals(X, t2)
    d, arc, tan, kind, ids, _ = seam_field(lines2, X)
    h = np.zeros(len(X))
    s1 = kind == 1
    h[s1] = 0.055 * np.exp(-((d[s1] - 0.115) / 0.07) ** 2) - 0.075 * np.exp(-(d[s1] / 0.05) ** 2)
    s4 = kind == 4
    h[s4] = -0.012 * np.exp(-(d[s4] / 0.06) ** 2)
    s3 = kind == 3
    h[s3] = -0.05 * np.exp(-(d[s3] / 0.05) ** 2)
    s2 = kind == 2
    h[s2] = -0.05 * np.exp(-(d[s2] / 0.08) ** 2)
    rim = np.clip((CUFF_X + 0.75 - X[:, 0]) / 0.75, 0, 1)
    h += 0.10 * np.sqrt(np.clip(1 - (2 * rim - 1) ** 2, 0, 1)) * (rim > 0)
    X = X + Nx * h[:, None]
    np.savez(BUILD / "glove.npz", P2=X.astype(np.float32), q2=q2, W2=W2.astype(np.float32), uv2=uv2.astype(np.float32), n1=len(P1), q1=q1, uv1=uv1.astype(np.float32), skin=P2.astype(np.float32), skinN=N.astype(np.float32),
             **{"seam_" + k: v[0].astype(np.float32) for k, v in lines2.items()}, seam_kind=np.array([v[1] for v in lines2.values()]), seam_name=np.array(list(lines2)))


if __name__ == "__main__":
    main()
