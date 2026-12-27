"""Mesh toolbox: noise and signed distance fields on the GPU, sparse surface nets, moss sprigs, snow caps, export.
All generators work in metres, right-handed, Z up. export() converts to Unreal.

Vertex contract of M_Rock, M_Wood and M_Moss (Shaders/DinoRock.ush):
  uv0 = straight space x, y (m); uv1 = straight space z, height above ground (m); uv2 = straight space normal x, y
  col = R moss, G ambient occlusion, B layer (wood: 0 bark, 0.5 bare, 1 rotten; rock: 0 weathered, 1 fresh/soot), A soil
Straight space is object space for stones, and a space with the grain along X for wood. It replaces UV unwrapping: the shader projects
the textures from its three axes, so nothing is stretched and there are no seams."""
import math
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
import dmesh  # noqa: E402

DEV = "cuda" if torch.cuda.is_available() else "cpu"
torch.set_grad_enabled(False)
if DEV == "cuda":
    # the machine is shared: small batches, and the cache is returned before the process grows
    torch.cuda.set_per_process_memory_fraction(1.6e9 / torch.cuda.get_device_properties(0).total_memory)


def T(x):
    return torch.as_tensor(np.asarray(x, np.float32), device=DEV)


def smooth(a, b, x):
    t = ((x - a) / (b - a)).clamp(0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- noise
def _hash(ix, iy, iz, seed):
    h = (ix * 374761393 + iy * 668265263 + iz * 2147483647 + seed * 1274126177) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = ((h ^ (h >> 16)) * 2246822519) & 0xFFFFFFFF
    return h ^ (h >> 15)


def noise(p, seed=0):
    """Gradient noise, about -1..1."""
    i = torch.floor(p)
    f = p - i
    i = i.long()
    u = f * f * f * (f * (f * 6 - 15) + 10)
    r = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                h = _hash(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
                gx = (h & 1023).float() / 511.5 - 1
                gy = ((h >> 10) & 1023).float() / 511.5 - 1
                gz = ((h >> 20) & 1023).float() / 511.5 - 1
                d = gx * (f[:, 0] - dx) + gy * (f[:, 1] - dy) + gz * (f[:, 2] - dz)
                w = (u[:, 0] if dx else 1 - u[:, 0]) * (u[:, 1] if dy else 1 - u[:, 1]) * (u[:, 2] if dz else 1 - u[:, 2])
                r = r + d * w
    return r * 1.5


def fbm(p, octaves=4, seed=0, gain=0.5, lac=2.03):
    a, s, n = 1.0, 0, 0
    for k in range(octaves):
        s = s + a * noise(p, seed + k * 31)
        n += a
        p = p * lac + 11.7
        a *= gain
    return s / n


def ridged(p, octaves=3, seed=0):
    a, s, n = 1.0, 0, 0
    for k in range(octaves):
        s = s + a * (1 - 2 * noise(p, seed + k * 31).abs())
        n += a
        p = p * 2.07 + 5.3
        a *= 0.5
    return s / n


def voronoi(p, seed=0, jitter=0.9, dims=3):
    """F1, F2, random value of the nearest cell."""
    i = torch.floor(p).long()
    f1 = torch.full((len(p),), 9.0, device=p.device)
    f2 = f1.clone()
    idv = torch.zeros_like(f1)
    zr = (-1, 0, 1) if dims == 3 else (0,)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in zr:
                c = i + torch.tensor([dx, dy, dz], device=p.device)
                h = _hash(c[:, 0], c[:, 1], c[:, 2], seed)
                q = torch.stack([(h & 1023).float(), ((h >> 10) & 1023).float(), ((h >> 20) & 1023).float()], -1) / 1023
                d = c.float() + 0.5 + (q - 0.5) * jitter - p
                if dims == 2:
                    d = d[:, :2]
                d = d.norm(dim=-1)
                rnd = (_hash(c[:, 0], c[:, 1], c[:, 2], seed + 77) & 0xFFFF).float() / 65535
                near = d < f1
                f2 = torch.where(near, f1, torch.minimum(f2, d))
                idv = torch.where(near, rnd, idv)
                f1 = torch.where(near, d, f1)
    return f1, f2, idv


def smax(a, b, k):
    h = (0.5 + 0.5 * (a - b) / k).clamp(0, 1)
    return b + (a - b) * h + k * h * (1 - h)


def smin(a, b, k):
    return -smax(-a, -b, k)


# ---------------------------------------------------------------- meshing
def chunks(fn, p, n=300000):
    if len(p) <= n:
        return fn(p)
    parts = [fn(p[i:i + n]) for i in range(0, len(p), n)]
    if isinstance(parts[0], tuple):
        return tuple(torch.cat(x) for x in zip(*parts))
    return torch.cat(parts)


def surface_nets(fn, lo, hi, cell, margin=None, coarse=4):
    """fn(points) -> signed distance (negative inside). cell: metres, scalar or 3 values. Evaluates fine cells only near the surface."""
    cell = np.broadcast_to(np.asarray(cell, float), 3)
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    nb = np.maximum(np.ceil((hi - lo) / (cell * coarse)).astype(int), 1)            # blocks
    cs = T(cell * coarse)
    g = torch.stack(torch.meshgrid(*[torch.arange(n, device=DEV) for n in nb], indexing="ij"), -1).reshape(-1, 3)
    ctr = T(lo) + (g.float() + 0.5) * cs
    d = chunks(fn, ctr)
    rad = float(np.linalg.norm(cell * coarse)) * 0.5
    margin = rad * 1.6 if margin is None else rad * 1.2 + margin
    dims = nb * coarse + 1
    full = torch.where(d.reshape(*nb) > 0, 1.0, -1.0)
    full = full.repeat_interleave(coarse, 0).repeat_interleave(coarse, 1).repeat_interleave(coarse, 2)
    F = torch.full(tuple(dims), 1.0, device=DEV)
    F[:-1, :-1, :-1] = full
    del full
    torch.cuda.empty_cache()
    near = g[d.abs() < margin]
    o = torch.stack(torch.meshgrid(*[torch.arange(coarse + 1, device=DEV)] * 3, indexing="ij"), -1).reshape(-1, 3)
    for k in range(0, len(near), 4000):
        ix = (near[k:k + 4000, None] * coarse + o[None]).reshape(-1, 3)
        v = chunks(fn, T(lo) + ix.float() * T(cell))
        F[ix[:, 0], ix[:, 1], ix[:, 2]] = v
    s = F < 0
    # cells with a sign change
    acc = torch.zeros([n - 1 for n in dims], dtype=torch.int8, device=DEV)
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                acc += s[dx:dims[0] - 1 + dx, dy:dims[1] - 1 + dy, dz:dims[2] - 1 + dz].to(torch.int8)
    c = torch.nonzero((acc > 0) & (acc < 8))
    index = torch.full(tuple(acc.shape), -1, dtype=torch.int32, device=DEV)
    index[c[:, 0], c[:, 1], c[:, 2]] = torch.arange(len(c), device=DEV, dtype=torch.int32)
    del acc
    corners = [(a, b, e) for a in (0, 1) for b in (0, 1) for e in (0, 1)]
    val = {q: F[c[:, 0] + q[0], c[:, 1] + q[1], c[:, 2] + q[2]] for q in corners}
    psum = torch.zeros(len(c), 3, device=DEV)
    cnt = torch.zeros(len(c), device=DEV)
    for a in corners:
        for ax in range(3):
            if a[ax] == 0:
                b = tuple(1 if i == ax else a[i] for i in range(3))
                va, vb = val[a], val[b]
                m = (va < 0) != (vb < 0)
                t = torch.where(m, va / (va - vb + 1e-12), torch.zeros_like(va))
                pt = T(a)[None].repeat(len(c), 1)
                pt[:, ax] = t
                psum += pt * m[:, None]
                cnt += m
    P = T(lo) + (c.float() + psum / cnt[:, None]) * T(cell)
    quads = []
    for ax in range(3):
        u, v = (ax + 1) % 3, (ax + 2) % 3
        n1 = [slice(None)] * 3
        n2 = [slice(None)] * 3
        n1[ax], n2[ax] = slice(0, -1), slice(1, None)
        e = torch.nonzero(s[tuple(n1)] != s[tuple(n2)])
        e = e[(e[:, u] > 0) & (e[:, v] > 0) & (e[:, u] < dims[u] - 1) & (e[:, v] < dims[v] - 1)]
        inside = s[e[:, 0], e[:, 1], e[:, 2]]
        def at(du, dv):
            q = e.clone()
            q[:, u] -= du
            q[:, v] -= dv
            return index[q[:, 0], q[:, 1], q[:, 2]].long()
        a, b, cc, dd = at(1, 1), at(0, 1), at(0, 0), at(1, 0)
        q = torch.stack([a, b, cc, dd], -1)
        q[~inside] = q[~inside].flip(-1)
        quads.append(q)
    q = torch.cat(quads)
    q = q[(q >= 0).all(-1)]
    # split along the shorter diagonal
    d1 = (P[q[:, 0]] - P[q[:, 2]]).norm(dim=-1)
    d2 = (P[q[:, 1]] - P[q[:, 3]]).norm(dim=-1)
    t1 = torch.where((d1 <= d2)[:, None], q[:, [0, 1, 2]], q[:, [0, 1, 3]])
    t2 = torch.where((d1 <= d2)[:, None], q[:, [0, 2, 3]], q[:, [1, 2, 3]])
    tri = torch.cat([t1, t2])
    del F, s, index
    torch.cuda.empty_cache()
    return P, tri


def largest_part(P, tri, keep=1):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    t = tri.cpu().numpy()
    n = len(P)
    m = coo_matrix((np.ones(len(t) * 2), (np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]])), shape=(n, n))
    _, lab = connected_components(m, directed=False)
    cnt = np.bincount(lab)
    good = np.isin(lab, np.argsort(cnt)[::-1][:keep])
    t = t[good[t[:, 0]]]
    return compact(P, torch.as_tensor(t, device=DEV))


def compact(P, tri, *extra):
    used, inv = torch.unique(tri, return_inverse=True)
    r = (P[used], inv.reshape(-1, 3), *[None if e is None else e[used] for e in extra])
    return r


def project(fn, P, eps, steps=2):
    """Pull the vertices exactly onto the surface; returns points and normals."""
    for _ in range(steps):
        n, d = grad(fn, P, eps)
        L = n.norm(dim=-1).clamp_min(1e-3)
        P = P - (n / L[:, None]) * (d / L).clamp(-2 * eps, 2 * eps)[:, None]
    n, _ = grad(fn, P, eps)
    return P, n / n.norm(dim=-1, keepdim=True).clamp_min(1e-6)


def grad(fn, P, eps):
    g = []
    for k in range(3):
        e = torch.zeros(3, device=DEV)
        e[k] = eps
        g.append((chunks(fn, P + e) - chunks(fn, P - e)) / (2 * eps))
    return torch.stack(g, -1), chunks(fn, P)


def vertex_normals(P, tri):
    a, b, c = P[tri[:, 0]], P[tri[:, 1]], P[tri[:, 2]]
    fn_ = torch.linalg.cross(b - a, c - a)
    n = torch.zeros_like(P)
    for k in range(3):
        n.index_add_(0, tri[:, k], fn_)
    return n / n.norm(dim=-1, keepdim=True).clamp_min(1e-12)


def ao_sdf(fn, P, N, dists):
    """Ambient occlusion from the distance field: cracks and undercuts get dark."""
    occ, w = 0, 0
    for k, d in enumerate(dists):
        f = chunks(fn, P + N * d)
        a = 1.0 / (1 + k * 0.4)
        occ = occ + a * ((d - f) / d).clamp(0, 1.4)
        w += a
    return (1 - occ / w).clamp(0, 1)


def simplify(P, tri, target):
    if len(tri) <= target:
        return P, tri
    import fast_simplification as fs
    c = P.mean(0)
    v, f = fs.simplify((P - c).cpu().numpy().astype(np.float64), tri.cpu().numpy().astype(np.int32), target_count=int(target), agg=3)
    return T(v) + c, torch.as_tensor(f.astype(np.int64), device=DEV)


# ---------------------------------------------------------------- tubes
def frames(C):
    """Parallel transport frames along a polyline (n,3): tangent, side, up."""
    C = np.asarray(C, float)
    t = np.gradient(C, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    s = np.cross([0, 0, 1.0], t[0])
    if np.linalg.norm(s) < 0.2:
        s = np.cross([1.0, 0, 0], t[0])
    s /= np.linalg.norm(s)
    S = [s]
    for i in range(1, len(C)):
        s = S[-1] - t[i] * (S[-1] @ t[i])
        S.append(s / np.linalg.norm(s))
    S = np.array(S)
    return t, S, np.cross(t, S)


def resample(C, R, step):
    """Catmull-Rom like smooth resampling of a polyline with radii."""
    from scipy.interpolate import CubicSpline
    C, R = np.asarray(C, float), np.asarray(R, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    n = max(int(d[-1] / step) + 1, 4)
    s = np.linspace(0, d[-1], n)
    return CubicSpline(d, C, bc_type="natural")(s), np.interp(s, d, R), s


# ---------------------------------------------------------------- mesh container
class Mesh:
    """pos, nrm, sp (straight space point), sn (straight space normal), gz (height above ground), col 0..1, tri, mat."""
    KEYS = ("pos", "nrm", "sp", "sn", "gz", "col")

    def __init__(self, slots):
        self.slots = list(slots)
        self.v = {k: [] for k in self.KEYS}
        self.t, self.m, self.n = [], [], 0

    def add(self, slot, pos, nrm, tri, sp=None, sn=None, col=None, gz=None):
        n = len(pos)
        if n == 0:
            return
        col = torch.zeros(n, 4, device=DEV) if col is None else col
        for k, x in dict(pos=pos, nrm=nrm, sp=pos if sp is None else sp, sn=nrm if sn is None else sn,
                         gz=pos[:, 2] if gz is None else gz, col=col).items():
            self.v[k].append(x.float())
        self.t.append(tri.long() + self.n)
        self.m.append(torch.full((len(tri),), self.slots.index(slot), device=DEV))
        self.n += n

    def arrays(self):
        return {k: torch.cat(x) for k, x in self.v.items()}, torch.cat(self.t), torch.cat(self.m)

    def save(self, path, info=None):
        v, t, m = self.arrays()
        f = lambda x: x.cpu().numpy()
        pos, nrm = dmesh.to_unreal(f(v["pos"]), f(v["nrm"]))
        # winding: our triangles are counter clockwise in a right-handed space, mirroring Y makes them clockwise as Unreal wants
        uv0 = f(v["sp"][:, :2])
        uv1 = f(torch.stack([v["sp"][:, 2], v["gz"]], -1))
        uv2 = f(v["sn"][:, :2])
        dmesh.save(path, slots=self.slots, pos=pos, nrm=nrm, uv0=uv0, uv1=uv1, uv2=uv2, tri=f(t), mat=f(m),
                   col=(f(v["col"]).clip(0, 1) * 255 + 0.5).astype(np.uint8))
        lo, hi = pos.min(0) / 100, pos.max(0) / 100
        print(f"{Path(path).stem}: {len(t)} tris, {len(pos)} verts, size {np.round(hi - lo, 2)}, z {lo[2]:.2f}..{hi[2]:.2f}", flush=True)
        return dict(tris=int(len(t)), size=[round(float(x), 2) for x in hi - lo], zmin=round(float(lo[2]), 2), zmax=round(float(hi[2]), 2), **(info or {}))


# ---------------------------------------------------------------- moss
def sample_surface(P, N, tri, weight, density, gen, extra=()):
    """Random points on triangles, density per square metre times the mean vertex weight."""
    a, b, c = P[tri[:, 0]], P[tri[:, 1]], P[tri[:, 2]]
    area = torch.linalg.cross(b - a, c - a).norm(dim=-1) * 0.5
    lam = area * density * (weight[tri[:, 0]] + weight[tri[:, 1]] + weight[tri[:, 2]]) / 3
    n = torch.poisson(lam, generator=gen).long()
    f = torch.repeat_interleave(torch.arange(len(tri), device=DEV), n)
    u = torch.rand(len(f), 2, device=DEV, generator=gen)
    s = u[:, 0].sqrt()
    w = torch.stack([1 - s, s * (1 - u[:, 1]), s * u[:, 1]], -1)
    mix = lambda x: (x[tri[f]] * (w[..., None] if x.dim() == 2 else w)).sum(1)
    n_ = mix(N)
    return [mix(P), n_ / n_.norm(dim=-1, keepdim=True)] + [mix(e) for e in extra]


def _sprig_shapes():
    """Small feather moss shoots, unit length along +X, up +Z: a bent spine with jagged barbs. Returns lists of (verts, tris, tip value)."""
    rng = np.random.default_rng(5)
    out = []
    for v in range(6):
        n = 6
        lift = 0.45 + 0.3 * rng.random()
        side_bend = 0.16 * math.sin(2.1 * v)
        spine = lambda t: np.array([t, side_bend * math.sin(2.6 * t), lift * (t - 0.8 * t * t)])
        ts = np.linspace(0, 1, n + 1)
        V = [spine(t) for t in ts]
        H = [0.10 + 0.85 * t for t in ts]
        F = []
        for i in range(n):
            t = ts[i] + 0.35 / n
            L = (0.36 * math.sin(math.pi * (0.24 + 0.62 * t)) + 0.04) * (0.75 + 0.5 * rng.random())
            for side in (-1, 1):
                a = math.radians(50 + 16 * rng.random() - 16 * t)
                d = np.array([math.cos(a), side * math.sin(a), 0.22 * rng.random() - 0.02])
                k = len(V)
                V.append(spine(t) + d * L)
                H.append(0.45 + 0.55 * t)
                F.append([i, i + 1, k] if side > 0 else [i, k, i + 1])
        out.append((np.array(V), np.array(F), np.array(H)))
    return out


def moss_sprigs(mesh, P, N, tri, mask, seed=1, density=8000, size=0.026, ao=None, slot="moss", gz_fn=None):
    """Feather moss shoots rooted on the surface where mask > 0. They lean outward and hang on steep sides."""
    gen = torch.Generator(device=DEV).manual_seed(seed)
    w = smooth(0.30, 0.75, mask)
    aov = torch.ones(len(P), device=DEV) if ao is None else ao
    p, n, m, o = sample_surface(P, N, tri, w, density, gen, (mask, aov))
    if len(p) == 0:
        return 0
    K = len(p)
    r = torch.rand(K, 6, device=DEV, generator=gen)
    down = T([0, 0, -1.0]).expand(K, 3)
    tang = down - n * (down * n).sum(-1, keepdim=True)                     # downhill direction, zero on flat tops
    steep = tang.norm(dim=-1, keepdim=True)
    rnd = torch.randn(K, 3, device=DEV, generator=gen)
    rnd = rnd - n * (rnd * n).sum(-1, keepdim=True)
    rnd = rnd / rnd.norm(dim=-1, keepdim=True).clamp_min(1e-6)
    x = rnd * (1.15 - 0.55 * steep) + tang * 1.3
    x = x / x.norm(dim=-1, keepdim=True).clamp_min(1e-6)
    lift = 0.25 + 0.75 * r[:, 0:1]                                        # some lie flat, some stand
    x = x + n * lift
    x = x / x.norm(dim=-1, keepdim=True)
    y = torch.linalg.cross(n, x)
    y = y / y.norm(dim=-1, keepdim=True).clamp_min(1e-6)
    z = torch.linalg.cross(x, y)
    clump = fbm(p * 22, 2, seed + 5)
    s = size * (0.6 + 0.7 * r[:, 1]) * (0.55 + 0.6 * m.clamp(0, 1)) * (1 + 0.35 * clump)
    tone = (0.5 + 0.55 * fbm(p * 7, 3, seed + 9) + 0.25 * (r[:, 2] - 0.5)).clamp(0, 1)
    shapes = _sprig_shapes()
    pick = (r[:, 3] * len(shapes)).long().clamp_max(len(shapes) - 1)
    total = 0
    for i, (V, F, H) in enumerate(shapes):
        q = torch.nonzero(pick == i)[:, 0]
        if not len(q):
            continue
        v, h = T(V), T(H)
        R = torch.stack([x[q], y[q], z[q]], 1)                              # rows are axes
        pos = (p[q] - n[q] * 0.002)[:, None] + torch.einsum("vk,qkj->qvj", v, R) * s[q][:, None, None]
        nn = (n[q] * 0.75 + z[q] * 0.45)[:, None] + x[q][:, None] * (h[None, :, None] - 0.5) * 0.5
        nn = nn / nn.norm(dim=-1, keepdim=True)
        k = len(v)
        f = torch.as_tensor(F.copy(), device=DEV)[None] + (torch.arange(len(q), device=DEV) * k)[:, None, None]
        col = torch.stack([h[None].expand(len(q), k), (o[q][:, None] * (0.35 + 0.65 * h[None])), tone[q][:, None].expand(-1, k),
                           r[q, 4][:, None].expand(-1, k)], -1)
        pos = pos.reshape(-1, 3)
        mesh.add(slot, pos, nn.reshape(-1, 3), f.reshape(-1, 3), col=col.reshape(-1, 4), gz=None if gz_fn is None else gz_fn(pos))
        total += len(q)
    return total


# ---------------------------------------------------------------- snow
def snow_cap(path, P, tri, thick=0.09, cell=0.018, seed=0, min_up=0.52):
    """A separate cap mesh: height field over the visible top, rounded at its ragged edge. uv1.x carries the thickness for the shader."""
    from scipy import ndimage as nd
    p, t = P.cpu().numpy().astype(np.float64), tri.cpu().numpy()
    lo, hi = p.min(0)[:2] - 3 * cell, p.max(0)[:2] + 3 * cell
    n = np.ceil((hi - lo) / cell).astype(int) + 1
    # rasterise the top of the mesh by dense sampling of its triangles
    a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
    ar = np.abs(np.cross(b - a, c - a)[:, 2]) * 0.5
    k = np.maximum((ar / cell ** 2 * 6).astype(int), 1) + 2
    f = np.repeat(np.arange(len(t)), np.minimum(k, 400))
    rng = np.random.default_rng(seed)
    u = np.sqrt(rng.random(len(f)))
    w = rng.random(len(f))
    q = a[f] * (1 - u)[:, None] + b[f] * (u * (1 - w))[:, None] + c[f] * (u * w)[:, None]
    ij = np.round((q[:, :2] - lo) / cell).astype(int)
    H = np.full(n, -1e3)
    np.maximum.at(H, (ij[:, 0], ij[:, 1]), q[:, 2])
    inside = H > -900
    H = np.where(inside, H, nd.grey_dilation(H, 3))
    inside = nd.binary_closing(H > -900, iterations=1)
    fill = nd.distance_transform_edt(H < -900, return_indices=True)[1]
    H = H[fill[0], fill[1]]
    Hs = nd.gaussian_filter(H, 0.02 / cell + 0.8)
    gx, gy = np.gradient(Hs, cell)
    up = 1 / np.sqrt(1 + gx ** 2 + gy ** 2)
    xy = np.stack(np.meshgrid(*[np.arange(m) for m in n], indexing="ij"), -1) * cell + lo
    nz = lambda fr, s: fbm(torch.cat([T(xy.reshape(-1, 2)) * fr, torch.zeros(n[0] * n[1], 1, device=DEV)], -1), 3, s).cpu().numpy().reshape(n)
    ok = inside & (up + 0.16 * nz(9.0, seed + 1) > min_up) & (H > 0.03)
    ok = nd.binary_opening(ok, iterations=2)
    lab, cnt = nd.label(ok)
    if cnt:
        big = np.bincount(lab.ravel())
        big[0] = 0
        ok = big[lab] * cell ** 2 > 0.004
    if ok.sum() < 30:
        return None
    dist = nd.distance_transform_edt(ok) * cell
    flat = np.clip((up - min_up) / 0.35, 0.15, 1)
    th = thick * nd.gaussian_filter(flat, 1.5) * (1 + 0.35 * nz(5.0, seed + 2))
    prof = np.sqrt(np.clip(1 - (1 - np.clip(dist / (th * 1.1 + 1e-4), 0, 1)) ** 2, 0, 1))
    smoothH = np.maximum(nd.gaussian_filter(H, 0.05 / cell), H - 0.01)
    Z = smoothH + th * prof - 0.004
    Tk = th * prof + (smoothH - H).clip(0)
    ring = nd.binary_dilation(ok, iterations=1)
    low = nd.grey_erosion(np.where(ok, Z, 1e3), 3)                     # the outer row drops just below the snow edge
    # Only a little below the nearest snow: on steep sides a row that follows the stone makes a saw of long triangles.
    near = nd.distance_transform_edt(~ok, return_indices=True)[1]
    rim = nd.gaussian_filter(Z[near[0], near[1]], 1.2)
    Z = np.where(ok, Z, np.maximum(np.where(inside, H - 0.03, low - 0.05), rim - 0.75 * cell - 0.02))
    idx = -np.ones(n, int)
    idx[ring] = np.arange(ring.sum())
    i, j = np.nonzero(ring[:-1, :-1] & ring[1:, :-1] & ring[:-1, 1:] & ring[1:, 1:] & (ok[:-1, :-1] | ok[1:, :-1] | ok[:-1, 1:] | ok[1:, 1:]))
    A, B, C, D = idx[i, j], idx[i + 1, j], idx[i + 1, j + 1], idx[i, j + 1]
    tr = np.concatenate([np.stack([A, B, C], -1), np.stack([A, C, D], -1)])
    pos = np.concatenate([xy[ring], Z[ring][:, None]], -1)
    pt, tt = T(pos), torch.as_tensor(tr, device=DEV)
    pt, tt, tk = compact(pt, tt, T(np.where(ok, Tk, 0.0)[ring]))
    nr = vertex_normals(pt, tt)
    M = Mesh(["snow"])
    M.add("snow", pt, nr, tt, gz=tk, col=torch.ones(len(pt), 4, device=DEV))
    return M.save(path)
