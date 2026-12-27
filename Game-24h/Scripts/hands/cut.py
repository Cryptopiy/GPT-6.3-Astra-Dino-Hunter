"""Glove mesh, step 3: the uv cuts run along the real seams. Shortest paths over mesh edges and quad diagonals close to the seam curves,
path vertices snapped to the curves, rest relaxed and projected -> Work/hands/glove_cut.npz (P, T triangles, E cut edges, isl island per triangle)"""
import numpy as np, torch, scipy.sparse as sp
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
import rig, sdf, seams

d = np.load("Work/hands/glove_quads.npz"); P, Q = d["P"], d["Q"]
with torch.no_grad():
    P = seams.project(P, 6); nv = len(P)
    E = np.unique(np.sort(np.stack([Q, np.roll(Q, -1, 1)], -1).reshape(-1, 2), 1), axis=0, return_counts=True); bnd = np.unique(E[0][E[1] == 1]); E = E[0]; G = np.concatenate([E, Q[:, [0, 2]], Q[:, [1, 3]]])
    paths = {}; fix = np.zeros(nv, bool); fix[bnd] = True; used = np.zeros(nv, bool)
    for name, start in (("main", None), ("thumb", "main"), ("palm", "thumb")):
        C = seams.seams()[name]; tree = cKDTree(C); dv = tree.query(P)[0]; mid = tree.query((P[G[:, 0]] + P[G[:, 1]]) / 2)[0]
        L = np.linalg.norm(P[G[:, 0]] - P[G[:, 1]], axis=1); w = L * (1 + (np.maximum(mid, (dv[G[:, 0]] + dv[G[:, 1]]) / 2) / .45) ** 2)
        bad = used.copy()
        A = lambda ex: sp.coo_matrix((np.r_[w, w] + 1e6 * np.r_[ex[G[:, 0]] | ex[G[:, 1]]] .repeat(2).reshape(-1, 2).T.ravel(), (np.r_[G[:, 0], G[:, 1]], np.r_[G[:, 1], G[:, 0]])), (nv, nv)).tocsr()
        a = bnd[np.linalg.norm(P[bnd] - C[0], axis=1).argmin()] if start is None else paths[start][np.linalg.norm(P[paths[start]] - C[0], axis=1).argmin()]
        b = bnd[np.linalg.norm(P[bnd] - C[-1], axis=1).argmin()]
        way = [a] + [int(np.linalg.norm(P - C[i], axis=1).argmin()) for i in range(12, len(C) - 10, 16)] + [b]; path = [int(a)]; ex = bad.copy(); ex[a] = False
        for s, t in zip(way[:-1], way[1:]):
            if s == t: continue
            M = A(ex); dist, pre = dijkstra(M, indices=s, return_predecessors=True); q = [t]
            while q[-1] != s: q.append(pre[q[-1]])
            path += [int(k) for k in q[::-1][1:]]
        # remove loops
        out = []; pos = {}
        for k in path:
            if k in pos:
                for r in out[pos[k] + 1:]: pos.pop(r)
                out = out[:pos[k] + 1]
            else: pos[k] = len(out); out.append(k)
        paths[name] = out; used[out] = True; P0 = P[out].copy()
        inner = [k for k in out if not fix[k]]; P[inner] = C[tree.query(P[inner])[1]]; fix[out] = True
        print(name, len(out), "steps, max snap", np.linalg.norm(P[out] - P0, axis=1).max().round(2))
    cutE = np.unique(np.sort(np.concatenate([np.stack([p[:-1], p[1:]], 1) for p in paths.values()]), 1), axis=0); cs = set(map(tuple, cutE.tolist()))
    N = lambda e: sp.coo_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (nv, nv)).tocsr()
    A = N(E); W = sp.diags(1 / np.asarray(A.sum(1)).ravel()) @ A
    for it in range(16):
        Lp = W @ P; P[~fix] = .5 * P[~fix] + .5 * Lp[~fix]
        if it % 4 == 3: P = seams.project(P, 3)
    P = seams.project(P, 4)
    # the forks between the fingers: smooth the mesh itself, the exact surface has a sharp valley there
    fk = [(seams.loc(a + "_01", 15, 0, 0) + seams.loc(b + "_01", 15, 0, 0)) / 2 for a, b in (("index", "middle"), ("middle", "ring"), ("ring", "pinky"))]
    d = np.min([np.linalg.norm((P - f) * [1, 1, .6], axis=1) for f in fk], 0); w = np.clip((17 - d) / 8, 0, 1)[:, None] * (~np.isin(np.arange(nv), bnd))[:, None]
    for it in range(10): P = P + (W @ P - P) * w * (.5 if it % 2 == 0 else -.42 if it < 8 else .3)
    k02 = np.array([tuple(sorted((a, c))) in cs for a, b, c, e in Q]); k13 = np.array([tuple(sorted((b, e))) in cs for a, b, c, e in Q])
    d02 = np.linalg.norm(P[Q[:, 0]] - P[Q[:, 2]], axis=1); d13 = np.linalg.norm(P[Q[:, 1]] - P[Q[:, 3]], axis=1); use13 = (k13 | (d13 < d02)) & ~k02
    T = np.concatenate([np.where(use13[:, None], Q[:, [0, 1, 3]], Q[:, [0, 1, 2]]), np.where(use13[:, None], Q[:, [1, 2, 3]], Q[:, [0, 2, 3]])])
e = np.sort(np.stack([T, np.roll(T, -1, 1)], -1).reshape(-1, 2), 1); fi = np.repeat(np.arange(len(T)), 3); o = np.lexsort((e[:, 1], e[:, 0])); e, fi = e[o], fi[o]; m = np.nonzero((e[1:] == e[:-1]).all(1))[0]
keep = np.array([tuple(x) not in cs for x in e[m].tolist()]); g = sp.coo_matrix((np.ones(keep.sum()), (fi[m][keep], fi[m + 1][keep])), (len(T), len(T)))
nc, isl = sp.csgraph.connected_components(g, directed=False); print("triangles", len(T), "islands", nc, np.bincount(isl)); np.savez("Work/hands/glove_cut.npz", P=P, T=T, E=cutE, isl=isl)
