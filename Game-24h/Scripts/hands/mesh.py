"""Glove mesh, step 1: surface nets from the field -> glove_dense.npz (P mm, Q quads). Step 2 (retopo.py, Blender) -> quads. Step 3 = this file with 'cut'."""
import sys, numpy as np, torch
import rig, sdf, seams

XCUT = -62.0


def surface_nets(F, lo, vox):
    """F[z,y,x] -> vertices (n,3) xyz, quads (m,4), outward winding (F<0 inside)"""
    s = F < 0; c = np.zeros(tuple(np.array(F.shape) - 1), np.int8)
    for dz in (0, 1):
        for dy in (0, 1):
            for dx in (0, 1): c += s[dz:F.shape[0] - 1 + dz, dy:F.shape[1] - 1 + dy, dx:F.shape[2] - 1 + dx]
    act = (c > 0) & (c < 8); idx = -np.ones(act.shape, np.int64); idx[act] = np.arange(act.sum()); Z = np.argwhere(act)
    acc = np.zeros((len(Z), 3)); cnt = np.zeros(len(Z)); C = [(a, b, d) for a in (0, 1) for b in (0, 1) for d in (0, 1)]
    val = {k: F[Z[:, 0] + k[0], Z[:, 1] + k[1], Z[:, 2] + k[2]] for k in C}
    for a in C:
        for ax in range(3):
            if a[ax]: continue
            b = list(a); b[ax] = 1; b = tuple(b); fa, fb = val[a], val[b]; m = (fa < 0) != (fb < 0); t = np.where(m, fa / np.where(m, fa - fb, 1), 0)
            p = np.tile(np.array(a, float), (len(Z), 1)); p[:, ax] += t; acc[m] += p[m]; cnt[m] += 1
    V = (Z + acc / cnt[:, None])[:, ::-1] * vox + np.asarray(lo)
    Q = []
    for ax in range(3):
        o = [k for k in range(3) if k != ax]; sl0 = [slice(None)] * 3; sl1 = [slice(None)] * 3; sl0[ax] = slice(0, -1); sl1[ax] = slice(1, None)
        ch = s[tuple(sl0)] != s[tuple(sl1)]; e = np.argwhere(ch); ok = np.ones(len(e), bool)
        for k in o: ok &= (e[:, k] > 0) & (e[:, k] < F.shape[k] - 1)
        e = e[ok]; q = []
        for d in ((0, 0), (1, 0), (1, 1), (0, 1)):
            f = e.copy(); f[:, o[0]] -= d[0]; f[:, o[1]] -= d[1]; q.append(idx[f[:, 0], f[:, 1], f[:, 2]])
        q = np.stack(q, 1); Q.append(q)
    Q = np.concatenate(Q); Q = Q[(Q >= 0).all(1)]
    n = np.cross(V[Q[:, 1]] - V[Q[:, 0]], V[Q[:, 2]] - V[Q[:, 0]]); g = sdf.grad(sdf.fast, seams.T(V[Q].mean(1)), .5).cpu().numpy()
    fl = (n * g).sum(1) < 0; Q[fl] = Q[fl][:, ::-1]
    return V, Q


def compact(V, Q, keep):
    Q = Q[keep]; u, inv = np.unique(Q, return_inverse=True); return V[u], inv.reshape(Q.shape)


if __name__ == "__main__":
    with torch.no_grad():
        F = sdf.grid()[0, 0, ::2, ::2, ::2].cpu().numpy(); V, Q = surface_nets(F, sdf.LO, sdf.VOX * 2)
        V, Q = compact(V, Q, (V[Q][:, :, 0] > XCUT).all(1)); V = seams.project(V, 4)
        np.savez("Work/hands/glove_dense.npz", P=V, Q=Q); print(len(V), "verts", len(Q), "quads")
        import json; json.dump({k: v.tolist() for k, v in seams.seams().items()}, open("Work/hands/seams.json", "w"))
