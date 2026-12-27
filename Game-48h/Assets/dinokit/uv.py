"""UV charts: labels per triangle from the species file, cuts along hidden paths, unwrapping and packing by Blender (uv_blender.py)."""
import subprocess
from pathlib import Path

import numpy as np
import scipy.sparse as sp

from . import mesh as M
from . import room

HERE = Path(__file__).resolve().parent
BLENDER = "blender.exe"


def smooth_labels(v, t, lab, it=3):
    """majority vote over neighbours: removes lonely triangles and saw teeth"""
    e = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1).astype(np.int64)
    f = np.tile(np.arange(len(t)), 3)
    o = np.lexsort((e[:, 1], e[:, 0]))
    e, f = e[o], f[o]
    s = (e[1:] == e[:-1]).all(1)
    a, b = f[:-1][s], f[1:][s]
    ln = lab.copy()
    for _ in range(it):
        nb = np.full((len(t), 3), -1)
        cnt = np.zeros(len(t), int)
        for p, q in ((a, b), (b, a)):
            # up to three neighbours each
            oo = np.argsort(p, kind="stable")
            p2, q2 = p[oo], q[oo]
            pos = np.arange(len(p2)) - np.searchsorted(p2, p2)
            ok = cnt[p2] + pos < 3
            nb[p2[ok], (cnt[p2] + pos)[ok]] = ln[q2[ok]]
            cnt += np.bincount(p, minlength=len(t))
        x = ln.copy()
        two = (nb[:, 0] == nb[:, 1]) | (nb[:, 0] == nb[:, 2])
        x[two] = nb[two, 0]
        tw = (nb[:, 1] == nb[:, 2]) & ~two
        x[tw] = nb[tw, 1]
        ln = np.where(x >= 0, x, ln)
    return ln


def components_of(t, lab, n):
    """splits labels into connected parts; small crumbs join their neighbour"""
    e = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1).astype(np.int64)
    f = np.tile(np.arange(len(t)), 3)
    o = np.lexsort((e[:, 1], e[:, 0]))
    e, f = e[o], f[o]
    s = (e[1:] == e[:-1]).all(1)
    a, b = f[:-1][s], f[1:][s]
    q = lab[a] == lab[b]                      # connected over a common edge; a common corner is not enough
    g = sp.coo_matrix((np.ones(q.sum()), (a[q], b[q])), shape=(len(t), len(t)))
    k, out = sp.csgraph.connected_components(g, directed=False)
    first = np.full(k, len(t))
    np.minimum.at(first, out, np.arange(len(t)))
    return out, [(lab[i], int(m)) for i, m in zip(first, np.bincount(out))]


def loops(t):
    """boundary loops (lists of vertices) of a triangle set"""
    e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    s = np.sort(e, 1).astype(np.int64)
    k = s[:, 0] * (t.max() + 1) + s[:, 1]
    u, i, c = np.unique(k, return_index=True, return_counts=True)
    b = e[i[c == 1]]
    if not len(b):
        return []
    n = t.max() + 1
    g = sp.coo_matrix((np.ones(len(b)), (b[:, 0], b[:, 1])), shape=(n, n))
    _, cc = sp.csgraph.connected_components(g, directed=False)
    vs = np.unique(b)
    return sorted([vs[cc[vs] == q] for q in np.unique(cc[vs])], key=len, reverse=True)


def cut(v, n, t, kind, cost, apex=None):
    """vertex path of a cut. kind: 'tube' joins the two longest loops (or those nearest to the points in apex), 'cone' goes from the longest loop to apex"""
    lp = loops(t)
    e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    L = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1) * (0.5 * (cost(v[e[:, 0]], n[e[:, 0]]) + cost(v[e[:, 1]], n[e[:, 1]])) + 0.02)
    N = len(v)
    g = sp.coo_matrix((np.r_[L, L], (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(N, N)).tocsr()
    g.data = np.maximum(g.data, 1e-9)
    if kind == "tube":
        if len(lp) < 2:
            return []
        if apex is not None:
            a = min(lp, key=lambda q: np.linalg.norm(v[q] - np.array(apex[0]), axis=1).min())
            b = min([q for q in lp if q is not a], key=lambda q: np.linalg.norm(v[q] - np.array(apex[1]), axis=1).min())
        else:
            a, b = lp[0], lp[1]
        goal = b
    else:
        used = np.unique(t)
        a = lp[0] if lp else used[:1]
        goal = np.array([used[np.argmin(np.linalg.norm(v[used] - np.array(apex), axis=1))]])
    d, pred, _ = sp.csgraph.dijkstra(g, indices=a, return_predecessors=True, min_only=True)
    q = goal[np.argmin(d[goal])]
    path = [q]
    while pred[q] >= 0:
        q = pred[q]
        path.append(q)
    return path


def unwrap(work, v, t, chart, sets, paths, margin=(0.0025, 0.0016), scale=None):
    """returns uv per corner (M,3,2), each set packed into 0..1. chart: id per triangle, sets: set id per triangle, scale: {chart: texel density factor}"""
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    seams = [(p[i], p[i + 1]) for p in paths for i in range(len(p) - 1)]
    sc = np.ones(chart.max() + 1, np.float32)
    for k, s in (scale or {}).items():
        sc[k] = s
    np.savez(work / "uv_in.npz", v=v, t=t, chart=chart, sets=sets, seams=np.array(seams, int).reshape(-1, 2), margin=np.array(margin), scale=sc)
    (work / "uv_out.npz").unlink(missing_ok=True)
    room.wait(2)
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python", str(HERE / "uv_blender.py"), "--", str(work)], capture_output=True, text=True, errors="replace")
    if not (work / "uv_out.npz").exists():
        raise RuntimeError(r.stdout[-3000:] + r.stderr[-3000:])
    print("\n".join(x for x in r.stdout.splitlines() if x.startswith("UV")))
    return np.load(work / "uv_out.npz")["uv"]


def stretch(v, t, uv):
    """area and angle distortion statistics per triangle (area ratio normalised to median 1)"""
    a3 = np.linalg.norm(M.face_normals(v, t), axis=1) / 2
    d1, d2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    a2 = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / 2
    q = np.sqrt(a2 / np.maximum(a3, 1e-12))
    return q, a3, a2


def pack(v, t, uvc, chart, factor, res=448, pad=2, tries=9):
    """places the charts of one set into the unit square: equal texel density (times factor per chart), bitmap packing with FFT collision tests"""
    import cv2
    from scipy.fft import irfft2, rfft2
    ids = np.unique(chart)
    P = {}
    q, a3, a2 = stretch(v, t, uvc)
    for c in ids:
        f = chart == c
        s = np.sqrt(a3[f].sum() / max(a2[f].sum(), 1e-12)) * factor.get(int(c), 1.0)
        x = uvc[f].astype(np.float64) * s
        # smallest box over the angles
        pts = cv2.convexHull(x.reshape(-1, 2).astype(np.float32))[:, 0]
        best = min((np.ptp(pts @ np.array([np.cos(a), np.sin(a)])) * np.ptp(pts @ np.array([-np.sin(a), np.cos(a)])), a) for a in np.linspace(0, np.pi / 2, 46)[:-1])[1]
        R = np.array([[np.cos(best), -np.sin(best)], [np.sin(best), np.cos(best)]])
        P[c] = (f, x @ R)
    order = sorted(ids, key=lambda c: -np.prod(np.ptp(P[c][1].reshape(-1, 2), 0)))
    total = sum(a3[P[c][0]].sum() * factor.get(int(c), 1.0) ** 2 for c in ids)
    N = 2 * res

    GOAL = [lambda r, c: r + 0.02 * c, lambda r, c: c + 0.02 * r, lambda r, c: np.maximum(r, c) + 0.02 * (r + c), lambda r, c: r + c]

    def attempt(k, goal):
        occ = np.zeros((res, res), np.float32)
        place = {}
        Fo = None
        for c in order:
            x = P[c][1] * k * res
            best = None
            if Fo is None:
                Fo = rfft2(occ.astype(np.float64), (N, N))
            for r in range(4):
                a = r * np.pi / 2
                R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
                y = x @ R
                lo = y.reshape(-1, 2).min(0)
                y = y - lo + pad
                w, h = np.ceil(y.reshape(-1, 2).max(0)).astype(int) + pad
                if w > res or h > res:
                    continue
                m = np.zeros((h, w), np.uint8)
                cv2.fillPoly(m, list(np.round(y * 16).astype(np.int32)), 1, shift=4)
                m = cv2.dilate(m, np.ones((2 * pad + 1, 2 * pad + 1), np.uint8))
                cr = irfft2(Fo * np.conj(rfft2(m.astype(np.float64), (N, N))), (N, N))[:res - h + 1, :res - w + 1]
                ok = np.argwhere(cr < 0.5)
                if not len(ok):
                    continue
                e = goal(ok[:, 0] + h, ok[:, 1] + w)
                i = e.argmin()
                if best is None or e[i] < best[0]:
                    best = (e[i], ok[i], R, lo, m)
            if best is None:
                return None
            _, (py, px), R, lo, m = best
            occ[py:py + m.shape[0], px:px + m.shape[1]] += m
            np.minimum(occ, 1, out=occ)
            Fo = None
            place[c] = (R, lo, px, py)
        return place

    lo, hi, good = 0.45 / np.sqrt(total), 0.97 / np.sqrt(total), None
    for _ in range(tries):
        k = (lo + hi) / 2
        a = next((x for x in (attempt(k, g) for g in GOAL) if x), None)
        if a:
            lo, good = k, (k, a)
        else:
            hi = k
    if good is None:
        raise RuntimeError("packing failed")
    k, a = good
    out = np.empty_like(uvc)
    for c in ids:
        f, x = P[c]
        R, l, px, py = a[c]
        out[f] = ((x * k * res) @ R - l + pad + [px, py]) / res
    print(f"  packed {len(ids)} charts, filled {total * k * k:.2f}")
    return out.astype(np.float32)
