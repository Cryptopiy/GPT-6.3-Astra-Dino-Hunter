"""Small exact modelling kit for the rifle (numpy, millimetres). Runs inside Blender's Python (needs mathutils' constrained Delaunay).
Everything is a list of patches; one patch = one uv chart: positions, triangles, uv in millimetres of surface.
Axes here: +X muzzle, +Y left, +Z up, bore axis = X axis. theta: angle in the YZ plane, 0 = left, 90 = up, 180 = right, 270 = down."""
import numpy as np
from math import pi, cos, sin, atan2, hypot

R = np.radians


class Model:
    def __init__(s):
        s.patches = []; s.ctx = dict(mat="metal", bone="rifle", part="x", smooth=48.0, dens=1.0, tag=0)

    def set(s, **k): s.ctx.update(k); return s

    def add(s, P, T, UV, **k):
        d = dict(s.ctx); d.update(k)
        P = np.asarray(P, float).reshape(-1, 3); T = np.asarray(T, int).reshape(-1, 3); UV = np.asarray(UV, float).reshape(-1, 2)
        a = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1)
        T = T[a > 1e-7]
        if len(T) == 0: return
        used = np.unique(T); m = -np.ones(len(P), int); m[used] = np.arange(len(used))
        if d.get('N') is not None: d['N'] = np.asarray(d['N'])[used]
        d.update(P=P[used], T=m[T], UV=UV[used]); s.patches.append(d)


# ---------- 2D curves ----------
def fillet(pts, rad, closed=False, seg=5, step=None):
    """polyline -> polyline with arcs of the given radii at the corners. rad: scalar or list."""
    pts = [np.asarray(p, float) for p in pts]; n = len(pts)
    rad = [rad] * n if np.isscalar(rad) else list(rad); out = []
    for i in range(n):
        p = pts[i]
        if not closed and i in (0, n - 1): out.append(p); continue
        a, b = pts[i - 1], pts[(i + 1) % n]; u, v = a - p, b - p; lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        r = rad[i]
        if r <= 0 or lu < 1e-9 or lv < 1e-9: out.append(p); continue
        u /= lu; v /= lv; c = np.clip(u @ v, -1, 1); ang = np.arccos(c)
        if ang > pi - 1e-3: out.append(p); continue
        t = min(r / np.tan(ang / 2), .499 * lu, .499 * lv); r = t * np.tan(ang / 2)
        w = u + v; w /= np.linalg.norm(w); ctr = p + w * (r / np.sin(ang / 2)); s0 = p + u * t - ctr; s1 = p + v * t - ctr
        a0 = atan2(s0[1], s0[0]); da = (atan2(s1[1], s1[0]) - a0 + pi) % (2 * pi) - pi
        k = max(2, int(np.ceil(abs(da) / (pi / 2) * seg)))
        if step: k = max(k, int(abs(da) * r / step))
        for j in range(k + 1):
            q = a0 + da * j / k; out.append(ctr + r * np.array([cos(q), sin(q)]))
    o = [out[0]]
    for q in out[1:]:
        if np.linalg.norm(q - o[-1]) > 1e-6: o.append(q)
    if closed and np.linalg.norm(o[0] - o[-1]) < 1e-6: o.pop()
    return np.array(o)


def circle(c, r, n=48, a0=0): a = R(a0) + np.arange(n) * 2 * pi / n; return np.stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a)], 1)


def area2(p): x, y = p[:, 0], p[:, 1]; return .5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)


def ccw(p): return p if area2(p) > 0 else p[::-1]


def spline(pts, n=None, step=None, closed=False):
    """centripetal Catmull-Rom through the points, resampled evenly."""
    p = np.asarray(pts, float); k = len(p)
    q = np.concatenate([p[-1:], p, p[:2]]) if closed else np.concatenate([2 * p[:1] - p[1:2], p, 2 * p[-1:] - p[-2:-1]])
    out = []
    for i in range(k if closed else k - 1):
        a, b, c, d = q[i:i + 4]; t = [0]
        for u, v in ((a, b), (b, c), (c, d)): t.append(t[-1] + max(np.linalg.norm(v - u), 1e-9) ** .5)
        x = np.linspace(t[1], t[2], 24, endpoint=False)[:, None]
        L = lambda A, B, ta, tb: A * (tb - x) / (tb - ta) + B * (x - ta) / (tb - ta)
        A1, A2, A3 = L(a, b, t[0], t[1]), L(b, c, t[1], t[2]), L(c, d, t[2], t[3])
        out.append(L(L(A1, A2, t[0], t[2]), L(A2, A3, t[1], t[3]), t[1], t[2]))
    out = np.concatenate(out + [p[:1] if closed else p[-1:]])
    out = resample(out, n, step)
    return out[:-1] if closed else out


def resample(p, n=None, step=None):
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    if n is None: n = max(2, int(round(d[-1] / step)) + 1)
    s = np.linspace(0, d[-1], n)
    return np.stack([np.interp(s, d, p[:, k]) for k in range(p.shape[1])], 1)


def offset(poly, d):
    """closed ccw polygon moved inwards by d (mitred)."""
    a = np.roll(poly, 1, 0); b = np.roll(poly, -1, 0)
    e0 = poly - a; e1 = b - poly
    e0 /= np.linalg.norm(e0, axis=1, keepdims=True); e1 /= np.linalg.norm(e1, axis=1, keepdims=True)
    n0 = np.stack([-e0[:, 1], e0[:, 0]], 1); n1 = np.stack([-e1[:, 1], e1[:, 0]], 1)
    m = n0 + n1; m /= np.linalg.norm(m, axis=1, keepdims=True)
    return poly + m * (d / np.maximum((m * n0).sum(1), .35))[:, None]


def inside(poly, q):
    x, y = q[:, 0], q[:, 1]; r = np.zeros(len(q), bool)
    a = poly; b = np.roll(poly, -1, 0)
    for (x0, y0), (x1, y1) in zip(a, b):
        c = (y0 > y) != (y1 > y)
        if c.any(): r[c] ^= x[c] < (x1 - x0) * (y[c] - y0) / (y1 - y0) + x0
    return r


def dist_poly(poly, q, closed=True):
    a = poly if closed else poly[:-1]; b = np.roll(poly, -1, 0) if closed else poly[1:]
    d = np.full(len(q), 1e9)
    for p0, p1 in zip(a, b):
        e = p1 - p0; t = np.clip(((q - p0) @ e) / max(e @ e, 1e-12), 0, 1); d = np.minimum(d, np.linalg.norm(q - p0 - t[:, None] * e, axis=1))
    return d


def cdt(loops, points=None, edges_extra=None, keep=None):
    """constrained Delaunay of closed loops + free points. loops[0] outer, the rest holes. Returns points, tris (ccw).
    edges_extra: list of open polylines. keep: function(centroids)->mask instead of the outer/hole rule."""
    from mathutils.geometry import delaunay_2d_cdt
    from mathutils import Vector
    V = []; E = []
    for l in loops:
        b = len(V); V += list(l); E += [(b + i, b + (i + 1) % len(l)) for i in range(len(l))]
    for l in edges_extra or []:
        b = len(V); V += list(l); E += [(b + i, b + i + 1) for i in range(len(l) - 1)]
    if points is not None: V += list(points)
    r = delaunay_2d_cdt([Vector((float(a), float(b))) for a, b in V], E, [], 0, 1e-6, True)
    P = np.array([(v.x, v.y) for v in r[0]]); T = np.array([f for f in r[2] if len(f) == 3])
    src = r[3]
    c = P[T].mean(1)
    if keep is not None: m = keep(c)
    else:
        m = inside(np.asarray(loops[0]), c)
        for h in loops[1:]: m &= ~inside(np.asarray(h), c)
    T = T[m]
    a = P[T]; s = (a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) - (a[:, 1, 1] - a[:, 0, 1]) * (a[:, 2, 0] - a[:, 0, 0])
    T[s < 0] = T[s < 0][:, ::-1]
    return P, T, src


# ---------- frames ----------
class Frame:
    def __init__(s, o=(0, 0, 0), x=(1, 0, 0), z=(0, 0, 1)):
        s.o = np.asarray(o, float); x = np.asarray(x, float); s.x = x / np.linalg.norm(x); z = np.asarray(z, float); y = np.cross(z, s.x); s.y = y / np.linalg.norm(y); s.z = np.cross(s.x, s.y)

    def __call__(s, a, b, c): return s.o + np.multiply.outer(np.asarray(a, float), s.x) + np.multiply.outer(np.asarray(b, float), s.y) + np.multiply.outer(np.asarray(c, float), s.z)


XF = Frame()


def grid_tris(n, m, flip=False, close=False):
    """vertices n rows x m columns"""
    i, j = np.meshgrid(np.arange(n - 1), np.arange(m if close else m - 1), indexing="ij"); i = i.ravel(); j = j.ravel(); k = (j + 1) % m
    a, b, c, d = i * m + j, (i + 1) * m + j, (i + 1) * m + k, i * m + k
    T = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
    return T[:, ::-1] if flip else T


def grid(M, P, flip=False, uv=None, **k):
    """P (n,m,3) patch; uv from mean lengths."""
    n, m = P.shape[:2]
    if uv is None:
        u = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=2).max(1))]
        lv = np.linalg.norm(np.diff(P, axis=1), axis=2); v = np.r_[0, np.cumsum(lv.max(0))]
        uv = np.stack(np.meshgrid(u, v, indexing="ij"), 2)
        if v[-1] > 260:      # long strips become several charts
            c = np.unique(np.searchsorted(v, np.linspace(0, v[-1], int(v[-1] / 200) + 2)).clip(0, m - 1))
            for a, b in zip(c[:-1], c[1:]): grid(M, P[:, a:b + 1], flip, uv[:, a:b + 1], **k)
            return
    M.add(P.reshape(-1, 3), grid_tris(n, m, flip), uv.reshape(-1, 2), **k)


def revolve(M, prof, frame=XF, seg=64, a0=270., a1=None, rmod=None, split=True, flip=False, **k):
    """profile [(x,r)] turned about the frame's x axis. Outside is on the left when walking +x with r>0 (use flip for bores).
    Steep pieces (faces) and gentle pieces (sides) become separate uv charts."""
    prof = np.asarray(prof, float); full = a1 is None; a1 = a0 + 360 if full else a1
    th = R(np.linspace(a0, a1, seg + 1))
    d = np.diff(prof, axis=0); steep = np.abs(d[:, 1]) > 1.8 * np.abs(d[:, 0]); L = np.hypot(d[:, 0], d[:, 1])
    runs = []; s = 0
    if split:
        for i in range(1, len(d) + 1):
            if i == len(d) or steep[i] != steep[s]: runs.append([s, i, bool(steep[s])]); s = i
        ch = True   # merge tiny runs (bevels) into their neighbour
        while ch and len(runs) > 1:
            ch = False
            for q, (a, b, st) in enumerate(runs):
                if L[a:b].sum() < 1.2:
                    j = q - 1 if q > 0 else q + 1
                    lo, hi = min(q, j), max(q, j); runs[lo] = [runs[lo][0], runs[hi][1], runs[j][2]]; runs.pop(hi); ch = True; break
    else: runs = [[0, len(d), False]]
    for a, b, st in runs:
        p = prof[a:b + 1]; n = len(p); rr = p[:, 1][:, None] * np.ones((1, seg + 1))
        if rmod is not None: rr = rmod(p[:, 0][:, None] * np.ones((1, seg + 1)), rr, th[None, :] * np.ones((n, 1)))
        P = frame(p[:, 0][:, None] * np.ones((1, seg + 1)), rr * np.cos(th), rr * np.sin(th))
        sl = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
        if st:   # disc chart
            r0 = p[0, 1] if p[0, 1] < p[-1, 1] else p[-1, 1]; q = r0 + (sl if p[0, 1] <= p[-1, 1] else sl[-1] - sl)
            uv = np.stack([q[:, None] * np.cos(th), q[:, None] * np.sin(th)], 2)
        else: uv = np.stack(np.broadcast_arrays(sl[:, None], (th - th[0])[None, :] * max(p[:, 1].mean(), .3)), 2)
        M.add(P.reshape(-1, 3), grid_tris(n, seg + 1, not flip), uv.reshape(-1, 2), **k)


def tube_loops(M, loops, closed=True, flip=False, **k):
    """loft through loops of equal point count, each (m,3)."""
    P = np.stack(loops); 
    if closed: P = np.concatenate([P, P[:, :1]], 1)
    grid(M, P, flip, **k)


def extrude(M, poly, d0, d1, bevel=.5, fmap=None, holes=(), bevel0=None, bevel1=None, nb=3, hole_bevel=None, caps=(True, True), interior=None, walls=True, side_step=None, **k):
    """closed outline (u,v) extruded along w from d0 to d1 with rounded edges. fmap(u,v,w)->xyz must be right handed (u x v = w)."""
    f = fmap or (lambda u, v, w: XF(u, v, w)); poly = ccw(np.asarray(poly, float)); holes = [ccw(np.asarray(h, float)) for h in holes]
    b0 = bevel if bevel0 is None else bevel0; b1 = bevel if bevel1 is None else bevel1; hb = min(b0, b1) if hole_bevel is None else hole_bevel
    def wall(p, inner, ba, bb):
        n = len(p); ins, w = [], []
        q = np.linspace(0, pi / 2, nb + 1)
        if ba > 0:
            for t in q[:-1]: ins.append(ba * (1 - sin(t))); w.append(d0 + ba * (1 - cos(t)))
        ins.append(0); w.append(d0 + ba)
        k2 = 0 if not side_step else int((d1 - d0 - ba - bb) / side_step)
        for j in range(1, k2 + 1): ins.append(0); w.append(d0 + ba + (d1 - d0 - ba - bb) * j / (k2 + 1))
        if d1 - bb > d0 + ba + 1e-9: ins.append(0); w.append(d1 - bb)
        if bb > 0:
            for t in q[::-1][1:]: ins.append(bb * (1 - sin(t))); w.append(d1 - bb * (1 - cos(t)))
        L = [offset(p, (-i if inner else i)) if i > 0 else p for i in ins]
        pc = np.concatenate([p, p[:1]]); per = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pc, axis=0), axis=1))]
        sl = np.r_[0, np.cumsum(np.hypot(np.diff(ins), np.diff(w)))]
        Q = np.stack([np.concatenate([f(l[:, 0], l[:, 1], np.full(n, ww)), f(l[:1, 0], l[:1, 1], np.full(1, ww))]) for l, ww in zip(L, w)])
        uv = np.stack(np.meshgrid(sl, per, indexing="ij"), 2)
        if walls: M.add(Q.reshape(-1, 3), grid_tris(len(L), n + 1, not inner), uv.reshape(-1, 2), **k)
        return L[0], L[-1]
    lo, hi = wall(poly, False, b0, b1); hl = [wall(h, True, min(hb, b0) if b0 else 0, min(hb, b1) if b1 else 0) for h in holes]
    for c, (o, hs, w, fl) in enumerate(((lo, [h[0] for h in hl], d0, True), (hi, [h[1] for h in hl], d1, False))):
        if not caps[c]: continue
        P, T, _ = cdt([o] + hs, interior)
        M.add(f(P[:, 0], P[:, 1], np.full(len(P), w)), T[:, ::-1] if fl else T, P * ([-1, 1] if fl else [1, 1]), **k)


def sweep(M, path, radii, seg=20, up=(0, 0, 1), squash=None, cap=(True, True), **k):
    """round bar along a 3D path. radii: per point r or (ra, rb)."""
    path = np.asarray(path, float); t = np.gradient(path, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True); a = np.arange(seg + 1) * 2 * pi / seg
    b = np.cross(np.asarray(up, float), t[0]); b /= np.linalg.norm(b); Q = []
    for i in range(len(path)):
        b = b - t[i] * (b @ t[i]); b /= np.linalg.norm(b); c = np.cross(t[i], b); r = radii[i]; ra, rb = (r, r) if np.isscalar(r) else r
        Q.append(path[i] + ra * np.cos(a)[:, None] * b + rb * np.sin(a)[:, None] * c)
    Q = np.stack(Q); grid(M, Q, True, **k)
    for e, fl in ((0, False), (-1, True)):
        if cap[0 if e == 0 else 1]:
            L = Q[e][:-1]; c = L.mean(0); P = np.concatenate([L, c[None]]); n = len(L); T = [(i, (i + 1) % n, n) for i in range(n)]
            r = np.linalg.norm(L[0] - c); uv = np.concatenate([np.stack([r * np.cos(a[:-1]), r * np.sin(a[:-1])], 1), [[0, 0]]])
            M.add(P, np.array(T)[:, ::-1] if not fl else T, uv, **k)
