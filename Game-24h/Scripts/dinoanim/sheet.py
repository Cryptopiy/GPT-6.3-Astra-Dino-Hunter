"""Pictures and numbers from a dump of dinotest / of the game (.pose file).

    import sheet; d = sheet.Dump("Work/anim/out/x.pose"); sheet.contact(d, "x.png", view="side", t0=0, t1=3, n=12)
Views: side (camera looks at the left flank), right, front, back, q (three quarter), top. The camera follows the animal smoothly.
Skinning in numpy, painter's algorithm in cv2: a frame takes ~20 ms, no Unreal needed.
"""
import json, struct, sys
from pathlib import Path
import numpy as np, cv2
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "Tools"))
import dmesh
LEG = ["HL", "HR", "FL", "FR"]


def light(path, tris=7000):
    """a cached low mesh of a heavy animal: enough for contact sheets"""
    c = ROOT / "Work/anim/cache"; c.mkdir(parents=True, exist_ok=True); p = Path(path); f = c / f"{p.parent.name}_{int(p.stat().st_mtime)}_skin2.dmesh"
    if f.exists(): return dmesh.load(str(f))
    m = dmesh.load(path)
    if len(m["T"]) < tris * 1.3: return m
    import fast_simplification; from scipy.spatial import cKDTree
    # The decimator cannot collapse thousands of disconnected tiny feather cards.
    # This proxy is only used for kinematic QA, soles retain their original mesh in sole_test.
    keep = ~np.isin(m["MAT"], [i for i,n in enumerate(m["materials"]) if n.startswith(("Feather","Tooth"))])
    if not keep.all():
        ix,tri = np.unique(m["T"][keep], return_inverse=True)
        for k in ("P", "BI", "BW"): m[k] = m[k][ix]
        m["T"] = tri.reshape(-1,3)
        m["MAT"] = m["MAT"][keep]
    P = np.round(m["P"], 5); U, inv = np.unique(P, axis=0, return_inverse=True); T = inv.reshape(-1)[m["T"]]; k = (T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2]); T = T[k]
    Q, F = fast_simplification.simplify(U.astype(np.float32), T.astype(np.int32), max(0., 1 - tris / len(T))); n = cKDTree(m["P"]).query(Q)[1]; fc = Q[F].mean(1); tm = cKDTree(m["P"][m["T"]].mean(1)).query(fc)[1]
    dmesh.save(str(f), Q, F, MAT=m["MAT"][tm], materials=m["materials"], bones=m["bones"], BI=m["BI"][n], BW=m["BW"][n]); return dmesh.load(str(f))


class Dump:
    def __init__(self, path, mesh=None, ground=None):
        p = Path(path)
        if p.is_file():
            b = p.read_bytes()
        else:
            import zipfile
            with zipfile.ZipFile(p.with_name("prior_trials.zip")) as z:
                b = z.read(p.name)
        n = struct.unpack("<I", b[:4])[0]; self.h = json.loads(b[4:4 + n]); h = self.h
        w = h["bones"] * 12 + h["cols"]; a = np.frombuffer(b, np.float32, offset=4 + n).reshape(-1, w); self.n = len(a); self.dt = h["dt"]
        self.X = a[:, :h["bones"] * 12].reshape(self.n, h["bones"], 3, 4); r = a[:, h["bones"] * 12:].astype(float)
        names = h["names"].split(","); ln = h["leg_names"].split(","); self.c = {k: r[:, i] for i, k in enumerate(names)}
        self.leg = [{k: r[:, len(names) + j * len(ln) + i] for i, k in enumerate(ln)} for j in range(4)]; self.nl = h["legs"]; self.H = h["H"]; self.events = h["events"]
        self.ground = ground or (lambda x, y: np.zeros_like(x)); self.water = -1e9
        if mesh:
            m = light(mesh); S = np.array([100, -100, 100.]); self.names = [b["name"] for b in m["bones"]]
            self.bp = np.array([b["pos"] for b in m["bones"]], float) * S; self.P = m["P"] * S; self.T = m["T"].astype(int)[:, ::-1]; self.M = m["MAT"]; self.mats = m["materials"]
            self.BI = m["BI"].astype(int); self.BW = m["BW"].astype(float); self.R = self.P[:, None] - self.bp[self.BI]

    def skin(self, f):
        X = self.X[f]; A = X[self.BI]  # (n,k,3,4)
        return ((np.einsum("nkij,nkj->nki", A[..., :3], self.R) + A[..., 3]) * self.BW[..., None]).sum(1)


COL = {"Body": (110, 125, 140), "Head": (120, 140, 165), "Eye": (20, 60, 200), "Horn": (185, 205, 215), "LegL": (90, 120, 170), "LegR": (150, 120, 85)}


def render(d, f, view="side", size=(480, 300), span=None, center=None, label=None, zoom=1.0):
    W, H = size; V = d.skin(f); yaw = d.c["yaw"][f] * np.pi / 180 if d.c["dead"].max() == 0 else d.c["yaw"][0] * np.pi / 180
    if center is None:
        k = max(1, int(.35 / d.dt)); a, b = max(0, f - k), min(d.n, f + k + 1); center = np.array([d.c["x"][a:b].mean(), d.c["y"][a:b].mean(), d.c["z"][a:b].mean()]) + np.array([np.cos(yaw), np.sin(yaw), 0]) * d.H * .25 + np.array([0, 0, d.H * .55])
    if not hasattr(d, "diag"): d.diag = np.linalg.norm(d.P.max(0) - d.P.min(0))
    span = span or d.diag * (1.12 if view not in ("front", "back") else .75) / zoom
    az = {"side": -90, "right": 90, "front": 0, "back": 180, "q": -38, "q2": 40, "qb": -145, "top": 180}[view]; el = {"top": 80, "q": 14, "q2": 14, "qb": 16}.get(view, 4)
    a = yaw + az * np.pi / 180; e = el * np.pi / 180
    fwd = -np.array([np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)]); dist = span * 2.6; cam = center - fwd * dist
    right = np.cross([0, 0, 1.], fwd); right /= np.linalg.norm(right); up = np.cross(fwd, right)  # left handed world: right = up x fwd
    fl = W / span * dist
    def proj(P):
        q = P - cam; z = q @ fwd; return np.stack([W / 2 + q @ right / z * fl, H / 2 - q @ up / z * fl], 1), z
    img = np.full((H, W, 3), (196, 192, 186), np.uint8)
    # ground tiles of half a hip height, world fixed: sliding feet are visible against them
    g = 50. if d.H > 150 else 25.; n = int(min(60, span * 1.6 / g)); ix = np.arange(int(center[0] // g) - n // 2, int(center[0] // g) + n // 2 + 1); iy = np.arange(int(center[1] // g) - n // 2, int(center[1] // g) + n // 2 + 1)
    gx, gy = np.meshgrid(ix * g, iy * g, indexing="ij"); gz = d.ground(gx, gy); Q, z = proj(np.stack([gx, gy, gz], -1).reshape(-1, 3)); Q = Q.reshape(len(ix), len(iy), 2); z = z.reshape(len(ix), len(iy)); cen = z[:-1, :-1]
    o = np.argsort(-cen.ravel())
    for k in o:
        i, j = divmod(k, len(iy) - 1)
        if cen[i, j] < 10: continue
        c = 168 if (ix[i] + iy[j]) & 1 else 148
        if (ix[i] % 4 == 0): c -= 14
        dzx = (gz[i + 1, j] - gz[i, j]) / g; c = int(np.clip(c * (1 - .35 * abs(dzx)) + 20 * dzx, 40, 230)); cv2.fillConvexPoly(img, np.round(np.array([Q[i, j], Q[i + 1, j], Q[i + 1, j + 1], Q[i, j + 1]]) * 16).astype(np.int32), (c, c + 4, c + 2), cv2.LINE_8, 4)
    # shadow
    sh = V.copy(); sh[:, 2] = d.ground(V[:, 0], V[:, 1]) + 1; q, z = proj(sh); lay = np.zeros((H, W), np.uint8); t = d.T[::1]
    cv2.fillPoly(lay, [p for p in np.round(q[t[::2]] ).astype(np.int32)], 255) if False else [cv2.fillConvexPoly(lay, p, 255) for p in np.round(q[t]).astype(np.int32)]
    img[lay > 0] = (img[lay > 0] * .62).astype(np.uint8)
    # body
    q, z = proj(V); T = d.T; v0, v1, v2 = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]; N = np.cross(v1 - v0, v2 - v0); N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9; c = (v0 + v1 + v2) / 3
    N = N * d.sgn if hasattr(d, "sgn") else N
    if not hasattr(d, "sgn"): d.sgn = 1.0 if (np.einsum("ij,ij->i", N, c - V.mean(0)).mean() > 0) else -1.0; N = N * d.sgn
    vis = np.einsum("ij,ij->i", N, c - cam) < 0; o = np.nonzero(vis)[0]; o = o[np.argsort(-z[T[o]].mean(1))]; L = np.array([.35 * np.cos(a) + .3 * right[0], .35 * np.sin(a) + .3 * right[1], .85]); L /= np.linalg.norm(L); sh = .38 + .62 * np.clip(N @ L, 0, 1) + .12 * np.clip(-N[:, 2], 0, 1); cols = np.array([COL.get(m, (128, 128, 128)) for m in d.mats], float)[d.M]
    qi = np.round(q * 16).astype(np.int32); cc = np.clip(cols * sh[:, None] * 1.25, 0, 255)
    for k in o: cv2.fillConvexPoly(img, qi[T[k]], cc[k].tolist(), cv2.LINE_AA if W > 900 else cv2.LINE_8, 4)
    if d.water > -1e8:
        gzw = np.array([[center[0] + sx * span, center[1] + sy * span, d.water] for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]); q, z = proj(gzw)
        if (z > 0).all(): lay = img.copy(); cv2.fillConvexPoly(lay, np.round(q).astype(np.int32), (190, 150, 90)); img = cv2.addWeighted(lay, .35, img, .65, 0)
    if label is not None: cv2.putText(img, label, (6, 14), cv2.FONT_HERSHEY_SIMPLEX, .42, (20, 20, 20), 1, cv2.LINE_AA)
    return img


def contact(d, path, view="side", t0=0., t1=None, n=12, cols=4, size=(480, 300), fixed=False, **kw):
    t1 = t1 if t1 is not None else d.n * d.dt; F = [min(d.n - 1, int((t0 + (t1 - t0) * i / max(1, n - 1)) / d.dt)) for i in range(n)]; I = []
    views = view if isinstance(view, (list, tuple)) else [view] * n
    for f, v in zip(F, views):
        s = "".join("|" if d.leg[k]["st"][f] == 0 else "^" if d.leg[k]["st"][f] == 1 else "o" for k in range(d.nl)); I.append(render(d, f, v, size, label=f"{f*d.dt:.2f}s v={d.c['speed'][f]:.1f} {s}", **kw))
    while len(I) % cols: I.append(np.full_like(I[0], 255))
    out = np.concatenate([np.concatenate(I[i:i + cols], 1) for i in range(0, len(I), cols)]); Path(path).parent.mkdir(parents=True, exist_ok=True); cv2.imwrite(str(path), out); return out


def metrics(d):
    """foot slip of planted feet (cm), penetration, stretch, knee jumps, head jitter"""
    r = {}; slip = []; pen = []; jump = []
    ix = {n: i for i, n in enumerate(d.names)} if hasattr(d, "names") else None
    for k in range(d.nl):
        L = d.leg[k]; b = ix[("toes_" if k < 2 else "finger_") + "lr"[k & 1]]; X = d.X[:, b]; st = (L["st"] == 0) & (d.c["dead"] == 0)
        P = np.stack([L["px"], L["py"], L["pz"]], 1); fwd = X[:, :, 0]; ball = X[:, :, 3]
        # sole point under the ball while the heel is down (toe pitch 0), rotated with the toe bone
        h = d.bp[b][2]; sole = ball - X[:, :, 2] * h; tp = d.tip[k] - d.bp[b]; tp = np.array([tp[0], 0, -h]); tip = ball + np.einsum("nij,j->ni", X[:, :, :3], tp)
        run = np.zeros(d.n, int); 
        for i in range(1, d.n): run[i] = run[i - 1] + 1 if st[i] and st[i - 1] else 0
        start = np.arange(d.n) - run
        dv = np.linalg.norm((tip - tip[start])[:, :2], axis=1); ok = run > 0; slip.append(dv[ok].max() if ok.any() else 0)
        gz = d.ground(tip[:, 0], tip[:, 1]); low = np.minimum(tip[:, 2] - gz, sole[:, 2] - d.ground(sole[:, 0], sole[:, 1])); alive = d.c["dead"] == 0; pen.append(-low[alive].min() if alive.any() else 0)
        kn = L["knee"]; dd = np.abs(np.diff(kn, 2)); jump.append((np.abs(np.diff(kn)).max() / d.dt, dd.max()))
    r["slip_cm"] = [round(float(x), 2) for x in slip]; r["penetration_cm"] = [round(float(x), 1) for x in pen]; r["stretch_max"] = [round(float(d.leg[k]["stretch"][d.c["dead"] == 0].max(initial=0)), 3) for k in range(d.nl)]
    r["knee_deg_s"] = [round(float(j[0])) for j in jump]; r["knee_kink_deg"] = [round(float(j[1]), 1) for j in jump]
    hz = np.stack([d.c["headx"], d.c["heady"], d.c["headz"]], 1); a = np.diff(hz, 2, axis=0) / d.dt ** 2; r["head_acc_max_m_s2"] = round(float(np.linalg.norm(a, axis=1)[3:].max(initial=0) / 100), 1); r["us"] = round(d.h["us"], 1)
    # biggest jump of any bone rotation between frames (pops)
    R = d.X[:, :, :, :3]; tr = np.einsum("fbij,fbij->fb", R[1:], R[:-1]) / np.einsum("fbij,fbij->fb", R[1:], R[1:]) * 3; ang = np.degrees(np.arccos(np.clip((tr - 1) / 2, -1, 1))); lid = np.array([n.startswith(("lid", "eye", "throat", "belly")) for n in d.names]); ang[:, lid] = 0; fb = np.unravel_index(ang.argmax(), ang.shape); r["max_turn_deg_frame"] = [round(float(ang.max()), 1), d.names[fb[1]], round(fb[0] * d.dt, 2)]
    return r


def graph(d, path, t0=0., t1=None):
    """knee angles, feet, hips and head over time"""
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    t1 = t1 or d.n * d.dt; f = slice(int(t0 / d.dt), int(t1 / d.dt)); t = np.arange(d.n)[f] * d.dt; ix = {n: i for i, n in enumerate(d.names)}; fig, ax = plt.subplots(6, 1, figsize=(15, 15), sharex=True)
    for k in range(d.nl):
        L = d.leg[k]; ax[0].plot(t, L["knee"][f], label=LEG[k]); ax[1].plot(t, L["stretch"][f], label=LEG[k]); ax[2].plot(t, (L["bz"] - d.ground(L["bx"], L["by"]))[f], label=LEG[k]); ax[2].fill_between(t, -5 - 4 * k, -2 - 4 * k, where=L["st"][f] == 0, color=f"C{k}")
    g = d.ground(d.c["x"], d.c["y"]); ax[3].plot(t, (d.X[:, ix["hips"], 2, 3] - g)[f] - (d.X[0, ix["hips"], 2, 3] - g[0]), label="hips z"); ax[3].plot(t, (d.X[:, ix["spine_04"], 2, 3] - g)[f] - (d.X[0, ix["spine_04"], 2, 3] - g[0]), label="chest z")
    ax[4].plot(t, (d.c["headz"] - g)[f] - (d.c["headz"] - g)[0], label="head z"); y = np.radians(d.c["yaw"]); lat = -(d.c["headx"] - d.c["x"]) * np.sin(y) + (d.c["heady"] - d.c["y"]) * np.cos(y); fw = (d.c["headx"] - d.c["x"]) * np.cos(y) + (d.c["heady"] - d.c["y"]) * np.sin(y); ax[4].plot(t, lat[f], label="head side"); ax[4].plot(t, (fw - fw[0])[f], label="head fwd")
    ax[5].plot(t, d.c["speed"][f], label="speed"); ax[5].plot(t, d.c["duty"][f], label="duty"); ax[5].plot(t, d.c["freq"][f], label="freq"); ax[5].plot(t, d.c["run"][f], label="run"); ax[5].plot(t, d.c["yawRate"][f] / 45, label="yawrate/45")
    for a, n in zip(ax, ("knee deg", "stretch", "ball height cm", "trunk cm", "head cm", "gait")): a.legend(loc="upper right", fontsize=7); a.set_ylabel(n); a.grid(alpha=.3)
    fig.tight_layout(); Path(path).parent.mkdir(parents=True, exist_ok=True); fig.savefig(path, dpi=70); plt.close(fig)
