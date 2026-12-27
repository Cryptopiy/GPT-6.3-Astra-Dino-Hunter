"""The old waxed jacket under the rifle (Style/08): own cloth in numpy, thrown over a bundle, pressed down by the rifle -> Work/fp/still_cloth.npz.  python Scripts/fp/still_drape.py [steps]   (about 1 min, 0.3 GB)
Still frame, metres, right handed: x view, y left, z up from the table top. Layout: Work/fp/still_frame.json."""
import sys, json, time; sys.path[:0] = ["Scripts/fp", "Tools", "Scripts/camp"]
import numpy as np, dmesh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as Rot
from kit import noise
F = json.load(open("Work/fp/still_frame.json")); S = .0072; dt = 1 / 100
ax = np.array(F["axis"]) * [1, -1]; ax /= np.linalg.norm(ax); side = np.array([-ax[1], ax[0]])
place = lambda s, c: s[..., None] * ax + c[..., None] * side
# ---- rifle as three tubes of ellipses in its own space (cm, y right)
m = dmesh.load("Source_Assets/rifle/rifle.dmesh"); G = m["P"] * [100., -100, 100]; mat = np.zeros(len(G), int)
for i in range(len(m["materials"])): mat[np.unique(m["T"][m["MAT"] == i])] = i
im = {n.split("_")[-1]: i for i, n in enumerate(m["materials"])}; W = Rot.from_quat(F["rifle"]["quat"]).as_matrix(); rp = np.array(F["rifle"]["pos"])
def tube(mask, x0, x1, step=2.):
    X = np.arange(x0, x1 + .1, step); r = []
    for x in X: q = G[mask & (np.abs(G[:, 0] - x) < 1.3)]; lo, hi = q.min(0), q.max(0); r.append([(lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2, (hi[1] - lo[1]) / 2 * 1.06, (hi[2] - lo[2]) / 2 * 1.06])
    return X, np.array(r)
GX0, GX1 = 4., 11.
wood = (mat == im["Wood"]) | (G[:, 0] < -27); TB = [tube(wood, -29, 51), tube((mat == im["Metal"]) & (np.abs(G[:, 1]) < 1.9), 52, 80), tube((mat == im["Scope"]) & (G[:, 2] > 5.8), 0, 32), tube((mat == im["Metal"]) & (G[:, 2] < -1.4), GX0, GX1, 1.)]
def gun(P, lift, gap):
    """pushes points out of the rifle, returns which were touched"""
    q = (P * [100, -100, 100] - rp - [0, 0, lift * 100]) @ W; hit = np.zeros(len(P), bool)
    for X, r in TB:
        s = (q[:, 0] > X[0] - 1) & (q[:, 0] < X[-1] + 1) & (np.abs(q[:, 1]) < 5)
        if not s.any(): continue
        p = q[s]; c = np.stack([np.interp(p[:, 0], X, r[:, k]) for k in range(4)], 1); a, b = c[:, 2] + gap * 100, c[:, 3] + gap * 100; y, z = p[:, 1] - c[:, 0], p[:, 2] - c[:, 1]; k = np.sqrt((y / a) ** 2 + (z / b) ** 2); ins = k < 1
        if not ins.any(): continue
        k_ = np.maximum(k[ins], .15); y, z, a, b = y[ins], z[ins], a[ins], b[ins]; gy, gz = y / (a * a * k_), z / (b * b * k_); g2 = gy * gy + gz * gz; d = np.minimum((1 - k_) / g2, 1e9)[:, None] * np.stack([gy, gz], 1); d *= np.minimum(1, 1.2 / np.maximum(np.linalg.norm(d, axis=1), 1e-9))[:, None]
        i = np.flatnonzero(s)[ins]; q[i, 1:] += d; hit[i] = True
    P[hit] = ((q[hit] @ W.T) + rp + [0, 0, lift * 100]) * [.01, -.01, .01]; return hit
# ---- the bundle below: one height field
gx = np.linspace(-.6, 1.2, 361); gy = np.linspace(-1., .8, 361); GX, GY = np.meshgrid(gx, gy, indexing="ij"); HF = np.zeros_like(GX)
for s, c, a, b, h, tw in F["bumps"]:
    o = s * ax + c * side; r = np.radians(tw); e = ax * np.cos(r) + side * np.sin(r); n = np.array([-e[1], e[0]]); u = ((GX - o[0]) * e[0] + (GY - o[1]) * e[1]) / a; v = ((GX - o[0]) * n[0] + (GY - o[1]) * n[1]) / b; HF = np.maximum(HF, h * np.sqrt(np.clip(1 - (u * u) ** 1.25 - (v * v) ** 1.25, 0, 1)))
A_, C_ = GX * ax[0] + GY * ax[1], GX * side[0] + GY * side[1]; wp = noise(np.c_[GX.ravel(), GY.ravel(), 0 * GX.ravel()] * 5, 1, 21, 2).reshape(GX.shape)
ph = (A_ + .45 * C_ + .05 * wp) / .150 * np.pi; HF += np.clip(HF / .09, 0, 1) * np.clip((C_ + .10) / .05, 0, 1) * (.35 + .65 * np.clip((C_ - .02) / .05, 0, 1)) * .066 * ((1 - np.abs(np.sin(ph))) ** 1.2 - .33)      # what is folded inside
HF *= 1 + .16 * noise(np.c_[GX.ravel(), GY.ravel(), 0 * GX.ravel()] * 11, 1, 5, 2).reshape(GX.shape); from scipy.ndimage import gaussian_filter, map_coordinates
HF = np.maximum(gaussian_filter(HF, 1.6), 0); DX, DY = np.gradient(HF, gx[1] - gx[0], gy[1] - gy[0])
at = lambda A, P: map_coordinates(A, [(P[:, 0] - gx[0]) / (gx[1] - gx[0]), (P[:, 1] - gy[0]) / (gy[1] - gy[0])], order=1, mode="nearest")
# ---- cloth on a grid
class Sheet:
    def __init__(s, P, su, sv, bend): s.P, s.su, s.sv, s.bend = P.astype(np.float64), su, sv, bend
    def springs(s):
        P = s.P
        def pull(A, B, L, k): d = B - A; l = np.sqrt((d * d).sum(-1, keepdims=True)); c = d * ((l - L) / np.maximum(l, 1e-9) * .5 * k); A += c; B -= c
        for o in (0, 1):
            n = (P.shape[0] - o) // 2 * 2; pull(P[o:o + n:2], P[o + 1:o + n:2], s.su, 1.)
            n = (P.shape[1] - o) // 2 * 2; pull(P[:, o:o + n:2], P[:, o + 1:o + n:2], s.sv, 1.)
        d = np.hypot(s.su, s.sv)
        for o in (0, 1):
            n = (P.shape[0] - o) // 2 * 2; pull(P[o:o + n:2, :-1], P[o + 1:o + n:2, 1:], d, .3); pull(P[o:o + n:2, 1:], P[o + 1:o + n:2, :-1], d, .3)
        for k, w in ((2, s.bend), (4, s.bend * .5), (8, s.bend * .16)):       # stiffness: far neighbours, only pushed apart
            for q in range(k):
                for A, B, L in ((P[q::2 * k], P[q + k::2 * k], k * s.su), (P[:, q::2 * k], P[:, q + k::2 * k], k * s.sv)):
                    n = min(A.shape[0], B.shape[0]), min(A.shape[1], B.shape[1]); A, B = A[:n[0], :n[1]], B[:n[0], :n[1]]; d_ = B - A; l = np.sqrt((d_ * d_).sum(-1, keepdims=True)); c = d_ * (np.minimum(l - L, 0) / np.maximum(l, 1e-9) * .5 * w); A += c; B -= c
def cut(s):
    P, X = s.P, s.flat
    def pull(A, B, a, b, k, push=False):
        n = min(A.shape[0], B.shape[0]), min(A.shape[1], B.shape[1]); A, B, a, b = [x[:n[0], :n[1]] for x in (A, B, a, b)]; L = np.linalg.norm(a - b, axis=-1, keepdims=True); d = B - A; l = np.sqrt((d * d).sum(-1, keepdims=True)); e = l - L; e = np.minimum(e, 0) if push else e; c = d * (e / np.maximum(l, 1e-9) * .5 * k); A += c; B -= c
    for o in (0, 1):
        pull(P[o::2], P[o + 1::2], X[o::2], X[o + 1::2], 1.); pull(P[:, o::2], P[:, o + 1::2], X[:, o::2], X[:, o + 1::2], 1.)
        pull(P[o::2, :-1], P[o + 1::2, 1:], X[o::2, :-1], X[o + 1::2, 1:], .3); pull(P[o::2, 1:], P[o + 1::2, :-1], X[o::2, 1:], X[o + 1::2, :-1], .3)
    for k, w in ((2, s.bend), (4, s.bend * .6), (8, s.bend * .3)):
        for q in range(k): pull(P[q::2 * k], P[q + k::2 * k], X[q::2 * k], X[q + k::2 * k], w, True); pull(P[:, q::2 * k], P[:, q + k::2 * k], X[:, q::2 * k], X[:, q + k::2 * k], w, True)
def fall(sh, steps, lift, fixed, name, thick=.0062, inner=12, field=True):
    n = sh.P.shape[:2]; I, J = np.indices(n); I, J = I.ravel(), J.ravel(); Q = sh.P.copy(); tree = cKDTree(fixed[0]) if fixed is not None else None; t0 = time.time(); pr = np.zeros((0, 2), int)
    for it in range(steps):
        v = (sh.P - Q) / dt; v *= .985 if it < steps * .75 else .90; v[..., 2] -= 9.81 * dt; sp = np.linalg.norm(v, axis=-1, keepdims=True); v *= np.minimum(1, 2.0 / np.maximum(sp, 1e-9)); Q = sh.P.copy(); sh.P = sh.P + v * dt; L = lift(it)
        if it % 2 == 0: pr = cKDTree(sh.P.reshape(-1, 3)).query_pairs(thick * 1.3, output_type="ndarray"); a, b = pr[:, 0], pr[:, 1]; pr = pr[(np.abs(I[a] - I[b]) > 2) | (np.abs(J[a] - J[b]) > 2)]
        for j in range(inner):
            sh.springs(); P = sh.P.reshape(-1, 3); q = Q.reshape(-1, 3)
            if j % 3 == 2:
                if len(pr): a, b = pr.T; d = P[b] - P[a]; l = np.sqrt((d * d).sum(1)); s = l < thick; a, b = a[s], b[s]; c = ((l[s] - thick) / np.maximum(l[s], 1e-6) * .45)[:, None] * d[s]; w = np.sqrt(np.bincount(np.r_[a, b], minlength=len(P)).clip(1)); np.add.at(P, a, c / w[a][:, None]); np.add.at(P, b, -c / w[b][:, None])
                if tree is not None:                                          # the sheets below
                    d, k = tree.query(P, distance_upper_bound=.012, workers=2); s = np.isfinite(d); k = k[s]; h = ((P[s] - fixed[0][k]) * fixed[1][k]).sum(1); w = h < .0048; i = np.flatnonzero(s)[w]; P[i] += fixed[1][k[w]] * (.0048 - h[w])[:, None]; mv = P[i] - q[i]; mv -= (mv * fixed[1][k[w]]).sum(1, keepdims=True) * fixed[1][k[w]]; P[i] -= mv * .45
                hf = (at(HF, P) if field else 0) + .0030; s = P[:, 2] < hf
                if s.any():
                    p = P[s]; dz = (hf[s] if field else hf) - p[:, 2]; nn = np.stack([-at(DX, p), -at(DY, p), np.ones(len(p))], 1) if field else np.tile([0, 0, 1.], (len(p), 1)); nn /= np.linalg.norm(nn, axis=1, keepdims=True); p = p + nn * (dz * nn[:, 2])[:, None]; mv = p - q[s]; mv -= (mv * nn).sum(1, keepdims=True) * nn; P[s] = p - mv * .4
                h = gun(P, L, .0030); P[h] -= (P[h] - q[h]) * [.3, .3, 0]
            sh.P = P.reshape(*n, 3)
        if it % 60 == 0 or it == steps - 1: print(name, it, "speed %.3f" % (np.linalg.norm(sh.P - Q, axis=-1).mean() / dt), "low %.3f high %.3f" % (sh.P[..., 2].min(), sh.P[..., 2].max()), "%.0f s" % (time.time() - t0), flush=True)
def normals(P): N = np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1)); N /= np.maximum(np.linalg.norm(N, axis=-1, keepdims=True), 1e-9); return N * (1 if N[..., 2].mean() > 0 else -1)
if __name__ == "__main__":
    q = float(sys.argv[1]) if len(sys.argv) > 1 else 1.; out = {}
    s0, s1, c0, c1 = F["sheet"]; Ls, Lc = s1 - s0, c1 - c0; EX = F.get("excess", [1.12, 1.18]); nu, nv = int(Ls * EX[0] / S), int(Lc * EX[1] / S); U, V = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij")
    xy = place(s0 + U * Ls + .016 * np.sin(V * 9), c0 + V * Lc + .020 * np.sin(U * 11 + 1)); wv = noise(np.c_[(U * Ls).ravel(), (V * Lc).ravel(), 0 * U.ravel()] * 7, 1, 9, 2).reshape(U.shape)
    z = at(HF, xy.reshape(-1, 2)).reshape(U.shape) + .060 + .05 * wv + .040 * np.sin(U * 34 + 7 * wv) + .034 * np.sin(V * 27 - U * 11 + 6 * wv)
    sh = Sheet(np.concatenate([xy, z[..., None]], -1), Ls * EX[0] / (nu - 1), Lc * EX[1] / (nv - 1), .06); fall(sh, int(330 * q), lambda i: max(0., .34 * (1 - max(0, i - 60 * q) / (110 * q))), None, "back"); out["back"] = sh.P; out["back_size"] = [Ls * EX[0], Lc * EX[1]]
    P, N = [sh.P.reshape(-1, 3)], [normals(sh.P).reshape(-1, 3)]
    for k, (cs, cc, L, Wd, turn, bend) in enumerate(F["flaps"]):
        r = np.radians(turn); e, n = ax * np.cos(r) + side * np.sin(r), -ax * np.sin(r) + side * np.cos(r); o = cs * ax + cc * side; nu, nv = int(L / S * 1.3), int(Wd / S * 1.3); a, b = np.meshgrid(np.linspace(-1, 1, nu), np.linspace(-1, 1, nv), indexing="ij"); kk = .34
        ma = np.maximum(np.abs(a) - 1 + kk * Wd / L, 0) / (kk * Wd / L); mb = np.maximum(np.abs(b) - 1 + kk, 0) / kk; l = np.hypot(ma, mb); f = np.where(l > 1e-6, np.maximum(ma, mb) / np.maximum(l, 1e-6), 1)     # rounded corners
        a2 = np.sign(a) * (np.minimum(np.abs(a), 1 - kk * Wd / L) + ma * f * kk * Wd / L); b2 = np.sign(b) * (np.minimum(np.abs(b), 1 - kk) + mb * f * kk); flat = np.stack([a2 * L / 2, b2 * Wd / 2], -1); xy = o + flat[..., :1] * e + flat[..., 1:] * n
        top = np.maximum(at(HF, xy.reshape(-1, 2)), 0); tr = cKDTree(np.concatenate(P)[:, :2]); d, i = tr.query(xy.reshape(-1, 2), k=6); top = np.maximum(top, np.where(d < .02, np.concatenate(P)[i, 2], 0).max(1)); z = gaussian_filter(top.reshape(nu, nv), 3, mode="nearest") + .024 + (.012 if k else .02) * np.sin(a * 5 + k) + (.008 if k else .018) * np.sin(b * 6 + a * 4)
        sh = Sheet(np.concatenate([xy, z[..., None]], -1), 1., 1., bend)
        # springs with the lengths of the cut piece: neighbours differ at the round corners
        sh.flat = flat; sh.springs = (lambda s: lambda: cut(s))(sh); fall(sh, int(220 * q), lambda i: max(0., .30 * (1 - max(0, i - 40 * q) / (90 * q))), (np.concatenate(P), np.concatenate(N)), f"flap{k}"); out[f"flap{k}"] = sh.P; out[f"flap{k}_size"] = [L, Wd]; P.append(sh.P.reshape(-1, 3)); N.append(normals(sh.P).reshape(-1, 3))
    fin = {}
    for k, v in out.items():
        fin[k] = np.array(v, np.float32)
        if not k.endswith("_size"): fin[k + "_n"] = np.array(v.shape[:2])
    np.savez("Work/fp/still_cloth.npz", **fin)
