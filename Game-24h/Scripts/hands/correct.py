"""Corrective shapes: skin every finger to its full curl, pull the skin back onto the exact field of the curled finger, express the difference in the rest pose -> Work/hands/correctives.npz (per vertex of glove_cut)"""
import numpy as np, torch, scipy.sparse as sp
import rig, sdf, seams, skin, pose_out
T = seams.T


def main():
    d = np.load("Work/hands/glove_cut.npz"); P, Tr = d["P"], d["T"]; k = np.load("Work/hands/glove_skin.npz"); W = k["W"]; out = {}; A = skin.cotan(P, Tr)[0]; A = sp.diags(1 / np.asarray(A.sum(1)).ravel()) @ A
    zero = {key: 0. for key in pose_out.RELAX}
    for n in rig.FN + ["thumb"]:
        q = dict(zero); q.update({"t_3": 70, "t_2": 45} if n == "thumb" else {n + "_1": 74, n + "_2": 92, n + "_3": 58}); R, H = rig.fk(pose_out.joints(q)); M = R @ np.transpose(rig.R0, (0, 2, 1)); B = np.einsum("vb,bij->vij", W, M); L = skin.lbs(P, W, (R, H)); infl = sum(W[:, rig.IDX[f"{n}_0{i}"]] for i in (1, 2, 3)); act = np.nonzero(infl > .01)[0]; base = rig.IDX[n + ("_02" if n == "thumb" else "_01")]; x1 = ((P - rig.H0[base]) @ rig.R0[base])[:, 0]
        with torch.no_grad():
            rest = T(P[act]); near = T(np.clip((26 - x1[act]) / 10, 0, 1)); cut = near if n != "thumb" else T(np.clip((12 - x1[act]) / 8, 0, 1))
            def field(p, pose):
                pal, fs = sdf.hand(p, pose, parts=True); f = fs[n]; j = sdf.smin(pal, f, 6.5 if n != "thumb" else 5); return torch.where(cut > .5, j, f)
            f0 = field(rest, (rig.R0, rig.H0)); p = T(L[act])
            for _ in range(8): g = sdf.grad(lambda z: field(z, (R, H)) if len(z) == len(act) else None, p); p = p - ((field(p, (R, H)) - f0) * .8).clamp(-1.5, 1.5)[:, None] * g
            t = p.cpu().numpy()
        D = np.zeros_like(P); u = t - L[act]; l = np.linalg.norm(u, axis=1, keepdims=True); u *= np.minimum(1, 4.0 / np.maximum(l, 1e-6)); D[act] = u * np.clip(infl[act] / .25, 0, 1)[:, None] * np.clip((x1[act] - (16 if n != 'thumb' else 4)) / 12, 0, 1)[:, None]      # the knuckle row itself skins well without help
        for _ in range(6): D = .5 * D + .5 * (A @ D)
        E = np.linalg.solve(B + 1e-4 * np.eye(3), D[..., None])[..., 0]; l = np.linalg.norm(E, axis=1); E *= np.minimum(1, 5 / np.maximum(l, 1e-9))[:, None]; out["fix_" + n] = E.astype(np.float32); print(n, "correction max", np.abs(l).max().round(2), "mean of moved", l[l > .05].mean().round(2), flush=True)
    np.savez("Work/hands/correctives.npz", **out)


if __name__ == "__main__": main()
