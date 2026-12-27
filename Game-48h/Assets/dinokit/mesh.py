"""Mesh helpers in numpy."""
import numpy as np
import scipy.sparse as sp


def face_normals(v, t):
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    return n


def vertex_normals(v, t):
    n = face_normals(v, t)
    o = np.zeros((len(v), 3))
    for k in range(3):
        for a in range(3):
            o[:, a] += np.bincount(t[:, k], n[:, a], len(v))
    return (o / (np.linalg.norm(o, axis=1, keepdims=True) + 1e-20)).astype(np.float32)


def components(v, t):
    n = len(v)
    g = sp.coo_matrix((np.ones(len(t) * 2), (np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]])), shape=(n, n))
    return sp.csgraph.connected_components(g, directed=False)


def keep(v, t, sel_tri, *attrs):
    t = t[sel_tri]
    u, i = np.unique(t, return_inverse=True)
    return (v[u], i.reshape(-1, 3).astype(np.int32)) + tuple(a[u] for a in attrs)


def largest(v, t):
    n, l = components(v, t)
    if n == 1:
        return v, t
    b = np.argmax(np.bincount(l[t[:, 0]]))
    return keep(v, t, l[t[:, 0]] == b)


def adjacency(n, t, normalise=True):
    e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    a = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr()
    a = ((a + a.T) > 0).astype(np.float32)
    if normalise:
        d = np.asarray(a.sum(1)).ravel()
        a = sp.diags(1 / np.maximum(d, 1)) @ a
    return a.tocsr()


def check(v, t):
    """closed / manifold statistics"""
    e = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1).astype(np.int64)
    k = e[:, 0] * len(v) + e[:, 1]
    _, c = np.unique(k, return_counts=True)
    vol = np.einsum("ij,ij->i", v[t[:, 0]].astype(float), np.cross(v[t[:, 1]], v[t[:, 2]])).sum() / 6
    ar = np.linalg.norm(face_normals(v, t), axis=1) / 2
    return {"verts": len(v), "tris": len(t), "open_edges": int((c == 1).sum()), "nonmanifold_edges": int((c > 2).sum()), "volume": float(vol), "area": float(ar.sum()), "parts": int(components(v, t)[0])}


def subdivide(v, t, *attrs, times=1):
    """each triangle into four, linear; attributes are interpolated"""
    for _ in range(times):
        e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
        s = np.sort(e, 1).astype(np.int64)
        _, f, i = np.unique(s[:, 0] * len(v) + s[:, 1], return_index=True, return_inverse=True)
        m = e[f]
        n = len(v)
        i = i.reshape(3, -1) + n
        a = np.vstack
        attrs = tuple(np.concatenate([x, 0.5 * (x[m[:, 0]] + x[m[:, 1]])]).astype(x.dtype) for x in attrs)
        v = np.vstack([v, 0.5 * (v[m[:, 0]] + v[m[:, 1]])]).astype(v.dtype)
        t = a([np.c_[t[:, 0], i[0], i[2]], np.c_[t[:, 1], i[1], i[0]], np.c_[t[:, 2], i[2], i[1]], np.c_[i[0], i[1], i[2]]]).astype(np.int32)
    return (v, t) + attrs


def fill_holes(v, t, largest_loop=64):
    """closes small holes with a fan around their centre"""
    e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]).astype(np.int64)
    n = len(v)
    k = np.sort(e, 1)
    u, i, c = np.unique(k[:, 0] * n + k[:, 1], return_index=True, return_counts=True)
    b = e[i[c == 1]]
    nxt = {}
    for a, q in b:                 # the hole runs against the triangles
        nxt.setdefault(int(q), []).append(int(a))
    newv, newt = [], []
    while nxt:
        s = next(iter(nxt))
        loop, x = [], s
        while x in nxt and nxt[x]:
            loop.append(x)
            y = nxt[x].pop()
            if not nxt[x]:
                del nxt[x]
            x = y
            if x == s:
                break
        if x == s and 3 <= len(loop) <= largest_loop:
            if len(loop) == 3:
                newt.append(loop)
                continue
            m = n + len(newv)
            newv.append(v[loop].mean(0))
            newt += [[loop[q], loop[(q + 1) % len(loop)], m] for q in range(len(loop))]
    if newt:
        t = np.vstack([t, np.array(newt, t.dtype)])
        v = np.vstack([v, np.array(newv, v.dtype).reshape(-1, 3)])
    return v, t


def unpinch(v, t, rounds=6):
    """Cuts out the triangles around edges that are shared by more than two faces, where two folds of skin touch, and closes the holes."""
    for k in range(rounds):
        e = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1).astype(np.int64)
        u, c = np.unique(e[:, 0] * len(v) + e[:, 1], return_counts=True)
        bad = u[c != 2]
        if not len(bad):
            break
        hit = np.zeros(len(v), bool)
        hit[bad // len(v)] = hit[bad % len(v)] = True
        for _ in range(k // 2):
            hit[t[hit[t].any(1)]] = True
        v, t = largest(*keep(v, t, ~hit[t].any(1)))
        v, t = fill_holes(v, t, 200)
    return v, t
