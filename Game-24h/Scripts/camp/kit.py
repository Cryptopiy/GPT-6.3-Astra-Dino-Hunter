"""Small modelling kit for the camp props (numpy). Metres, Z up, X forward, Y left, triangles CCW from outside. Output: .dmesh"""
import sys, math
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
import dmesh
OUT = ROOT / "Source_Assets" / "camp"
OUT.mkdir(parents=True, exist_ok=True)


# ---- noise -------------------------------------------------------------------------------------------------------
def _h(ix, iy, iz, seed):
    n = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + iz.astype(np.int64) * 2147483647 + seed * 1274126177) & 0xffffffff
    n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
    return ((n ^ (n >> 16)) & 0xffffff) / 0xffffff

def noise(p, freq=1.0, seed=0, octaves=1, gain=0.5):
    """value noise -1..1 at (n,3) points"""
    p = np.asarray(p, float); r = np.zeros(len(p)); a = 1.0; s = 0.0
    for o in range(octaves):
        q = p * freq * 2 ** o + 17.3 * o; i = np.floor(q).astype(int); f = q - i; f = f * f * f * (f * (f * 6 - 15) + 10)
        v = 0
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                    v = v + w * _h(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed + o)
        r += a * (v * 2 - 1); s += a; a *= gain
    return r / s

def worley(p, freq, seed=0):
    p = np.asarray(p, float) * freq; i = np.floor(p).astype(int); best = np.full(len(p), 9.0); sec = best.copy()
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                c = i + (dx, dy, dz)
                q = c + np.stack([_h(c[:, 0], c[:, 1], c[:, 2], seed + k) for k in range(3)], 1)
                d = np.linalg.norm(q - p, axis=1); m = d < best
                sec = np.where(m, best, np.minimum(sec, d)); best = np.where(m, d, best)
    return best, sec


# ---- mesh container ----------------------------------------------------------------------------------------------
class M:
    """verts already split at seams; UV0 texture coordinates, COL rgba (r = cavity/soot, g = random id, b = up/mask, a = free)"""
    def __init__(s, P, T, UV=None, COL=None, slot="Default", N=None):
        s.P = np.asarray(P, float).reshape(-1, 3); s.T = np.asarray(T, int).reshape(-1, 3)
        s.UV = np.zeros((len(s.P), 2)) if UV is None else np.asarray(UV, float)
        s.COL = np.ones((len(s.P), 4)) if COL is None else np.asarray(COL, float)
        s.slot = slot; s.N = N
    def copy(s): return M(s.P.copy(), s.T.copy(), s.UV.copy(), s.COL.copy(), s.slot, None if s.N is None else s.N.copy())
    def move(s, t): s.P = s.P + np.asarray(t, float); return s
    def scale(s, k): s.P = s.P * np.asarray(k, float); return s
    def rot(s, axis, deg, at=(0, 0, 0)):
        R = rotm(axis, deg); a = np.asarray(at, float); s.P = (s.P - a) @ R.T + a
        if s.N is not None: s.N = s.N @ R.T
        return s
    def flip(s): s.T = s.T[:, ::-1]; return s
    def col(s, ch, v): s.COL[:, ch] = v; return s
    def normals(s):
        if s.N is None: s.N = welded_normals(s.P, s.T)
        return s

def rotm(axis, deg):
    a = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}.get(axis, axis); a = np.asarray(a, float); a = a / np.linalg.norm(a)
    t = math.radians(deg); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K

def welded_normals(P, T, crease=None):
    """smooth normals over position-welded vertices (uv seams do not show)"""
    key = np.round(P, 6); _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.reshape(-1)
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); n = inv.max() + 1; N = np.zeros((n, 3))
    for i in range(3):
        for a in range(3): N[:, a] += np.bincount(inv[T[:, i]], weights=fn[:, a], minlength=n)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-20)
    return N[inv]

def hard(m, deg=40):
    """split normals at edges sharper than deg (by face groups): returns mesh with corner normals"""
    P, T = m.P, m.T; key = np.round(P, 6); _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.reshape(-1)
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); ar = np.linalg.norm(fn, axis=1, keepdims=True); un = fn / np.maximum(ar, 1e-20)
    order = np.argsort(inv[T].reshape(-1), kind="stable"); vi = inv[T].reshape(-1)[order]; tri = order // 3
    st = np.r_[0, np.flatnonzero(np.diff(vi)) + 1, len(vi)]; CN = np.zeros((len(T) * 3, 3)); c = math.cos(math.radians(deg))
    for a, b in zip(st[:-1], st[1:]):
        t = tri[a:b]; U = un[t]; W = (U @ U.T) > c; n = W @ fn[t]; CN[order[a:b]] = n / max(1e-20, 1) 
    CN /= np.maximum(np.linalg.norm(CN, axis=1, keepdims=True), 1e-20)
    p, t, uv, n, src = dmesh.split_by_corner(P, T, m.UV[T], CN.reshape(-1, 3, 3))
    r = M(P[src], t, uv, m.COL[src], m.slot, n.astype(float)); return r

def join(ms, slot=None):
    P, T, U, C, N, o = [], [], [], [], [], 0
    for m in ms:
        m.normals(); P.append(m.P); T.append(m.T + o); U.append(m.UV); C.append(m.COL); N.append(m.N); o += len(m.P)
    return M(np.concatenate(P), np.concatenate(T), np.concatenate(U), np.concatenate(C), slot or ms[0].slot, np.concatenate(N))

def save(name, parts, meta=None):
    slots = []; P, T, U, C, N, S, o = [], [], [], [], [], [], 0
    for m in parts:
        if m.slot not in slots: slots.append(m.slot)
        m.normals(); P.append(m.P); T.append(m.T + o); U.append(m.UV); C.append(m.COL); N.append(m.N); S.append(np.full(len(m.T), slots.index(m.slot))); o += len(m.P)
    T = np.concatenate(T); P = np.concatenate(P); area = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1); ok = area > 1e-14
    f = OUT / f"{name}.dmesh"
    dmesh.save(str(f), P, T[ok], N=np.concatenate(N), UV0=np.concatenate(U), COL=np.clip(np.concatenate(C), 0, 1), MAT=np.concatenate(S)[ok], materials=slots, meta=meta or {})
    print(f"{name}: {len(P)} verts {ok.sum()} tris size {np.round(P.max(0) - P.min(0), 3)} slots {slots}")


# ---- shapes ------------------------------------------------------------------------------------------------------
def grid(nu, nv, wrap_u=False):
    """triangles of a (nu, nv) vertex grid, index = u*nv+v"""
    u = np.arange(nu - 1); v = np.arange(nv - 1); a = (u[:, None] * nv + v[None]).reshape(-1)
    return np.concatenate([np.stack([a, a + nv, a + nv + 1], 1), np.stack([a, a + nv + 1, a + 1], 1)])

def surf(fn, nu, nv, uvscale=(1, 1), slot="Default", **k):
    u, v = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij"); u = u.reshape(-1); v = v.reshape(-1)
    return M(fn(u, v), grid(nu, nv), np.stack([u * uvscale[0], v * uvscale[1]], 1), slot=slot)

def lathe(prof, seg=64, slot="Default", uv=(1.0, 1.0), closed=False):
    """prof (r,z) polyline from bottom outside... orientation: outward when going upwards on the outside. uv in metres / uv[]"""
    p = np.asarray(prof, float); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    a = np.linspace(0, 2 * math.pi, seg + 1); R = max(p[:, 0].max(), 1e-6)
    P = np.stack([np.outer(np.cos(a), p[:, 0]), np.outer(np.sin(a), p[:, 0]), np.outer(np.ones(seg + 1), p[:, 1])], -1).reshape(-1, 3)
    UV = np.stack([np.repeat(a * R / uv[0], len(p)), np.tile(L / uv[1], seg + 1)], 1)
    return M(P, grid(seg + 1, len(p)), UV, slot=slot)

def smooth_prof(pts, n=8, r=None):
    """round the inner corners of a profile polyline: list of (r,z,round)"""
    out = []; q = [np.array(p[:2], float) for p in pts]
    for i, p in enumerate(pts):
        rr = p[2] if len(p) > 2 else 0
        if rr and 0 < i < len(pts) - 1:
            a = q[i - 1] - q[i]; b = q[i + 1] - q[i]; la, lb = np.linalg.norm(a), np.linalg.norm(b); rr = min(rr, la * .49, lb * .49)
            A = q[i] + a / la * rr; B = q[i] + b / lb * rr
            for t in np.linspace(0, 1, n): out.append((1 - t) ** 2 * A + 2 * t * (1 - t) * q[i] + t * t * B)
        else: out.append(q[i])
    return np.array(out)

def tube(path, r, seg=12, slot="Default", uv=(1.0, 1.0), cap=True, up=(0, 0, 1), twist=0.0):
    """r scalar or per point; path (n,3)"""
    c = np.asarray(path, float); n = len(c); r = np.broadcast_to(np.asarray(r, float), (n,)) if np.ndim(r) < 2 else r
    t = np.gradient(c, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True)
    u0 = np.asarray(up, float); s = np.cross(t[0], u0)
    if np.linalg.norm(s) < 1e-3: s = np.cross(t[0], (1, 0, 0))
    s /= np.linalg.norm(s); S = []
    for i in range(n):
        s = s - t[i] * (s @ t[i]); s /= np.linalg.norm(s); S.append(s)
    S = np.array(S); B = np.cross(t, S); a = np.linspace(0, 2 * math.pi, seg + 1); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
    ang = a[:, None] + twist * L[None]
    P = c[None] + (np.cos(ang)[..., None] * S[None] - np.sin(ang)[..., None] * B[None]) * r[None, :, None]
    UV = np.stack([np.repeat(a / (2 * math.pi) * 2 * math.pi * r.max() / uv[0], n), np.tile(L / uv[1], seg + 1)], 1)
    m = M(P.reshape(-1, 3), grid(seg + 1, n), UV, slot=slot)
    # orientation check
    f = m.P[m.T[0]]; nrm = np.cross(f[1] - f[0], f[2] - f[0])
    if nrm @ (f.mean(0) - c[0]) < 0: m.flip()
    if not cap: return m
    ms = [m.normals()]
    for e, d in ((0, -1), (n - 1, 1)):
        ring = P[:-1, e]; ctr = c[e] ; v = np.vstack([ctr, ring]); k = np.arange(1, seg + 1); T = np.stack([np.zeros(seg, int), k, np.roll(k, -1)], 1)
        nn = np.cross(v[T[0, 1]] - v[0], v[T[0, 2]] - v[0])
        if nn @ (t[e] * d) < 0: T = T[:, ::-1]
        q = v - ctr; ms.append(M(v, T, np.stack([q @ S[e], q @ B[e]], 1) / uv[0], slot=slot, N=np.tile(t[e] * d, (len(v), 1))))
    return join(ms, slot)

def block(size, step, r=0.004, slot="Default", uv=1.0, axis=0):
    """solid box (centred, bottom z=0) with rounded edges, all faces gridded with `step` metres; uv: along the grain (axis x) = u"""
    sx, sy, sz = size; ms = []
    def face(o, a, b, la, lb, ua, ub):
        na, nb = max(2, int(la / step) + 1), max(2, int(lb / step) + 1)
        # denser near the edges for the rounding
        def ax(l, n):
            t = np.linspace(0, l, n); e = np.array([0, .15, .35, .6, 1]) * min(r * 1.6, l * .4); return np.unique(np.r_[e, t[(t > e[-1] * 1.2) & (t < l - e[-1] * 1.2)], l - e])
        A, B = ax(la, na), ax(lb, nb); P = (np.asarray(o, float) + A[:, None, None] * np.asarray(a, float) + B[None, :, None] * np.asarray(b, float)).reshape(-1, 3)
        U = np.stack([(np.repeat(A, len(B)) + ua) / uv, (np.tile(B, len(A)) + ub) / uv], 1); ms.append(M(P, grid(len(A), len(B)), U, slot=slot))
    x, y = sx / 2, sy / 2
    face((-x, -y, sz), (1, 0, 0), (0, 1, 0), sx, sy, 0, 0)                 # top
    face((-x, y, 0), (1, 0, 0), (0, -1, 0), sx, sy, 0, sy + sz)            # bottom
    face((-x, -y, 0), (1, 0, 0), (0, 0, 1), sx, sz, 0, -sz)                # -y side
    face((-x, y, sz), (1, 0, 0), (0, 0, -1), sx, sz, 0, sy)                # +y side
    face((x, -y, 0), (0, 1, 0), (0, 0, 1), sy, sz, 0, 0)
    face((-x, y, 0), (0, -1, 0), (0, 0, 1), sy, sz, 0, 0)
    ends = [np.zeros(len(m.P)) for m in ms[:4]] + [np.ones(len(m.P)) for m in ms[4:]]
    P = np.concatenate([m.P for m in ms]); T = []; o = 0
    for m in ms: T.append(m.T + o); o += len(m.P)
    c = np.array([0, 0, sz / 2]); h = np.array([x, y, sz / 2]); q = P - c; core = np.clip(q, -(h - r), h - r); d = q - core; l = np.linalg.norm(d, axis=1, keepdims=True)
    P = c + core + np.where(l > 1e-9, d / np.maximum(l, 1e-9) * np.minimum(l, r), 0)
    m = M(P, np.concatenate(T), np.concatenate([k.UV for k in ms]), slot=slot); m.end = np.concatenate(ends); return m

def ico(sub=4):
    t = (1 + 5 ** .5) / 2
    V = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    V = np.array(V, float); V /= np.linalg.norm(V, axis=1, keepdims=True); F = np.array(F)
    for _ in range(sub):
        E = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1); u, inv = np.unique(E, axis=0, return_inverse=True); inv = inv.reshape(-1)
        mid = V[u[:, 0]] + V[u[:, 1]]; mid /= np.linalg.norm(mid, axis=1, keepdims=True); n = len(V); k = len(F); a, b, c = inv[:k] + n, inv[k:2 * k] + n, inv[2 * k:] + n
        F = np.concatenate([np.stack([F[:, 0], a, c], 1), np.stack([F[:, 1], b, a], 1), np.stack([F[:, 2], c, b], 1), np.stack([a, b, c], 1)]); V = np.concatenate([V, mid])
    return V, F

def line(a, b, n=40, wob=.0, seed=0):
    t = np.linspace(0, 1, n)[:, None]; p = np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t; k = np.stack([noise(p * 2.5 + 11 * i + seed, 1, seed + i) for i in range(3)], 1); return p + k * wob * np.sin(t * math.pi)
