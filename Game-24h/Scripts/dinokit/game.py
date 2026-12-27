"""Stage 5: game mesh. high.npz -> clean isotropic mesh, mouth cut open with a simple mouth inside, eyes with lids, uv charts, weights.
    python Scripts/dinokit/game.py triceratops [--verts 110000] [--stage retopo,parts,uvin | uvout], between uvin and uvout Blender runs uvmap_bl.py: use game.sh
Results: Work/dinos/<species>/retopo.npz, game.npz (P,T,L,mat,chart,cuv corner uv,W)."""
import sys, os, json, argparse, importlib, subprocess, time
import numpy as np, scipy.sparse as sps
from scipy.sparse.csgraph import dijkstra, connected_components
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "species"), os.path.join(ROOT, "Tools")]
import mesh as M, skin

SLOTS = ["Body", "Rear", "Head", "Eye", "Mouth"]        # Body = front half with the fore legs, Rear = hips, hind legs, tail


# ---- generic mesh surgery -----------------------------------------------------------------------------------------
def split_iso(P, T, g, where, attrs, snap=.28):
    """insert the zero line of the vertex function g into the mesh, only triangles touching `where` (bool per vertex).
    Vertices close to the line are moved onto it. returns P,T,g,attrs,on (vertex lies on the line)"""
    P = P.copy(); g = g.copy(); e = M.edges(T); L = np.linalg.norm(P[e[:, 0]] - P[e[:, 1]], axis=1)
    cr = (g[e[:, 0]] * g[e[:, 1]] < 0) & where[e].any(1); tt = np.abs(g[e[:, 0]]) / np.maximum(np.abs(g[e[:, 0]]) + np.abs(g[e[:, 1]]), 1e-12)
    # snap: the nearer end moves along the edge onto the line
    best = np.full(len(P), 9.); tgt = P.copy()
    for a, b, q in ((e[:, 0], e[:, 1], tt), (e[:, 1], e[:, 0], 1 - tt)):
        m = cr & (q < snap); o = np.argsort(-q[m]); ia, ib, qq = a[m][o], b[m][o], q[m][o]
        k = qq < best[ia]; tgt[ia[k]] = P[ia[k]] + (P[ib[k]] - P[ia[k]]) * qq[k][:, None]; best[ia[k]] = qq[k]
    s = best < 9; P[s] = tgt[s]; g[s] = 0
    on = s.copy(); e0 = (g[e[:, 0]] * g[e[:, 1]] < 0) & where[e].any(1); ce = e[e0]; n = len(P)
    t = np.abs(g[ce[:, 0]]) / (np.abs(g[ce[:, 0]]) + np.abs(g[ce[:, 1]])); mix = lambda A: A[ce[:, 0]] * (1 - t).reshape((-1,) + (1,) * (A.ndim - 1)) + A[ce[:, 1]] * t.reshape((-1,) + (1,) * (A.ndim - 1))
    ids = {(int(a), int(b)): n + i for i, (a, b) in enumerate(ce)}
    P2 = np.concatenate([P, mix(P)]); g2 = np.concatenate([g, np.zeros(len(ce))]); on = np.concatenate([on, np.ones(len(ce), bool)])
    at = [np.concatenate([A, A[np.where(t < .5, ce[:, 0], ce[:, 1])] if A.dtype.kind in "iub" else mix(A)]) for A in attrs]
    sg = np.sign(g[T]); mixd = np.nonzero((sg.min(1) < 0) & (sg.max(1) > 0) & where[T].any(1))[0]; keep = np.ones(len(T), bool); keep[mixd] = False; new = []; par = []
    gid = lambda a, b: ids.get((min(a, b), max(a, b)))
    for f in mixd:
        v = [int(q) for q in T[f]]; poly = []
        for i in range(3):
            a, b = v[i], v[(i + 1) % 3]; poly.append(a); m = gid(a, b) if g[a] * g[b] < 0 else None
            if m is not None: poly.append(m)
        for sgn in (1, -1):
            q = [x for x in poly if g2[x] * sgn > 0 or on[x] and g2[x] == 0]
            for i in range(1, len(q) - 1): new.append((q[0], q[i], q[i + 1])); par.append(f)
    T2 = np.concatenate([T[keep], np.array(new, dtype=T.dtype).reshape(-1, 3)]); src = np.concatenate([np.nonzero(keep)[0], np.array(par, int)])
    return P2, T2, g2, at, on, src


def boundary_loops(T):
    """directed boundary edges chained into loops (lists of vertices)"""
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); n = int(T.max()) + 1; k = e[:, 0].astype(np.int64) * n + e[:, 1]; r = e[:, 1].astype(np.int64) * n + e[:, 0]
    b = e[~np.isin(k, r)]; nx = {}
    for a, c in b: nx.setdefault(int(a), []).append(int(c))
    loops = []
    while nx:
        s = next(iter(nx)); L = [s]; c = s
        while True:
            q = nx.get(c)
            if not q: break
            d = q.pop()
            if not q: del nx[c]
            if d == s: break
            L.append(d); c = d
        loops.append(L)
    return sorted(loops, key=len, reverse=True)


def poly_sdf(x, y, pts, closed=False):
    """distance to a polyline and the arc parameter of the nearest point"""
    p = np.stack([x, y], 1); pts = np.asarray(pts, float); best = np.full(len(p), 1e9); s0 = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]; S = np.zeros(len(p))
    for i in range(len(pts) - 1):
        d = pts[i + 1] - pts[i]; l = np.linalg.norm(d); u = np.clip(((p - pts[i]) @ d) / l ** 2, 0, 1); q = np.linalg.norm(p - pts[i] - u[:, None] * d, axis=1); m = q < best; best[m] = q[m]; S[m] = s0[i] + u[m] * l
    return best, S


def inside(x, y, pts):
    r = np.zeros(len(x), bool); n = len(pts); j = n - 1
    for i in range(n):
        (xi, yi), (xj, yj) = pts[i], pts[j]
        r ^= ((yi > y) != (yj > y)) & (x < (xj - xi) * (y - yi) / (yj - yi + 1e-15) + xi); j = i
    return r


def stitch(A, B):
    """triangles between two open polylines (vertex ids with positions) running the same way; A,B = (ids, parameter 0..1)"""
    (ia, ta), (ib, tb) = A, B; i = j = 0; T = []
    while i < len(ia) - 1 or j < len(ib) - 1:
        if j == len(ib) - 1 or (i < len(ia) - 1 and ta[i + 1] <= tb[j + 1]): T.append((ia[i], ia[i + 1], ib[j])); i += 1
        else: T.append((ia[i], ib[j + 1], ib[j])); j += 1
    return T


def arc01(P): s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; return s / s[-1]


# ---- 1 retopology --------------------------------------------------------------------------------------------------
def retopo(sp, w, nv, src="high.npz"):
    d = np.load(os.path.join(w, src)); P, T, L = d["P"].astype(float), d["T"].astype(np.int64), d["L"]; names = [str(n) for n in d["names"]]
    rho = sp.density(P, L, names); X, F, s = M.acvd(P, T, nv, density=rho, it=22)
    # leftovers of the clustering: drop flaps on non manifold edges, close tiny holes
    X, F = repair(X, F); s = cKDTree(P).query(X, workers=4)[1]
    print("retopo", len(X), len(F), M.topology(F, len(X))); np.savez(os.path.join(w, "retopo.npz"), P=X, T=F, L=L[s], names=d["names"])


def simple_loops(T):
    """boundary loops cut into simple ones at vertices that occur twice"""
    out = []
    for l in boundary_loops(T):
        st, pos = [], {}
        for v in l:
            if v in pos: k = pos[v]; c = st[k:]; [pos.pop(x) for x in c]; st = st[:k]; out.append(c)
            pos[v] = len(st); st.append(v)
        out.append(st)
    return [l for l in out if len(l) >= 3]


def repair(P, T, rounds=12):
    """closed 2-manifold: triangles at bad edges are removed (a wider ring every round), holes are filled by ears"""
    n = len(P); T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 2] != T[:, 0])]
    for r in range(rounds):
        m = len(T); e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); es = np.sort(e, 1); k = es[:, 0].astype(np.int64) * n + es[:, 1]; _, inv, c = np.unique(k, return_inverse=True, return_counts=True); ce = c[inv].reshape(3, m).T
        kd = e[:, 0].astype(np.int64) * n + e[:, 1]; _, inv2, c2 = np.unique(kd, return_inverse=True, return_counts=True); flip = (c2[inv2] > 1).reshape(3, m).T
        bad = (ce > 2).any(1) | flip.any(1); _, i1 = np.unique(np.sort(T, 1), axis=0, return_index=True); dup = np.ones(m, bool); dup[i1] = False; bad |= dup
        if not bad.any() and not (ce == 1).any(): break
        if r >= 2 and bad.any(): v = np.zeros(n, bool); v[T[bad]] = True; bad |= v[T].any(1)
        T = T[~bad]; T = T[biggest_tris(T, n)]; add = []
        for l in simple_loops(T):
            if len(l) > 80: continue
            q = l[::-1]
            while len(q) > 3: dd = [np.linalg.norm(P[q[i - 1]] - P[q[(i + 1) % len(q)]]) for i in range(len(q))]; i = int(np.argmin(dd)); add.append((q[i - 1], q[i], q[(i + 1) % len(q)])); q.pop(i)
            add.append(tuple(q))
        if add: T = np.concatenate([T, np.array(add, T.dtype)])
    P, T, _ = M.biggest_component(P, T); return P, T


def biggest_tris(T, n):
    c = connected_components(M.adjacency(T, n), directed=False)[1]; k = np.bincount(c[T[:, 0]]).argmax(); return c[T[:, 0]] == k


# ---- 2 mouth, eyes --------------------------------------------------------------------------------------------------
def mouth(P, T, L, names, sp):
    """cut along the closed lips and add palate, floor and tongue. returns P,T,L, tag per triangle (0 skin, 1 mouth), jaw side marks"""
    line = np.array([sp.P3(a, b, 0)[[0, 2]] for a, b in sp.MOUTH_LINE]); jawp = np.array([sp.P3(a, b, 0)[[0, 2]] for a, b in sp.MOUTH_LINE + sp.JAW_POLY])
    dist, S = poly_sdf(P[:, 0], P[:, 2], line); ins = inside(P[:, 0], P[:, 2], jawp); g = np.where(ins, -dist, dist)
    xc = line[0, 0]; zc = line[0, 1]; near = (dist < .05) & (P[:, 0] > xc - .004)
    P, T, g, (L,), on, _ = split_iso(P, T, g, near, [L])
    d2, _ = poly_sdf(P[:, 0], P[:, 2], line); on &= (d2 < .004) & (P[:, 0] > xc - .004)
    # the cut: cheapest way over mesh edges from the left to the right mouth corner, edges on the lip line are cheap; it must pass the front (y = 0 at the end of the line)
    n = len(P); e = M.edges(T); onl = on[e].all(1); el = np.linalg.norm(P[e[:, 0]] - P[e[:, 1]], axis=1); dl, sl_ = poly_sdf(P[:, 0], P[:, 2], line); el = el * np.where(onl, 1, 12 + 900 * (dl[e].max(1)) ** 1 * 10) * np.where((P[e][:, :, 0] < xc - .006).any(1), 1e4, 1)
    G = sps.coo_matrix((np.r_[el, el], (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n)).tocsr(); cd = np.hypot(P[:, 0] - xc, P[:, 2] - zc) + 10 * ~on
    left = np.argmin(cd + 10 * (P[:, 1] < .05)); right = np.argmin(cd + 10 * (P[:, 1] > -.05)); fr = np.argmin(np.abs(P[:, 1]) + .4 * np.hypot(P[:, 0] - line[-2, 0], P[:, 2] - line[-2, 1]) + 10 * ~on)
    def way(a, b, used=()):
        H = G
        if len(used): H = G.copy(); u = np.zeros(n, bool); u[list(used)] = True; u[[a, b]] = False; co = H.tocoo(); H.data = np.where(u[co.row] | u[co.col], 1e6, H.data)
        _, pr = dijkstra(H, indices=int(a), return_predecessors=True); q = [int(b)]
        while q[-1] != a: q.append(int(pr[q[-1]]))
        return q[::-1]
    path = way(left, fr); path = path + way(fr, right, path[:-1])[1:]; seen = {}; path = np.array(path)
    assert len(np.unique(path)) == len(path), "mouth line crosses itself"
    print("  mouth line", len(path), "vertices, corners", P[[left, right]].round(3).tolist(), "front", P[fr].round(3).tolist(), "on the line", round(float(on[path].mean()), 2))
    mid = path[1:-1]; new = np.full(n, -1); new[mid] = n + np.arange(len(mid)); P = np.concatenate([P, P[mid]]); L = np.concatenate([L, L[mid]])
    # triangles around the cut fall into two fans, left and right of the path; the one with the smaller g is the jaw side
    tr = np.nonzero(np.isin(T, mid).any(1))[0]; F0 = T[tr]; pk_ = set(tuple(sorted(q)) for q in zip(path[:-1].tolist(), path[1:].tolist())); ed = {}; A_, B_ = [], []
    for k, f in enumerate(F0.tolist()):
        for q in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            q = tuple(sorted(q))
            if q in pk_ or (new[q[0]] < 0 and new[q[1]] < 0): continue
            if q in ed: A_.append(k); B_.append(ed[q])
            else: ed[q] = k
    nc, cp = connected_components(sps.coo_matrix((np.ones(len(A_)), (A_, B_)), shape=(len(tr),) * 2), directed=False); gs = np.bincount(cp, weights=g[F0].sum(1), minlength=nc); lowt = np.zeros(len(T), bool); lowt[tr] = gs[cp] < 0; print("  fans", nc, np.bincount(cp).tolist()[:8])
    q = T[lowt]; T = T.copy(); T[lowt] = np.where(new[q] >= 0, new[q], q)
    lowp = path.copy(); lowp[1:-1] = new[mid]; jawmark = np.zeros(len(P), bool); jawmark[new[mid]] = True
    # --- inside: rows across the mouth, i along the lips from the corners to the front, then a pocket behind the corners
    par = arc01(P[path]); nr, nj = 26, 13; tl = np.linspace(0, .468, nr); f = lambda u: np.stack([np.interp(u, par, P[path][:, a]) for a in range(3)], 1)
    lf, rt = f(tl), f(1 - tl); s = np.linspace(0, 1, nj)[None, :, None]; X = lf[:, None] * (1 - s) + rt[:, None] * s; wd = np.linalg.norm(lf - rt, axis=1)
    prof = (4 * s * (1 - s))[..., 0] ** .55; back = np.linspace(1, 0, 9)[:-1][::-1]                                                          # pocket rows
    U, D = X.copy(), X.copy(); lip_scale = sp.MOUTH_IN.get('scale',1.)
    inw = np.array([-.035 * lip_scale, 0, 0])
    fr = np.clip(wd / wd.max(), 0, 1)[:, None] ** .8; U[:, 1:-1] += inw * fr[..., None]; D[:, 1:-1] += inw * fr[..., None]; U[..., 1] *= .90; D[..., 1] *= .88; hU, hD = sp.MOUTH_IN["roof"], sp.MOUTH_IN["floor"]
    U[..., 2] += .012 * lip_scale * fr + hU * prof * fr; D[..., 2] -= .012 * lip_scale * fr + hD * prof * fr; D[..., 2] = np.minimum(D[..., 2], U[..., 2] - .004 * lip_scale * fr)
    pk = []
    for i, b in enumerate(np.linspace(0, 1, 9)[1:]):
        o = np.array([-sp.MOUTH_IN["deep"] * b, 0, sp.MOUTH_IN.get("rise", .05) * b]); k = np.sqrt(1 - b * b * .98); ctr = (U[0] + D[0]) / 2 * [1, .92, 1]
        pk.append(((ctr + (U[0] - ctr) * [1, .96, k]) + o, (ctr + (D[0] - ctr) * [1, .96, k]) + o))
    U = np.concatenate([np.stack([p[0] for p in pk[::-1]]), U]); D = np.concatenate([np.stack([p[1] for p in pk[::-1]]), D]); npk = len(pk); R = len(U)
    base = len(P); iu = base + np.arange(R * nj).reshape(R, nj); idn = base + R * nj + np.arange(R * nj).reshape(R, nj); P = np.concatenate([P, U.reshape(-1, 3), D.reshape(-1, 3)]); F = []
    for G_, fl in ((iu, 0), (idn, 1)):
        a, b, c, d = G_[:-1, :-1].ravel(), G_[1:, :-1].ravel(), G_[1:, 1:].ravel(), G_[:-1, 1:].ravel(); q = np.stack([a, b, c, a, c, d], 1).reshape(-1, 3); F.append(q[:, ::-1] if fl else q)
    q = []                                                                                                                                   # side walls and end of the pocket
    for i in range(npk): 
        a, b, c, d = iu[i, 0], iu[i + 1, 0], idn[i + 1, 0], idn[i, 0]; q += [(a, b, c), (a, c, d)]; a, b, c, d = iu[i, -1], iu[i + 1, -1], idn[i + 1, -1], idn[i, -1]; q += [(a, c, b), (a, d, c)]
    q = [tri[::-1] for tri in q]
    for j in range(nj - 1): a, b, c, d = iu[0, j], iu[0, j + 1], idn[0, j + 1], idn[0, j]; q += [(a, b, c), (a, c, d)]
    F.append(np.array(q))
    # lips: strips between the skin border and the first inner row
    for pth, G_, fl in ((path, iu, 1), (lowp, idn, 0)):
        # Include the transverse end row. Collapsing it to a single
        # point gave 24 zero-area faces and left an open border.
        rim = np.r_[G_[npk:, 0], G_[-1, 1:-1], G_[npk:, -1][::-1]]
        tr_ = np.r_[tl, np.linspace(tl[-1],1.-tl[-1],nj)[1:-1], 1 - tl[::-1]]
        q = np.array(stitch((list(pth), list(par)), (list(rim), list(tr_)))); F.append(q if fl else q[:, ::-1])
    # corner gaps between the two rows of the pocket and the corner vertex
    F.append(np.array([(left, iu[npk, 0], idn[npk, 0]), (right, idn[npk, -1], iu[npk, -1])]))
    # tongue
    tx = np.linspace(0, 1, 22); ta = np.linspace(0, 2 * np.pi, 15)[:-1]; x0 = lf[0, 0] - sp.MOUTH_IN["deep"] * .75; x1 = lf[0, 0] + (lf[-1, 0] - lf[0, 0]) * sp.MOUTH_IN.get("tongue_length",.62); tb = base + 2 * R * nj; ring = []
    zf = lambda x: np.interp(x, D[:, nj // 2, 0], D[:, nj // 2, 2]); zu = lambda x: np.interp(x, U[:, nj // 2, 0], U[:, nj // 2, 2]); wf = lambda x: np.interp(x, D[:, 0, 0], np.abs(D[:, 0, 1]))
    for q in tx:
        x = x0 + (x1 - x0) * q; k = np.sqrt(np.clip(1 - max(0, (q - .55) / .45) ** 2, 0, 1)) + 1e-3; h = min((zu(x) - zf(x)) * .30, sp.MOUTH_IN.get("tongue_height",.05)) * k; wt = min(wf(x) * .55, sp.MOUTH_IN.get("tongue_radius",.09)) * k; ring.append(np.stack([np.full(len(ta), x), wt * np.cos(ta), zf(x) + h * .9 + h * np.sin(ta) * (1 - .25 * np.cos(ta) ** 8)], 1))
    ring = np.array(ring); nt, na = ring.shape[:2]; P = np.concatenate([P, ring.reshape(-1, 3)]); G_ = tb + np.arange(nt * na).reshape(nt, na); H = np.roll(G_, -1, 1); a, b, c, d = G_[:-1].ravel(), G_[1:].ravel(), H[1:].ravel(), H[:-1].ravel(); F.append(np.stack([a, c, b, a, d, c], 1).reshape(-1, 3))
    F = np.concatenate(F).astype(T.dtype); tag = np.r_[np.zeros(len(T), int), np.ones(len(F), int)]; T = np.concatenate([T, F]); L = np.concatenate([L, np.full(len(P) - len(L), next(names.index(k) for k in ("beak_low", "beak_up", "skull") if k in names), L.dtype)])
    # weights of the new vertices: roof = head, floor and tongue = jaw, pocket blends
    jw = np.zeros(len(P)); jw[:len(jawmark)][jawmark] = 1; jw[idn[npk:]] = 1; bl = np.linspace(.35, .9, npk)[:, None]; jw[idn[:npk]] = bl; jw[iu[:npk]] = .0; jw[tb:] = np.repeat(np.linspace(.75, 1, nt), na)
    kind = np.zeros(len(P), int); kind[base:] = 1; kind[path] = 2; kind[lowp] = 3; kind[[left, right]] = 4
    return P, T, L, tag, jw, kind


def eyes(P, T, L, tag, jw, kind, names, sp):
    """almond opening in the skin around the eye axis, lid rim turned inwards, eyeball. tag: 2 = eyeball, 3 = lid rim"""
    E = np.array(sp.EYE); r = sp.EYE_R; a, b, tilt = sp.EYE_OPEN; lid = np.zeros(len(P))
    for q in (1, -1):
        c = E * [1, q, 1]; ax = np.array(sp.EYE_AXIS) * [1, q, 1]; up = np.array([0, 0, 1.0]); up -= ax * (up @ ax); up /= np.linalg.norm(up); fw = np.cross(up, ax) * q; fw /= np.linalg.norm(fw)      # fw = towards the snout
        fw *= np.sign(fw[0]); ct, st = np.cos(tilt), np.sin(tilt)
        def loc(P): d = P - c; x, z, w = d @ fw, d @ up, d @ ax; return (x * ct + z * st) / a, (-x * st + z * ct) / b, w, np.hypot(x, z)
        u, v, wv, rad = loc(P); side = (wv > .0) & (rad < .3) & (wv < .25); rr = np.sqrt(u * u + v * v * (1 + .6 * u * u)); g = np.where(side, (rr - 1) * b, .3); where = side & (np.abs(rr - 1) < .8)
        P, T, g, (L, jw, kind, lid), on, src = split_iso(P, T, g, where, [L, jw, kind, lid], snap=.25); tag = tag[src]
        ce = P[T].mean(1) - c; hole = (g[T] < 1e-12).all(1) & (ce @ ax > 0) & (np.linalg.norm(ce, axis=1) < .2) & (tag == 0); T, tag = T[~hole], tag[~hole]
        lp = [l for l in boundary_loops(T) if len(l) > 8 and np.linalg.norm(P[l].mean(0) - c) < .14]; assert lp, "eye opening not found: skin does not cover the ball"
        lp = np.array(lp[0]); n = len(lp); prev = lp; F = []
        d = P[lp] - c; ln = np.linalg.norm(d, axis=1, keepdims=True); tgt = c + d / ln * np.clip(ln, r * 1.04, r * 1.13); mv = tgt - P[lp]                               # the skin border lies on the ball
        k_, i_ = cKDTree(P[lp]).query(P, workers=4); f = np.exp(-(k_ / getattr(sp,'ORBIT_SOFT',.035)) ** 2) * (side_ok := ((P - c) @ ax > -.02)); P = P + mv[i_] * f[:, None]
        for s, dep in ((.985, 1.005), (.92, .965), (.84, .93)):
            d = P[lp] - c; dv = d / np.linalg.norm(d, axis=1, keepdims=True); al = dv @ ax; pr = dv - al[:, None] * ax; nd = pr / np.maximum(np.linalg.norm(pr, axis=1, keepdims=True), 1e-9) * np.sin(np.minimum(np.arccos(np.clip(al, -1, 1)) + (1 - s) * 2.2, 1.5))[:, None]; nd = nd + ax * np.sqrt(np.maximum(1 - (nd ** 2).sum(1), 0))[:, None]; X = c + nd * r * dep
            new = len(P) + np.arange(n); P = np.concatenate([P, X]); L = np.r_[L, L[lp]]; jw = np.r_[jw, jw[lp]]; kind = np.r_[kind, np.full(n, 5)]; lid = np.r_[lid, np.zeros(n)]; nx = np.roll(np.arange(n), -1); F += [np.stack([prev[nx], prev, new], 1), np.stack([prev[nx], new, new[nx]], 1)]; prev = new
        F = np.concatenate(F); T = np.concatenate([T, F.astype(T.dtype)]); tag = np.r_[tag, np.full(len(F), 3)]
        u, v, wv, rad = loc(P); rr = np.sqrt(u * u + v * v); f = np.clip(1 - (rr - 1) / sp.LID_FALL, 0, 1); f = f * f * (3 - 2 * f); upw = np.clip(v / np.maximum(rr, 1e-6) * 1.8 + .10, 0, 1); lid = np.maximum(lid, np.where((wv > -.03) & (rad < .3), f * upw, 0))
        nu, nv = 40, 26; th = np.linspace(0, 2 * np.pi, nu, endpoint=False); ph = np.linspace(0, np.pi * .62, nv); ir = sp.EYE_IRIS; X = [c + ax * r * 1.055]
        for p in ph[1:]: bul = 1 + .055 * np.exp(-(p / ir) ** 4); X += [c + r * bul * (ax * np.cos(p) + np.sin(p) * (fw * np.cos(t) + up * np.sin(t))) for t in th]
        X = np.array(X); b0 = len(P); g_ = b0 + 1 + np.arange((nv - 1) * nu).reshape(nv - 1, nu); h = np.roll(g_, -1, 1); F = [np.stack([np.full(nu, b0), g_[0], h[0]], 1)]; A, B, C, D = g_[:-1].ravel(), g_[1:].ravel(), h[1:].ravel(), h[:-1].ravel(); F += [np.stack([A, B, C, A, C, D], 1).reshape(-1, 3)]; F = np.concatenate(F)
        fn = np.cross(X[F[0, 1] - b0] - X[F[0, 0] - b0], X[F[0, 2] - b0] - X[F[0, 0] - b0]); F = F if fn @ ax > 0 else F[:, ::-1]
        P = np.concatenate([P, X]); T = np.concatenate([T, F.astype(T.dtype)]); tag = np.r_[tag, np.full(len(F), 2)]; k = len(X); L = np.r_[L, np.full(k, names.index("skull"), L.dtype)]; jw = np.r_[jw, np.zeros(k)]; kind = np.r_[kind, np.full(k, 6 if q > 0 else 7)]; lid = np.r_[lid, np.zeros(k)]
    return P, T, L, tag, jw, kind, lid


def side_of_cut(P, T, kind):
    """True = below the mouth cut: nearer along the skin to the lower lip than to the upper one"""
    e = M.edges(T); l = np.linalg.norm(P[e[:, 0]] - P[e[:, 1]], axis=1); G = sps.coo_matrix((np.r_[l, l], (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(len(P),) * 2).tocsr()
    far = lambda k: dijkstra(G, indices=np.nonzero(kind == k)[0], min_only=True, limit=.6)
    return far(3) < far(2)


def parts(sp, w):
    d = np.load(os.path.join(w, "retopo.npz")); P, T, L = d["P"].astype(float), d["T"].astype(np.int64), d["L"]; names = [str(n) for n in d["names"]]
    rig = json.load(open(os.path.join(ROOT, "Source_Assets", "dinos", sp.FOLDER, "rig.json"))); ids = {b["name"]: i for i, b in enumerate(rig["bones"])}
    W0 = skin.weights(P, T, rig, sp, L, names); n0 = len(P); P0 = P.copy()
    if hasattr(sp,'articulate'): W0 = skin.prune(sp.articulate(P,T,W0,ids,L,names))
    P, T, L, tag, jw, kind = mouth(P, T, L, names, sp); P, T, L, tag, jw, kind, lid = eyes(P, T, L, tag, jw, kind, names, sp)
    dd, ii = cKDTree(P0).query(P, k=4, workers=4); ww = 1 / np.maximum(dd, 1e-5) ** 2; ww /= ww.sum(1, keepdims=True); W = (W0[ii] * ww[..., None]).sum(1)
    H, J = ids["head"], ids["jaw"]; m = kind == 1; W[m] = 0; W[m, H] = 1 - jw[m]; W[m, J] = jw[m]; m = kind == 2; W[m, H] += W[m, J]; W[m, J] = 0; m = kind == 3; s = W[m].sum(1); W[m] = 0; W[m, J] = 1
    m = kind == 4; W[m, H], W[m, J] = .5, .5
    # sharp lips: skin in front of the mouth corner belongs fully to its side of the cut
    cx = sp.P3(*sp.MOUTH_LINE[0], 0)[0]; m = (P[:, 0] > cx) & (kind == 0); sj = W[:, H] + W[:, J]; low = side_of_cut(P, T[tag == 0], kind)
    if hasattr(sp,"CUT_BAND"):
        # Farther than a narrow ring the uncut skin already has the
        # species-specific throat weights. Large jaws exceed the bounded
        # surface search, where neither lip would be found.
        m &= cKDTree(P[(kind==2)|(kind==3)]).query(P,workers=2)[0] < sp.CUT_BAND
    W[m, J] = np.where(low, sj, 0)[m]; W[m, H] = np.where(low, 0, sj)[m]
    # Let the commissure flex instead of separating two coincident lip
    # vertices by a full jaw rotation at the common endpoint.
    corner = getattr(sp,"LIP_SOFT",0.)
    if corner and np.any(kind==4):
        distance = cKDTree(P[kind==4]).query(P,workers=2)[0]
        u = np.clip(distance/corner,0,1)
        strength = (1-u*u*(3-2*u))*.5
        adjust = (W[:,H]-W[:,J])*strength
        W[:,H]-=adjust
        W[:,J]+=adjust
    for s, k, b in ((1, 6, "eye_l"), (-1, 7, "eye_r")): m = kind == k; W[m] = 0; W[m, ids[b]] = 1
    for q, b in ((1, "lid_l"), (-1, "lid_r")): f = lid * (P[:, 1] * q > 0) * (kind != 6) * (kind != 7); W *= (1 - f)[:, None]; W[:, ids[b]] += f
    W = skin.prune(W)
    if hasattr(sp,"fold_skin"): W=skin.prune(sp.fold_skin(P,T,W,list(ids)))
    np.savez(os.path.join(w, "parts.npz"), P=P, T=T, L=L, tag=tag, W=W, kind=kind, names=d["names"]); print("parts", len(P), "verts", len(T), "tris")


# ---- 3 uv ------------------------------------------------------------------------------------------------------------
def smooth_faces(P, T, it):
    N = M.normals(P, T); S = M.uniform_smoother(T, len(P))
    for _ in range(it): N = .3 * N + .7 * (S @ N)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9); return N


def clean_labels(T, lab, it=8, minf=150):
    """majority smoothing of face labels, small islands go to the neighbour"""
    n = len(T); e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); es = np.sort(e, 1); k = es[:, 0].astype(np.int64) * (int(T.max()) + 1) + es[:, 1]; o = np.argsort(k, kind="stable"); f = np.tile(np.arange(n), 3)[o]; ks = k[o]; s = ks[1:] == ks[:-1]; a, b = f[:-1][s], f[1:][s]
    A = sps.coo_matrix((np.ones(2 * len(a)), (np.r_[a, b], np.r_[b, a])), shape=(n, n)).tocsr(); nl = lab.max() + 1
    for _ in range(it):
        H = sps.coo_matrix((np.ones(n), (np.arange(n), lab)), shape=(n, nl)).tocsr(); V = (A @ H + H * 1.5).toarray(); lab = V.argmax(1)
    for _ in range(3):
        same = lab[a] == lab[b]; G = sps.coo_matrix((np.ones(same.sum()), (a[same], b[same])), shape=(n, n)); nc, c = connected_components(G, directed=False); sz = np.bincount(c); big = {}
        for i in np.argsort(-sz): big.setdefault(lab[np.argmax(c == i)] if sz[i] < 5 else lab[np.nonzero(c == i)[0][0]], i) if sz[i] >= minf else None
        bad = sz[c] < minf
        if not bad.any(): break
        for x, y in ((a, b), (b, a)): m = bad[x] & ~bad[y]; lab[x[m]] = lab[y[m]]; bad[x[m]] = False
    return lab


def components(T, lab):
    """every connected piece of a label becomes its own chart"""
    n = len(T); e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); es = np.sort(e, 1); k = es[:, 0].astype(np.int64) * (int(T.max()) + 1) + es[:, 1]; o = np.argsort(k, kind="stable"); f = np.tile(np.arange(n), 3)[o]; ks = k[o]; s = ks[1:] == ks[:-1]; a, b = f[:-1][s], f[1:][s]; m = lab[a] == lab[b]
    return connected_components(sps.coo_matrix((np.ones(m.sum()), (a[m], b[m])), shape=(n, n)), directed=False)[1]


def cut_path(P, T, start, end, cost, allowed=None):
    e = M.edges(T); L = np.linalg.norm(P[e[:, 0]] - P[e[:, 1]], axis=1) * (1 + (cost[e[:, 0]] + cost[e[:, 1]]) / 2)
    if allowed is not None: L = np.where(allowed[e].all(1), L, 1e5)
    G = sps.coo_matrix((np.r_[L, L], (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(len(P),) * 2).tocsr(); _, pr = dijkstra(G, indices=int(start), return_predecessors=True); p = [int(end)]
    while p[-1] != start and pr[p[-1]] >= 0: p.append(int(pr[p[-1]]))
    return np.array(p)


def uvin(sp, w):
    d = np.load(os.path.join(w, "parts.npz")); P, T = d["P"], d["T"]; names = [str(n) for n in d["names"]]
    slot, chart, seams = sp.charts(P, T, d["L"], names, d["tag"], d["W"], sys.modules[__name__])
    # Separate the palate and mouth floor on their junction with
    # the throat, then open the underside of the tongue lengthwise.
    oral = np.flatnonzero(d["tag"] == 1)
    if len(oral) >= 2*33*12*2 + 56 + 588:
        label = chart.max()+1
        ns = 33*12*2
        k = (len(oral)-2*ns-56-2-588)//2
        chart[oral[:ns]] = label
        chart[oral[ns:ns*2]] = label+1
        chart[oral[ns*2:ns*2+56]] = label+2
        rim = 2*ns+56
        chart[oral[rim:rim+k]] = label
        chart[oral[rim+k:rim+2*k]] = label+1
        chart[oral[rim+2*k:rim+2*k+2]] = label+2
        chart[oral[-588:]] = label+3
        ring = np.unique(T[oral[-588:]]).reshape(22,14)[:,10]
        seams.append(np.column_stack((ring[:-1],ring[1:])))
    base = chart.copy(); chart = components(T, chart); den = {int(c): getattr(sp, "UV_DENSITY", {}).get(int(base[np.argmax(chart == c)]), 1.0) for c in np.unique(chart)}
    np.savez(os.path.join(w, "uvin.npz"), P=P, T=T, slot=slot, chart=chart, seams=np.concatenate(seams) if len(seams) else np.zeros((0, 2), int), den=json.dumps(den)); print("charts", {SLOTS[s]: int(len(np.unique(chart[slot == s]))) for s in np.unique(slot)})


def uvout(sp, w):
    d = np.load(os.path.join(w, "parts.npz")); u = np.load(os.path.join(w, "uvin.npz")); o = np.load(os.path.join(w, "uvout.npz")); P, T, slot, chart = d["P"], d["T"], u["slot"], u["chart"]; den = {int(k): v for k, v in json.loads(str(u["den"])).items()}
    if os.environ.get("DINO_ORAL_UV") == "1":
        # Only the mouth mesh changed. Reuse coordinates solely for
        # unchanged vertices, triangles and slots. Verify before writing.
        edited = (slot == 4)
        cu = np.zeros_like(o["uv"])
        with np.load(os.path.join(w, "game.npz")) as prior:
            prev = prior["slot"] != 4
            if (not np.array_equal(T[~edited],prior["T"][prev]) or
                    not np.array_equal(slot[~edited],prior["slot"][prev]) or
                    not np.allclose(P[T[~edited]],prior["P"][prior["T"][prev]],atol=1.e-7)):
                raise ValueError("Surface changed. Full unwrap required.")
            cu[~edited] = prior["cuv"][prev]
        cu[edited] = pack(P,T[edited],slot[edited],chart[edited],o["uv"][edited],den)
    else:
        cu = pack(P, T, slot, chart, o["uv"], den)
    cu = eye_uv(P, T, d["kind"], cu, sp)
    np.savez(os.path.join(w, "game.npz"), P=P, T=T, L=d["L"], tag=d["tag"], W=d["W"], kind=d["kind"], names=d["names"], slot=slot, chart=chart, cuv=cu)


def eye_uv(P, T, kind, uv, sp):
    """both eyeballs use the whole square: centre = axis of the eye, radius = angle, u towards the snout, v up"""
    for q, k in ((1, 6), (-1, 7)):
        f = (kind[T] == k).all(1); c = np.array(sp.EYE) * [1, q, 1]; ax = np.array(sp.EYE_AXIS) * [1, q, 1]; up = np.array([0, 0, 1.0]); up -= ax * (up @ ax); up /= np.linalg.norm(up); fw = np.cross(up, ax); fw *= np.sign(fw[0]) / np.linalg.norm(fw)
        d = P[T[f]] - c; d /= np.linalg.norm(d, axis=2, keepdims=True); p = np.arccos(np.clip(d @ ax, -1, 1)); x, y = d @ fw, d @ up; l = np.maximum(np.hypot(x, y), 1e-9); r = p / (np.pi * .62) * .49; uv[f] = np.stack([.5 + r * x / l, .5 + r * y / l], -1)
    return uv


def pack(P, T, slot, chart, uv, dens, N=1024, gap=2):
    """our own packer: charts at true scale (times dens[chart]), 36 rotations, first free place, largest common scale. gap in cells of 1/N"""
    import cv2; out = np.zeros_like(uv)
    for s in np.unique(slot):
        C = []
        for c in np.unique(chart[slot == s]):
            f = np.nonzero((slot == s) & (chart == c))[0]; q = uv[f].astype(float); p = P[T[f]]; a3 = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum() / 2; d1, d2 = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]; sg = (d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]).sum() / 2
            if sg < 0: q[..., 0] *= -1
            q = (q - q.reshape(-1, 2).mean(0)) * np.sqrt(a3 / max(abs(sg), 1e-12)) * dens.get(int(c), 1.0); C.append((f, q, a3 * dens.get(int(c), 1.0) ** 2))
        C.sort(key=lambda c: -c[2]); tot = sum(c[2] for c in C); best = None; lo, hi = .05 / np.sqrt(tot), 1.0 / np.sqrt(tot)
        def mask(q, k):
            z = q * k * N; mn = z.reshape(-1, 2).min(0); z = z - mn; W, H = (np.ceil(z.reshape(-1, 2).max(0)) + 2 * gap + 1).astype(int)
            if W > N or H > N: return None, mn
            m = np.zeros((H, W), np.uint8)
            for tr in ((z + gap) * 16).astype(np.int32): cv2.fillConvexPoly(m, tr, 1, shift=4)
            return cv2.dilate(m, np.ones((2 * gap - 1,) * 2, np.uint8)), mn
        def attempt(k):
            occ = np.zeros((N, N), np.float32); res = []
            for f, q, _ in C:
                bestp = None; big = q.shape[0] > 400
                for a in np.arange(0, 180, 15 if big else 45):
                    r = np.radians(a); R = np.array([[np.cos(r), -np.sin(r)], [np.sin(r), np.cos(r)]]); z = q @ R.T; m, mn = mask(z, k)
                    if m is None: continue
                    h = 4; mo = cv2.dilate(m, np.ones((h, h), np.uint8), anchor=(0, 0))[::1]; oc = cv2.resize(occ, (N // h, N // h), interpolation=cv2.INTER_AREA); ms = np.zeros((-(-m.shape[0] // h), -(-m.shape[1] // h)), np.float32); mm = np.zeros((ms.shape[0] * h, ms.shape[1] * h), np.uint8); mm[:m.shape[0], :m.shape[1]] = m; ms = mm.reshape(ms.shape[0], h, ms.shape[1], h).max((1, 3)).astype(np.float32)
                    if ms.shape[0] > oc.shape[0] or ms.shape[1] > oc.shape[1]: continue
                    hit = cv2.matchTemplate((oc > 0).astype(np.float32), ms, cv2.TM_CCORR); fr = np.argwhere(hit < .5)
                    if not len(fr): continue
                    sc = np.maximum(fr[:, 0] + ms.shape[0], fr[:, 1] + ms.shape[1]) * 1.0 + .02 * (fr[:, 0] + fr[:, 1]); i = sc.argmin()
                    if bestp is None or sc[i] < bestp[0]: bestp = (sc[i], fr[i] * h, z, m, mn)
                if bestp is None: return None
                _, (y, x), z, m, mn = bestp; occ[y:y + m.shape[0], x:x + m.shape[1]] = np.maximum(occ[y:y + m.shape[0], x:x + m.shape[1]], m[:N - y, :N - x]); res.append((f, (z * k * N - mn + gap + [x, y]) / N))
            return res
        for _ in range(9):
            k = (lo + hi) / 2; r = attempt(k)
            if r is None: hi = k
            else: best, lo = r, k
        for f, z in best: out[f] = np.stack([z[..., 0], 1 - z[..., 1]], -1)[:, :, :] if False else z
        print("pack", SLOTS[s], "fill", round(tot * lo * lo, 3), "texel/m at 4096", round(lo * 4096))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("species"); ap.add_argument("--verts", type=int, default=110000); ap.add_argument("--stage", default="retopo,parts,uvin"); ap.add_argument("--src", default="high.npz"); a = ap.parse_args(); sp = importlib.import_module(a.species); w = os.path.join(ROOT, "Work", "dinos", sp.FOLDER)
    for s in a.stage.split(","):
        t0 = time.time(); {"retopo": lambda: retopo(sp, w, a.verts, a.src), "parts": lambda: parts(sp, w), "uvin": lambda: uvin(sp, w), "uvout": lambda: uvout(sp, w)}[s](); print(s, f"{time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__": main()
