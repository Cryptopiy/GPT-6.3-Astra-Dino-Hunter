"""Stage 3: silhouette fit. The base volume is moved smoothly until its orthographic outlines match the view masks.
    python Scripts/dinokit/fit.py triceratops [--it 12]      base.npz -> fit.npz + fit.json (IoU per view) + fit_<view>.png
Outline pixels of the mesh look for the nearest target outline with a similar direction; a coarse control mesh carries the movement
(least squares with a bilaplacian), left and right stay symmetric."""
import sys, os, json, argparse, importlib
import numpy as np, scipy.sparse as sp, cv2, torch
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "species"), os.path.join(ROOT, "Tools")]
import mesh as M, raster as R


class View:
    """orthographic view of views.json, reduced to about `ppm` pixels per metre"""
    def __init__(self, d, v, ppm=200, su=1.0, sv=1.0, ignore=None):
        self.s = v["px_per_m"]; f = ppm / self.s; W, H = v["size"]; self.W, self.H = int(round(W * f)), int(round(H * f))
        self.u, self.v, self.d = (np.array(v[k], float) for k in ("axis_u", "axis_v", "view_dir")); self.u *= su; self.v *= sv; self.su, self.sv = su, sv; self.ppm = self.s * f
        self.o = (np.array(v["origin_px"], float) + .5) * f
        m = cv2.imread(os.path.join(d, v["files"]["mask"]), 0); self.mask = cv2.resize(m, (self.W, self.H), interpolation=cv2.INTER_AREA) > 127
        self.use = np.ones((self.H, self.W), bool)                       # ignore: rectangles (u0, v0, u1, v1) in metres along axis_u, axis_v
        for q in ignore or []: x0, x1 = sorted((q[0] * self.ppm * su + self.o[0], q[2] * self.ppm * su + self.o[0])); y0, y1 = sorted((q[1] * self.ppm * sv + self.o[1], q[3] * self.ppm * sv + self.o[1])); self.use[max(0, int(y0)):int(y1), max(0, int(x0)):int(x1)] = False

    def px(self, P): return np.stack([P @ self.u * self.ppm + self.o[0], P @ self.v * self.ppm + self.o[1], P @ self.d], 1)

    def render(self, P, T):
        tid, ba, z = R.raster(self.px(P), T, self.W, self.H); return tid.cpu().numpy(), ba.cpu().numpy()


def outline(m):
    """outline pixels with outward normals (y,x order -> returns x,y,nx,ny)"""
    f = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 2.0); e = m & ~cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    gy, gx = np.gradient(f); y, x = np.nonzero(e); n = -np.stack([gx[y, x], gy[y, x]], 1); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    return np.stack([x + .5, y + .5], 1), n


def iou(a, b): return (a & b).sum() / max(1, (a | b).sum())


def fit(P, T, views, weights, it=12, n_ctrl=9000, lam=(6e-3, 5e-4), maxd=.35, frozen=None, log=print):
    C, CT, src = M.acvd(P, T, n_ctrl, it=8, verbose=False)
    A = M.uniform_smoother(CT, len(C)); L = sp.identity(len(C)) - A; L2 = (L.T @ L).tocsc()
    N = M.normals(P, T); CN = M.normals(C, CT)
    d, idx = cKDTree(np.concatenate([C, CN * .12], 1)).query(np.concatenate([P, N * .12], 1), k=6, workers=4)
    w = np.exp(-(d / d[:, 2:3].clip(1e-6)) ** 2); w /= w.sum(1, keepdims=True)
    near = idx[:, 0]; mir = cKDTree(np.concatenate([C, CN * .1], 1)).query(np.concatenate([C * [1, -1, 1], CN * [.1, -.1, .1]], 1))[1]
    Sm = M.uniform_smoother(T, len(P)); hist = []
    for i in range(it):
        num = np.zeros((len(C), 3)); den = np.zeros(len(C)); r = {}
        W3 = np.zeros((len(C), 3, 3)); b3 = np.zeros((len(C), 3))
        for k, V in views.items():
            tid, ba = V.render(P, T); m = tid >= 0; r[k] = round(float(iou(m & V.use, V.mask & V.use)), 4)
            a, na = outline(m); b, nb = outline(V.mask); s = 25.0
            dd, j = cKDTree(np.concatenate([b, nb * s], 1)).query(np.concatenate([a, na * s], 1)); mv = b[j] - a
            ok = (np.linalg.norm(mv, axis=1) < maxd * V.ppm) & ((na * nb[j]).sum(1) > .5)
            ix = np.clip(a.astype(int), 0, None); ok &= V.use[ix[:, 1], ix[:, 0]] & V.use[np.clip(b[j][:, 1].astype(int), 0, V.H - 1), np.clip(b[j][:, 0].astype(int), 0, V.W - 1)]; tv = tid[ix[:, 1], ix[:, 0]]; bv = ba[ix[:, 1], ix[:, 0]]; ok &= tv >= 0
            vv = T[tv[ok], bv[ok].argmax(1)]; mv = mv[ok]; nn = na[ok]
            g = (mv * nn).sum(1, keepdims=True) * nn * .85 + mv * .15                 # mostly along the outline normal
            t3 = (g[:, :1] * V.u / V.su ** 2 + g[:, 1:] * V.v / V.sv ** 2) / V.ppm; c = near[vv]
            for q in range(3): b3[:, q] += weights[k] * np.bincount(c, weights=t3[:, q], minlength=len(C))
            den += weights[k] * np.bincount(c, minlength=len(C))
        hist.append(r); log(i, r)
        if i == it - 1: break
        l = lam[0] * (lam[1] / lam[0]) ** (i / max(1, it - 2)); f = 1 / max(den.max(), 1)
        ww = np.minimum(den, 6) / 6; tt = b3 / np.maximum(den, 1e-9)[:, None]
        fz = 0 if frozen is None else frozen[src] * 10.0
        K = (sp.diags(ww + 2e-4 + fz) + L2 * (l * 3e3)).tocsc(); D = splu(K).solve(ww[:, None] * tt)
        D = (D + D[mir] * [1, -1, 1]) / 2
        mv = (D[idx] * w[..., None]).sum(1)
        for _ in range(12): mv = Sm @ mv
        P = P + mv * (.8 if i < it - 3 else .6)
    return P, hist


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("species");  ap.add_argument("--it", type=int, default=12); ap.add_argument("--src", default="base.npz"); ap.add_argument("--dst", default="fit.npz"); ap.add_argument("--json"); a = ap.parse_args()
    s = importlib.import_module(a.species); w = os.path.join(ROOT, "Work", "dinos", s.FOLDER); jd = a.json or os.path.join(ROOT, "Source_Assets", "dinos", s.FOLDER, "views", "views.json"); d = os.path.dirname(jd)
    J = json.load(open(jd))["views"]; V = {k: View(d, J[k], **o) for k, _, o in s.FIT if k in J}; wt = {k: q for k, q, _ in s.FIT}
    b = np.load(os.path.join(w, a.src)); P, h = fit(b["P"], b["T"], V, wt, a.it)
    if hasattr(s,"finish_shape"): P=s.finish_shape(P)
    if hasattr(s,"preserve_trunk"): P=s.preserve_trunk(P,b["P"])
    np.savez(os.path.join(w, a.dst), P=P, T=b["T"], L=b["L"], names=b["names"]); json.dump(h, open(os.path.join(w, "fit.json"), "w"))
    for k, v in V.items():
        m = v.render(P, b["T"])[0] >= 0; cv2.imwrite(os.path.join(w, f"fit_{k}.png"), np.stack([v.mask * 255, m * 255, v.mask * 255], 2).astype(np.uint8))


if __name__ == "__main__": main()
