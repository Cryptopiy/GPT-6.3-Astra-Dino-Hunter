"""Implicit modelling on a regular grid (torch, CUDA). The body is symmetric: only y >= 0 is computed (plus a small margin), the mesh is mirrored.

    M = Model(lo=(-3.6,0.0), hi=(5.4,3.8), ymax=1.4, h=0.012)
    M.add("torso", lambda x,y,z: field, box, k=0.05)      # smooth union, k = blend radius in metres
    M.cut("eye", fn, box, k)                               # smooth subtraction
    P, Q, label = M.mesh()                                 # surface nets: verts, quads, part index per vertex
Fields may be any implicit function (negative inside): they are normalised to first order distance by their gradient.
"""
import numpy as np, torch
from scipy.interpolate import PchipInterpolator

import os as _os
DEV = "cuda" if torch.cuda.is_available() and not _os.environ.get("DINO_CPU") else "cpu"


from curves import curve


def smin(a, b, k):
    if k <= 0: return torch.minimum(a, b)
    h = (k - (a - b).abs()).clamp(min=0) / k
    return torch.minimum(a, b) - h * h * h * k / 6


class Model:
    def __init__(self, lo, hi, ymax, h):
        self.h = h; self.lo = np.array([lo[0], -3 * h - h / 2, lo[1]]); self.hi = np.array([hi[0], ymax, hi[1]])
        self.n = np.ceil((self.hi - self.lo) / h).astype(int) + 1
        self.ax = [torch.arange(int(self.n[i]), device=DEV, dtype=torch.float32) * h + float(self.lo[i]) for i in range(3)]
        self.F = torch.full(tuple(int(i) for i in self.n), 0.5, device=DEV)
        self.L = torch.full_like(self.F, 255, dtype=torch.uint8); self.names = []

    def _block(self, box, pad):
        i0 = np.clip(np.floor((np.array(box[0]) - pad - self.lo) / self.h).astype(int), 0, self.n - 2)
        i1 = np.clip(np.ceil((np.array(box[1]) + pad - self.lo) / self.h).astype(int) + 1, i0 + 2, self.n)
        return tuple(slice(int(a), int(b)) for a, b in zip(i0, i1))

    def _eval(self, fn, s, raw):
        x, y, z = self.ax[0][s[0]][:, None, None], self.ax[1][s[1]][None, :, None], self.ax[2][s[2]][None, None, :]
        f = fn(x, y.abs(), z)
        f = f.expand(len(x), y.shape[1], z.shape[2]).contiguous()
        if raw: return f
        g = torch.gradient(f, spacing=self.h)
        gn = torch.sqrt(g[0] ** 2 + g[1] ** 2 + g[2] ** 2); del g
        return f / gn.clamp(min=1e-3)

    def add(self, name, fn, box, k=0.03, raw=False, pad=None):
        """box = ((x0,y0,z0),(x1,y1,z1)) of the part; k blend radius: number or function(x,y,z)"""
        if name not in self.names: self.names.append(name)
        i = self.names.index(name)
        kk = 0.3 if callable(k) else k
        s = self._block(box, kk + 0.05 if pad is None else pad)
        d = self._eval(fn, s, raw).clamp(-0.5, 0.5)
        F = self.F[s]
        x, y, z = self.ax[0][s[0]][:, None, None], self.ax[1][s[1]][None, :, None], self.ax[2][s[2]][None, None, :]
        self.L[s] = torch.where(d < F, torch.full_like(self.L[s], i), self.L[s])
        if callable(k):
            kt = k(x, y.abs(), z).clamp(min=1e-3); h = ((kt - (d - F).abs()).clamp(min=0) / kt)
            self.F[s] = torch.minimum(d, F) - h ** 3 * kt / 6
        else: self.F[s] = smin(d, F, k)
        return self

    def cut(self, name, fn, box, k=0.02, raw=False):
        if name not in self.names: self.names.append(name)
        i = self.names.index(name)
        s = self._block(box, k + 0.05)
        d = -self._eval(fn, s, raw).clamp(-0.5, 0.5)
        F = self.F[s]
        self.L[s] = torch.where(d > F, torch.full_like(self.L[s], i), self.L[s])
        self.F[s] = -smin(-F, -d, k)
        return self

    def _resolve_saddles(self, field):
        """One vertex per occupied cell in dual contouring. A checkerboard of
        signs on a face would put four quads on its shared edge. Resolve
        the sample closest to the surface, before mirroring across y=0.
        """
        for _ in range(6):
            changes = 0
            for ax in range(3):
                f = field.movedim(ax, 0)
                sign = f < 0
                a, b = sign[:, :-1, :-1], sign[:, :-1, 1:]
                c, d = sign[:, 1:, :-1], sign[:, 1:, 1:]
                q = torch.nonzero((a == d) & (b == c) & (a != b))
                if not len(q): continue
                xyz = q[:, None, :] + q.new_tensor([[0,0,0],[0,0,1],[0,1,0],[0,1,1]])
                values = f[tuple(xyz.unbind(2))]
                pick = values.abs().argmin(1)
                row = torch.arange(len(q), device=q.device)
                p = tuple(xyz[row, pick].T)
                opposite = .5 * (values[row, pick ^ 1] + values[row, pick ^ 2])
                f[p] = opposite.sign() * opposite.abs().clamp(self.h * .032, self.h * .24)
                changes += len(q)
            if not changes: break
            print("resolved ambiguous SDF faces:", changes)
        return field

    def mesh(self, newton=3):
        F = self.F; h = self.h
        # mirror: field symmetric about y = 0, samples at y = -3.5h, -2.5h, .., i.e. +-0.5h around the plane
        F = torch.nn.functional.pad(F[None, None], (1, 1, 1, 1, 1, 1), mode="replicate"); w = torch.tensor([.25, .5, .25], device=DEV)      # light smoothing: no ambiguous cells
        for a in range(3): F = torch.nn.functional.conv3d(F, w.reshape([3 if a == q else 1 for q in range(3)])[None, None])
        F = self.F * .25 + F[0, 0] * .75
        if getattr(self, 'resolve_saddles', False): F = self._resolve_saddles(F)
        F = torch.cat([F[:, 4:].flip(1), F[:, 4:]], 1); L = torch.cat([self.L[:, 4:].flip(1), self.L[:, 4:]], 1)
        lo = np.array([self.lo[0], -(self.F.shape[1] - 4) * h + h / 2, self.lo[2]])
        F[0], F[-1], F[:, 0], F[:, -1], F[:, :, 0], F[:, :, -1] = (0.5,) * 6
        S = F < 0
        nx, ny, nz = F.shape
        act = torch.zeros((nx - 1, ny - 1, nz - 1), dtype=torch.bool, device=DEV)
        c = [S[a:nx - 1 + a, b:ny - 1 + b, d:nz - 1 + d] for a in (0, 1) for b in (0, 1) for d in (0, 1)]
        al = c[0].clone(); an = c[0].clone()
        for q in c[1:]: al &= q; an |= q
        act = an & ~al; del al, an, c
        idx = torch.nonzero(act); vid = torch.full(act.shape, -1, dtype=torch.int64, device=DEV)
        vid[act] = torch.arange(len(idx), device=DEV)
        flat = lambda i, j, k: i * ny * nz + j * nz + k
        Ff = F.reshape(-1)
        acc = torch.zeros((len(idx), 3), device=DEV); cnt = torch.zeros(len(idx), device=DEV)
        i, j, k = idx.T
        for ax in range(3):
            o = [a for a in range(3) if a != ax]
            for u in (0, 1):
                for v in (0, 1):
                    q = [i, j, k]; q[o[0]] = q[o[0]] + u; q[o[1]] = q[o[1]] + v
                    a = Ff[flat(*q)]; q2 = list(q); q2[ax] = q2[ax] + 1; b = Ff[flat(*q2)]
                    m = (a < 0) != (b < 0); t = a / (a - b)
                    p = torch.zeros((len(idx), 3), device=DEV); p[:, o[0]] = u; p[:, o[1]] = v; p[:, ax] = t
                    acc[m] += p[m]; cnt[m] += 1
        V = (idx.float() + acc / cnt[:, None])
        lab = L[i, j, k]
        quads = []
        for ax in range(3):
            o = [(ax + 1) % 3, (ax + 2) % 3]
            sl0 = [slice(1, n - 1) for n in F.shape]; sl1 = list(sl0)
            sl0[ax] = slice(0, F.shape[ax] - 1); sl1[ax] = slice(1, F.shape[ax])
            a, b = S[tuple(sl0)], S[tuple(sl1)]
            e = torch.nonzero(a != b)
            sgn = a[e[:, 0], e[:, 1], e[:, 2]]
            base = e + torch.tensor([0 if d == ax else 1 for d in range(3)], device=DEV)
            def at(du, dv):
                q = base.clone(); q[:, o[0]] -= du; q[:, o[1]] -= dv
                return vid[q[:, 0], q[:, 1], q[:, 2]]
            Q = torch.stack([at(1, 1), at(0, 1), at(0, 0), at(1, 0)], 1)
            Q[~sgn] = Q[~sgn].flip(1)
            quads.append(Q)
        Q = torch.cat(quads)
        # newton steps to the zero set
        G = F[None, None]
        size = torch.tensor([nx, ny, nz], device=DEV, dtype=torch.float32)
        def fs(p):
            g = (p / (size - 1) * 2 - 1).flip(-1)[None, None, None]
            return torch.nn.functional.grid_sample(G, g, align_corners=True, mode="bilinear", padding_mode="border")[0, 0, 0, 0]
        for _ in range(newton):
            f = fs(V); g = torch.stack([(fs(V + d) - fs(V - d)) for d in torch.eye(3, device=DEV) * 0.75], 1) / 1.5
            st = f[:, None] * g / (g * g).sum(1, keepdim=True).clamp(min=1e-8)
            ln = st.norm(dim=1, keepdim=True); V = V - st * (0.4 / ln.clamp(min=1e-6)).clamp(max=1)
        P = V.cpu().numpy().astype(np.float64) * h + lo
        return P, Q.cpu().numpy(), lab.cpu().numpy()


def quads_to_tris(P, Q):
    d1 = np.linalg.norm(P[Q[:, 0]] - P[Q[:, 2]], axis=1); d2 = np.linalg.norm(P[Q[:, 1]] - P[Q[:, 3]], axis=1)
    a = d1 <= d2
    return np.concatenate([Q[a][:, [0, 1, 2]], Q[a][:, [0, 2, 3]], Q[~a][:, [0, 1, 3]], Q[~a][:, [1, 2, 3]]])


# ---- shapes -------------------------------------------------------------------------------------------------
def T(a): return torch.as_tensor(np.asarray(a), dtype=torch.float32, device=DEV)


def endcap(t, rng, cap):
    """0 inside the range, grows to 1 over `cap` metres outside: closes a loft with a rounded end"""
    a, b = cap if isinstance(cap, tuple) else (cap, cap)          # (low end, high end)
    return ((t - rng[1] + b).clamp(min=0) / b) ** 2 + ((rng[0] + a - t).clamp(min=0) / a) ** 2


def loft_x(top, bot, hw, zc, nt, nb, cy=None, rng=None, cap=.05):
    """Tube along x. All arguments are functions of x (numpy): upper and lower profile, half width, height of the widest place,
    superellipse exponents of the upper and lower half (2 = ellipse, 3 = boxy, 1.6 = ridge)."""
    def fn(x, y, z):
        xs = x[:, 0, 0].cpu().numpy(); g = lambda f: T(f(xs))[:, None, None]
        zz, hh = g(zc), g(hw).clamp(min=1e-3)
        up = (z - zz) / (g(top) - zz).clamp(min=1e-3); dn = (zz - z) / (zz - g(bot)).clamp(min=1e-3)
        yy = y if cy is None else (y - g(cy)).abs()
        u = (yy / hh).clamp(min=1e-4); f = 0
        a, b = g(nt), g(nb)
        fu = (u ** a + up.clamp(min=0) ** a) ** (1 / a); fd = (u ** b + dn.clamp(min=0) ** b) ** (1 / b)
        f = torch.where(up > 0, fu, fd)
        if rng: f = torch.sqrt(f * f + endcap(x, rng, cap))
        return f - 1
    return fn


def loft_z(front, back, inner, outer, n=None, rng=None, cap=.12):
    """Column along z (legs): x limits front/back, y limits inner/outer as functions of z."""
    def fn(x, y, z):
        zs = z[0, 0].cpu().numpy(); g = lambda f: T(f(zs))[None, None, :]
        f, b, i, o = g(front), g(back), g(inner), g(outer)
        u = ((x - (f + b) / 2) / ((f - b) / 2).clamp(min=1e-3)).abs().clamp(min=1e-4)
        v = ((y - (i + o) / 2) / ((o - i) / 2).clamp(min=1e-3)).abs().clamp(min=1e-4)
        m = g(n) if n is not None else 2.3
        f = (u ** m + v ** m) ** (1 / m)
        if rng: f = torch.sqrt(f * f + endcap(z, rng, cap))
        return f - 1
    return fn


def ellipsoid(c, r, R=None):
    c, r = np.asarray(c, float), np.asarray(r, float)
    def fn(x, y, z):
        d = [x - c[0], y - c[1], z - c[2]]
        if R is not None: d = [sum(d[j] * float(R[j][i]) for j in range(3)) for i in range(3)]
        return torch.sqrt((d[0] / r[0]) ** 2 + (d[1] / r[1]) ** 2 + (d[2] / r[2]) ** 2) - 1
    return fn


def tube(pts, rad, samples=24, flat=None):
    """Round tube along a smooth curve through pts with radii rad (rounded ends). Exact distance, use raw=True."""
    pts = np.asarray(pts, float); rad = np.asarray(rad, float)
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    s = np.linspace(0, t[-1], samples)
    from scipy.interpolate import make_interp_spline
    k = min(3, len(pts) - 1)
    c = make_interp_spline(t, pts, k=k)(s); r = PchipInterpolator(t, rad)(s) if len(pts) > 2 else np.interp(s, t, rad)
    def fn(x, y, z):
        best = None
        for a, b, ra, rb in zip(c[:-1], c[1:], r[:-1], r[1:]):
            ab = b - a; l2 = float(ab @ ab) + 1e-12
            dx, dy, dz = x - a[0], y - a[1], z - a[2]
            q = ((dx * ab[0] + dy * ab[1] + dz * ab[2]) / l2).clamp(0, 1)
            d = torch.sqrt((dx - q * ab[0]) ** 2 + (dy - q * ab[1]) ** 2 + (dz - q * ab[2]) ** 2) - (ra + (rb - ra) * q)
            best = d if best is None else torch.minimum(best, d)
        return best
    fn.box = ((c - r[:, None]).min(0), (c + r[:, None]).max(0)); fn.c = c; fn.r = r
    return fn


def shell(S, thick):
    """Thin shell around a sampled surface S (nu,nv,3) with half thickness (nu,nv). Distance to a dense point cloud, use raw=True."""
    from scipy.spatial import cKDTree
    import torch.nn.functional as Fn
    up = lambda A, m: Fn.interpolate(T(A).permute(2, 0, 1)[None], scale_factor=m, mode="bicubic", align_corners=True)[0].permute(1, 2, 0).cpu().numpy()
    D = up(np.concatenate([S, thick[..., None]], 2), 4); X = D[..., :3].reshape(-1, 3); th = D[..., 3].reshape(-1)
    gu = np.gradient(D[..., :3], axis=0); gv = np.gradient(D[..., :3], axis=1)
    n = np.cross(gu, gv).reshape(-1, 3); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    tree = cKDTree(X)
    def fn(x, y, z):
        sh = (x.shape[0], y.shape[1], z.shape[2])
        q = torch.stack([x.expand(sh), y.expand(sh), z.expand(sh)], -1).reshape(-1, 3).cpu().numpy()
        d, i = tree.query(q, distance_upper_bound=0.35, workers=4)
        ok = np.isfinite(d); r = np.full(len(q), 0.35, np.float32)
        j = i[ok]; r[ok] = d[ok] - th[j]
        return T(r).reshape(sh)
    fn.box = (X.min(0) - th.max(), X.max(0) + th.max()); fn.points = X
    return fn
