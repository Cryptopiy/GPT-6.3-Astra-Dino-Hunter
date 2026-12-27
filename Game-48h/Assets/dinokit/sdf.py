"""Implicit sculpting on the GPU. Frame: metres, X forward, Y left, Z up (right-handed, as Blender).

Every primitive is a callable p (N,3) -> distance (N,), good to first order near its surface. Smooth unions join them.
mesh(f, lo, hi, h) evaluates only the blocks near the surface and returns a closed triangle mesh (surface nets).
"""
import numpy as np
import torch
from scipy.interpolate import PchipInterpolator, RBFInterpolator

DEV = "cuda" if torch.cuda.is_available() else "cpu"
_ready = False


def T(a):
    global _ready
    if not _ready and DEV == "cuda":
        torch.cuda.set_per_process_memory_fraction(0.25)      # the card is shared: stay below 3 GB
    _ready = True
    return torch.as_tensor(np.asarray(a, np.float32), device=DEV)


# ------------------------------------------------------------------ combining
def smin(a, b, k):
    h = torch.clamp(k - (a - b).abs(), min=0) / k
    return torch.minimum(a, b) - h * h * h * k / 6


def smax(a, b, k):
    return -smin(-a, -b, k)


def carve(a, b, k=0.01):
    """a without b"""
    return smax(a, -b, k)


def sabs(y, e=0.02):
    """|y| without a crease on the middle plane"""
    return torch.sqrt(y * y + e * e) - e * 0


def left(p, e=0.0):
    """mirror the right half onto the left one"""
    q = p.clone()
    q[:, 1] = sabs(p[:, 1], e) if e else p[:, 1].abs()
    return q


# ------------------------------------------------------------------ primitives
class Prim:
    lo = hi = None      # bounding box (numpy), used to skip far blocks

    def __call__(self, p):
        if self.lo is not None:
            a, b = p.min(0)[0].cpu().numpy(), p.max(0)[0].cpu().numpy()
            gap = np.maximum(np.maximum(self.lo - b, a - self.hi), 0)
            g = float(np.linalg.norm(gap))
            if g > 0.35:
                return torch.full((len(p),), g, device=p.device)
        return self.f(p)


class Loft(Prim):
    """Body tube along X. rows: x, top, bottom, half width, height of the widest point (0..1 from bottom), [exponent top, exponent bottom]"""

    def __init__(self, rows, n=1024, round_ends=True, defn=2.2):
        r = np.array([list(q) + [defn] * (7 - len(q)) for q in rows], float)
        r = r[np.argsort(r[:, 0])]
        x = np.linspace(r[0, 0], r[-1, 0], n)
        c = PchipInterpolator(r[:, 0], r[:, 1:])(x)
        top, bot, w, hc, nt, nb = c.T
        zc = bot + (top - bot) * hc
        self.x0, self.x1, self.n = x[0], x[-1], n
        self.tab = T(np.stack([zc, np.maximum(top - zc, 1e-3), np.maximum(zc - bot, 1e-3), np.maximum(w, 1e-3), nt, nb], 1))
        self.lo = np.array([x[0], -w.max(), bot.min()])
        self.hi = np.array([x[-1], w.max(), top.max()])
        self.ends = (min(w[0], (top - bot)[0] / 2), min(w[-1], (top - bot)[-1] / 2))

    def r(self, x, y, z):
        u = ((x - self.x0) / (self.x1 - self.x0) * (self.n - 1)).clamp(0, self.n - 1.001)
        i = u.long()
        f = (u - i)[:, None]
        c = self.tab[i] * (1 - f) + self.tab[i + 1] * f
        dz = z - c[:, 0]
        up = dz > 0
        h = torch.where(up, c[:, 1], c[:, 2])
        n = torch.where(up, c[:, 4], c[:, 5])
        a, b = (y.abs() / c[:, 3]).clamp(1e-5), (dz.abs() / h).clamp(1e-5)
        return (a ** n + b ** n) ** (1 / n), torch.minimum(c[:, 3], h)

    def f(self, p):
        x, y, z = p.unbind(1)
        xc = x.clamp(self.x0, self.x1)
        r, m = self.r(xc, y, z)
        e = 2e-3
        gx = (self.r(xc + e, y, z)[0] - self.r(xc - e, y, z)[0]) / (2 * e)
        gy = (self.r(xc, y + e, z)[0] - r) / e
        gz = (self.r(xc, y, z + e)[0] - r) / e
        g = torch.sqrt(gx * gx + gy * gy + gz * gz).clamp(min=0.3 / m)
        d = torch.maximum((r - 1) / g, -m)
        dx = (x - xc).abs()
        return torch.where(dx > 0, torch.sqrt(d.clamp(min=0) ** 2 + dx * dx) + torch.where(d < 0, 0 * d, 0 * d), d)


def spline(pts, n):
    """centripetal-ish Catmull-Rom through the rows of pts, n samples; the parameter follows the chord length"""
    pts = np.asarray(pts, float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts[:, :3], axis=0), axis=1))]
    s /= s[-1]
    t = np.linspace(0, 1, n)
    if len(pts) == 2:
        return pts[0] + (pts[1] - pts[0]) * t[:, None], t
    from scipy.interpolate import CubicSpline
    out = np.empty((n, pts.shape[1]))
    out[:, :3] = CubicSpline(s, pts[:, :3], bc_type="natural")(t)
    if pts.shape[1] > 3:
        out[:, 3:] = PchipInterpolator(s, pts[:, 3:])(t)
    return out, t


class Tube(Prim):
    """Tube along a spline. rows: x, y, z, r_front, r_back, r_out, r_in (front = the direction `up`, out = +Y side). Missing radii copy the first.
    caps: length of the rounded ends in units of the mean end radius."""

    def __init__(self, rows, up=(1, 0, 0), n=40, caps=(1.0, 1.0), power=2.0):
        r = [list(q) for q in rows]
        for q in r:
            if len(q) == 4:
                q += [q[3]] * 3
            elif len(q) == 5:          # front/back, side
                q[3:] = [q[3], q[3], q[4], q[4]]
        c, _ = spline(np.array(r, float), n + 1)
        c[:, 3:] = np.maximum(c[:, 3:], 1e-3)
        self.c = T(c)
        P = c[:, :3]
        t = np.gradient(P, axis=0)
        t /= np.linalg.norm(t, axis=1)[:, None]
        u = np.asarray(up, float)[None] - t * (t @ np.asarray(up, float))[:, None]
        u /= np.linalg.norm(u, axis=1)[:, None]
        o = np.cross(t, u)
        # Interpolate a continuous frame. Flipping the side at every knot
        # can cancel the normal halfway through a tight bend, extruding
        # thin spikes from a brow or a curled claw. Pick the outside on
        # the interpolated frame when assigning asymmetric radii.
        self.t, self.u, self.o = T(t), T(u), T(o)
        self.caps, self.pw = caps, power
        m = c[:, 3:].max(1)[:, None] * 1.2
        self.lo, self.hi = (P - m).min(0), (P + m).max(0)
        self.P = P

    def f(self, p, want=False):
        c = self.c
        a, b = c[:-1, :3], c[1:, :3]
        ab = b - a
        L2 = (ab * ab).sum(1)
        best = None
        for i in range(0, len(p), 400_000):
            q = p[i:i + 400_000]
            s = ((q @ ab.T) - (a * ab).sum(1)) / L2
            s = s.clamp(0, 1)
            d2 = (q * q).sum(1, keepdim=True) - 2 * (q @ a.T) + (a * a).sum(1) - 2 * s * ((q @ ab.T) - (a * ab).sum(1)) + s * s * L2
            k = d2.argmin(1)
            r = (k, s.gather(1, k[:, None])[:, 0])
            best = r if best is None else (torch.cat([best[0], r[0]]), torch.cat([best[1], r[1]]))
        k, s = best
        s1 = s[:, None]
        lerp = lambda X: X[k] * (1 - s1) + X[k + 1] * s1
        C = lerp(c)
        t, u, o = lerp(self.t), lerp(self.u), lerp(self.o)
        v = p - C[:, :3]
        x, y, z = (v * u).sum(1), (v * o).sum(1), (v * t).sum(1)
        ra = torch.where(x > 0, C[:, 3], C[:, 4])
        rb = torch.where(y * (o[:, 1] + 1.e-9) > 0, C[:, 5], C[:, 6])
        rm = 0.5 * (ra + rb)
        first = (k == 0) & (s <= 0)
        last = (k == len(c) - 2) & (s >= 1)
        rc = torch.where(first, rm * self.caps[0], torch.where(last, rm * self.caps[1], rm))
        n = self.pw
        if n == 2:
            q = torch.sqrt((x / ra) ** 2 + (y / rb) ** 2 + (z / rc) ** 2 + 1e-12)
            g = torch.sqrt((x / ra ** 2) ** 2 + (y / rb ** 2) ** 2 + (z / rc ** 2) ** 2 + 1e-12) / q
        else:
            A, B, D = (x / ra).abs().clamp(1e-5), (y / rb).abs().clamp(1e-5), (z / rc).abs().clamp(1e-5)
            S = A ** n + B ** n + D ** n
            q = S ** (1 / n)
            g = torch.sqrt((A ** (n - 1) / ra) ** 2 + (B ** (n - 1) / rb) ** 2 + (D ** (n - 1) / rc) ** 2) * S ** (1 / n - 1)
        d = torch.maximum((q - 1) / g, -torch.minimum(ra, rb))
        # radius slope along the tube
        dr = ((c[1:, 3:].mean(1) - c[:-1, 3:].mean(1)) / torch.sqrt(L2))[k]
        d = d / torch.sqrt(1 + torch.where(first | last, 0 * dr, dr) ** 2)
        if want:
            return d, (k + s) / (len(c) - 1)
        return d


class Ellipsoid(Prim):
    def __init__(self, c, r, R=None):
        self.c, self.r = T(c), T(r)
        self.R = None if R is None else T(R)      # columns = axes
        m = max(r)
        self.lo, self.hi = np.array(c) - m, np.array(c) + m

    def f(self, p):
        v = p - self.c
        if self.R is not None:
            v = v @ self.R
        k0 = torch.sqrt(((v / self.r) ** 2).sum(1) + 1e-12)
        k1 = torch.sqrt(((v / self.r ** 2) ** 2).sum(1) + 1e-12)
        return torch.maximum(k0 * (k0 - 1) / k1, -self.r.min().expand(len(p)))


class Sheet(Prim):
    """A curved plate x = X(y, z) (for a frill): control points (y, z, x) of the middle surface, closed outline in the (y, z) plane,
    thickness as function of the distance to the outline. |y| symmetric."""

    def __init__(self, ctrl, outline, thick, smooth=0.0, res=0.005, rim_k=0.05):
        c = np.array(ctrl, float)
        m = c[c[:, 0] > 1e-6] * [-1, 1, 1]
        c = np.vstack([c, m])
        o = np.array(outline, float)
        pad = 0.3
        self.lo2, self.hi2 = o.min(0) - pad, o.max(0) + pad
        ny, nz = [int(np.ceil((self.hi2[i] - self.lo2[i]) / res)) + 1 for i in (0, 1)]
        Y, Z = np.meshgrid(np.linspace(self.lo2[0], self.hi2[0], ny), np.linspace(self.lo2[1], self.hi2[1], nz), indexing="ij")
        X = RBFInterpolator(c[:, :2], c[:, 2], kernel="thin_plate_spline", smoothing=smooth)(np.c_[Y.ravel(), Z.ravel()]).reshape(ny, nz)
        from matplotlib.path import Path
        ins = Path(o).contains_points(np.c_[Y.ravel(), Z.ravel()]).reshape(ny, nz)
        from scipy.ndimage import distance_transform_edt as edt
        dy = (self.hi2 - self.lo2) / [ny - 1, nz - 1]
        E = np.where(ins, -edt(ins, sampling=dy) + dy[0] / 2, edt(~ins, sampling=dy) - dy[0] / 2)
        from scipy.ndimage import gaussian_filter
        E = gaussian_filter(E, 2.0)
        gy, gz = np.gradient(X, *dy)
        cs = 1 / np.sqrt(1 + gy ** 2 + gz ** 2)
        # true distance from the rim on the slanted surface: stretch by the slope across the rim
        ey, ez = np.gradient(E, *dy)
        nrm = np.hypot(ey, ez) + 1e-6
        slope = (gy * ey + gz * ez) / nrm
        st = np.sqrt(1 + slope ** 2)
        dist = np.array(thick, float)      # rows: distance inside from the rim, half thickness
        E = np.where(E > -0.12, E * gaussian_filter(st, 2.0), E * 1.2)
        t = gaussian_filter(np.interp(np.maximum(-E, 0), dist[:, 0], dist[:, 1]), 5.0)
        self.tab = T(np.stack([X, cs, E, t]))[None]
        self.rim_k = rim_k
        self.lo = np.array([X[E < 0.05].min() - 0.15, self.lo2[0] + pad - 0.05, self.lo2[1] + pad - 0.05])
        self.hi = np.array([X[E < 0.05].max() + 0.15, self.hi2[0] - pad + 0.05, self.hi2[1] - pad + 0.05])
        self.grid = (Y, Z, X, E)

    def sample(self, p):
        g = torch.stack([(p[:, 2] - float(self.lo2[1])) / float(self.hi2[1] - self.lo2[1]), (p[:, 1] - float(self.lo2[0])) / float(self.hi2[0] - self.lo2[0])], 1) * 2 - 1
        return torch.nn.functional.grid_sample(self.tab, g[None, None], align_corners=True, padding_mode="border")[0, :, 0]

    def f(self, p):
        X, cs, E, t = self.sample(p)
        d = (p[:, 0] - X) * cs
        # rounded plate: 2D box in (d, E)
        k = torch.minimum(t, torch.full_like(t, self.rim_k))
        # outside of the table: at least the way to it
        oy = torch.maximum(float(self.lo2[0]) - p[:, 1], p[:, 1] - float(self.hi2[0])).clamp(min=0)
        oz = torch.maximum(float(self.lo2[1]) - p[:, 2], p[:, 2] - float(self.hi2[1])).clamp(min=0)
        E = E + oy + oz
        qx, qy = d.abs() - (t - k), E + k
        return torch.sqrt(qx.clamp(min=0) ** 2 + qy.clamp(min=0) ** 2) + torch.maximum(qx, qy).clamp(max=0) - k

    def x_at(self, y, z):
        return self.sample(T(np.c_[np.zeros_like(y), y, z]))[0].cpu().numpy()


def polydist(p, pts):
    """distance to a 3D polyline"""
    c = T(np.asarray(pts))
    a, ab = c[:-1], c[1:] - c[:-1]
    s = (((p[:, None] - a) * ab).sum(-1) / (ab * ab).sum(-1)).clamp(0, 1)
    return (p[:, None] - a - s[..., None] * ab).norm(dim=-1).min(1)[0]


def plane_dist(p, pts, axes=(0, 2)):
    """distance to a polyline in one projection"""
    c = pts if torch.is_tensor(pts) else T(pts)
    q = p[:, list(axes)]
    a, ab = c[:-1], c[1:] - c[:-1]
    s = (((q[:, None] - a) * ab).sum(-1) / (ab * ab).sum(-1)).clamp(0, 1)
    return (q[:, None] - a - s[..., None] * ab).norm(dim=-1).min(1)[0]


def ring(c, axis, R, r, n=36, squash=1.0):
    """torus around `axis`"""
    c, a = np.asarray(c, float), np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    u = np.cross(a, [0.3, 0.9, 0.1])
    u /= np.linalg.norm(u)
    v = np.cross(a, u)
    R = np.broadcast_to(R, (2,))
    t = np.linspace(0, 2 * np.pi, n + 1)

    class Ring(Prim):
        def __init__(self):
            self.lo, self.hi = c - max(R) - r, c + max(R) + r
            self.M, self.c = T(np.stack([u, v, a])), T(c)

        def f(self, p):
            q = (p - self.c) @ self.M.T
            rho = torch.sqrt((q[:, 0] * R[0] / R[0]) ** 2 + (q[:, 1] * R[0] / R[1]) ** 2 + 1e-9)
            return torch.sqrt((rho - float(R[0])) ** 2 + (q[:, 2] / squash) ** 2 + 1e-12) - r

    return Ring()


class Groove:
    """Crease along a spline on the surface: call g(p) >= 0 gives the depth to ADD to the distance."""

    def __init__(self, pts, width, depth, n=24, cusp=True, ends=0.25):
        c, t = spline(np.asarray(pts, float), n + 1)
        self.c, self.w, self.dep, self.cusp = c, width, depth, cusp
        self.env = T(np.clip(np.minimum(t, 1 - t) / max(ends, 1e-3), 0.0, 1))
        self.C = T(c)
        self.lo, self.hi = c.min(0) - 4 * width, c.max(0) + 4 * width

    def __call__(self, p):
        a_, b_ = p.min(0)[0].cpu().numpy(), p.max(0)[0].cpu().numpy()
        if (np.maximum(self.lo - b_, a_ - self.hi) > 0).any():
            return torch.zeros(len(p), device=p.device)
        out = torch.zeros(len(p), device=p.device)
        m = ((p > T(self.lo)) & (p < T(self.hi))).all(1).nonzero()[:, 0]
        if not len(m):
            return out
        q = p[m]
        a, ab = self.C[:-1], self.C[1:] - self.C[:-1]
        s = (((q[:, None] - a) * ab).sum(-1) / (ab * ab).sum(-1)).clamp(0, 1)
        d, k = (q[:, None] - a - s[..., None] * ab).norm(dim=-1).min(1)
        s = s.gather(1, k[:, None])[:, 0]
        e = self.env[k] * (1 - s) + self.env[k + 1] * s
        x = d / self.w
        prof = torch.exp(-x) if self.cusp else torch.exp(-x * x)
        out[m] = prof * self.dep * e
        return out


class Fold:
    """Crease drawn on one projection: pts in the plane of `axes`, active where the coordinate `side` is above `minimum`.
    Adds depth * profile(distance) to the field; lip: height of the bulge on the side of the crease given by its normal."""

    def __init__(self, pts, width, depth, axes=(0, 2), side=1, minimum=0.2, lip=0.0, ends=0.2, n=32):
        c, t = spline(np.c_[np.asarray(pts, float), np.zeros(len(pts))], n + 1)
        self.C, self.ax, self.side, self.m = T(c[:, :2]), list(axes), side, minimum
        self.w, self.dep, self.lip = width, depth, lip
        self.env = T(np.clip(np.minimum(t, 1 - t) / max(ends, 1e-3), 0, 1))
        self.lo, self.hi = c[:, :2].min(0) - 5 * width, c[:, :2].max(0) + 5 * width

    def __call__(self, p):
        q = p[:, self.ax]
        out = torch.zeros(len(p), device=p.device)
        m = ((q > T(self.lo)) & (q < T(self.hi))).all(1) & (p[:, self.side] > self.m)
        i = m.nonzero()[:, 0]
        if not len(i):
            return out
        q = q[i]
        a, ab = self.C[:-1], self.C[1:] - self.C[:-1]
        s = (((q[:, None] - a) * ab).sum(-1) / (ab * ab).sum(-1)).clamp(0, 1)
        v = q[:, None] - a - s[..., None] * ab
        d, k = v.norm(dim=-1).min(1)
        g = lambda X: X.gather(1, k[:, None])[:, 0]
        s = g(s)
        e = self.env[k] * (1 - s) + self.env[k + 1] * s
        x = d / self.w
        y = self.dep * torch.exp(-1.6 * x) * (1 + 0.6 * x)
        if self.lip:
            cr = torch.sign(ab[k, 0] * v[torch.arange(len(k)), k, 1] - ab[k, 1] * v[torch.arange(len(k)), k, 0])
            y = y - self.lip * (cr > 0) * x * torch.exp(1 - x) * (x < 6)
        out[i] = y * e * ((p[i, self.side] - self.m) / 0.1).clamp(0, 1)
        return out


# ------------------------------------------------------------------ meshing
def _tables():
    """crossed edges of a cube -> surface patch, for the 256 sign patterns (manifold dual meshing: one vertex per patch)"""
    cor = [(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
    idx = {c: i for i, c in enumerate(cor)}
    edges = [(a, b) for a in range(8) for b in range(a + 1, 8) if bin(a ^ b).count("1") == 1]
    eid = {e: i for i, e in enumerate(edges)}
    faces = []
    for ax in range(3):
        for s in (0, 1):
            u, w = [k for k in range(3) if k != ax]
            q = []
            for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
                c = [0, 0, 0]
                c[ax], c[u], c[w] = s, a, b
                q.append(idx[tuple(c)])
            faces.append(q)
    tab = -np.ones((256, 12), np.int64)
    for m in range(256):
        neg = [(m >> i) & 1 for i in range(8)]
        cr = [i for i, (a, b) in enumerate(edges) if neg[a] != neg[b]]
        par = {i: i for i in cr}

        def root(i):
            while par[i] != i:
                i = par[i]
            return i
        for q in faces:
            fe = [eid[tuple(sorted((q[k], q[(k + 1) % 4])))] for k in range(4)]
            c = [e for e in fe if e in par]
            if len(c) == 2:
                par[root(c[0])] = root(c[1])
            elif len(c) == 4:       # keep the inside corners apart: join the two edges at each negative corner
                for k in range(4):
                    if neg[q[k]]:
                        par[root(fe[k])] = root(fe[(k - 1) % 4])
        r = sorted({root(i) for i in cr})
        for i in cr:
            tab[m, i] = r.index(root(i))
    return edges, eid, idx, tab


def mesh(f, lo, hi, h, batch=64, verbose=False, reach=0.9):
    """Sparse manifold surface nets of f = 0 in the box, voxel size h. Returns vertices (N,3) and triangles (M,3), counter-clockwise outside."""
    B = 16
    lo = np.asarray(lo, float)
    edges, eid, idx, tab = _tables()
    TAB = torch.tensor(tab, device=DEV)
    nb = np.ceil((np.asarray(hi, float) - lo) / (h * B)).astype(int)
    ijk = np.stack(np.meshgrid(*[np.arange(n) for n in nb], indexing="ij"), -1).reshape(-1, 3)
    key = np.zeros(len(ijk), np.int64)      # keep neighbours together in a batch
    for b in range(8):
        for a in range(3):
            key |= ((ijk[:, a] >> b) & 1).astype(np.int64) << (3 * b + a)
    ijk = ijk[np.argsort(key)]
    keep = []
    with torch.no_grad():
        o = np.stack(np.meshgrid(*[[1 / 6, 0.5, 5 / 6]] * 3, indexing="ij"), -1).reshape(-1, 3)     # probes, so that thin parts are not lost
        for i in range(0, len(ijk), 512):
            q = ijk[i:i + 512]
            d = f(T((q[:, None] + o[None]).reshape(-1, 3) * h * B + lo)).reshape(len(q), 27)
            keep.append(((d.abs().min(1)[0] < h * B * reach) | ((d.min(1)[0] < 0) & (d.max(1)[0] > 0))).cpu().numpy())
        ijk = ijk[np.concatenate(keep)]
        gT = T(np.stack(np.meshgrid(*[np.arange(B + 1)] * 3, indexing="ij"), -1).reshape(-1, 3))
        N = nb * B + 2
        ck = lambda c: (c[:, 0].long() * int(N[1]) + c[:, 1].long()) * int(N[2]) + c[:, 2].long()
        corners = torch.tensor([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], device=DEV, dtype=torch.float32)
        ea, eb = torch.tensor([e[0] for e in edges], device=DEV), torch.tensor([e[1] for e in edges], device=DEV)
        pw = 2 ** torch.arange(8, device=DEV)
        cells, conf, verts, vkey, quads, qedge = [], [], [], [], [], []
        for i in range(0, len(ijk), batch):
            q = ijk[i:i + batch]
            base = T(q * B * h + lo)
            d = f((base[:, None] + gT[None] * h).reshape(-1, 3)).reshape(len(q), B + 1, B + 1, B + 1)
            d = torch.where(d.abs() < 1e-7, torch.full_like(d, 1e-7), d)
            C = torch.stack([d[:, x:B + x, y:B + y, z:B + z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], -1)
            neg = (C < 0).sum(-1)
            act = ((neg > 0) & (neg < 8)).nonzero()
            if not len(act):
                continue
            v = C[act[:, 0], act[:, 1], act[:, 2], act[:, 3]]
            m = ((v < 0) * pw).sum(1)
            g = TAB[m]                                             # (n,12) patch of each crossed edge, -1 = not crossed
            va, vb = v[:, ea], v[:, eb]
            t = torch.where(g >= 0, va / (va - vb), 0 * va)[..., None]
            x = corners[ea] * (1 - t) + corners[eb] * t            # crossing points
            bi = T(q).long()[act[:, 0]] * B + act[:, 1:]
            k = ck(bi)
            cells.append(k.cpu())
            conf.append(m.cpu())
            for p in range(int(g.max()) + 1):
                s = (g == p)
                w = s.sum(1)
                r = w > 0
                c = (x * s[..., None]).sum(1)[r] / w[r][:, None]
                verts.append(((bi[r] + c) * h + T(lo)).cpu())
                vkey.append((k[r] * 4 + p).cpu())
            for ax, cb in ((0, 4), (1, 2), (2, 1)):
                e = (v[:, 0] < 0) != (v[:, cb] < 0)
                bb = bi[e]
                u, w2 = [(1, 2), (2, 0), (0, 1)][ax]
                du = torch.zeros(3, dtype=torch.long, device=DEV)
                dw = du.clone()
                du[u] = 1
                dw[w2] = 1
                qd = torch.stack([ck(bb - du - dw), ck(bb - dw), ck(bb), ck(bb - du)], 1)
                # the same edge seen from the four cells
                le = []
                for off in (du + dw, dw, 0 * du, du):
                    a = off.cpu().numpy()
                    b = a.copy()
                    b[ax] += 1
                    le.append(eid[tuple(sorted((idx[tuple(a)], idx[tuple(b)])))])
                le = torch.tensor(le, device=DEV).expand(len(qd), 4).clone()
                fl = v[e, 0] >= 0
                qd[fl], le[fl] = qd[fl].flip(1), le[fl].flip(1)
                quads.append(qd.cpu())
                qedge.append(le.cpu())
    if DEV == "cuda":
        torch.cuda.empty_cache()
    cells, conf = torch.cat(cells).numpy(), torch.cat(conf).numpy()
    o = np.argsort(cells)
    cells, conf = cells[o], conf[o]
    verts, vkey = torch.cat(verts).numpy(), torch.cat(vkey).numpy()
    o = np.argsort(vkey)
    verts, vkey = verts[o], vkey[o]
    quads, qedge = torch.cat(quads).numpy(), torch.cat(qedge).numpy()
    c = np.searchsorted(cells, quads).clip(0, len(cells) - 1)
    ok = (cells[c] == quads).all(1)
    if verbose or (~ok).any():
        print(f"surface nets: {len(ijk)} blocks, {len(verts)} vertices, {(~ok).sum()} open quads")
    c, quads, qedge = c[ok], quads[ok], qedge[ok]
    ix = np.searchsorted(vkey, quads * 4 + tab[conf[c], qedge])
    a = np.linalg.norm(verts[ix[:, 0]] - verts[ix[:, 2]], axis=1)
    b = np.linalg.norm(verts[ix[:, 1]] - verts[ix[:, 3]], axis=1)
    s = a <= b                                                     # shorter diagonal
    t = np.vstack([ix[s][:, [0, 1, 2]], ix[s][:, [0, 2, 3]], ix[~s][:, [0, 1, 3]], ix[~s][:, [1, 2, 3]]])
    return verts.astype(np.float32), t.astype(np.int32)


def evaluate(f, p, chunk=600_000):
    p = np.asarray(p, np.float32)
    o = []
    with torch.no_grad():
        for i in range(0, len(p), chunk):
            o.append(f(T(p[i:i + chunk])).cpu().numpy())
    return np.concatenate(o)


def gradient(f, p, e=1e-3):
    g = np.stack([evaluate(f, p + d) - evaluate(f, p - d) for d in np.eye(3, dtype=np.float32) * e], 1) / (2 * e)
    return g


def project(f, p, it=4):
    for _ in range(it):
        g = gradient(f, p)
        n2 = (g * g).sum(1, keepdims=True).clip(0.05)
        p = p - evaluate(f, p)[:, None] * g / n2
    return p.astype(np.float32)
