"""Signed distance modelling on the GPU (torch) and a sparse surface-net mesher. Units: centimetres.

A shape is a function f(p) -> d with p (N,3). Negative inside. Everything has rounded edges because the
unions and cuts use circular fillets, so the bevels of the rifle are real geometry with exact normals.
"""
import math
import os
import time

import numpy as np
import torch

DEV = os.environ.get("RIFLE_DEV") or ("cuda" if torch.cuda.is_available() else "cpu")
if DEV == "cuda":
    torch.cuda.set_per_process_memory_fraction(0.18)      # 2 GB of the shared card
torch.set_grad_enabled(False)


def T(x):
    return torch.as_tensor(x, dtype=torch.float32, device=DEV)


def dot(q, v):
    v = np.asarray(v, np.float64)
    return q[:, 0] * float(v[0]) + q[:, 1] * float(v[1]) + q[:, 2] * float(v[2])      # no BLAS: its setup fails when the shared card is full


# ---- combinations -------------------------------------------------------------------------------
def union(*d):
    r = d[0]
    for x in d[1:]:
        r = torch.minimum(r, x)
    return r


def inter(*d):
    r = d[0]
    for x in d[1:]:
        r = torch.maximum(r, x)
    return r


def cut(a, b):
    return torch.maximum(a, -b)


def rinter(a, b, r):
    """Intersection with a rounded edge of radius r."""
    u, v = torch.clamp(a + r, min=0), torch.clamp(b + r, min=0)
    return torch.minimum(torch.maximum(a, b), torch.full_like(a, -r)) + torch.sqrt(u * u + v * v)


def rcut(a, b, r):
    return rinter(a, -b, r)


def runion(a, b, r):
    """Union with a circular fillet of radius r in the corner."""
    return -rinter(-a, -b, r)


def cinter(a, b, r):
    """Intersection with a 45 degree chamfer."""
    return torch.maximum(torch.maximum(a, b), (a + b + r) * 0.70710678)


def smin(a, b, k):
    h = torch.clamp(k - (a - b).abs(), min=0) / k
    return torch.minimum(a, b) - h * h * h * k / 6


def smax(a, b, k):
    return -smin(-a, -b, k)


# ---- 2D ----------------------------------------------------------------------------------------
def box2(u, v, hu, hv, r=0.0):
    a, b = u.abs() - hu + r, v.abs() - hv + r
    return torch.sqrt(torch.clamp(a, min=0) ** 2 + torch.clamp(b, min=0) ** 2) + torch.clamp(torch.maximum(a, b), max=0) - r


def poly2(u, v, pts):
    """Exact signed distance to a closed polygon (list of (u,v))."""
    P = np.asarray(pts, np.float64)
    n = len(P)
    if n > 6 and len(u) * n < 9_000_000:          # all edges at once: far fewer GPU calls for small batches
        a, b = T(P), T(np.roll(P, 1, 0))
        e = b - a
        wx, wy = u[:, None] - a[:, 0], v[:, None] - a[:, 1]
        t = torch.clamp((wx * e[:, 0] + wy * e[:, 1]) / (e * e).sum(1).clamp(min=1e-12), 0, 1)
        d = ((wx - e[:, 0] * t) ** 2 + (wy - e[:, 1] * t) ** 2).amin(1)
        c1, c2, c3 = wy >= 0, v[:, None] < b[:, 1], e[:, 0] * wy > e[:, 1] * wx
        flip = ((c1 & c2 & c3) | (~c1 & ~c2 & ~c3)).sum(1) % 2 == 1
        return torch.where(flip, -torch.sqrt(d), torch.sqrt(d))
    d = torch.full_like(u, 1e9)
    s = torch.ones_like(u)
    j = n - 1
    for i in range(n):
        ex, ey = float(P[j, 0] - P[i, 0]), float(P[j, 1] - P[i, 1])
        wx, wy = u - float(P[i, 0]), v - float(P[i, 1])
        t = torch.clamp((wx * ex + wy * ey) / (ex * ex + ey * ey + 1e-12), 0, 1)
        bx, by = wx - ex * t, wy - ey * t
        d = torch.minimum(d, bx * bx + by * by)
        c1, c2, c3 = wy >= 0, v < float(P[j, 1]), ex * wy > ey * wx
        flip = (c1 & c2 & c3) | (~c1 & ~c2 & ~c3)
        s = torch.where(flip, -s, s)
        j = i
    return s * torch.sqrt(d)


def spline(pts, n=12, closed=False):
    """Centripetal Catmull-Rom polyline through pts (M,k)."""
    P = np.asarray(pts, np.float64)
    if closed:
        Q = np.vstack([P[-1], P, P[0], P[1]])
    else:
        Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(1, len(Q) - 2):
        p0, p1, p2, p3 = Q[i - 1:i + 3]
        t0 = 0.0
        t1 = t0 + max(np.linalg.norm(p1 - p0), 1e-6) ** 0.5
        t2 = t1 + max(np.linalg.norm(p2 - p1), 1e-6) ** 0.5
        t3 = t2 + max(np.linalg.norm(p3 - p2), 1e-6) ** 0.5
        for t in np.linspace(t1, t2, n, endpoint=False):
            a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
            a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
            b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
            out.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    if not closed:
        out.append(P[-1])
    return np.array(out)


class Curve:
    """Smooth 1D function through (x, y) knots, monotone cubic (PCHIP), evaluated from a fine table."""

    def __init__(self, *knots, n=4096):
        from scipy.interpolate import PchipInterpolator
        k = np.asarray(knots, np.float64)
        self.x0, self.x1 = float(k[0, 0]), float(k[-1, 0])
        self.f = PchipInterpolator(k[:, 0], k[:, 1])
        xs = np.linspace(self.x0, self.x1, n)
        ys = self.f(xs)
        # a light blur removes the curvature jumps of the cubic pieces
        w = np.exp(-0.5 * (np.arange(-120, 121) / 45.0) ** 2)
        ys = np.convolve(np.pad(ys, 120, mode="reflect", reflect_type="odd"), w / w.sum(), "valid")
        self.tab, self.n, self.ys = T(ys), n, ys

    def __call__(self, x):
        if not torch.is_tensor(x):
            return float(np.interp(x, np.linspace(self.x0, self.x1, self.n), self.ys))
        t = torch.clamp((x - self.x0) / (self.x1 - self.x0), 0, 1) * (self.n - 1)
        i = torch.clamp(t.long(), 0, self.n - 2)
        w = t - i
        return self.tab[i] * (1 - w) + self.tab[i + 1] * w


# ---- 3D ----------------------------------------------------------------------------------------
def ax(p, c=(0, 0, 0)):
    return p[:, 0] - c[0], p[:, 1] - c[1], p[:, 2] - c[2]


def box(p, c, h, r=0.0):
    x, y, z = ax(p, c)
    a, b, d = x.abs() - h[0] + r, y.abs() - h[1] + r, z.abs() - h[2] + r
    o = torch.sqrt(torch.clamp(a, min=0) ** 2 + torch.clamp(b, min=0) ** 2 + torch.clamp(d, min=0) ** 2)
    return o + torch.clamp(torch.maximum(a, torch.maximum(b, d)), max=0) - r


def aabb(p, lo, hi, r=0.0):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    return box(p, (lo + hi) / 2, (hi - lo) / 2, r)


def extrude(d2, w, h, r=0.0):
    """2D distance d2, extruded along coordinate w to |w| <= h with rounded edges."""
    a, b = d2 + r, w.abs() - h + r
    return torch.sqrt(torch.clamp(a, min=0) ** 2 + torch.clamp(b, min=0) ** 2) + torch.clamp(torch.maximum(a, b), max=0) - r


def cylx(p, x0, x1, r, y=0.0, z=0.0, e=0.0):
    rr = torch.sqrt((p[:, 1] - y) ** 2 + (p[:, 2] - z) ** 2) - r
    return extrude(rr, p[:, 0] - (x0 + x1) / 2, (x1 - x0) / 2, e)


def cyly(p, y0, y1, r, x=0.0, z=0.0, e=0.0):
    rr = torch.sqrt((p[:, 0] - x) ** 2 + (p[:, 2] - z) ** 2) - r
    return extrude(rr, p[:, 1] - (y0 + y1) / 2, (y1 - y0) / 2, e)


def cylz(p, z0, z1, r, x=0.0, y=0.0, e=0.0):
    rr = torch.sqrt((p[:, 0] - x) ** 2 + (p[:, 1] - y) ** 2) - r
    return extrude(rr, p[:, 2] - (z0 + z1) / 2, (z1 - z0) / 2, e)


def cyl(p, a, b, r, e=0.0):
    """Cylinder between two points."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = float(np.linalg.norm(b - a))
    d = (b - a) / L
    q = p - T(a)
    t = dot(q, d)
    rr = torch.sqrt(torch.clamp((q * q).sum(1) - t * t, min=0) + 1e-12) - r
    return extrude(rr, t - L / 2, L / 2, e)


def sphere(p, c, r):
    return torch.linalg.norm(p - T(c), dim=1) - r


def capsule_chain(p, pts, radii, k=0.0):
    """Round tube through points with linearly changing radius."""
    d = None
    if k == 0 and len(pts) > 6 and len(p) * len(pts) < 6_000_000:
        a, r0 = T(pts[:-1]), T(radii[:-1])
        ab, dr = T(pts[1:]) - a, T(radii[1:]) - r0
        w = p[:, None] - a
        t = torch.clamp((w * ab).sum(-1) / (ab * ab).sum(-1), 0, 1)
        return (torch.linalg.norm(w - t[..., None] * ab, dim=-1) - r0 - dr * t).amin(1)
    for i in range(len(pts) - 1):
        a, b = T(pts[i]), T(pts[i + 1])
        ab = b - a
        t = torch.clamp(((p - a) * ab).sum(1) / (ab * ab).sum(), 0, 1)
        q = torch.linalg.norm(p - a - t[:, None] * ab, dim=1) - (radii[i] + (radii[i + 1] - radii[i]) * t)
        d = q if d is None else (torch.minimum(d, q) if k == 0 else smin(d, q, k))
    return d


def rotx(p, deg, z=0.0, y=0.0):
    """Coordinates of p in a frame turned by deg about the X axis through (y, z): inverse rotation of points."""
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    Y, Z = p[:, 1] - y, p[:, 2] - z
    return torch.stack([p[:, 0], c * Y + s * Z + y, -s * Y + c * Z + z], 1)


def roty(p, deg, x=0.0, z=0.0):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    X, Z = p[:, 0] - x, p[:, 2] - z
    return torch.stack([c * X + s * Z + x, p[:, 1], -s * X + c * Z + z], 1)


def wait_commit(gb=4.0, most=1800):
    """Windows refuses allocations when the commit limit of the shared machine is reached: wait for room."""
    import ctypes

    class M(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("tp", "ap", "tc", "ac", "tv", "av", "ax")]
    m = M()
    m.len = ctypes.sizeof(M)
    t0 = time.time()
    while time.time() - t0 < most:
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        if m.ac > gb * 2 ** 30:
            return
        time.sleep(3)


def retry(call, n=30):
    """The graphics card is shared: wait when another program has taken the memory."""
    for k in range(n):
        try:
            return call()
        except RuntimeError as e:
            if k == n - 1 or "unknown" in str(e):
                raise
            torch.cuda.empty_cache()
            wait_commit(3)
            time.sleep(4)


# ---- evaluation and meshing ---------------------------------------------------------------------
def evaluate(f, P, chunk=200_000):
    P = np.asarray(P, np.float32)
    out = np.empty(len(P), np.float32)
    for i in range(0, len(P), chunk):
        out[i:i + chunk] = retry(lambda: f(T(P[i:i + chunk])).cpu().numpy())
    return out


def gradient(f, P, e=0.004, chunk=200_000):
    """Not normalised gradient by the tetrahedron rule."""
    P = np.asarray(P, np.float32)
    K = np.array([[1, -1, -1], [-1, -1, 1], [-1, 1, -1], [1, 1, 1]], np.float32)
    out = np.empty_like(P)
    for i in range(0, len(P), chunk):
        q = T(P[i:i + chunk])
        g = torch.zeros_like(q)
        for k in K:
            g += f(q + T(k) * e)[:, None] * T(k)
        out[i:i + chunk] = (g / (4 * e)).cpu().numpy()
    return out


def normals(f, P, e=0.004):
    g = gradient(f, P, e)
    return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)


def project(f, P, it=4, maxstep=0.05):
    for _ in range(it):
        d = evaluate(f, P)
        g = gradient(f, P)
        g2 = np.maximum((g * g).sum(1), 0.05)
        s = np.clip(d / g2, -maxstep, maxstep)
        P = P - s[:, None] * g
    return P.astype(np.float32)


def mesh(f, lo, hi, h, block=16, verbose=None, lipschitz=1.6):
    """Surface nets on a sparse grid. Returns vertices and triangles; the numeric normal cross(b-a, c-a) points outward."""
    lo, hi = np.asarray(lo, np.float64) - 2 * h, np.asarray(hi, np.float64) + 2 * h
    nb = np.ceil((hi - lo) / (h * block)).astype(int)
    B = np.stack(np.meshgrid(*[np.arange(n) for n in nb], indexing="ij"), -1).reshape(-1, 3)
    # keep the blocks that can contain the surface; the shapes are not exact distances, so be generous
    bs = h * block
    c = lo + (B + 0.5) * bs
    d = evaluate(f, c)
    B = B[np.abs(d) < bs * 0.87 * lipschitz + 0.02]
    N = nb * block + 1                        # grid corners
    stride = np.array([N[1] * N[2], N[2], 1], np.int64)
    g = np.arange(block + 1)
    loc = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1).reshape(-1, 3)
    m = block + 1
    cell_id, cell_p = [], []
    edges = [[], [], []]
    lo_t = lo.astype(np.float64)
    step = max(1, 350_000 // len(loc))
    corner = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)])
    ce = [(a, b) for a in range(8) for b in range(a + 1, 8) if np.abs(corner[a] - corner[b]).sum() == 1]
    for s in range(0, len(B), step):
        b = B[s:s + step]
        idx = (b[:, None, :] * block + loc[None]).astype(np.int64)          # (nb, m^3, 3)
        P = (lo_t + idx * h).reshape(-1, 3)
        v = retry(lambda: f(T(P))).reshape(len(b), m, m, m)
        neg = v < 0
        cn = torch.stack([neg[:, i:m - 1 + i, j:m - 1 + j, k:m - 1 + k] for i, j, k in corner.tolist()], -1)
        act = cn.any(-1) & ~cn.all(-1)
        q = act.nonzero()
        if len(q) == 0:
            continue
        cv = torch.stack([v[q[:, 0], q[:, 1] + i, q[:, 2] + j, q[:, 3] + k] for i, j, k in corner.tolist()], -1)
        acc, cnt = torch.zeros(len(q), 3, device=DEV), torch.zeros(len(q), device=DEV)
        for a, bb in ce:
            va, vb = cv[:, a], cv[:, bb]
            x = (va < 0) != (vb < 0)
            t = torch.where(x, va / torch.where(x, va - vb, torch.ones_like(va)), torch.zeros_like(va))
            pa, pb = T(corner[a]), T(corner[bb])
            acc += torch.where(x[:, None], pa + t[:, None] * (pb - pa), torch.zeros_like(acc))
            cnt += x
        off = (acc / cnt[:, None]).cpu().numpy()
        qn = q.cpu().numpy()
        g0 = b[qn[:, 0]] * block + qn[:, 1:]
        cell_id.append((g0 * stride).sum(1))
        cell_p.append(lo_t + (g0 + off) * h)
        for axis in range(3):
            sl_a = [slice(None)] + [slice(0, block)] * 3
            sl_b = list(sl_a)
            sl_b[1 + axis] = slice(1, block + 1)
            na, nbb = neg[tuple(sl_a)], neg[tuple(sl_b)]
            e = (na != nbb).nonzero()
            if len(e):
                sg = na[e[:, 0], e[:, 1], e[:, 2], e[:, 3]].cpu().numpy()
                en = e.cpu().numpy()
                edges[axis].append(np.column_stack([(((b[en[:, 0]] * block + en[:, 1:])) * stride).sum(1), sg]))
        del v, neg, cn, act
    if not cell_id:
        raise ValueError("empty shape")
    cid = np.concatenate(cell_id)
    cp = np.concatenate(cell_p)
    o = np.argsort(cid)
    cid, cp = cid[o], cp[o]
    tris = []
    for axis in range(3):
        if not edges[axis]:
            continue
        E = np.concatenate(edges[axis])
        u, w = [(1, 2), (2, 0), (0, 1)][axis]
        ids = np.stack([E[:, 0], E[:, 0] - stride[u], E[:, 0] - stride[u] - stride[w], E[:, 0] - stride[w]], 1)
        pos = np.searchsorted(cid, ids)
        pos = np.minimum(pos, len(cid) - 1)
        ok = (cid[pos] == ids).all(1)
        pos, sg = pos[ok], E[ok, 1].astype(bool)
        pos = np.where(sg[:, None], pos, pos[:, ::-1])
        # split along the shorter diagonal
        P4 = cp[pos]
        d1 = ((P4[:, 0] - P4[:, 2]) ** 2).sum(1)
        d2 = ((P4[:, 1] - P4[:, 3]) ** 2).sum(1)
        a = d1 <= d2
        q = pos
        t1 = np.where(a[:, None], q[:, [0, 1, 2]], q[:, [0, 1, 3]])
        t2 = np.where(a[:, None], q[:, [0, 2, 3]], q[:, [1, 2, 3]])
        tris += [t1, t2]
    F = np.concatenate(tris).astype(np.int64)
    V = project(f, cp.astype(np.float32), 3, h * 0.5)
    if verbose:
        print(f"  {verbose}: {len(B)} blocks, {len(V)} verts, {len(F)} tris", flush=True)
    return V, F
