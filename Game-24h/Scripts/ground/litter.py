"""Litter: cut the pieces out of the Astra sheets, build an atlas and patches of real geometry.  python Scripts/ground/litter.py"""
import sys, math, numpy as np, cv2
from matplotlib.tri import Triangulation
from matplotlib.path import Path as MP
from geo import *
import wood
AT = 2048
SH = [("litter_pieces", [(0, 165, "needles", 3.2), (165, 395, "twig", 7.), (395, 640, "cone", 8.), (640, 775, "small", 2.6), (775, 1005, "leaf", 9.), (1005, 1254, "spray", 10.)]), ("aspen_leaves_yellow", [(0, 1254, "gold", 5.)]), ("aspen_leaves_brown", [(0, 1254, "tan", 5.)])]
def pieces():
    out, tiles = [], []
    have = [(n, r) for n, r in SH if (ROOT / f"References/foliage_sheets/{n}.png").exists()]
    q = AT // 2 if len(have) > 1 else AT
    A = np.zeros((AT, AT, 3), np.uint8)
    for i, (n, rows) in enumerate(have):
        im = cv2.imread(str(ROOT / f"References/foliage_sheets/{n}.png")); H = im.shape[0]; lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB).astype(np.float32); bg = np.median(lab[:12].reshape(-1, 3), 0); d = np.linalg.norm(lab - bg, axis=2); m = (d > 22).astype(np.uint8); m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3)))
        inner = cv2.erode(m, np.ones((3, 3))); col = cv2.inpaint(im, ((inner == 0) & (cv2.dilate(m, np.ones((9, 9))) > 0)).astype(np.uint8), 3, cv2.INPAINT_TELEA); col[cv2.dilate(m, np.ones((9, 9))) == 0] = im[inner > 0].mean(0)
        ox, oy = (i % 2) * q, (i // 2) * q; A[oy:oy + q, ox:ox + q] = cv2.resize(col, (q, q), interpolation=cv2.INTER_CUBIC if q > H else cv2.INTER_AREA)
        c, L, st, cen = cv2.connectedComponentsWithStats(m, connectivity=8); sc = H / 1254
        for k in range(1, c):
            x, y, w, h, a = st[k]
            if a < 160 * sc * sc: continue
            row = next((r for r in rows if r[0] * sc <= cen[k][1] < r[1] * sc), None)
            if row is None: continue
            if row[2] == 'needles' and w > .5 * h: continue
            mk = (L[y:y + h, x:x + w] == k).astype(np.uint8); mk = cv2.copyMakeBorder(mk, 2, 2, 2, 2, cv2.BORDER_CONSTANT); cs, hier = cv2.findContours(mk, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); ct = max(cs, key=cv2.contourArea)[:, 0].astype(np.float32)
            eps = {"needles": 1.0, "spray": 1.3}.get(row[2], 1.2) * sc; ap = cv2.approxPolyDP(ct[:, None], eps, True)[:, 0]
            if len(ap) < 4: continue
            st_ = max(8 * sc, max(w, h) / (5 if row[2] != "cone" else 14)); gx, gy = np.meshgrid(np.arange(0, w + 4, st_), np.arange(0, h + 4, st_)); g = np.stack([gx.ravel(), gy.ravel()], 1); dt = cv2.distanceTransform(mk, cv2.DIST_L2, 5); g = g[dt[np.clip(g[:, 1].astype(int), 0, h + 3), np.clip(g[:, 0].astype(int), 0, w + 3)] > st_ * .4]
            p = np.concatenate([ap, g]) + np.random.default_rng(k).normal(0, 1e-3, (len(ap) + len(g), 2)); t = Triangulation(p[:, 0], p[:, 1]).triangles; ce = p[t].mean(1); ins = mk[np.clip(np.round(ce[:, 1]).astype(int), 0, h + 3), np.clip(np.round(ce[:, 0]).astype(int), 0, w + 3)] > 0; t = t[ins]
            s = row[3] / 100 / ((row[1] - row[0]) * sc * .82); 
            if row[2] in ("gold", "tan"): s = .05 / max(w, h)
            uv = np.stack([(ox + (p[:, 0] + x - 2) / H * q) / AT, 1 - (oy + (p[:, 1] + y - 2) / H * q) / AT], 1); xy = (p - p.mean(0)) * [1, -1] * s; z = np.zeros(len(p)); dv = dt[np.clip(p[:, 1].astype(int), 0, h + 3), np.clip(p[:, 0].astype(int), 0, w + 3)] * s
            if row[2] == "cone" or (row[2] == "small" and x < 420 * sc): z = np.sqrt(np.maximum(dv * (2 * dv.max() - dv), 0)) * .9
            a_, b_, c_ = xy[t[:, 0]], xy[t[:, 1]], xy[t[:, 2]]; e1, e2 = b_ - a_, c_ - a_; fl = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0] < 0; t[fl] = t[fl][:, ::-1]; out.append(dict(kind=row[2], P=np.c_[xy, z], T=t, UV=uv, size=max(w, h) * s, dt=dv))
    cv2.imwrite(str(ROOT / "Source_Assets/ground/tex/litter_C.png"), A); print(len(out), "pieces", {k: sum(o["kind"] == k for o in out) for k in {o["kind"] for o in out}}); return out
def scatter(name, R, spec, twigs, seed, pcs, bark=.0):
    rng = np.random.default_rng(seed); P, F, U, C, N = [], [], [], [], []; off = 0
    for kind, cnt, zmax in spec:
        L = [p for p in pcs if p["kind"] in kind.split("|")]
        if not L: continue
        for i in range(cnt):
            o = L[rng.integers(len(L))]; p = o["P"].copy() * rng.uniform(.75, 1.2); r = R * math.sqrt(rng.random()) * (1 if rng.random() < .8 else 1.15); a = rng.uniform(0, 6.283); 
            if o["kind"] in ("leaf", "gold", "tan", "spray"): c = rng.uniform(-9, 14); b = rng.uniform(0, 6.283); w = p[:, 0] * math.cos(b) + p[:, 1] * math.sin(b); p[:, 2] += c * w * w + rng.uniform(-6, 6) * p[:, 0] * p[:, 1] + rng.normal(0, .0012, len(p))
            M = rotm(rng.uniform(0, 6.283), rng.normal(0, .16), rng.normal(0, .16)); 
            if rng.random() < .4 and o["kind"] in ("leaf", "gold", "tan"): M = M @ np.diag([1, -1, -1.])
            q = p @ M.T; q[:, 2] -= np.percentile(q[:, 2], 15); q += [r * math.cos(a), r * math.sin(a), rng.uniform(0, zmax)]; P.append(q); F.append(o["T"] + off); U.append(o["UV"]); off += len(q); v = rng.random(); C.append(np.c_[np.clip(.55 + q[:, 2] / .02, .5, 1), np.zeros(len(q)), np.zeros(len(q)), np.full(len(q), v)])
    P, F, U, C = map(np.concatenate, (P, F, U, C)); n = dmesh.smooth_normals(P, F); n[n[:, 2] < 0] *= -1; parts = [dict(P=P, T=F, UV0=U, COL=C, N=n)]; names = ["Litter"]
    cs = []
    for i in range(twigs):
        l = .05 + .40 * rng.random() ** 2; b = wood.lay(wood.branch(rng, l, rng.uniform(.0011, .0018) + l * .0062, .10, 1 if l > .15 else 0, .1, (1, 4), .3), .003, .2); r = R * math.sqrt(rng.random()) * .95; a = rng.uniform(0, 6.283); M = rotm(rng.uniform(0, 6.283), rng.normal(0, .05), 0); o = np.array([r * math.cos(a), r * math.sin(a), rng.uniform(.0, .012)]); cs += [wood.Curve(c.c @ M.T + o, c.r, .02) for c in b]
    if cs: parts.append(wood.tubes(cs, .35, seed)); names.append("Twig")
    save(name, parts, names)
from rocks import rotm
if __name__ == "__main__":
    p = pieces()
    scatter("Litter_Needles", .9, [("needles", 1500, .008), ("small", 26, .01), ("cone", 5, .004), ("spray", 14, .012), ("leaf", 3, .01)], 16, 1, p)
    scatter("Litter_Twigs", 1.0, [("needles", 700, .008), ("twig", 30, .008), ("cone", 8, .004), ("small", 20, .008), ("spray", 10, .012)], 38, 2, p)
    scatter("Litter_Leaves", .9, [("leaf", 60, .02), ("needles", 350, .006), ("spray", 12, .01), ("tan", 20, .02)], 8, 3, p)
    scatter("Litter_Cedar", .8, [("spray", 90, .015), ("needles", 500, .008), ("small", 22, .01), ("leaf", 4, .01)], 12, 4, p)
    scatter("Litter_Aspen", 1.1, [("gold", 260, .025), ("tan", 90, .012), ("needles", 120, .006)], 10, 5, p)
