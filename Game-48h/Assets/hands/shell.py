"""Thin shell with too much material: the folds of leather and waxed cotton are not painted, they buckle by themselves.

Position based (Jacobi) solver on a quad mesh: stretch and shear springs with their own rest length, bending springs across every edge,
contact given by a callback. Growth = rest length larger than the place that is there.
"""
import numpy as np
import torch

from meshing import edges


def springs(q):
    """edge pairs, diagonal pairs, bending pairs (vertices opposite to each other across an edge)."""
    E, fe = edges(q)
    dia = np.concatenate([q[:, [0, 2]], q[:, [1, 3]]])
    o = np.argsort(fe.ravel(), kind="stable")
    f, c = np.repeat(np.arange(len(q)), 4)[o], np.tile(np.arange(4), len(q))[o]
    e = fe.ravel()[o]
    same = np.nonzero(e[1:] == e[:-1])[0]
    f0, c0, f1, c1 = f[same], c[same], f[same + 1], c[same + 1]
    # edge of face f0 runs from corner c0 to c0+1; the neighbour c0-1 hangs on c0, c0+2 on c0+1
    a, b = q[f0, c0], q[f0, (c0 + 1) % 4]
    a0, b0 = q[f0, (c0 - 1) % 4], q[f0, (c0 + 2) % 4]
    same_dir = q[f1, c1] == a
    a1 = np.where(same_dir, q[f1, (c1 - 1) % 4], q[f1, (c1 + 2) % 4])
    b1 = np.where(same_dir, q[f1, (c1 + 2) % 4], q[f1, (c1 - 1) % 4])
    ben = np.concatenate([np.stack([a0, a, a1], 1), np.stack([b0, b, b1], 1)])
    return E, dia, ben


def relax(X, q, scale, contact, it=1500, k_shear=0.35, k_bend=0.25, bend_target=None, omega=1.15, noise=0.0, seed=1, pin=None, pull=None, gravity=None, dev=None, damp=0.90, say=None):
    """scale(pairs) -> factor of the rest length for (n,2) vertex pairs. contact(X tensor) -> X tensor. pin: mask of fixed vertices."""
    dev = dev or ("cuda" if torch.cuda.is_available() else "cpu")
    E, dia, ben = springs(q)
    L = lambda p: np.linalg.norm(X[p[:, 0]] - X[p[:, 1]], axis=1)
    pairs = np.concatenate([E, dia, ben[:, [0, 2]]])
    rest = np.concatenate([L(E) * scale(E), L(dia) * scale(dia), L(ben[:, [0, 2]]) * 0.5 * (scale(ben[:, :2]) + scale(ben[:, 1:]))])
    if np.isscalar(k_bend):
        kb = np.full(len(ben), k_bend)
    else:
        kb = k_bend[ben[:, 1]]
    kk = np.concatenate([np.ones(len(E)), np.full(len(dia), k_shear), kb])
    T = lambda a, d=torch.float32: torch.as_tensor(np.asarray(a), dtype=d, device=dev)
    i, j, r, k = T(pairs[:, 0], torch.long), T(pairs[:, 1], torch.long), T(rest), T(kk)
    n = len(X)
    w = torch.zeros(n, device=dev).index_add_(0, i, k).index_add_(0, j, k).clamp(min=1e-3)
    x = T(X)
    if noise:
        rng = np.random.default_rng(seed)
        nz = rng.standard_normal((n, 3)).astype(np.float32)
        for _ in range(3):                                     # a little correlated, so that folds and not vertices start
            s = np.zeros_like(nz)
            for a in range(3):
                s[:, a] = np.bincount(E[:, 0], nz[E[:, 1], a], n) + np.bincount(E[:, 1], nz[E[:, 0], a], n)
            nz = 0.5 * nz + 0.5 * s / 4
        x = x + T(nz) * noise
    fix = None if pin is None else T(pin, torch.bool)
    x0 = x.clone()
    v = torch.zeros_like(x)
    pl = None if pull is None else T(pull)[:, None]
    g = None if gravity is None else T(gravity)
    with torch.no_grad():
        for s in range(it):
            y = x + v
            d = y[i] - y[j]
            l = torch.sqrt((d * d).sum(1) + 1e-12)
            c = (0.5 * k * (l - r) / l)[:, None] * d
            acc = torch.zeros_like(x).index_add_(0, i, -c).index_add_(0, j, c)
            y = y + omega * acc / w[:, None]
            if pl is not None:
                y = y + pl * (x0 - y)
            if g is not None:
                y = y + g
            y = contact(y)
            if fix is not None:
                y = torch.where(fix[:, None], x0, y)
            v = (y - x) * damp
            x = y
            if say and s % 300 == 0:
                print(say, s, "strain", round(float(((l - r).abs() / r)[:len(E)].mean()), 4), flush=True)
    return x.cpu().numpy().astype(np.float64)


def fbm(P, scale, seed=0, octaves=3):
    """Smooth value noise at 3D points, about -1..1."""
    rng = np.random.default_rng(seed)
    out, a = np.zeros(len(P)), 1.0
    tot = 0
    for o in range(octaves):
        T = rng.uniform(-1, 1, (32, 32, 32))
        p = P / scale * 2 ** o + rng.uniform(0, 32, 3)
        i = np.floor(p).astype(int)
        f = p - i
        f = f * f * (3 - 2 * f)
        s = 0
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    s = s + T[(i[:, 0] + dx) % 32, (i[:, 1] + dy) % 32, (i[:, 2] + dz) % 32] * (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
        out += a * s
        tot += a
        a *= 0.5
    return out / tot * 1.6
