"""Mesh tools for quads: Catmull-Clark with attributes, edge paths, normals, sampling. numpy and scipy only."""
import numpy as np
import scipy.sparse as sp
from scipy.sparse.csgraph import dijkstra


def tris(q):
    return np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])


def edges(q):
    """Unique undirected edges, and for every quad the four edge ids (edge k joins corner k and k+1)."""
    e = np.stack([q, np.roll(q, -1, 1)], 2).reshape(-1, 2)
    s = np.sort(e, 1)
    u, inv = np.unique(s, axis=0, return_inverse=True)
    return u, inv.reshape(-1, 4)


def refine(P, q, W=None, quv=None, sharp=0):
    """One Catmull-Clark step. W: per-vertex attributes that follow the same rule. quv (m,4,2): corner UV, refined linearly.
    Borders use the cubic curve rule. Returns the same tuple plus nothing else; old vertices keep their index."""
    n, m = len(P), len(q)
    E, fe = edges(q)
    k = len(E)
    cnt = np.bincount(fe.ravel(), minlength=k)
    border = cnt == 1
    # face points, edge points, vertex points as sparse matrices
    F = sp.coo_matrix((np.full(m * 4, 0.25), (np.repeat(np.arange(m), 4), q.ravel())), shape=(m, n)).tocsr()
    Em = sp.coo_matrix((np.full(2 * k, 0.5), (np.repeat(np.arange(k), 2), E.ravel())), shape=(k, n)).tocsr()
    fe_m = sp.coo_matrix((np.ones(m * 4), (fe.ravel(), np.repeat(np.arange(m), 4))), shape=(k, m)).tocsr()
    inner = sp.diags((~border).astype(float))
    Ep = inner @ (0.5 * Em + 0.25 * fe_m @ F) + sp.diags(border.astype(float)) @ Em
    val = np.bincount(E.ravel(), minlength=n).astype(float)
    VF = sp.coo_matrix((np.ones(m * 4), (q.ravel(), np.repeat(np.arange(m), 4))), shape=(n, m)).tocsr()
    nf = np.maximum(np.bincount(q.ravel(), minlength=n), 1)
    VE = sp.coo_matrix((np.ones(2 * k), (E.ravel(), np.repeat(np.arange(k), 2))), shape=(n, k)).tocsr()
    v = np.maximum(val, 1)
    Vi = sp.diags(1 / v) @ (sp.diags(1.0 / nf) @ VF @ F) + sp.diags(2 / v) @ (sp.diags(1 / v) @ VE @ Em) + sp.diags((v - 3) / v)
    be = E[border]
    onb = np.zeros(n, bool)
    onb[be.ravel()] = True
    B = sp.coo_matrix((np.full(len(be) * 2, 0.125), (be.ravel(), be[:, ::-1].ravel())), shape=(n, n)).tocsr() + sp.eye(n) * 0.75
    V = sp.diags((~onb).astype(float)) @ Vi + sp.diags(onb.astype(float)) @ B
    M = sp.vstack([V, Ep, F]).tocsr()
    P2 = M @ P
    ei, fi = n + fe, n + k + np.arange(m)
    q2 = np.stack([np.stack([q[:, c], ei[:, c], fi, ei[:, (c - 1) % 4]], 1) for c in range(4)], 1).reshape(-1, 4)
    out = [P2, q2]
    if W is not None:
        out.append(M @ W)
    if quv is not None:
        mid = 0.5 * (quv + np.roll(quv, -1, 1))
        cen = quv.mean(1)
        out.append(np.stack([np.stack([quv[:, c], mid[:, c], cen, mid[:, (c - 1) % 4]], 1) for c in range(4)], 1).reshape(-1, 4, 2))
    return tuple(out)


def adjacency(n, q):
    E, _ = edges(q)
    a = sp.coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(n, n)).tocsr()
    a = a + a.T
    return sp.diags(1 / np.maximum(np.asarray(a.sum(1)).ravel(), 1)) @ a


def blur(X, A, it=1, k=0.5, mask=None):
    """Laplacian smoothing of any per-vertex data; mask 0..1 limits it."""
    m = 1.0 if mask is None else (mask[:, None] if X.ndim > 1 else mask)
    for _ in range(it):
        X = X + k * m * (A @ X - X)
    return X


def taubin(X, A, it=10, lam=0.5, mu=-0.53, mask=None):
    for _ in range(it):
        X = blur(X, A, 1, lam, mask)
        X = blur(X, A, 1, mu, mask)
    return X


def vnormals(v, t):
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    o = np.stack([sum(np.bincount(t[:, k], n[:, a], len(v)) for k in range(3)) for a in range(3)], 1)
    return o / (np.linalg.norm(o, axis=1, keepdims=True) + 1e-20)


def path(P, q, way, cost):
    """Edge path through the way points (vertex ids) with the lowest sum of length * cost(mid point)."""
    E, _ = edges(q)
    L = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1) * cost(E)
    G = sp.coo_matrix((np.r_[L, L], (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(len(P), len(P))).tocsr()
    out = [way[0]]
    for a, b in zip(way[:-1], way[1:]):
        _, pr = dijkstra(G, indices=a, return_predecessors=True)
        s = [b]
        while s[-1] != a:
            s.append(pr[s[-1]])
        out += s[::-1][1:]
    return np.array(out)


def weld_uv(q, quv):
    """Corner UV -> vertices split along the UV borders: (vertex source index, new quads, uv per new vertex)."""
    key = np.concatenate([q.reshape(-1, 1), np.round(quv.reshape(-1, 2) * 1e6).astype(np.int64)], 1)
    u, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return u[:, 0].astype(int), inv.reshape(-1, 4), quv.reshape(-1, 2)[first]


def tangents(P, N, uv, t):
    """Per-vertex tangent frame (T, B) in the usual averaged way."""
    a, b = P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]]
    d1, d2 = uv[t[:, 1]] - uv[t[:, 0]], uv[t[:, 2]] - uv[t[:, 0]]
    det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    s = np.sign(det)[:, None]
    tu = (a * d2[:, 1:2] - b * d1[:, 1:2]) * s
    tv = (b * d1[:, :1] - a * d2[:, :1]) * s
    acc = lambda x: np.stack([sum(np.bincount(t[:, k], x[:, c], len(P)) for k in range(3)) for c in range(3)], 1)
    T, B = acc(tu), acc(tv)
    T = T - N * (T * N).sum(1, keepdims=True)
    T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-20
    h = np.sign((np.cross(N, T) * B).sum(1, keepdims=True))
    return T, np.cross(N, T) * np.where(h == 0, 1, h)
