"""Skin weights of the right arm. glove(P,T) and sleeve(P,LAY) -> (nv, nbones) in the order rig.NAMES.
Hard bone labels from the anatomy are diffused over the surface (implicit heat flow), so neighbouring fingers never bleed into each other."""
import numpy as np, torch, scipy.sparse as sp, scipy.sparse.linalg as spl
import rig, sdf, seams


def smooth(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def labels(P):
    p = seams.T(P); L = np.full(len(P), rig.IDX["hand"]); sig = np.full(len(P), 7.0)
    with torch.no_grad():
        pal, fs = sdf.hand(p, parts=True); D = np.stack([fs[n].cpu().numpy() for n in rig.FN], 1); th = fs["thumb"].cpu().numpy()
        t1 = (p - seams.T(rig.H0[rig.IDX["thumb_01"]])) @ seams.T(rig.R0[rig.IDX["thumb_01"]]); T = rig.THUMB
        dt = torch.minimum(sdf.cone(t1, (4, 0, -2), (T["L"][0], 0, 0), 13.0, T["r"][1]), sdf.ell(t1, (24, -3, -9), (24, 13.5, 14))).cpu().numpy()
        dm = np.stack([sdf.cone(((p - seams.T(rig.H0[rig.IDX[n + "_meta"]])) @ seams.T(rig.R0[rig.IDX[n + "_meta"]])), (6, 0, -5), (float(rig.LEN[rig.IDX[n + "_meta"]]), 0, -3), 11., 12.).cpu().numpy() for n in rig.FN], 1)
    lp = lambda n: (P - rig.H0[rig.IDX[n]]) @ rig.R0[rig.IDX[n]]
    x = P[:, 0]; m = x > 30; L[m] = np.array([rig.IDX[n + "_meta"] for n in rig.FN])[dm[m].argmin(1)]
    m = (dt < dm.min(1) - 1.0) & (x > 8); L[m] = rig.IDX["thumb_01"]
    f = D.argmin(1)
    for i, n in enumerate(rig.FN):
        q1, q2, q3 = lp(n + "_01"), lp(n + "_02"), lp(n + "_03"); r = rig.FINGERS[n]["r"][0]
        own = (f == i) & (q1[:, 0] > 1.5 - q1[:, 2] * .55) & (D[:, i] < 4); L[own] = rig.IDX[n + "_01"]; sig[own] = np.where(q1[own, 0] > 20, 4.3, 6.0)
        b = own & (q2[:, 0] > 0) & (q1[:, 0] > 25); L[b] = rig.IDX[n + "_02"]; b = b & (q3[:, 0] > 0); L[b] = rig.IDX[n + "_03"]; sig[b] = 3.8
    q1, q2, q3 = lp("thumb_01"), lp("thumb_02"), lp("thumb_03"); own = (th < D.min(1)) & (q2[:, 0] > -q2[:, 2] * .3) & (th < 5) & (q1[:, 0] > 30); L[own] = rig.IDX["thumb_02"]; sig[own] = 5.0; b = own & (q3[:, 0] > 0); L[b] = rig.IDX["thumb_03"]; sig[b] = 4.6
    L[x < -2] = rig.IDX["forearm_twist"]; sig[x < 14] = 9.5
    return L, sig


def cotan(P, T):
    n = len(P); W = sp.csr_matrix((n, n)); A = np.zeros(n)
    for k in range(3):
        i, j, l = T[:, k], T[:, (k + 1) % 3], T[:, (k + 2) % 3]; u, v = P[i] - P[l], P[j] - P[l]; cr = np.linalg.norm(np.cross(u, v), axis=1); c = np.clip((u * v).sum(1) / np.maximum(cr, 1e-9), .02, 5) / 2
        W = W + sp.coo_matrix((np.r_[c, c], (np.r_[i, j], np.r_[j, i])), (n, n)).tocsr(); np.add.at(A, l, cr / 6)
    return W, A


def glove(P, T):
    L, sig = labels(P); n = len(P); W, A = cotan(P, T); k = sig ** 2 / 2; C = W.tocoo(); C = sp.coo_matrix((C.data * (k[C.row] + k[C.col]) / 2, (C.row, C.col)), (n, n)).tocsr(); K = sp.diags(np.asarray(C.sum(1)).ravel()) - C
    H = np.zeros((n, len(rig.NAMES))); H[np.arange(n), L] = 1; M = sp.diags(np.maximum(A, 1e-6)); S = spl.splu((M + K).tocsc()); X = H
    for _ in range(1): X = S.solve(M @ X)
    return prune(X), L


def sleeve(P):
    x = P[:, 0]; w = np.zeros((len(P), len(rig.NAMES))); e = smooth(rig.ELBOW - 42, rig.ELBOW + 42, x); t = smooth(-240, -65, x)
    w[:, rig.IDX["upperarm"]] = 1 - e; w[:, rig.IDX["lowerarm"]] = e * (1 - t); w[:, rig.IDX["forearm_twist"]] = e * t; return w


def prune(X, k=6):
    X = np.maximum(X, 0); X[X < .004] = 0; th = np.sort(X, 1)[:, -k][:, None]; X = np.where(X >= th, X, 0); return X / X.sum(1, keepdims=True)


def lbs(P, W, pose, N=None):
    R, H = pose; M = R @ np.transpose(rig.R0, (0, 2, 1)); t = H - np.einsum("bij,bj->bi", M, rig.H0); A = np.einsum("vb,bij->vij", W, M); p = np.einsum("vij,vj->vi", A, P) + W @ t
    if N is None: return p
    n = np.einsum("vij,vj->vi", A, N); return p, n / np.linalg.norm(n, axis=1, keepdims=True)


def curl(f=1.0, thumb=(0, 0, 0, 0, 0), spread=0.0, only=None):
    Y = lambda a: rig.rot((0, 1, 0), a); Z = lambda a: rig.rot((0, 0, 1), a); d = {}
    for i, n in enumerate(rig.FN):
        if only and n not in only: continue
        g = f[i] if hasattr(f, "__len__") else f; d[n + "_01"] = Z(spread * (1.5 - i)) @ Y(75 * g); d[n + "_02"] = Y(92 * g); d[n + "_03"] = Y(58 * g)
    a = thumb; d["thumb_01"] = Z(a[0]) @ Y(a[1]) @ rig.rot((1, 0, 0), a[2]); d["thumb_02"] = Y(a[3]); d["thumb_03"] = Y(a[4]); return d


if __name__ == "__main__":
    import rast; from PIL import Image
    d = np.load("Work/hands/glove_cut.npz"); P, T = d["P"], d["T"]; W, L = glove(P, T); np.savez("Work/hands/glove_skin.npz", W=W, L=L); print("max influences", (W > 0).sum(1).max())
    rng = np.random.default_rng(1); C = rng.uniform(.35, 1, (len(rig.NAMES), 3)); C = W @ C; ims = []
    for dl in ({}, curl(.45, (0, 10, 0, 10, 15)), curl(1.0, (-8, 25, -20, 35, 45), spread=2)):
        q = lbs(P, W, rig.fk(dl)); ims += [rast.view(q, T, a, u, (62, 5, -12), 250, (900, 620), C=C if not dl else None, dev=sdf.DEV) for a, u in (((0, 0, -1), (0, 1, 0)), ((-.5, -.7, -.45), (0, 0, 1)), ((0, 0, 1), (0, -1, 0)))]
    Image.fromarray(rast.sheet(ims, 3)).save("Work/hands/pv_skin.png")
