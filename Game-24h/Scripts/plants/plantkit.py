"""Geometry kit: curves, leaves placed in space, stems, ambient occlusion, export.

Vertex data (all plants, read by Shaders/Plants.ush and M_Plant):
  COL.r bend weight 0 ground .. 1 top of the plant (already squared-ish), COL.g random per leaf/frond/blade, COL.b flutter 0..1 (leaf edge/tip), COL.a ambient occlusion
  UV0 atlas; as the material sees them: UV1 = leaf pivot x,y (m, Unreal axes), UV2 = leaf pivot z (m), leaf flag (1 = tissue that can fall, 0 = stem)
"""
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
import dmesh
OUT = ROOT / "Source_Assets/plants"
UP = np.array([0., 0., 1.])


def unit(v): v = np.asarray(v, float); return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
def rot(v, k, a):
    """rotate vectors v around unit axis k by angle a"""
    v = np.asarray(v, float); k = np.asarray(k, float); c, s = np.cos(a), np.sin(a)
    return v * c + np.cross(k, v) * s + k * (v @ k)[..., None] * (1 - c) if v.ndim > 1 else v * c + np.cross(k, v) * s + k * (k @ v) * (1 - c)
def direction(az, el): return np.array([np.cos(az) * np.cos(el), np.sin(az) * np.cos(el), np.sin(el)])
def perp(d, up=UP):
    """unit normal of d that looks as much up as possible"""
    n = up - d * (d @ up)
    if np.linalg.norm(n) < 1e-3: n = np.array([1., 0, 0]) - d * d[0]
    return unit(n)


class Curve:
    """polyline with frames: P points, T tangents, N upper normals, S side vectors, s arc length 0..1, L length"""
    def __init__(s, P, up=None):
        s.P = np.asarray(P, float); d = np.diff(s.P, axis=0); l = np.linalg.norm(d, axis=1); s.L = l.sum()
        s.s = np.concatenate([[0], np.cumsum(l)]) / s.L
        t = d / l[:, None]; s.T = unit(np.concatenate([t[:1], (t[:-1] + t[1:]) / 2, t[-1:]]))
        n = perp(s.T[0], UP if up is None else up); N = [n]
        for i in range(1, len(s.P)):
            n = unit(n - s.T[i] * (n @ s.T[i])); N.append(n)
        s.N = np.array(N); s.S = np.cross(s.N, s.T)      # S = left when looking along T with N up

    def at(s, t):
        t = np.asarray(t, float); f = lambda A: np.stack([np.interp(t, s.s, A[:, i]) for i in range(3)], -1)
        return f(s.P), unit(f(s.T)), unit(f(s.N)), unit(f(s.S))

    def shifted(s, d): s.P = s.P + d; return s


def arch(O, az, el, L, droop, n=12, power=1.4, sway=0.0, rng=None, tipcurl=0.0):
    """curve that leaves O at elevation el and bends down by `droop` radians in total (more towards the tip); sway = sideways bend"""
    t = (np.arange(n) + .5) / n; e = el - droop * t ** power - tipcurl * np.clip(t - .8, 0, 1) ** 1.5 * 10
    a = az + sway * (t - .2)
    if rng is not None: q = np.linspace(0, 1, 4); e = e + np.interp(t, q, rng.normal(size=4)) * .05; a = a + np.interp(t, q, rng.normal(size=4)) * .08
    d = np.stack([np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)], -1) * L / n
    return Curve(np.concatenate([[O], O + np.cumsum(d, 0)]), up=np.array([-np.cos(az) * np.sin(el), -np.sin(az) * np.sin(el), np.cos(el)]))


class Plant:
    def __init__(s, name, slots=("Leaf",)):
        s.name, s.slots = name, list(slots); s.A = []; s.nv = 0; s.stats = {}

    def add(s, P, T, uv, N=None, leaf=0.0, rnd=0.5, flutter=0.0, pivot=None, slot=0):
        n = len(P)
        if n == 0: return
        f = lambda v: np.broadcast_to(np.asarray(v, np.float32), (n,))
        pv = np.broadcast_to(np.asarray(P[0] if pivot is None else pivot, np.float32), (n, 3))
        s.A.append(dict(P=np.asarray(P, np.float32), T=np.asarray(T, np.int64) + s.nv, uv=np.asarray(uv, np.float32), N=np.asarray(N if N is not None else dmesh.smooth_normals(P, T), np.float32),
                        leaf=f(leaf), rnd=f(rnd), fl=f(flutter), pv=pv, M=np.full(len(T), slot)))
        s.nv += n

    def leaf(s, fl, O, d, nrm, L, rng, droop=.4, fold=.25, curl=0.0, twist=0.0, wave=.0, width=1.0, rnd=None, flutter=1.0, slot=0, power=1.0, leafflag=1.0, cup=0.0):
        """place a FlatLeaf: base O, direction d, upper side nrm, length L (m). droop = total downward bend (rad), fold = V angle (rad) of the halves
        (+ = edges up), width < 0 mirrors the leaf, curl = edges bending down (rad at the edge), twist (rad base..tip), wave = random undulation (fraction of L)"""
        a, b = fl.a * L, fl.b * L * width; d = unit(d); nrm = unit(nrm - d * (nrm @ d)); S = np.cross(nrm, d)
        z = np.zeros_like(a); ab = np.abs(b); hw = max(np.abs(fl.b).max() * L * abs(width), 1e-6)
        if fl.axes is None:
            z = np.sin(fold) * ab - np.sin(curl) * ab * ab / hw * .8; bb = b * np.cos(fold * .8)
        else:                       # palmate: every leaflet folded along its own axis and drooping outwards
            r = np.hypot(a, b); th = np.arctan2(b, a); ax = np.asarray(fl.axes)
            dd = np.angle(np.exp(1j * (th[:, None] - ax[None]))); k = np.abs(dd).argmin(1); q = dd[np.arange(len(a)), k]
            la, lb = r * np.cos(q), np.abs(r * np.sin(q)); dr = np.asarray(droop if np.ndim(droop) else [droop] * len(ax))[k] if np.ndim(droop) else droop
            z = np.sin(fold) * lb - dr * la * la / L * .55 + cup * la; bb = b
        if wave:
            ph = rng.uniform(0, 6.28, 4); z = z + wave * L * (np.sin(a / L * 7 + ph[0]) * .5 + np.sin(a / L * 13 + ph[1]) * .3 * b / hw + np.sin(b / hw * 2.6 + a / L * 4 + ph[2]) * .5) * np.clip(np.hypot(a, b) / L * 2, 0, 1)
        t = np.clip(a / L, 0, 1.2)
        if fl.axes is None and np.ndim(droop) == 0 and abs(droop) > 1e-3:
            K = 24; tt = np.linspace(0, 1.2, K); th = -droop * tt ** power; h = tt[1] - tt[0]
            x = np.concatenate([[0], np.cumsum(np.cos((th[1:] + th[:-1]) / 2) * h)]); y = np.concatenate([[0], np.cumsum(np.sin((th[1:] + th[:-1]) / 2) * h)])
            tx = np.interp(t, tt, x) * L + np.minimum(a, 0); ty = np.interp(t, tt, y) * L; thv = np.interp(t, tt, th)
        else: tx, ty, thv = a, np.zeros_like(a), np.zeros_like(a)
        D = np.cos(thv)[:, None] * d + np.sin(thv)[:, None] * nrm; M = -np.sin(thv)[:, None] * d + np.cos(thv)[:, None] * nrm
        tw = twist * t; c, sn = np.cos(tw)[:, None], np.sin(tw)[:, None]
        S2 = c * S + sn * M; M2 = -sn * S + c * M
        P = O + tx[:, None] * d + ty[:, None] * nrm + bb[:, None] * S2 + z[:, None] * M2
        f = flutter * np.clip(np.hypot(t, b / L), 0, 1)
        s.add(P, fl.T if width > 0 else fl.T[:, [0, 2, 1]], fl.uv, leaf=leafflag, rnd=rng.random() if rnd is None else rnd, flutter=f, pivot=O, slot=slot)
        return P

    def ribbon(s, cv, w, uvf, nw=2, fold=.3, rnd=.5, flutter=.6, slot=0, twist=0.0, roll=0.0, leafflag=1.0, seg=None):
        """blade along a Curve: w(t) half width in m, uvf(u,v) -> uv; nw = 2 (V fold, 3 vertices per row) or 1 (flat)"""
        t = np.linspace(0, 1, (seg or len(cv.P) - 1) + 1); P, T, N, S = cv.at(t); W = np.array([w(x) for x in t]) if callable(w) else np.asarray(w)
        ang = roll + twist * t; c, sn = np.cos(ang)[:, None], np.sin(ang)[:, None]; S2 = c * S + sn * N; N2 = -sn * S + c * N
        us = [-1, 0, 1] if nw == 2 else [-1, 1]; k = len(us); V = []; U = []
        for u in us:
            V.append(P + S2 * (u * W * np.cos(fold))[:, None] + N2 * (abs(u) * W * np.sin(fold))[:, None]); U.append(uvf((u + 1) / 2 * np.ones_like(t), t))
        V = np.stack(V, 1).reshape(-1, 3); U = np.stack(U, 1).reshape(-1, 2); n = len(t); T3 = []
        for i in range(n - 1):
            for j in range(k - 1):
                a, b, cc, d = i * k + j, i * k + j + 1, (i + 1) * k + j, (i + 1) * k + j + 1
                T3 += [[a, cc, d], [a, d, b]]
        T3 = np.array(T3)
        if W[-1] < 1e-5:            # pointed tip: collapse
            last = (n - 1) * k; T3 = np.where(T3 > last, last, T3); T3 = T3[(T3[:, 0] != T3[:, 1]) & (T3[:, 1] != T3[:, 2]) & (T3[:, 0] != T3[:, 2])]
            V = V[:last + 1]; U = U[:last + 1]; U[last] = uvf(np.array([.5]), np.array([1.]))[0]; t2 = np.repeat(t, k)[:last + 1]
        else: t2 = np.repeat(t, k)
        Nn = dmesh.smooth_normals(V, T3)
        s.add(V, T3, U, N=Nn, leaf=leafflag, rnd=rnd, flutter=flutter * t2 ** 1.5, pivot=cv.P[0], slot=slot)

    def tube(s, cv, r0, r1, uvf, sides=5, seg=None, rnd=.5, slot=0, cap=False, power=1.0, rings=None, leafflag=0.0, flutter=0.0, vrep=None, pivot=None):
        """round stem along a Curve; uvf(u 0..1, v) -> uv"""
        t = np.linspace(0, 1, (seg or len(cv.P) - 1) + 1) if rings is None else np.asarray(rings); P, T, N, S = cv.at(t)
        R = np.asarray([r0(x) for x in t]) if callable(r0) else r0 + (r1 - r0) * t ** power
        k = sides + 1; an = np.linspace(0, 2 * np.pi, k); V = []; U = []; M = []
        vr = cv.L / .5 if vrep is None else vrep
        for a in an:
            q = np.cos(a) * S + np.sin(a) * N; V.append(P + q * R[:, None]); M.append(q); U.append(uvf(np.full_like(t, 1 - abs(2 * a / (2 * np.pi) - 1)), t * vr))
        V = np.stack(V, 1).reshape(-1, 3); M = np.stack(M, 1).reshape(-1, 3); U = np.stack(U, 1).reshape(-1, 2); n = len(t); T3 = []
        for i in range(n - 1):
            for j in range(k - 1):
                a, b, c, d = i * k + j, i * k + j + 1, (i + 1) * k + j, (i + 1) * k + j + 1; T3 += [[a, b, d], [a, d, c]]
        s.add(V, np.array(T3), U, N=M, leaf=leafflag, rnd=rnd, flutter=flutter, pivot=cv.P[0] if pivot is None else pivot, slot=slot)

    # -------------------------------------------------------------
    def arrays(s):
        c = lambda k: np.concatenate([a[k] for a in s.A]); return {k: c(k) for k in ("P", "T", "uv", "N", "leaf", "rnd", "fl", "pv", "M")}

    def save(s, ao_strength=1.0, normal_up=0.0, bend_h=None, density=1.0, folder=OUT, ao_cell=None, ground_ao=.5, bend_power=1.5, normal_from=None):
        a = s.arrays(); P = a["P"]; H = max(P[:, 2].max(), .02)
        ao = 1 - ao_strength * (1 - occlusion(P, a["T"], ao_cell, density, ground_ao))
        hh = np.clip(P[:, 2] / (bend_h or H), 0, 1); rr = np.hypot(P[:, 0], P[:, 1]) / max(H, .3)
        bend = np.clip(hh ** bend_power + .15 * np.clip(rr, 0, 1), 0, 1) * np.clip(P[:, 2] / .02, 0, 1)
        N = a["N"]
        if normal_up: N = np.where((N[:, 2] < 0)[:, None], -N, N) * (1 - normal_up) + UP * normal_up; N = unit(N)
        COL = np.stack([bend, a["rnd"], a["fl"], np.clip(ao, 0, 1)], 1)
        f = Path(folder) / f"{s.name}.dmesh"
        dmesh.save(str(f), P, a["T"], N=N, UV0=a["uv"], UV1=np.stack([a["pv"][:, 0], 1 + a["pv"][:, 1]], 1), UV2=np.stack([a["pv"][:, 2], 1 - a["leaf"]], 1), COL=COL, MAT=a["M"], materials=s.slots)
        s.stats = dict(tris=len(a["T"]), verts=len(P), size=np.round(P.max(0) - P.min(0), 2).tolist())
        print(f"{s.name:26s} {s.stats['tris']:6d} tris {s.stats['verts']:6d} verts  size {s.stats['size']}  ao {ao.mean():.2f}", flush=True)
        return s


def occlusion(P, T, cell=None, density=1.0, ground=.5):
    """light reaching every vertex from the upper hemisphere through the leaves around it (voxel area density, 26 directions)"""
    lo, hi = P.min(0), P.max(0); ext = (hi - lo).max(); cell = cell or max(ext / 40, .004); n = np.ceil((hi - lo) / cell).astype(int) + 3
    A, B, C = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]; ar = np.linalg.norm(np.cross(B - A, C - A), axis=1) / 2
    ix = lambda X: np.clip(((X - lo) / cell + 1).astype(int), 0, n - 1)
    g = np.zeros(n, np.float32)
    for w in ((1/3, 1/3, 1/3), (.6, .2, .2), (.2, .6, .2), (.2, .2, .6)):
        i = ix(A * w[0] + B * w[1] + C * w[2]); np.add.at(g, (i[:, 0], i[:, 1], i[:, 2]), ar / 4)
    g = g / cell ** 3 * .5 * density       # extinction per metre
    D = []
    for az in np.linspace(0, 2 * np.pi, 8, endpoint=False): D += [(direction(az, .25), .6), (direction(az + .39, .8), 1.1)]
    D.append((UP, 1.0)); out = np.zeros(len(P)); W = 0
    for d, w in D:
        tau = np.zeros(len(P)); st = cell * 1.0
        for k in range(1, 26):
            q = P + d * st * (k + .4); j = ((q - lo) / cell + 1).astype(int); ok = ((j >= 0) & (j < n)).all(1)
            if not ok.any(): break
            tau[ok] += g[j[ok, 0], j[ok, 1], j[ok, 2]] * st
        out += w * np.exp(-tau); W += w
    ao = out / W
    return ao * (1 - ground * np.exp(-np.clip(P[:, 2], 0, None) / .06) * .6)
