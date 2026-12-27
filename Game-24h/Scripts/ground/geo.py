"""Geometry kit of the ground team: noise, distance fields on a dense grid (torch), surface nets, textures as relief, moss, export.
Space: metres, Z up, right handed. Vertex colours of every ground mesh (linear): R cavity/AO, G moss amount, B layer blend (wood: 0 bark .. 1 bare wood;
rock: tone variation), A random per element (stone, sprig, leaf)."""
import os; os.environ.setdefault("OMP_NUM_THREADS", "4")
import sys, math
from pathlib import Path
import numpy as np, torch
import torch.nn.functional as Fn
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
import dmesh
DEV = "cuda" if torch.cuda.is_available() else "cpu"
torch.set_grad_enabled(False)
def T(a): return torch.as_tensor(np.asarray(a), dtype=torch.float32, device=DEV)

# ---------------------------------------------------------------- noise
def _h(i, j, k, s):
    n = (i * 374761393 + j * 668265263 + k * 1274126177 + s * 1103515245) & 0x7fffffff
    n = ((n ^ (n >> 13)) * 1274126177) & 0x7fffffff
    return n ^ (n >> 16)

def noise(p, seed=0):
    """gradient-like noise about -1..1, p (...,3)"""
    f = torch.floor(p); w = p - f; i = f.long(); w = w * w * w * (w * (w * 6 - 15) + 10)
    r = 0
    d = p - f
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                h = _h(i[..., 0] + a, i[..., 1] + b, i[..., 2] + c, seed)
                gx = (h & 1023).float() / 511.5 - 1; gy = ((h >> 10) & 1023).float() / 511.5 - 1; gz = ((h >> 20) & 1023).float() / 511.5 - 1
                g = gx * (d[..., 0] - a) + gy * (d[..., 1] - b) + gz * (d[..., 2] - c)
                r = r + g * (w[..., 0] if a else 1 - w[..., 0]) * (w[..., 1] if b else 1 - w[..., 1]) * (w[..., 2] if c else 1 - w[..., 2])
    return r * 1.6

def fbm(p, oct=4, seed=0, gain=.5, lac=2.03, ridge=False):
    r, a = 0, 1.0; s = 0
    for o in range(oct):
        n = noise(p, seed + o * 17)
        r = r + a * ((1 - 2 * n.abs()) if ridge else n); s += a; a *= gain; p = p * lac + 11.7
    return r / s

def worley(p, seed=0, jitter=.9, want_id=False):
    """F1, F2 (and cell hash 0..1)"""
    f = torch.floor(p); i = f.long(); f1 = torch.full(p.shape[:-1], 9., device=p.device); f2 = f1.clone(); cid = torch.zeros_like(f1)
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            for c in (-1, 0, 1):
                h = _h(i[..., 0] + a, i[..., 1] + b, i[..., 2] + c, seed)
                o = torch.stack([(h & 1023).float() / 1023, ((h >> 10) & 1023).float() / 1023, ((h >> 20) & 1023).float() / 1023], -1)
                q = f + torch.tensor([a, b, c], device=p.device) + .5 + (o - .5) * jitter - p
                d = (q * q).sum(-1)
                m = d < f1
                f2 = torch.where(m, f1, torch.minimum(f2, d)); f1 = torch.where(m, d, f1)
                if want_id: cid = torch.where(m, (_h(i[..., 0] + a, i[..., 1] + b, i[..., 2] + c, seed + 5) & 65535).float() / 65535, cid)
    return (f1.sqrt(), f2.sqrt(), cid) if want_id else (f1.sqrt(), f2.sqrt())

def smin(a, b, k):
    h = (k - (a - b).abs()).clamp(min=0) / k
    return torch.minimum(a, b) - h * h * h * k / 6
def smax(a, b, k): return -smin(-a, -b, k)
def sstep(a, b, x):
    t = ((x - a) / (b - a)).clamp(0, 1); return t * t * (3 - 2 * t)

# ---------------------------------------------------------------- grid + surface nets
class Grid:
    def __init__(self, lo, hi, h):
        self.lo = np.asarray(lo, float); self.h = h
        self.n = np.ceil((np.asarray(hi, float) - self.lo) / h).astype(int) + 1
        self.F = torch.full(tuple(int(v) for v in self.n), 1.0, device=DEV)
    def pts(self, s=None):
        s = s or [slice(0, int(n)) for n in self.n]
        ax = [torch.arange(q.start, q.stop, device=DEV, dtype=torch.float32) * self.h + float(self.lo[i]) for i, q in enumerate(s)]
        return torch.stack(torch.meshgrid(*ax, indexing="ij"), -1)
    def block(self, lo, hi):
        a = np.clip(np.floor((np.asarray(lo) - self.lo) / self.h).astype(int), 0, self.n - 1); b = np.clip(np.ceil((np.asarray(hi) - self.lo) / self.h).astype(int) + 1, a + 1, self.n)
        return tuple(slice(int(x), int(y)) for x, y in zip(a, b))
    def apply(self, fn, step=64):
        """F = fn(points, F) in slabs along x"""
        for x in range(0, int(self.n[0]), step):
            s = (slice(x, min(x + step, int(self.n[0]))), slice(0, int(self.n[1])), slice(0, int(self.n[2])))
            self.F[s] = fn(self.pts(s), self.F[s])
        return self
    def sample(self, p):
        """trilinear value at points (n,3)"""
        q = (p - T(self.lo)) / self.h; sz = T(self.n - 1)
        g = (q / sz * 2 - 1).flip(-1)[None, None, None]
        return Fn.grid_sample(self.F[None, None], g, mode="bilinear", padding_mode="border", align_corners=True).reshape(-1)
    def grad(self, p, e=None):
        e = e or self.h
        r = []
        for i in range(3):
            d = torch.zeros(3, device=DEV); d[i] = e; r.append(self.sample(p + d) - self.sample(p - d))
        g = torch.stack(r, -1)
        return g / g.norm(dim=-1, keepdim=True).clamp(min=1e-9)
    def blur(self, r):
        k = int(r * 2 + 1) | 1; w = torch.exp(-((torch.arange(k, device=DEV) - k // 2).float() / max(r, .3)) ** 2); w /= w.sum()
        F = self.F[None, None]
        for ax in range(3):
            sh = [1, 1, 1, 1, 1]; sh[2 + ax] = k; pad = [0] * 6; pad[(2 - ax) * 2] = pad[(2 - ax) * 2 + 1] = k // 2
            F = Fn.conv3d(Fn.pad(F, pad, mode="replicate"), w.view(sh))
        self.F = F[0, 0]; return self
    def mesh(self):
        F = self.F.clone(); h = self.h
        F[0], F[-1], F[:, 0], F[:, -1], F[:, :, 0], F[:, :, -1] = (1.,) * 6
        S = F < 0; nx, ny, nz = F.shape
        al = torch.ones((nx - 1, ny - 1, nz - 1), dtype=torch.bool, device=DEV); an = torch.zeros_like(al)
        for a in (0, 1):
            for b in (0, 1):
                for d in (0, 1):
                    q = S[a:nx - 1 + a, b:ny - 1 + b, d:nz - 1 + d]; al &= q; an |= q
        act = an & ~al; del al, an
        idx = torch.nonzero(act); vid = torch.full(act.shape, -1, dtype=torch.int32, device=DEV)
        vid[act] = torch.arange(len(idx), device=DEV, dtype=torch.int32); del act
        Ff = F.reshape(-1); flat = lambda q: (q[0] * ny + q[1]) * nz + q[2]
        acc = torch.zeros((len(idx), 3), device=DEV); cnt = torch.zeros(len(idx), device=DEV); I = idx.T
        for ax in range(3):
            o = [a for a in range(3) if a != ax]
            for u in (0, 1):
                for v in (0, 1):
                    q = [I[0], I[1], I[2]]; q[o[0]] = q[o[0]] + u; q[o[1]] = q[o[1]] + v; a = Ff[flat(q)]
                    q[ax] = q[ax] + 1; b = Ff[flat(q)]
                    m = (a < 0) != (b < 0); t = a / (a - b); t[~m] = 0
                    acc[:, o[0]] += u * m; acc[:, o[1]] += v * m; acc[:, ax] += t; cnt += m
        V = (idx.float() + acc / cnt[:, None]) * h + T(self.lo)
        Q = []
        for ax in range(3):
            o = [(ax + 1) % 3, (ax + 2) % 3]
            s0 = [slice(1, n - 1) for n in F.shape]; s1 = list(s0); s0[ax] = slice(0, F.shape[ax] - 1); s1[ax] = slice(1, F.shape[ax])
            A, B = S[tuple(s0)], S[tuple(s1)]
            for inv in (False, True):
                e = torch.nonzero((A & ~B) if not inv else (~A & B)); e = e.clone()
                e[:, o[0]] += 1; e[:, o[1]] += 1
                def v(du, dv):
                    c = [e[:, 0], e[:, 1], e[:, 2]]; c[o[0]] = c[o[0]] - du; c[o[1]] = c[o[1]] - dv
                    return vid[c[0], c[1], c[2]].long()
                q = torch.stack([v(1, 1), v(0, 1), v(0, 0), v(1, 0)], 1)
                Q.append(q.flip(1) if inv else q)
        Q = torch.cat(Q)
        for _ in range(2):  # back onto the surface
            V = V - self.grad(V) * self.sample(V)[:, None].clamp(-h, h) * .8
        a, b = V[Q[:, 0]] - V[Q[:, 2]], V[Q[:, 1]] - V[Q[:, 3]]
        d = (a * a).sum(1) < (b * b).sum(1)
        t = torch.cat([torch.where(d[:, None], Q[:, [0, 1, 2]], Q[:, [0, 1, 3]]), torch.where(d[:, None], Q[:, [0, 2, 3]], Q[:, [1, 2, 3]])])
        return V, t

def vnormals(V, F):
    n = torch.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]], dim=1); N = torch.zeros_like(V)
    for i in range(3): N.index_add_(0, F[:, i], n)
    return N / N.norm(dim=1, keepdim=True).clamp(min=1e-12)

def largest_part(V, F, keep=1, minfrac=0.0):
    """drop floating crumbs: keep the biggest components"""
    import scipy.sparse as sp, scipy.sparse.csgraph as cg
    f = F.cpu().numpy(); n = len(V)
    g = sp.coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), (n, n))
    c, lab = cg.connected_components(g, False); cnt = np.bincount(lab); o = np.argsort(-cnt)
    good = set(o[:keep]) if not minfrac else {i for i in o if cnt[i] >= minfrac * cnt[o[0]]}
    m = np.isin(lab, list(good)); new = np.cumsum(m) - 1
    fm = m[f[:, 0]]
    mt = torch.as_tensor(m, device=V.device)
    return V[mt], torch.as_tensor(new[f[fm]], device=V.device)

def simplify(V, F, tris, attrs=()):
    """quadric decimation; attributes (n,k) are taken from the nearest original vertex"""
    import fast_simplification as fs
    from scipy.spatial import cKDTree
    v = V.cpu().numpy(); f = F.cpu().numpy()
    if len(f) <= tris: return v, f, [a.cpu().numpy() for a in attrs]
    p, t = fs.simplify(v.astype(np.float32), f.astype(np.int32), target_count=int(tris), agg=3)
    d, i = cKDTree(v).query(p, workers=4)
    return p, t, [a.cpu().numpy()[i] for a in attrs]

# ---------------------------------------------------------------- relief from height maps
_tex = {}
def tex(path, blur=0):
    """grey height map -> tensor 0..1 centred on its mean (tileable)"""
    k = (str(path), blur)
    if k not in _tex:
        import cv2
        a = cv2.imread(str(ROOT / path) if not Path(path).is_absolute() else str(path), cv2.IMREAD_UNCHANGED).astype(np.float32)
        if a.ndim == 3: a = a[..., 0]
        a /= 65535. if a.max() > 255 else 255.
        if blur: a = cv2.GaussianBlur(np.pad(a, 64, mode="wrap"), (0, 0), blur)[64:-64, 64:-64]
        _tex[k] = T(a)
    return _tex[k]
def lookup(t, uv):
    """uv in repeats, v up"""
    H, W = t.shape; x = (uv[:, 0] % 1) * W - .5; y = ((-uv[:, 1]) % 1) * H - .5
    x0, y0 = torch.floor(x), torch.floor(y); fx, fy = x - x0, y - y0; x0, y0 = x0.long(), y0.long()
    g = lambda a, b: t[(y0 + b) % H, (x0 + a) % W]
    return (g(0, 0) * (1 - fx) + g(1, 0) * fx) * (1 - fy) + (g(0, 1) * (1 - fx) + g(1, 1) * fx) * fy
def triplanar(t, V, N, size, sharp=6.):
    """same projection as TriSample in Shaders/Ground.ush: uv = pos / size on yz, xz, xy"""
    w = N.abs() ** sharp; w = w / w.sum(1, keepdim=True); p = V / size
    return lookup(t, p[:, [1, 2]]) * w[:, 0] + lookup(t, p[:, [0, 2]] + .37) * w[:, 1] + lookup(t, p[:, [0, 1]] + .71) * w[:, 2]

def cavity(grid, V, N, dists=(.03, .08, .2)):
    """1 open .. 0 deep, from the distance field"""
    r = 1.
    for d in dists: r = r * (.35 + .65 * (grid.sample(V + N * d) / d).clamp(0, 1))
    return r

# ---------------------------------------------------------------- moss sprigs
def sprig_shapes(rng, count=12, leaves=5):
    """small feathery moss shoots, unit length ~1 along +Z growing from the origin; list of (P, T, tip 0..1)"""
    out = []
    for c in range(count):
        P, F, C = [], [], []
        nsh = 3
        for s in range(nsh):
            az = rng.uniform(0, 2 * np.pi); lean = rng.uniform(.25, .95); L = rng.uniform(.6, 1.05); bend = rng.uniform(.2, .8)
            dirh = np.array([math.cos(az), math.sin(az), 0]); side = np.array([-dirh[1], dirh[0], 0])
            def at(t):
                a = lean + bend * t
                return L * t * (dirh * math.sin(a) + np.array([0, 0, 1]) * math.cos(a))
            for k in range(leaves):
                t = .12 + .8 * k / (leaves - 1); p = at(t); q = at(min(t + .08, 1.)); ax = q - p; ax /= np.linalg.norm(ax) + 1e-9
                nrm = np.cross(side, ax); wl = .30 * (1 - .75 * t) * rng.uniform(.75, 1.2) + .05
                for sg in (-1, 1):
                    tip = p + side * sg * wl + ax * wl * .75 + nrm * rng.uniform(-.05, .1)
                    i = len(P); P += [p - ax * .035, p + ax * .055, tip]; C += [t * .75, t * .8, min(1, t + .25)]
                    F.append([i, i + 1, i + 2] if sg < 0 else [i + 1, i, i + 2])
            i = len(P); e = at(1.); b = at(.84); P += [b - side * .045, b + side * .045, e + (e - b) * .4]; C += [.8, .8, 1.]; F.append([i, i + 1, i + 2])
            i = len(P); P += [np.zeros(3) - side * .03, side * .03, at(.9)]; C += [0, 0, .7]; F.append([i, i + 1, i + 2])
        out.append((np.array(P, np.float32), np.array(F, np.int64), np.array(C, np.float32)))
    return out

def scatter_on(V, F, w, n, rng):
    """n random points on a mesh with per vertex weight w; returns positions, face index, bary"""
    a = V[F[:, 1]] - V[F[:, 0]]; b = V[F[:, 2]] - V[F[:, 0]]
    ar = np.linalg.norm(np.cross(a, b), axis=1) * .5 * w[F].mean(1); c = np.cumsum(ar)
    if c[-1] <= 0: return np.zeros((0, 3)), np.zeros(0, int), np.zeros((0, 3))
    f = np.searchsorted(c, rng.random(n) * c[-1]).clip(0, len(F) - 1)
    r1, r2 = np.sqrt(rng.random(n)), rng.random(n); ba = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
    return (V[F[f]] * ba[..., None]).sum(1), f, ba

def frame_from(n, ang):
    """rotation matrices with z = n, spun by ang"""
    ref = np.where(np.abs(n[:, 2:3]) < .9, [[0., 0, 1]], [[1., 0, 0]]); x = np.cross(ref, n); x /= np.linalg.norm(x, axis=1, keepdims=True); y = np.cross(n, x)
    c, s = np.cos(ang)[:, None], np.sin(ang)[:, None]
    return np.stack([x * c + y * s, -x * s + y * c, n], 2)

def moss_layer(V, F, N, w, density, size, rng, droop=.35, up=.35, shapes=None, budget=260000):
    """sprigs over the mesh where weight w>0. density per m2, size (lo, hi) metres. Returns dict mesh"""
    shapes = shapes or sprig_shapes(rng)
    a = V[F[:, 1]] - V[F[:, 0]]; b = V[F[:, 2]] - V[F[:, 0]]; area = (np.linalg.norm(np.cross(a, b), axis=1) * .5 * w[F].mean(1)).sum()
    n = int(min(area * density, budget / 36))
    if n < 1: return None
    p, f, ba = scatter_on(V, F, w, n, rng); nn = (N[F[f]] * ba[..., None]).sum(1)
    d = nn + np.array([0, 0, up]) * (nn[:, 2:3] > .2) - np.array([0, 0, droop]) * (nn[:, 2:3] <= .2); d += rng.normal(0, .18, d.shape); d /= np.linalg.norm(d, axis=1, keepdims=True)
    ww = (w[F[f]] * ba).sum(1)
    R = frame_from(d, rng.uniform(0, 2 * np.pi, n)); s = rng.uniform(size[0], size[1], n) * (.55 + .45 * ww); kind = rng.integers(0, len(shapes), n); rnd = rng.random(n)
    PP, FF, CC, NN = [], [], [], []; off = 0
    for k, (sp, sf, sc) in enumerate(shapes):
        m = np.nonzero(kind == k)[0]
        if not len(m): continue
        q = np.einsum("nij,kj->nki", R[m], sp) * s[m][:, None, None] + (p[m] - nn[m] * .004)[:, None]
        PP.append(q.reshape(-1, 3)); FF.append((sf[None] + (np.arange(len(m)) * len(sp))[:, None, None]).reshape(-1, 3) + off); off += q.shape[0] * q.shape[1]
        CC.append(np.stack([np.tile(sc, len(m)) * .75 + .25, np.tile(sc, len(m)), np.ones(len(m) * len(sp)), np.repeat(rnd[m], len(sp))], 1))
        NN.append(np.repeat(d[m] * .5 + nn[m] * .5, len(sp), 0) + (q - (p[m])[:, None]).reshape(-1, 3) / np.repeat(s[m], len(sp))[:, None] * .7)
    NN = np.concatenate(NN); NN /= np.linalg.norm(NN, axis=1, keepdims=True)
    P = np.concatenate(PP)
    return dict(P=P, T=np.concatenate(FF), N=NN, COL=np.concatenate(CC), UV0=P[:, :2] * 2)

# ---------------------------------------------------------------- snow cap
def snow_cap(grid, depth, soft=2.2, slope=(.25, .6), pad=0.0):
    """new Grid with a smooth snow cushion lying on the solid of `grid`: solid shifted up by depth where the ground under it is flat enough"""
    g = Grid(grid.lo, grid.lo + (grid.n - 1) * grid.h, grid.h)
    inside = (grid.F < 0); nz = grid.F.shape[2]
    zi = torch.arange(nz, device=DEV); top = torch.where(inside.any(2), (inside * (zi + 1)).amax(2) - 1, torch.full(inside.shape[:2], -1, device=DEV)).float() * grid.h
    has = top >= 0
    big = torch.where(has, top, torch.zeros_like(top)); w = has.float()
    k = 9; ker = torch.ones(1, 1, k, k, device=DEV)
    den = Fn.conv2d(w[None, None], ker, padding=k // 2)[0, 0]; sm = Fn.conv2d(big[None, None], ker, padding=k // 2)[0, 0] / den.clamp(min=1)
    gx, gy = torch.gradient(sm, spacing=grid.h); nzv = 1 / torch.sqrt(1 + gx ** 2 + gy ** 2)
    edge = (den / (k * k)).clamp(0, 1)
    t = depth * sstep(slope[0], slope[1], nzv) * sstep(.45, .95, edge) * has
    for _ in range(3): t = Fn.avg_pool2d(t[None, None], 7, 1, 3)[0, 0] * has
    z = zi.float() * grid.h
    base = torch.where(has, sm * .75 + big * .25, torch.zeros_like(top))
    f = (z[None, None] - (base + t)[..., None])            # below the snow top
    f = torch.maximum(f, (base - .06 - t * .3)[..., None] - z[None, None])
    f = torch.where((has & (t > .006))[..., None], f, torch.full_like(f, .5 * depth))
    g.F = f.clamp(-.2, .2); g.blur(soft)
    return g

# ---------------------------------------------------------------- export
def join(parts, names):
    """parts: list of dict(P,T,N,COL,UV0) or None; names: material slot per part -> kwargs for dmesh.save"""
    L = [(p, n) for p, n in zip(parts, names) if p is not None and len(p["P"])]
    mats = list(dict.fromkeys(n for _, n in L)); off = 0; T_, M = [], []
    for p, n in L:
        T_.append(np.asarray(p["T"]) + off); off += len(p["P"]); M.append(np.full(len(p["T"]), mats.index(n)))
    c = lambda k: np.concatenate([np.asarray(p[k], np.float32) for p, _ in L])
    return dict(P=c("P"), T=np.concatenate(T_), N=c("N"), COL=c("COL"), UV0=c("UV0"), MAT=np.concatenate(M), materials=mats)
OUT = ROOT / "Source_Assets/ground/mesh"
NORM = dict(scale=1., shift=(0, 0, 0), turn=False)      # set by the generators: planter's nominal size and origin (Scripts/planting/types_.py)
FINAL = dict(Boulder="boulder", Giant="giant", Ledge="ledge", Stone="stone", Cobbles="cobble", RotLog="log_rotten", Drift="driftwood", Branch="branch", Stump="stump")
TRUNK = dict(FallenTrunk_A="log_mossy_c", FallenTrunk_B="log_mossy_b", FallenTrunk_C="log_mossy_a", SnagFork="snag_forked")
def final_name(n):
    """Boulder_A_Moss -> boulder_a (the standard mesh has moss), Boulder_A -> boulder_a_nomoss, Boulder_A_Snow -> boulder_a_snow"""
    st = ""; mossy = n.startswith(("Boulder", "Giant", "Ledge", "Stone"))
    if n.endswith("_Snow"): n, st = n[:-5], "_snow"
    elif n.endswith("_Moss"): n = n[:-5]
    elif mossy: st = "_nomoss"
    if n in TRUNK: return TRUNK[n] + st
    k = n.split("_")[0]; return (FINAL[k] + "_" + n.split("_")[1].lower() if k in FINAL else n) + st
def save(name, parts, names, meta=None):
    k = join(parts, names); P, N = k.pop("P"), k["N"]; q = NORM
    if q["turn"]: P = np.stack([-P[:, 1], P[:, 0], P[:, 2]], 1); k["N"] = np.stack([-N[:, 1], N[:, 0], N[:, 2]], 1)
    P = (P + np.asarray(q["shift"], np.float32)) * q["scale"]; n = final_name(name); dmesh.save(str(OUT / f"{n}.dmesh"), P, k.pop("T"), meta=meta or {}, **k)
    e = P.max(0) - P.min(0); print(f"{n}: {len(np.concatenate([p['T'] for p in parts if p is not None]))} tris, {e[0]:.2f} x {e[1]:.2f} x {e[2]:.2f} m, z from {P[:, 2].min():.2f}", flush=True)
