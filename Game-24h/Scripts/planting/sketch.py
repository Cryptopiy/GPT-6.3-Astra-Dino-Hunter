"""Fast painter's sketch of the planting from the named views, no engine, no GPU: composition check in a few seconds per view.
    python Scripts/planting/sketch.py [--src ..] [--scat DIR] [--data DIR] [--out DIR] [names...] [--cam name,x,y,eye,yaw,pitch,hfov]"""
import argparse, json, math, sys
from pathlib import Path
import numpy as np, cv2
sys.path.insert(0, str(Path(__file__).parent)); from kit import Map; from types_ import T, NAMES

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(); ap.add_argument("names", nargs="*"); ap.add_argument("--src", default=str(ROOT / "Source_Assets/world")); ap.add_argument("--scat", default=str(ROOT / "Source_Assets/world/scatter")); ap.add_argument("--data", default=str(ROOT / "Content/Data")); ap.add_argument("--out", default=str(ROOT / "Work/planting/sketch")); ap.add_argument("--cam", action="append", default=[])
A = ap.parse_args(); OUT = Path(A.out); OUT.mkdir(parents=True, exist_ok=True)
H = Map(np.load(Path(A.src) / "height.npy")); Z = np.load(Path(A.src) / "maps.npz"); M = {k: Map(np.nan_to_num(Z[k], nan=-999)) for k in ("depth", "water_z", "trail", "z_meadow", "z_gravel", "shore")}
L = {c: np.load(Path(A.scat) / f"{c}.npz") for c in ("tree", "small", "shrub", "log", "rock")}
t = np.concatenate([x["type"] for x in L.values()]); P = np.concatenate([x["pos"] for x in L.values()]).astype(float); Q = np.concatenate([x["quat"] for x in L.values()]); S = np.concatenate([x["scale"] for x in L.values()])
far = Path(A.scat) / "far_pos.npy"; Fp = np.load(far) if far.exists() else np.zeros((0, 4))
W, HH = 1672, 941


def view(name, x, y, z, yaw, pitch, hfov):
    f = W / 2 / math.tan(math.radians(hfov / 2)); a = math.radians(yaw); fw = np.array([math.cos(a), math.sin(a)]); rt = np.array([-fw[1], fw[0]]); cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    def proj(p):
        d = p[..., :2] - [x, y]; u = d @ fw; r = d @ rt; h = p[..., 2] - z; zc = u * cp + h * sp; yc = h * cp - u * sp; zc = np.maximum(zc, .05); return np.stack([W / 2 + f * r / zc, HH / 2 - f * yc / zc], -1), zc
    im = np.zeros((HH, W, 3), np.uint8); im[:] = (235, 205, 175); haze = np.array([215, 200, 185.]); fog = lambda d: 1 - math.exp(-d / 5200)
    ds = np.r_[.6, np.geomspace(1.0, 1500 if True else 0, 230)]; half = math.radians(hfov / 2 + 4); az = np.linspace(-half, half, 240); keep = np.hypot(P[:, 0] - x, P[:, 1] - y); u = (P[:, 0] - x) * fw[0] + (P[:, 1] - y) * fw[1]; r = (P[:, 0] - x) * rt[0] + (P[:, 1] - y) * rt[1]
    h_ = np.array([T[n]["h"] for n in NAMES])[t] * S; ok = (u > .3) & (np.abs(r) < u * math.tan(half) + 6) & (keep < 1500) & (h_ * f / np.maximum(keep, 1) > 2); I = np.nonzero(ok)[0]; I = I[np.argsort(-keep[I])]
    fd = np.hypot(Fp[:, 0] - x, Fp[:, 1] - y) if len(Fp) else np.zeros(0)
    if len(Fp):
        fu = (Fp[:, :2] - [x, y]) @ fw; fr = (Fp[:, :2] - [x, y]) @ rt; J = np.nonzero((fu > 5) & (np.abs(fr) < fu * math.tan(half)))[0]; J = J[np.argsort(-fd[J])]
        for j in J: hh = 30 * Fp[j, 3]; q, _ = proj(np.array([[*Fp[j, :3]], [*Fp[j, :2], Fp[j, 2] + hh]])); w = max(.6, 3.4 * Fp[j, 3] * f / fd[j]); k = fog(fd[j]); c = np.array([44, 62, 42]) * (1 - k) + haze * k; cv2.fillConvexPoly(im, np.int32([[q[0, 0] - w, q[0, 1]], [q[0, 0] + w, q[0, 1]], [q[1, 0], q[1, 1]]]), c.tolist())
    n = 0
    for i in range(len(ds) - 2, -1, -1):
        d0, d1 = ds[i], ds[i + 1]
        while n < len(I) and keep[I[n]] >= d0: item(im, I[n], proj, f, keep[I[n]], fog, haze); n += 1
        dirs = np.stack([np.cos(a + az), np.sin(a + az)], -1); p0 = [x, y] + dirs * d0 / np.cos(az)[:, None] * 1; p1 = [x, y] + dirs * d1 / np.cos(az)[:, None]
        def g(p): q = np.clip(p, -1511, 1511); h = H(q); w = np.where(M["depth"](q) > .02, M["water_z"](q), -999); return np.maximum(h, w), w > h
        z0, w0 = g(p0); z1, w1 = g(p1); q0, _ = proj(np.concatenate([p0, z0[:, None]], 1)); q1, _ = proj(np.concatenate([p1, z1[:, None]], 1)); mid = np.clip((p0 + p1) / 2, -1511, 1511); tr = M["trail"](mid); me = M["z_meadow"](mid); gr = M["z_gravel"](mid); sl = (z1 - z0) / (d1 - d0)
        for k in range(len(az) - 1):
            c = np.array([120, 105, 80.]) * 1.05 if w0[k] else np.array([52, 72, 88.]) * (1 - me[k]) + np.array([62, 128, 120.]) * me[k]
            if not w0[k]: c = c * (1 - gr[k]) + np.array([140, 145, 150.]) * gr[k]; c = np.array([70, 92, 120.]) if tr[k] < 1 else c; c = c * (1 + .5 * np.clip(sl[k], -.6, .6))
            v = fog(d0); c = c * (1 - v) + haze * v; cv2.fillConvexPoly(im, np.int32([q0[k], q0[k + 1], q1[k + 1], q1[k]]), c.tolist())
    while n < len(I): item(im, I[n], proj, f, keep[I[n]], fog, haze); n += 1
    cv2.imwrite(str(OUT / f"{name}.jpg"), im, [1, 88]); print(name, len(I), "items")


def item(im, i, proj, f, d, fog, haze):
    N = NAMES[t[i]]; b = N.rsplit("_", 1)[0]; ty = T[N]; s = S[i]; p = P[i]; k = fog(d); H0 = ty["h"] * s; rng = (i * 7919) % 100 / 100; sh = .75 + .4 * rng
    def C(bgr): return (np.array(bgr) * sh * (1 - k) + haze * k).tolist()
    def poly(q, c): cv2.fillConvexPoly(im, np.int32(np.clip(q, -20000, 20000)), C(c))
    if ty["cat"] in ("log",):
        q = Q[i]; fx = np.array([1 - 2 * (q[1] ** 2 + q[2] ** 2), 2 * (q[0] * q[1] + q[2] * q[3]), 2 * (q[0] * q[2] - q[1] * q[3])]); a, _ = proj(np.stack([p + [0, 0, ty["r"] * s], p + fx * H0 + [0, 0, ty["r"] * s * .7]])); cv2.line(im, tuple(np.int32(np.clip(a[0], -9999, 9999)).tolist()), tuple(np.int32(np.clip(a[1], -9999, 9999)).tolist()), C((175, 185, 195) if b in ("driftwood", "snag_forked") else (50, 72, 98)), max(1, int(2 * ty["r"] * s * f / d))); return
    q, zc = proj(np.stack([p, p + [0, 0, H0]])); m = f / d; (x0, y0), (x1, y1) = q
    if ty["cat"] == "rock": rr = H0 * .5 * m if b != "cobble" else .8 * m; cv2.ellipse(im, (int(np.clip(x0, -9999, 9999)), int(np.clip(y0 - H0 * .2 * m, -9999, 9999))), (max(1, int(min(rr, 3000))), max(1, int(min(rr * (.65 if b != "cobble" else .15), 3000)))), 0, 0, 360, C((132, 138, 135)), -1); return
    if b in ("maple", "willow", "aspen_sapling", "fir_sapling"):
        r = ty["c"] * s * m; r2 = np.random.default_rng(i); c = {"maple": (60, 168, 140), "willow": (76, 150, 128), "aspen_sapling": (70, 175, 150)}.get(b, (52, 88, 60))
        for _ in range(int(min(26, 3 + r / 2))): a = r2.normal(0, .42, 2); cv2.circle(im, (int(np.clip(x0 + a[0] * r, -9999, 9999)), int(np.clip(y0 - H0 * m * (.55 + a[1] * .6), -9999, 9999))), max(1, int(min(r * .16, 400))), C(np.array(c) * r2.uniform(.6, 1.2)), -1)
        return
    tw = max(.5, ty["r"] * s * m); bark = (196, 206, 206) if b == "aspen" else (150, 160, 165) if b == "snag" else (44, 58, 92) if b.startswith("cedar") else (44, 54, 66); top = .25
    poly([[x0 - tw * 1.3, y0], [x0 + tw * 1.3, y0], [x1 + tw * top, y1 * .9 + y0 * .1], [x1 - tw * top, y1 * .9 + y0 * .1]], bark)
    if b == "snag": return
    base = {"fir_old": .34, "cedar_old": .28, "aspen": .42}.get(b, .04); cr = ty["c"] * s ** .9 * m; r2 = np.random.default_rng(i); green = {"cedar_old": (52, 84, 58), "cedar_young": (58, 104, 74), "aspen": (62, 172, 150)}.get(b, (44, 66, 46))
    if b == "aspen":
        for _ in range(int(min(40, 5 + cr / 2))): a = r2.normal(0, .42, 2); cv2.circle(im, (int(np.clip(x0 + (x1 - x0) * .7 + a[0] * cr, -9999, 9999)), int(np.clip(y0 + (y1 - y0) * (.7 + a[1] * .3), -9999, 9999))), max(1, int(min(cr * .13, 300))), C(np.array(green) * r2.uniform(.65, 1.2)), -1)
        return
    nl = int(np.clip(H0 * m / 14, 2, 26))
    for j in range(nl): u = base + (1 - base) * j / nl; yy = y0 + (y1 - y0) * u; xx = x0 + (x1 - x0) * u; w = cr * (1 - (u - base) / (1 - base)) ** .8 * r2.uniform(.7, 1.1) + 1; hh = (y0 - y1) * (1 - base) / nl * 1.6; poly([[xx - w, yy + hh * .35], [xx + w * r2.uniform(.7, 1), yy + hh * .35], [xx, yy - hh]], np.array(green) * r2.uniform(.75, 1.15))


V = json.loads((Path(A.data) / "views.json").read_text())
for n in (A.names or ([] if A.cam else V)): v = V[n]; view(n, v["x"], v["y"], v["z"], v["yaw"], v["pitch"], v["hfov"])
for c in A.cam: n, *r = c.split(","); x, y, e, yaw, pit, fov = map(float, r); view(n, x, y, float(H(np.array([[x, y]]))[0]) + e, yaw, pit, fov)
