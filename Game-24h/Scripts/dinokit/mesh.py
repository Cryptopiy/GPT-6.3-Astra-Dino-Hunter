"""Mesh helpers: normals, adjacency, Laplacians, smoothing, sparse solvers on the GPU, remeshing (ACVD like), components."""
import numpy as np, scipy.sparse as sp, torch
from scipy.spatial import cKDTree
from scipy.sparse.csgraph import connected_components

import os as _os
DEV = "cuda" if torch.cuda.is_available() and not _os.environ.get("DINO_CPU") else "cpu"


def patient(f):
    """the PC is shared and runs out of commit memory for moments: wait and try again"""
    import functools, time, gc
    @functools.wraps(f)
    def g(*a, **k):
        for i in range(12):
            try: return f(*a, **k)
            except MemoryError: gc.collect(); print(f"[mem] {f.__name__} waits", flush=True); time.sleep(10)
        return f(*a, **k)
    return g


@patient
def normals(P, T):
    P = np.asarray(P, np.float64)
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    N = np.zeros_like(P)
    for i in range(3):
        for a in range(3):
            N[:, a] += np.bincount(T[:, i], weights=fn[:, a], minlength=len(P))
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-20)


@patient
def vertex_areas(P, T):
    a = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1) / 6
    A = np.zeros(len(P))
    for i in range(3):
        A += np.bincount(T[:, i], weights=a, minlength=len(P))
    return A


@patient
def edges(T):
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); e = np.sort(e, 1)
    n = int(T.max()) + 1
    k = np.unique(e[:, 0].astype(np.int64) * n + e[:, 1])
    return np.stack([k // n, k % n], 1)


@patient
def adjacency(T, n=None):
    n = n or int(T.max()) + 1
    e = edges(T)
    A = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n))
    return (A + A.T).tocsr()


@patient
def uniform_smoother(T, n):
    A = adjacency(T, n); d = np.asarray(A.sum(1)).ravel()
    return sp.diags(1 / np.maximum(d, 1)) @ A


def to_torch(M, dtype=torch.float32):
    M = M.tocsr()
    return torch.sparse_csr_tensor(torch.from_numpy(M.indptr.astype(np.int64)), torch.from_numpy(M.indices.astype(np.int64)),
                                   torch.from_numpy(M.data), size=M.shape, dtype=dtype, device=DEV)


_SM = {}


def smoother_gpu(T, n):
    """neighbour averaging as a torch matrix, the last one is kept"""
    k = (n, len(T), int(T[0, 0]), int(T[-1, -1]))
    if k not in _SM: _SM.clear(); _SM[k] = to_torch(uniform_smoother(T, n))
    return _SM[k]


def smooth(P, T, it=5, lam=0.5, mu=None, w=None):
    """Laplacian (mu None) or Taubin smoothing on the GPU, optional per vertex weight."""
    S = smoother_gpu(T, len(P))
    X = torch.as_tensor(np.asarray(P), dtype=torch.float32, device=DEV)
    sq = X.ndim == 1
    if sq: X = X[:, None]
    W = 1.0 if w is None else torch.as_tensor(w, dtype=torch.float32, device=DEV)[:, None]
    for i in range(it):
        X = X + lam * W * (S @ X - X)
        if mu is not None: X = X + mu * W * (S @ X - X)
    X = X[:, 0] if sq else X
    return X.cpu().numpy()


@patient
def cotan(P, T):
    P = np.asarray(P, np.float64); n = len(P)
    I, J, W = [], [], []
    for k in range(3):
        i, j, o = T[:, k], T[:, (k + 1) % 3], T[:, (k + 2) % 3]
        u, v = P[i] - P[o], P[j] - P[o]
        c = (u * v).sum(1) / np.maximum(np.linalg.norm(np.cross(u, v), axis=1), 1e-12)
        c = np.clip(c, -5, 20) * 0.5
        I += [i, j]; J += [j, i]; W += [c, c]
    M = sp.coo_matrix((np.concatenate(W), (np.concatenate(I), np.concatenate(J))), shape=(n, n)).tocsr()
    return sp.diags(np.asarray(M.sum(1)).ravel()) - M      # positive semidefinite


def cg(A, b, x=None, it=200, tol=1e-6, M=None):
    """Conjugate gradients, A callable or torch sparse, b (n,k), Jacobi preconditioner M (n,)."""
    f = A if callable(A) else (lambda v: A @ v)
    x = torch.zeros_like(b) if x is None else x.clone()
    r = b - f(x); z = r if M is None else r * M[:, None]
    p = z.clone(); rz = (r * z).sum(0); r0 = (b * b).sum(0).clamp(min=1e-30)
    for i in range(it):
        Ap = f(p); a = rz / (p * Ap).sum(0).clamp(min=1e-30)
        x += a * p; r -= a * Ap
        if i % 20 == 19 and float(((r * r).sum(0) / r0).max()) < tol * tol: break
        z = r if M is None else r * M[:, None]
        rn = (r * z).sum(0); p = z + (rn / rz.clamp(min=1e-30)) * p; rz = rn
    return x


def compact(P, T, *attrs):
    u, inv = np.unique(T.reshape(-1), return_inverse=True)
    return (P[u], inv.reshape(-1, 3)) + tuple(a[u] for a in attrs) + (u,)


def biggest_component(P, T):
    n, l = connected_components(adjacency(T, len(P)), directed=False)
    if n == 1: return P, T, np.arange(len(P))
    k = np.bincount(l).argmax()
    T = T[l[T[:, 0]] == k]
    return compact(P, T)


@patient
def subdivide(P, T, attrs=()):
    """1 -> 4, linear. attrs: list of (n,k) arrays interpolated too."""
    n = len(P)
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); es = np.sort(e, 1)
    key = es[:, 0].astype(np.int64) * n + es[:, 1]
    k, inv = np.unique(key, return_inverse=True)
    a, b = k // n, k % n
    m = len(T); m0, m1, m2 = inv[:m] + n, inv[m:2 * m] + n, inv[2 * m:] + n
    T2 = np.concatenate([np.stack(q, 1) for q in ((T[:, 0], m0, m2), (m0, T[:, 1], m1), (m2, m1, T[:, 2]), (m0, m1, m2))])
    out = [np.concatenate([x, (x[a] + x[b]) * 0.5]) for x in (P, *attrs)]
    return (out[0], T2, *out[1:])


@patient
def loop_subdivide(P, T, attrs=()):
    """Loop scheme for positions (smooth), linear for the attributes."""
    n = len(P)
    r = subdivide(P, T, attrs)
    P2, T2 = r[0].copy(), r[1]
    # odd vertices: 3/8 (a+b) + 1/8 (c+d)
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); o = np.concatenate([T[:, 2], T[:, 0], T[:, 1]])
    es = np.sort(e, 1); k, inv = np.unique(es[:, 0].astype(np.int64) * n + es[:, 1], return_inverse=True)
    cnt = np.bincount(inv); so = np.stack([np.bincount(inv, weights=P[o][:, a]) for a in range(3)], 1)
    inner = cnt == 2
    a, b = k // n, k % n
    mid = (P[a] + P[b]) * 0.5
    mid[inner] = (P[a] + P[b])[inner] * 0.375 + so[inner] * 0.125
    P2[n:] = mid
    A = adjacency(T, n); d = np.asarray(A.sum(1)).ravel()
    beta = np.where(d == 3, 3 / 16, 3 / (8 * np.maximum(d, 1)))
    P2[:n] = P * (1 - d * beta)[:, None] + (A @ P) * beta[:, None]
    bnd = np.unique(np.concatenate([a[~inner], b[~inner]]))
    P2[bnd] = P[bnd]
    return (P2, T2, *r[2:])


@patient
def acvd(P, T, n_out, density=None, it=25, seed=1, nw=0.03, verbose=True):
    """Isotropic remesh by clustering the vertices of a dense mesh (centroidal Voronoi, Valette et al.).
    density: per vertex wish (bigger = finer, number of output vertices per area ~ density).
    nw = weight in metres of the normal in the 6D distance (keeps thin shells apart).
    Returns P2, T2 (closed when the input is closed and dense enough), src index of the nearest input vertex."""
    rng = np.random.default_rng(seed)
    P = np.asarray(P, np.float64); N = normals(P, T); A = vertex_areas(P, T)
    rho = np.ones(len(P)) if density is None else np.asarray(density, np.float64)
    pr = A * rho; pr /= pr.sum()
    s = rng.choice(len(P), n_out, replace=False, p=pr)
    Q = np.concatenate([P, N * nw], 1); C = Q[s].copy()
    # local spacing scales the metric so that denser zones keep their cells: Lloyd with weights rho^2
    w = A * rho ** 2
    for i in range(it):
        _, l = cKDTree(C).query(Q, workers=4)
        cw = np.bincount(l, weights=w, minlength=len(C))
        D = np.stack([np.bincount(l, weights=w * Q[:, a], minlength=len(C)) for a in range(6)], 1)
        ok = cw > 0
        C[ok] = D[ok] / cw[ok, None]
        nn = np.linalg.norm(C[:, 3:], axis=1, keepdims=True); C[:, 3:] *= nw / np.maximum(nn, 1e-9)
        if (~ok).any(): C[~ok] = Q[rng.choice(len(P), (~ok).sum(), p=pr)]
    _, l = cKDTree(C).query(Q, workers=4)
    # make every cluster connected: vertices not in the main piece of their cluster go to a neighbour cluster
    e = edges(T)
    for _ in range(12):
        same = l[e[:, 0]] == l[e[:, 1]]
        G = sp.coo_matrix((np.ones(same.sum()), (e[same, 0], e[same, 1])), shape=(len(P),) * 2)
        _, comp = connected_components(G, directed=False)
        sz = np.bincount(comp)
        order = np.lexsort((-sz[comp], l)); first = np.r_[True, l[order][1:] != l[order][:-1]]
        main = np.full(len(C), -1); main[l[order][first]] = comp[order][first]
        bad = main[l] != comp
        if not bad.any(): break
        for x, y in ((0, 1), (1, 0)):
            m = bad[e[:, x]] & ~bad[e[:, y]]
            l[e[m, x]] = l[e[m, y]]
    L = l[T]
    m = (L[:, 0] != L[:, 1]) & (L[:, 1] != L[:, 2]) & (L[:, 2] != L[:, 0])
    T2 = L[m]
    k = np.sort(T2, 1); _, ui = np.unique(k, axis=0, return_index=True); T2 = T2[ui]
    # vertex position: centroid pulled to the surface along the quadric of its cluster (keeps ridges)
    cw = np.maximum(np.bincount(l, weights=A, minlength=len(C)), 1e-20)
    X = np.stack([np.bincount(l, weights=A * P[:, a], minlength=len(C)) for a in range(3)], 1) / cw[:, None]
    d = (P * N).sum(1)
    AA = np.zeros((len(C), 3, 3)); bb = np.zeros((len(C), 3))
    for a in range(3):
        bb[:, a] = np.bincount(l, weights=A * N[:, a] * d, minlength=len(C)) / cw
        for b in range(3): AA[:, a, b] = np.bincount(l, weights=A * N[:, a] * N[:, b], minlength=len(C)) / cw
    AA += np.eye(3) * 0.05; bb += X * 0.05
    X2 = np.linalg.solve(AA, bb[:, :, None])[:, :, 0]
    lim = np.sqrt(cw)[:, None]; dd = X2 - X; ln = np.linalg.norm(dd, axis=1, keepdims=True)
    X = X + dd * np.minimum(1, lim * 0.7 / np.maximum(ln, 1e-12))
    X, T2, u = compact(X, T2)
    if verbose: print("acvd", len(P), "->", len(X), "verts", len(T2), "tris", topology(T2, len(X)))
    return X, T2, cKDTree(P).query(X, workers=4)[1]


def topology(T, n):
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); es = np.sort(e, 1)
    k, c = np.unique(es[:, 0].astype(np.int64) * n + es[:, 1], return_counts=True)
    return {"open": int((c == 1).sum()), "nonmanifold": int((c > 2).sum()), "euler": int(n - len(k) + len(T))}
