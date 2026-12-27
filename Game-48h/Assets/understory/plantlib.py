"""Mesh building for small plants. Unreal space: centimetres, Z up, the plant stands on Z = 0.

Vertex data read by Shaders/DinoPlant.ush
  UV0  atlas
  UV1  x: height along the stem 0..1 (bending weight), y: flexibility of the plant part 0..1 (1 = 30 cm at the tip in strong wind)
  UV2  x: random of the frond or branch (wind phase, hue), +2 for parts that are dead all year; y: distance to the pivot of the leaf in cm (negative: a flower)
  UV3  octahedral direction from the leaf pivot to the vertex, in mesh space
  RGB  R: ambient occlusion inside the plant, G: 1 leaf (takes the season) .. 0 wood, B: random of the leaf
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "Tools"))
import dmesh  # noqa: E402

UP = np.array([0.0, 0, 1])


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(1e-9, np.linalg.norm(v, axis=-1, keepdims=True))


def rot(v, axis, a):
    """Rotates vectors v around a unit axis by angle a."""
    v, k = np.asarray(v, float), unit(axis)
    c, s = np.cos(a), np.sin(a)
    if np.ndim(a):
        c, s = np.asarray(c)[..., None], np.asarray(s)[..., None]
    return v * c + np.cross(k, v) * s + k * (v @ k)[..., None] * (1 - c) if v.ndim > 1 else v * c + np.cross(k, v) * s + k * np.dot(k, v) * (1 - c)


def azel(az, el):
    return np.array([math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)])


def octa(d):
    d = np.asarray(d, float)
    d = d / np.maximum(1e-9, np.abs(d).sum(-1, keepdims=True))
    xy = d[:, :2].copy()
    neg = d[:, 2] < 0
    sg = np.where(xy >= 0, 1.0, -1.0)
    xy[neg] = ((1 - np.abs(d[:, [1, 0]])) * sg)[neg]
    return xy * 0.5 + 0.5


class Curve:
    """Smooth centre line with a frame: point, tangent, normal (up side) for s in 0..1."""

    def __init__(self, pts, normal=None):
        self.p = np.asarray(pts, float)
        d = np.linalg.norm(np.diff(self.p, axis=0), axis=1)
        self.s = np.concatenate([[0], np.cumsum(d)])
        self.length = self.s[-1]
        self.s /= max(1e-9, self.length)
        self.t = unit(np.gradient(self.p, self.s, axis=0))
        n = np.array(normal if normal is not None else UP, float)
        N = []
        for t in self.t:
            n = n - t * np.dot(n, t)
            if np.linalg.norm(n) < 1e-4:
                n = np.cross(t, [1.0, 0.3, 0])
            n = unit(n)
            N.append(n)
        self.n = np.array(N)

    def at(self, s):
        s = np.clip(s, 0, 1)
        f = lambda A: np.stack([np.interp(s, self.s, A[:, i]) for i in range(3)], -1)
        return f(self.p), unit(f(self.t)), unit(f(self.n))


def arc(origin, az, el0, length, sag, n=14, power=1.3, wob=0.0, rng=None, side=0.0):
    """Stem that starts with elevation el0 and loses `sag` radians on its way; side: sideways turn in radians."""
    s = np.linspace(0, 1, n)
    el = el0 - sag * s ** power
    a = az + side * s ** 1.2
    if rng is not None and wob:
        k = rng.normal(0, wob, (2, 4))
        for i in range(4):
            el = el + k[0, i] * np.sin((i + 1) * 2.4 * s + i) * s
            a = a + k[1, i] * np.sin((i + 1) * 2.1 * s + 2 * i) * s
    d = np.stack([np.cos(a) * np.cos(el), np.sin(a) * np.cos(el), np.sin(el)], -1)
    st = length / (n - 1)
    p = np.concatenate([[[0, 0, 0]], np.cumsum((d[1:] + d[:-1]) / 2 * st, axis=0)]) + np.asarray(origin, float)
    # the frond faces up and outwards: its normal starts as the vertical direction seen from the stem
    nrm = np.array([-math.cos(az) * math.sin(el0), -math.sin(az) * math.sin(el0), math.cos(el0)])
    return Curve(p, nrm)


class Plant:
    def __init__(self, name, seed=0):
        self.name = name
        self.rng = np.random.default_rng(seed)
        self.parts = []
        self.n = 0
        self.tall = 1.0

    def add(self, P, T, uv, h, flex, rnd, leaf, leafrnd, pivot=None, flower=False, N=None, twosided=True):
        """T counter-clockwise seen from the normal side (right-handed cross product gives the normal)."""
        P = np.asarray(P, float)
        T = np.asarray(T, int)
        m = len(P)
        if N is None:
            fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
            N = np.zeros_like(P)
            for k in range(3):
                np.add.at(N, T[:, k], fn)
            N = unit(N)
        piv = np.zeros_like(P) if pivot is None else P - np.asarray(pivot, float)
        d = np.linalg.norm(piv, axis=1)
        if flower:
            d = np.maximum(d, .02)         # the sign marks petals
        if np.max(leaf) > 1.5:               # dead all year: marked by random + 2
            leaf, rnd = 1.0, rnd + 2.0
        full = lambda v: np.broadcast_to(np.asarray(v, float), (m,)).copy()
        self.parts.append(dict(P=P, T=T, N=N, uv=uv, u1=np.stack([full(h), full(flex)], -1),
                               u2=np.stack([full(rnd), d * (-1 if flower else 1)], -1), u3=octa(np.where(d[:, None] > 1e-6, piv, UP)),
                               leaf=full(leaf), lr=full(leafrnd), dark=1.0))
        self.n += len(T)

    # ---- leaves from cut-outs
    def leaf(self, piece, O, d, n, L, cut=(6, 4, 0), wide=1.0, curl=0.0, power=1.0, fold=0.0, twist=0.0, wave=0.0, side=0.0, h=1.0, flex=0.5, rnd=0.5,
             season=1.0, flower=False, mirror=False, base=0.0, pivot=None, leafrnd=None, cup=0.0, mesh=None, center=None, hgrow=0.0, wavek=2.0):
        """One flat piece as a bent leaf. O attachment, d direction, n upper side, L length in cm (whole piece height).
        curl: radians of bend over the length (positive: tip falls), fold: V fold along the midrib in radians, side: sideways sickle bend."""
        V, T = mesh if mesh is not None else piece.cut(*cut)
        H = piece.h
        cx = piece.midline(9)[0, 0] if center is None else center
        s = np.clip(V[:, 1] / H - base, 0, 1)
        x = (V[:, 0] - cx) / H * L * wide * (-1 if mirror else 1)
        T = T[:, ::-1] if mirror else T
        d = unit(d)
        n = unit(np.asarray(n, float) - d * np.dot(n, d))
        b = np.cross(d, n)
        g = np.linspace(0, 1, 33)
        phi = -curl * g ** power
        cxs = np.concatenate([[0], np.cumsum((np.cos(phi[1:]) + np.cos(phi[:-1])) / 2)]) / 32 * L
        czs = np.concatenate([[0], np.cumsum((np.sin(phi[1:]) + np.sin(phi[:-1])) / 2)]) / 32 * L
        a = -curl * s ** power
        X, Z = np.interp(s, g, cxs), np.interp(s, g, czs)
        tw = twist * s
        xx = x + side * L * s ** 2
        zz = np.abs(x) * math.tan(fold) + cup * (x * x) / max(L, 1e-3)
        if wave:
            ph = self.rng.uniform(0, 6.28)
            zz = zz + wave * np.abs(x) * np.sin(s * 6.28 * wavek + ph + np.sign(x) * 0.8)
        lx = xx * np.cos(tw) - zz * np.sin(tw)
        lz = xx * np.sin(tw) + zz * np.cos(tw)
        Nn = np.outer(-np.sin(a), d) + np.outer(np.cos(a), n)
        P = np.asarray(O, float) + np.outer(X, d) + np.outer(Z, n) + np.outer(lx, b) + Nn * lz[:, None]
        hh = np.clip(h + hgrow * s, 0, 1.2)
        self.add(P, T, piece.uv(V), hh, flex, rnd, season, self.rng.random() if leafrnd is None else leafrnd, O if pivot is None else pivot, flower)

    def tube(self, curve, r0, r1, piece, sides=5, segs=None, h0=0.0, h1=1.0, flex=0.5, rnd=0.5, season=0.0, taper=1.0, vlen=None, hpow=1.0, close=True):
        """Stem. Texture runs along the piece."""
        k = segs or max(2, len(curve.p) - 1)
        s = np.linspace(0, 1, k + 1)
        p, t, n = curve.at(s)
        b = np.cross(t, n)
        r = r0 + (r1 - r0) * s ** taper
        a = np.linspace(0, 2 * np.pi, sides + 1)
        ca, sa = np.cos(a), np.sin(a)
        D = n[:, None] * ca[None, :, None] + b[:, None] * sa[None, :, None]
        P = p[:, None] + D * r[:, None, None]
        # stay inside of the outline of the piece: u over the middle 70 percent, v repeats by mirroring
        L = vlen or curve.length
        v = s * L / max(1e-3, piece.length_cm)
        v = 1 - np.abs((v % 2) - 1)
        v = 0.03 + 0.94 * v
        cx = np.interp(v, np.linspace(0.03, 0.97, 9), piece.midline(9)[:, 0])
        w = piece.w * 0.33
        u = np.abs(np.linspace(-1, 1, sides + 1))
        X = cx[:, None] + (u[None] * 2 - 1) * w
        V = np.stack([X, np.broadcast_to((v * (piece.h - 1))[:, None], X.shape)], -1).reshape(-1, 2)
        i = np.arange(k)[:, None] * (sides + 1) + np.arange(sides)[None]
        i = i.ravel()
        q = sides + 1
        T = np.concatenate([np.stack([i, i + 1, i + q], -1), np.stack([i + 1, i + q + 1, i + q], -1)])
        # orientation outward
        PP = P.reshape(-1, 3)
        f = np.cross(PP[T[0, 1]] - PP[T[0, 0]], PP[T[0, 2]] - PP[T[0, 0]])
        if np.dot(f, D.reshape(-1, 3)[T[0, 0]]) < 0:
            T = T[:, ::-1]
        hh = np.repeat(h0 + (h1 - h0) * s ** hpow, sides + 1)
        self.add(PP, T, piece.uv(V), hh, flex, rnd, season, self.rng.random(), None, N=D.reshape(-1, 3))

    def blade(self, piece, curve, width, segs=5, fold=0.0, h0=0.0, h1=1.0, flex=1.0, rnd=0.5, season=1.0, twist=0.0, s0=0.0, taper=None, hpow=1.0, flower=False):
        """Grass blade along a curve, texture and outline from a scanned blade."""
        s = np.linspace(0, 1, segs + 1) ** 0.9
        p, t, n = curve.at(s)
        b = np.cross(t, n)
        if twist:
            a = twist * s
            b, n = b * np.cos(a)[:, None] + n * np.sin(a)[:, None], n * np.cos(a)[:, None] - b * np.sin(a)[:, None]
        v = s0 + (1 - s0) * np.clip(s, 0, 0.995)
        rows = np.clip((piece.h - 1 - v * (piece.h - 1)).astype(int), 0, piece.h - 1)
        lo, hi = piece_extent(piece)
        x0, x1 = lo[rows], hi[rows]
        w = (np.sqrt(np.clip(1 - (2 * np.clip(s - 0.25, 0, 1) / 1.5) ** 2, 0, 1)) * (0.55 + 0.45 * np.clip(s * 4, 0, 1)) if taper is None else taper(s)) * width / 2
        w[-1] = min(w[-1], width * 0.03)
        cols = [-1.0, 0.0, 1.0] if fold else [-1.0, 1.0]
        P, V = [], []
        for c in cols:
            P.append(p + b * (w * c * math.cos(fold))[:, None] + n * (w * abs(c) * math.sin(fold))[:, None])
            V.append(np.stack([(x0 + x1) / 2 + (x1 - x0) * 0.46 * c, v * (piece.h - 1)], -1))
        k = len(cols)
        P, V = np.stack(P, 1).reshape(-1, 3), np.stack(V, 1).reshape(-1, 2)
        T = []
        for i in range(segs):
            for c in range(k - 1):
                q = i * k + c
                T += [[q, q + 1, q + k], [q + 1, q + k + 1, q + k]]
        T = np.array(T)
        f = np.cross(P[T[0, 1]] - P[T[0, 0]], P[T[0, 2]] - P[T[0, 0]])
        if np.dot(f, n[0]) < 0:
            T = T[:, ::-1]
        hh = np.repeat(h0 + (h1 - h0) * s ** hpow, k)
        self.add(P, T, piece.uv(V), hh, flex, rnd, season, self.rng.random(), None, flower)

    # ---- finish
    def merged(self):
        out, off = {}, 0
        T = []
        for q in self.parts:
            T.append(q["T"] + off)
            off += len(q["P"])
        for k in ("P", "N", "uv", "u1", "u2", "u3", "leaf", "lr"):
            out[k] = np.concatenate([q[k] for q in self.parts])
        out["T"] = np.concatenate(T)
        out["dark"] = np.concatenate([np.full(len(q["P"]), q["dark"]) for q in self.parts])
        return out

    def finish(self, path, soft=0.35, center=None, ao_cell=None, ao_gain=1.0, ao_floor=0.12, ground=True, sink=0.0):
        """soft: share of the round plant normal in every leaf normal. Returns statistics."""
        m = self.merged()
        P, N, T = m["P"], m["N"], m["T"]
        P[:, 2] -= sink
        lo, hi = P.min(0), P.max(0)
        c = np.array(center if center is not None else [0, 0, (hi[2]) * 0.15])
        R = unit((P - c) / np.maximum(1.0, np.array([hi[0] - lo[0], hi[1] - lo[1], 1.2 * hi[2]])))
        R = unit(R + UP * 0.35)
        leaf = m["leaf"][:, None]
        s = np.sign((R * N).sum(1, keepdims=True))
        s[s == 0] = 1
        # bend toward the plant normal but never over the edge of the leaf: the back side keeps its own light
        k = soft * np.clip(leaf, 0, 1)
        N2 = unit(N * (1 - k) + R * s * k)
        ao = self.occlusion(P, T, N, ao_cell or max(1.5, float((hi - lo).max()) / 28), ground)
        ao = np.clip(ao_floor + (1 - ao_floor) * ao ** ao_gain, 0, 1) * m["dark"]
        col = np.stack([ao, np.clip(m["leaf"], 0, 1), m["lr"], np.ones(len(P))], -1)
        dmesh.save(path, pos=P, nrm=N2, uv0=m["uv"], uv1=m["u1"], uv2=m["u2"], uv3=m["u3"], col=(col * 255 + 0.5).astype(np.uint8), tri=T[:, ::-1], slots=["plant"])
        r = dict(tris=int(len(T)), width_cm=round(float(max(hi[0] - lo[0], hi[1] - lo[1])), 1), height_cm=round(float(hi[2]), 1))
        print(f"{self.name}: {r}")
        return r

    @staticmethod
    def occlusion(P, T, N, cell, ground):
        lo = P.min(0) - 2 * cell
        dim = np.ceil((P.max(0) - lo) / cell).astype(int) + 3
        A = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1) / 2
        g = np.zeros(dim)
        w = np.array([[1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4]], float)
        w /= w.sum(1, keepdims=True)
        for q in w:
            ci = ((np.einsum("k,tkj->tj", q, P[T]) - lo) / cell).astype(int)
            np.add.at(g, tuple(ci.T), A / 4)
        g /= cell ** 3
        dirs = [azel(a, e) for e, k in ((0.25, 5), (0.75, 5), (1.25, 3)) for a in np.arange(k) * 2 * np.pi / k + e]
        ws = np.array([math.sin(math.asin(d[2])) + 0.25 for d in dirs])
        out = np.zeros(len(P))
        for d, wt in zip(dirs, ws):
            tau = np.zeros(len(P))
            for i in range(1, 15):
                q = ((P + d * cell * (i + 0.2) - lo) / cell).astype(int)
                ok = ((q >= 0) & (q < dim)).all(1)
                tau[ok] += g[tuple(q[ok].T)] * cell * 0.5
            out += wt * np.exp(-tau)
        return out / ws.sum()


_ext = {}


def piece_extent(p):
    """Left and right edge of the piece per picture row."""
    if p.name not in _ext:
        from scipy import ndimage as ndi
        m = p.mask
        any_ = m.any(1)
        lo = np.where(any_, m.argmax(1), np.nan)
        hi = np.where(any_, m.shape[1] - 1 - m[:, ::-1].argmax(1), np.nan)
        r = np.arange(len(lo))
        for a in (lo, hi):
            ok = ~np.isnan(a)
            a[:] = np.interp(r, r[ok], a[ok])
        _ext[p.name] = (ndi.gaussian_filter1d(lo, 6), ndi.gaussian_filter1d(hi, 6))
    return _ext[p.name]
