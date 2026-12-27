"""Helpers of the reserve planter: maps, noise, spacing, orientation. numpy + scipy only.
World axes in files = Unreal axes in metres: X north, Y east, Z up, yaw 0 = north, 90 = east (left handed, as in Unreal)."""
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

HALF = 1512.0


class Map:
    """a square raster [ix, iy] over the playable square, bilinear lookup in metres"""
    def __init__(s, a, half=HALF):
        s.a = np.asarray(a, np.float32); s.n = s.a.shape[0]; s.half = half; s.step = 2 * half / (s.n - 1)

    def __call__(s, p):
        p = np.asarray(p, np.float64); u = (p[..., 0] + s.half) / s.step; v = (p[..., 1] + s.half) / s.step
        u = np.clip(u, 0, s.n - 1.001); v = np.clip(v, 0, s.n - 1.001); i = u.astype(np.int64); j = v.astype(np.int64); fu = u - i; fv = v - j; a = s.a
        return (a[i, j] * (1 - fu) + a[i + 1, j] * fu) * (1 - fv) + (a[i, j + 1] * (1 - fu) + a[i + 1, j + 1] * fu) * fv


def noise(p, scale, seed, octaves=1):
    """smooth gradient-free value noise at points, about -1..1 (unit variance scaled by 0.5)"""
    p = np.asarray(p, np.float64)[..., :2]; out = 0; amp = 1; tot = 0
    for o in range(octaves):
        q = p / (scale / 2 ** o) + 4096.37 * (o + 1); i = np.floor(q).astype(np.int64); f = q - i; f = f * f * f * (f * (f * 6 - 15) + 10)
        def h(a, b):
            v = (a * 374761393 + b * 668265263 + (seed + 77 * o) * 1274126177) & 0xFFFFFFFF
            v = ((v ^ (v >> 13)) * 1274126177) & 0xFFFFFFFF; v = v ^ (v >> 16)
            return (v & 0xFFFFFF) / 0xFFFFFF * 2 - 1
        a, b = i[..., 0], i[..., 1]; fx, fy = f[..., 0], f[..., 1]
        out = out + amp * ((h(a, b) * (1 - fx) + h(a + 1, b) * fx) * (1 - fy) + (h(a, b + 1) * (1 - fx) + h(a + 1, b + 1) * fx) * fy); tot += amp ** 2; amp *= 0.5
    return out / np.sqrt(tot)


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def candidates(rng, spacing_map, per=2.2, tile=24.0, half=HALF):
    """random points, about `per` candidates per spacing^2 (spacing_map: Map of wanted mean distance, inf = none)"""
    n = int(2 * half / tile); c = (np.arange(n) + .5) * tile - half; X, Y = np.meshgrid(c, c, indexing="ij"); q = np.stack([X.ravel(), Y.ravel()], 1)
    # densest corner of each tile decides, the rest is thinned
    k = 5; o = (np.arange(k) / (k - 1) - .5) * tile; dens = np.zeros(len(q))
    for a in o:
        for b in o:
            s = spacing_map(q + [a, b]); dens = np.maximum(dens, np.where(np.isfinite(s) & (s < 900), 1 / np.maximum(s, .3) ** 2, 0))
    m = rng.poisson(dens * per * tile * tile); idx = np.repeat(np.arange(len(q)), m)
    p = q[idx] + (rng.random((len(idx), 2)) - .5) * tile
    s = spacing_map(p); keep = (s < 900) & (rng.random(len(p)) < (1 / np.maximum(s, .3) ** 2) / dens[idx]); return p[keep], s[keep]


def thin(p, r, prio, rounds=60):
    """dart throwing: keep points so that no two kept ones are closer than the mean of their radii; smaller prio wins"""
    n = len(p)
    if n == 0: return np.zeros(0, bool)
    keep = np.zeros(n, bool); alive = np.ones(n, bool); r = np.minimum(r, np.quantile(r, .995) * 1.1); rm = float(r.max()); out = []
    o = np.argsort(p[:, 0]); x = p[o, 0]; w = max(128.0, 4 * rm)                                    # strips of the map, so that memory stays small
    for x0 in np.arange(x[0], x[-1] + 1e-6, w):
        i0, i1, i2 = np.searchsorted(x, [x0, x0 + w, x0 + w + rm]); m = o[i0:i2]
        if i1 == i0: continue
        q = cKDTree(p[m]).query_pairs(rm, output_type="ndarray"); q = q[(q[:, 0] < i1 - i0) | (q[:, 1] < i1 - i0)]; u, v = m[q[:, 0]], m[q[:, 1]]; d = np.hypot(p[u, 0] - p[v, 0], p[u, 1] - p[v, 1]); ok = d < (r[u] + r[v]) * .5; out.append(np.stack([u[ok], v[ok]], 1).astype(np.int32))
    pairs = np.concatenate(out) if out else np.zeros((0, 2), np.int32)
    a, b = pairs[:, 0], pairs[:, 1]; sw = prio[a] > prio[b]; a, b = np.where(sw, b, a), np.where(sw, a, b)   # a wins over b
    for _ in range(rounds):
        lose = np.zeros(n, bool); lose[b] = True
        win = alive & ~lose; keep |= win; alive &= ~win
        dead = np.zeros(n, bool); dead[b[win[a]]] = True; alive &= ~dead
        ok = alive[a] & alive[b]; a, b = a[ok], b[ok]
        if not alive.any(): break
    return keep | alive


def clear_of(p, r, q, rq):
    """True where point p (own radius r) keeps the distance r+rq to every obstacle q"""
    if len(q) == 0 or len(p) == 0: return np.ones(len(p), bool)
    r = np.broadcast_to(r, len(p)); rq = np.broadcast_to(rq, len(q)); ok = np.ones(len(p), bool)
    lo = 0.0
    for hi in np.unique(np.quantile(rq, [.5, .85, .97, 1.0])):      # by obstacle size, keeps the search radius small
        s = (rq > lo) & (rq <= hi) if lo else rq <= hi
        lo = hi
        if not s.any(): continue
        t = cKDTree(q[s]); rs = rq[s]; k = min(4, s.sum())
        d, i = t.query(p, k=k, distance_upper_bound=float(r.max() + hi)); d = d.reshape(len(p), -1); i = i.reshape(len(p), -1)
        rr = np.where(i < len(rs), rs[np.minimum(i, len(rs) - 1)], 0); ok &= ~((d < r[:, None] + rr) & (i < len(rs))).any(1)
    return ok


def splat(p, r, n=1009, half=HALF, soft=.25, w=None):
    """raster (n,n) of the summed discs (soft edge), 1 = one crown over the cell"""
    st = 2 * half / (n - 1); a = np.zeros((n, n), np.float32); w = np.ones(len(p)) if w is None else w
    R = int(np.ceil(r.max() * (1 + soft) / st)); i0 = np.rint((p[:, 0] + half) / st).astype(int); j0 = np.rint((p[:, 1] + half) / st).astype(int)
    for di in range(-R, R + 1):
        for dj in range(-R, R + 1):
            i = i0 + di; j = j0 + dj; d = np.hypot(i * st - half - p[:, 0], j * st - half - p[:, 1]); v = np.clip((r * (1 + soft) - d) / (2 * soft * r), 0, 1) * w
            m = (v > 0) & (i >= 0) & (j >= 0) & (i < n) & (j < n); np.add.at(a, (i[m], j[m]), v[m])
    return a


# ------------------------------------------------------------------ orientation: quaternions x,y,z,w in Unreal's left handed space
def qmul(a, b):
    ax, ay, az, aw = np.moveaxis(a, -1, 0); bx, by, bz, bw = np.moveaxis(b, -1, 0)
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], -1)


def q_axis(axis, ang):
    axis = np.asarray(axis, float); ang = np.asarray(ang, float); s = np.sin(ang / 2)
    return np.stack([axis[..., 0] * s, axis[..., 1] * s, axis[..., 2] * s, np.cos(ang / 2) * np.ones_like(s)], -1)


def q_yaw(yaw_deg):
    a = np.radians(np.asarray(yaw_deg, float)); z = np.zeros_like(a); return np.stack([z, z, np.sin(a / 2), np.cos(a / 2)], -1)


def q_frame(fwd, up):
    """rotation whose local X is fwd and local Z is as near as possible to up (works on component arrays, same algebra in both handednesses)"""
    x = fwd / np.linalg.norm(fwd, axis=-1, keepdims=True); y = np.cross(up, x); y /= np.maximum(np.linalg.norm(y, axis=-1, keepdims=True), 1e-9); z = np.cross(x, y)
    m = np.stack([x, y, z], -1)
    from scipy.spatial.transform import Rotation
    return Rotation.from_matrix(m).as_quat()


def q_up(normal, yaw_deg):
    """stand on a surface with this normal, turned by yaw"""
    n = np.asarray(normal, float); a = np.radians(np.asarray(yaw_deg, float)); f = np.stack([np.cos(a), np.sin(a), np.zeros_like(a)], -1)
    f = f - n * (f * n).sum(-1, keepdims=True); return q_frame(f, n)


def q_rot(q, v):
    u = q[..., :3]; w = q[..., 3:4]; t = 2 * np.cross(u, v); return v + w * t + np.cross(u, t)
