"""Finishes the still life: jacket (thickness, hems, stitches, press studs) from Work/fp/still_cloth.npz and a pair of empty gloves from the arms.
python Scripts/fp/still_mesh.py [preview] -> Source_Assets/still/{jacket,glove_a,glove_b}.dmesh, T_Jacket_{C,N,ORM}.png. Still frame, metres, x forward, y left, z up."""
import sys, json, os; sys.path[:0] = ["Scripts/fp", "Scripts/camp", "Tools"]
from pathlib import Path
import numpy as np, cv2, dmesh, kit
from kit import M, lathe, smooth_prof, welded_normals, noise
from scipy.interpolate import RectBivariateSpline
from scipy.ndimage import gaussian_filter
OUT = Path("Source_Assets/still"); OUT.mkdir(parents=True, exist_ok=True); kit.OUT = OUT
TILE = .30
def textures():
    c = cv2.imread("References/hands/waxed_cotton_C.png").astype(np.float32) / 255; h = cv2.imread("References/hands/waxed_cotton_C_H.png", 0).astype(np.float32) / 255; w = cv2.imread("References/textures/canvas_waxed_H.png", 0).astype(np.float32) / 255
    n = 2048; c, h, w = [cv2.resize(x, (n, n), interpolation=cv2.INTER_CUBIC) for x in (c, h, w)]
    g = lambda x, s: gaussian_filter(x, s, mode="wrap")
    H = (g(h, 1.2) - g(h, 60)) * 9 + (g(w, .8) - g(w, 6)) * 1.6                     # creases, weave: in texels of height
    dx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) / 2; dy = (np.roll(H, -1, 0) - np.roll(H, 1, 0)) / 2; k = 2.6; N = np.stack([-dx * k, dy * k, np.ones_like(dx)], -1); N /= np.linalg.norm(N, axis=-1, keepdims=True)
    cr = np.clip((g(h, 2) - g(h, 40)) * 9, 0, 1); ao = np.clip(1 - (g(h, 5) - h) * 2.5, .6, 1); ro = np.clip(.66 + cr * .16 - (g(h, 30) - .5) * .3, .45, .95)
    cv2.imwrite(str(OUT / "T_Jacket_C.png"), (np.clip(c, 0, 1) * 255).astype(np.uint8)); cv2.imwrite(str(OUT / "T_Jacket_N.png"), ((N[..., ::-1] * .5 + .5) * 255).astype(np.uint8)); cv2.imwrite(str(OUT / "T_Jacket_ORM.png"), (np.stack([ao * 0, ro, ao], -1) * 255).astype(np.uint8))
def spacing(L, fine=.0014, coarse=.0042, edge=.018):
    a = np.arange(0, edge, fine); m = np.linspace(edge, L - edge, max(3, int((L - 2 * edge) / coarse))); return np.r_[a, m, (L - a)[::-1]]
class Sheet:
    def __init__(s, P, n, size, off, seed, th=.0011, hem=.0009):
        nu, nv = n; s.L, s.W = size; g = P.reshape(nu, nv, 3).astype(float); g = np.stack([gaussian_filter(g[..., i], .55, mode="nearest") for i in range(3)], -1)
        u0, v0 = np.linspace(0, s.L, nu), np.linspace(0, s.W, nv); s.f = [RectBivariateSpline(u0, v0, g[..., i], kx=3, ky=3) for i in range(3)]; s.off, s.seed, s.th, s.hem = off, seed, th, hem
    def at(s, u, v): return np.stack([f(u, v, grid=False) for f in s.f], -1)
    def nrm(s, u, v): a = np.stack([f(u, v, dx=1, grid=False) for f in s.f], -1); b = np.stack([f(u, v, dy=1, grid=False) for f in s.f], -1); n = np.cross(a, b); n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9); return n
    def build(s, sign, stitch=("u0", "u1", "v0", "v1"), inset=.0095):
        u, v = spacing(s.L), spacing(s.W); U, V = np.meshgrid(u, v, indexing="ij"); C = s.at(U, V); N = s.nrm(U, V) * sign; d = np.minimum(np.minimum(U, s.L - U), np.minimum(V, s.W - V)); along = np.where(np.minimum(U, s.L - U) < np.minimum(V, s.W - V), V, U)
        # crumpled waxed cotton: sharp little ridges between flat facets, softer at the sewn hem
        q = np.c_[U.ravel(), V.ravel(), 0 * U.ravel()] + s.seed * 3.1; w2 = np.stack([noise(q * 9, 1, 31, 2), noise(q * 9, 1, 47, 2)], 1) * .03; q2 = q.copy(); q2[:, :2] += w2
        rid = lambda f, k, a: ((1 - np.abs(noise(q2 * [f, f * a, f], 1, k, 1))) ** 3).reshape(U.shape)
        C = C + N * ((.0050 * (rid(11, 5, .55) - .35) + .0026 * (rid(24, 9, 1.5) - .35) + .0010 * (rid(55, 13, 1) - .35)) * (.35 + .65 * np.clip((d - .012) / .02, 0, 1)))[..., None]
        q = np.c_[U.ravel(), V.ravel(), 0 * U.ravel()]; pk = noise(q * 260, 1, s.seed, 2).reshape(U.shape)
        t = s.th + s.hem * (1 - np.clip((d - .012) / .003, 0, 1)) - .0008 * np.exp(-((d - inset) / .0016) ** 2) * (.75 + .25 * np.cos(along / .005 * 2 * np.pi)) + .0004 * pk * np.exp(-((d - .010) / .008) ** 2)
        t = t * np.clip(d / .0016, 0, 1) ** .5 + .0002                                              # round edge
        top = C + N * t[..., None]; bot = C - N * t[..., None]
        # wear on what stands out, darkness in what lies in
        P = top; lap = np.zeros(U.shape)
        for r in (2, 5): Pm = np.stack([gaussian_filter(P[..., i], r, mode="nearest") for i in range(3)], -1); lap += ((P - Pm) * N).sum(-1) / (.0009 * r)
        wear = np.clip(lap * .8 - .1, 0, 1) * .8 + .55 * np.exp(-(d / .0022) ** 2); cav = np.clip(1 + lap * .55, .35, 1) * (1 - .35 * np.exp(-((d - inset) / .0016) ** 2)) * (1 - .3 * np.exp(-((d - .0145) / .0015) ** 2))
        uv = np.c_[(U.ravel() + s.off[0]) / TILE, (V.ravel() + s.off[1]) / TILE]; col = np.c_[wear.ravel(), cav.ravel(), 0 * wear.ravel(), np.ones(wear.size)]; nu, nv = U.shape; T = kit.grid(nu, nv)
        if sign < 0: T = T[:, ::-1]
        a = M(top.reshape(-1, 3), T, uv, col, "Jacket"); b = M(bot.reshape(-1, 3), T[:, ::-1], uv, col, "Jacket"); parts = [a, b]
        # thread: single stitches along the hem
        S = []
        for e in stitch:
            L = s.W if e[0] == "u" else s.L; k = np.arange(inset + .001, L - inset - .003, .0052)
            for w in k:
                x = np.linspace(w, w + .0040, 5); y = np.full(5, inset + .0003 * np.sin(w * 900)); y = y if e[1] == "0" else (s.L if e[0] == "u" else s.W) - y; uu, vv = (y, x) if e[0] == "u" else (x, y); S.append((uu, vv))
        uu = np.array([a for a, _ in S]); vv = np.array([b for _, b in S]); c = s.at(uu, vv); n = s.nrm(uu, vv) * sign; c = c + n * RectBivariateSpline(u, v, ((C - s.at(U, V)) * N).sum(-1), kx=1, ky=1)(uu, vv, grid=False)[..., None]; tn = np.gradient(c, axis=1); tn /= np.linalg.norm(tn, axis=-1, keepdims=True); bn = np.cross(n, tn); lift = np.array([-.35, .55, .8, .55, -.35]) * .0004; r = np.array([.0002, .00040, .00043, .0004, .0002])
        base = c + n * (s.th + s.hem - .0006 + lift)[..., None]; an = np.linspace(0, 2 * np.pi, 7)[:-1]; V_ = base[:, :, None] + (np.cos(an)[None, None, :, None] * bn[:, :, None] + np.sin(an)[None, None, :, None] * n[:, :, None]) * r[None, :, None, None]
        ns = len(S); idx = np.arange(ns * 5 * 6).reshape(ns, 5, 6); A, B_, C_, D_ = idx[:, :-1], np.roll(idx[:, :-1], -1, 2), np.roll(idx[:, 1:], -1, 2), idx[:, 1:]; T = np.concatenate([np.stack([A, B_, C_], -1).reshape(-1, 3), np.stack([A, C_, D_], -1).reshape(-1, 3)])
        th = M(V_.reshape(-1, 3), T, None, np.tile([0, 1, 1, 1.], (ns * 30, 1)), "Jacket"); n_ = welded_normals(th.P, th.T); rad = th.P - np.repeat(base.reshape(-1, 3), 6, 0)
        if (n_ * rad).sum() < 0: th.flip()
        parts.append(th); s.sign = sign; return parts
    def stud(s, u, v, r=.0088):
        p = s.at(np.array([u]), np.array([v]))[0]; n = s.nrm(np.array([u]), np.array([v]))[0] * s.sign; b = lathe(smooth_prof([(r, 0, .0004), (r, .0012, .0008), (r * .93, .0022, .0007), (r * .80, .0021, .0005), (r * .74, .0017, .0004), (r * .4, .0022, .001), (0, .0024)], 6), 40, "Stud")
        z = n; x = np.cross([0, 1., 0], z); x /= np.linalg.norm(x); R = np.stack([x, np.cross(z, x), z], 1); b.P = b.P @ R.T + p + n * (s.th + .0002); b.COL[:] = (.3, 1, 0, 1); b.UV *= 25
        nn = welded_normals(b.P, b.T)
        if (nn * (b.P - p)).sum() < 0: b.flip()
        b.N = None; return b
def jacket():
    z = np.load("Work/fp/still_cloth.npz"); parts = []
    for k, name in enumerate(["back"] + sorted(n for n in z.files if n.startswith("flap") and n[-1].isdigit())):
        P = z[name]; n = z[name + "_n"]; s = Sheet(P, n, z[name + "_size"], (.13 * k, .07 * k), k + 1); m = s.nrm(np.array([s.L / 2]), np.array([s.W / 2]))[0]; sg = 1. if np.mean([s.nrm(np.array([s.L * a]), np.array([s.W * b]))[0][2] for a in (.2, .5, .8) for b in (.2, .5, .8)]) > 0 else -1.
        parts += s.build(sg)
        if name == "flap1": parts += [s.stud(.026, .030), s.stud(s.L - .028, .030)]
        if name == "flap0": parts += [s.stud(s.L * .42, .034)]
    kit.save("jacket", parts); return parts
def glove(name, thumb_in, curl, seed):
    """the glove of the arms, empty: flattened, cuff open, fingers a little bent. Frame: cuff middle at 0, fingers to +x, palm down on z = 0, metres"""
    a = dmesh.load("Source_Assets/hands/arms.dmesh"); T = a["T"][a["MAT"] == a["materials"].index("M_Glove")]; P = a["P"].astype(float); side = P[T].mean(1)[:, 1] < 0; T = T[side]; ids, inv = np.unique(T, return_inverse=True); T = inv.reshape(-1, 3); P = P[ids]; UV = a["UV0"][ids]; cy = P[:, 1].mean()
    # fingers of an empty glove lie side by side, the thumb folds under
    bn = [b["name"] for b in a["bones"]]; bp = np.array([b["pos"] for b in a["bones"]]); BI, BW = a["BI"][ids].astype(int), a["BW"][ids]; Pn = np.zeros_like(P)
    turn = {}
    for f_, k in (("index", .80), ("middle", .8), ("ring", .85), ("pinky", .88)): q0, q1 = bp[bn.index(f_ + "_01_r")], bp[bn.index(f_ + "_03_r")]; turn[f_] = (q0, -k * np.arctan2(q1[1] - q0[1], q1[0] - q0[0]))
    q0, q1 = bp[bn.index("thumb_01_r")], bp[bn.index("thumb_03_r")]; turn["thumb"] = (q0, -1.08 * np.arctan2(q1[1] - q0[1], q1[0] - q0[0]))
    for j in range(BI.shape[1]):
        for b in np.unique(BI[:, j]):
            s = BI[:, j] == b; k = bn[b].split("_")[0]; p = P[s]
            if k in turn and "meta" not in bn[b] and bn[b].endswith("_r"): c0, an = turn[k]; d = p - c0; p = c0 + np.c_[d[:, 0] * np.cos(an) - d[:, 1] * np.sin(an), d[:, 0] * np.sin(an) + d[:, 1] * np.cos(an), d[:, 2] - (.022 if k == "thumb" else 0)]
            Pn[s] += p * BW[s, j][:, None]
    P = Pn; x0 = P[:, 0].min(); X = P[:, 0] - x0; Y = P[:, 1] - np.median(P[X < .02, 1]); Z = P[:, 2].copy()
    # skeleton of the open hand is flat: lower side of every place becomes the table
    g = .002; ix, iy = np.round(X / g).astype(int), np.round((Y - Y.min()) / g).astype(int); lo = np.full((ix.max() + 1, iy.max() + 1), np.inf); hi = -lo; np.minimum.at(lo, (ix, iy), Z); np.maximum.at(hi, (ix, iy), Z); ok = np.isfinite(lo)
    lo[~ok] = hi[~ok] = 0; mid = (lo + hi) / 2; w = gaussian_filter(ok * 1., 3.); mid = gaussian_filter(mid, 3.) / np.maximum(w, 1e-3); c = mid[ix, iy]; h = np.where(ok, hi - lo, 0); h = gaussian_filter(h, 2.5) / np.maximum(gaussian_filter(ok * 1., 2.5), 1e-3); th = h[ix, iy]
    cuff = np.clip((.075 - X) / .055, 0, 1); fing = np.clip((X - .145) / .03, 0, 1); k = .52 * (1 - fing) + .62 * fing; k = k * (1 - cuff) + .55 * cuff; nzv = noise(np.c_[X, Y, Z] * 38, 1, seed, 3)
    rz = (Z - c) * k; Y2 = Y * (1 + .26 * cuff); rest = .5 * th * k * .93
    z = rest + rz + .0022 * nzv + .006 * np.sin(np.clip(X / .10, 0, 1) * np.pi) * (1 - fing) * .5
    z += curl * np.clip(X - .15, 0, 1) ** 2 * .7 + .010 * cuff ** 2                                      # finger ends and the mouth of the cuff stand up a little
    Y2 = Y2 + thumb_in * np.clip(np.abs(Y) - .045, 0, 1) * np.sign(Y) * -1 * (Y * np.sign(np.median(P[:, 1])) < 0) * .5
    Q = np.c_[X, Y2, z]; N = welded_normals(Q, T)
    if (N * (Q - Q.mean(0)))[:, 2].mean() < 0: T = T[:, ::-1]; N = -N
    m = M(Q, T, UV, np.tile([0, 1, 0, 1.], (len(Q), 1)), "Glove", N); parts = [m]
    # lining: what one sees in the open cuff
    ring = X < .045; Ti = T[ring[T].all(1)][:, ::-1]; i, inv = np.unique(Ti, return_inverse=True); d = np.minimum(.0021, .0006 + X[i] * .4); L = Q[i] - N[i] * d[:, None]; L[:, 0] = np.where(X[i] < .0015, Q[i, 0] - .0004, L[:, 0]); parts.append(M(L, inv.reshape(-1, 3), UV[i], np.tile([0, .45, 0, 1.], (len(i), 1)), "Glove", -N[i]))
    kit.save(name, parts); return parts
def preview(items, cams, path, size=(1000, 563)):
    from preview import _d, _p; import ctypes as C
    W, H = size; S = np.array([100., -100, 100]); out = []
    for cam in cams:
        q = np.array(cam["quat"]); from scipy.spatial.transform import Rotation as R; Rc = R.from_quat(q).as_matrix(); e = np.array(cam["pos"]); f = W / 2 / np.tan(np.radians(cam["fov"] / 2)); im = np.zeros((H, W, 3), np.uint8); im[:] = (150, 160, 165); Z = np.zeros((H, W), np.float32)
        for P, N, UV, T, tex, gl in items:
            p = np.ascontiguousarray((P * S - e) @ Rc, np.float32); n = np.ascontiguousarray((N * S / 100) @ Rc, np.float32); T = np.ascontiguousarray(T, np.int32); uv = np.ascontiguousarray(UV % 1.0 if gl == 7 else UV, np.float32); _d.raster(len(T), _p(T), _p(p), _p(n), _p(uv), _p(tex), tex.shape[0], C.c_float(gl), C.c_float(0), W, H, C.c_float(f), _p(Z), _p(im))
        out.append(im)
    cv2.imwrite(path, np.hstack(out)[..., ::-1])
def load(f):
    m = dmesh.load(f); return m
if __name__ == "__main__":
    textures() if not (OUT / "T_Jacket_C.png").exists() or "tex" in sys.argv else None
    glove("glove_a", .25, .55, 3); glove("glove_b", .1, .35, 8)
    J = jacket() if os.path.exists("Work/fp/still_cloth.npz") else []
    F = json.load(open("Work/fp/still_frame.json")); flat = lambda c: np.full((1024, 1024, 3), c, np.uint8); jt = np.ascontiguousarray(cv2.resize(cv2.imread(str(OUT / "T_Jacket_C.png")), (1024, 1024))[..., ::-1]) ; jt = np.clip(jt.astype(int) * 2, 0, 255).astype(np.uint8); gt = np.ascontiguousarray(cv2.resize(cv2.imread("Source_Assets/hands/T_Glove_C.png"), (1024, 1024), interpolation=cv2.INTER_AREA)[..., ::-1])
    it = []; tb = np.array([[-.5, -2, 0], [3, -2, 0], [3, 2, 0], [-.5, 2, 0]]); it.append((tb, np.tile([0, 0, 1.], (4, 1)), tb[:, :2] * 0, np.array([[0, 1, 2], [0, 2, 3]]), flat(120), 3))
    for m in J: m.normals(); it.append((m.P, m.N, m.UV * 0 if m.COL[0, 2] > .5 else m.UV, m.T, flat((150, 120, 60)) if m.COL[0, 2] > .5 else flat(190) if m.slot == "Stud" else jt, 7))
    from scipy.spatial.transform import Rotation as R
    r = dmesh.load("Source_Assets/rifle/rifle.dmesh"); W = R.from_quat(F["rifle"]["quat"]).as_matrix(); S = np.array([1., -1, 1]); P = (r["P"] * S @ W.T + np.array(F["rifle"]["pos"]) / 100) * S; N = (r["N"] * S @ W.T) * S
    for i, n in enumerate(r["materials"]): it.append((P, N, r["UV0"] * 0, r["T"][r["MAT"] == i], flat((130, 70, 35) if "Wood" in n else 40), 20))
    for g in F.get("gloves", []):
        m = dmesh.load(f"Source_Assets/still/{g['mesh']}.dmesh"); p, y, ro = np.radians(g["rot"]); Rm = R.from_euler("ZYX", [-y, -p, ro]).as_matrix(); sc = np.array([1, g.get("flip", 1), 1]); it.append((m["P"] * sc @ Rm.T + np.array(g["pos"]) * [.01, -.01, .01], m["N"] * sc @ Rm.T, m["UV0"], m["T"], gt, 6))
    preview(it, [F["cams"]["08"], F["cams"]["09"]], "Work/fp/still_pv.png")
    top = dict(pos=[20, 10, 150], quat=R.from_matrix(np.stack([[0, 0, -1.], [0, 1, 0], [1, 0, 0]], 1)).as_quat().tolist(), fov=50); preview(it, [top], "Work/fp/still_top.png")
