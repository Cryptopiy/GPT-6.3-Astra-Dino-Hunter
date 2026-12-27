"""Grasp solver: joint angles and wrist transform of the right hand so that chosen skin regions touch the rifle and nothing goes in.
The left hand is solved as a right hand on the mirrored rifle. python pose.py [pose,pose] -> Work/hands/poses_raw.json (right hand space, mm) + pictures"""
import sys, json, os, time, numpy as np
sys.path.insert(0, "Tools"); import dmesh
if "torch" not in sys.modules: import litetorch; litetorch.install()          # no autograd needed: Gauss-Newton with finite differences
import torch
from scipy.optimize import least_squares
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree
import rig, skin, rast
from PIL import Image
DEV = "cuda" if torch.cuda.is_available() else "cpu"; T = lambda x: torch.as_tensor(np.asarray(x), dtype=torch.float32, device=DEV)
RIG = json.load(open("Source_Assets/rifle/rifle_rig.json"))


def rifle(turn=0.0, travel=0.0, mirror=False, load=0, fired=False):
    """triangle soup (n,3,3) mm and corner normals, moving parts posed"""
    m = dmesh.load("Source_Assets/rifle/rifle.dmesh"); P = m["P"].astype(float) * 1000; N = m["N"].astype(float); names = [b["name"] for b in m["bones"]]; b = m["BI"][np.arange(len(P)), m["BW"].argmax(1)]
    par = {x["name"]: (names[x["parent"]] if x["parent"] >= 0 else None) for x in m["bones"]}
    def under(n, a):
        while n: 
            if n == a: return True
            n = par[n]
        return False
    for k, n in enumerate(names):
        s = b == k
        if not s.any(): continue
        if under(n, "bolt") and turn: R = rig.rot((1, 0, 0), turn); c = np.array(RIG["bones"]["shroud"]["pos"]) * 1000; P[s] = (P[s] - c) @ R.T + c; N[s] = N[s] @ R.T
        if under(n, "shroud") or n == "shroud": P[s] -= [travel, 0, 0]
    T_ = m["T"].astype(int); mat = m["MAT"]; V, NN = P[T_], N[T_]
    if load:
        V2, N2 = cartridge(); o = np.array(RIG["bones"]["mag_top"]["pos"]) * 1000 - [42, 0, 6.5]; V = np.concatenate([V, V2 + o]); NN = np.concatenate([NN, N2]); mat = np.r_[mat, np.full(len(V2), 5)]
    if mirror: V = V[:, ::-1] * [1, -1, 1]; NN = NN[:, ::-1] * [1, -1, 1]
    return V, NN, mat


def cartridge():
    m = dmesh.load("Source_Assets/rifle/cartridge.dmesh"); return m["P"][m["T"].astype(int)] * 1000., m["N"][m["T"].astype(int)].astype(float)


class Field:
    """signed distance on a grid around the hand (mm); sign from the nearest surface normals"""
    def __init__(s, V, N, lo, hi, vox=1.8, spacing=.8):
        s.lo, s.vox = np.array(lo, float), vox; c = V.mean(1); k = ((c > s.lo - 40) & (c < np.array(hi) + 40)).all(1); V, N = V[k], N[k]; ar = np.linalg.norm(np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0]), axis=1) / 2
        n = np.minimum(np.ceil(ar / spacing ** 2 * 1.5).astype(int) + 1, 4000); i = np.repeat(np.arange(len(V)), n); rng = np.random.default_rng(0); r = rng.random((len(i), 2)); f = r.sum(1) > 1; r[f] = 1 - r[f]
        S = V[i, 0] + r[:, :1] * (V[i, 1] - V[i, 0]) + r[:, 1:] * (V[i, 2] - V[i, 0]); nn = N[i, 0] + r[:, :1] * (N[i, 1] - N[i, 0]) + r[:, 1:] * (N[i, 2] - N[i, 0]); nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9)
        s.tree = cKDTree(S); s.nn = nn; s.S = S; ax = [np.arange(l, h, vox) for l, h in zip(lo, hi)]; G = np.stack(np.meshgrid(*ax, indexing="ij"), -1); s.shape = G.shape[:3]; D = s.exact(G.reshape(-1, 3)).reshape(s.shape); s.D = D.astype(np.float32)

    def exact(s, p, k=4):
        d, j = s.tree.query(p, k=k, workers=4, distance_upper_bound=27.0, eps=.05); far = ~np.isfinite(d); d = np.where(far, 27.0, d); j = np.where(far, 0, j); v = p[:, None] - s.S[j]; dn = (v * s.nn[j]).sum(-1); w = 1 / (d + .15) ** 2; w = np.where(far, 1e-12, w); sg = np.sign((dn * w).sum(1)); sg = np.where(far[:, 0], 1, sg); dist = np.where(d[:, 0] < 1.5, np.abs((dn * w).sum(1) / w.sum(1)), d[:, 0]); return np.where(sg == 0, 1, sg) * np.maximum(dist, 0)

    def __call__(s, p): return map_coordinates(s.D, ((np.asarray(p) - s.lo) / s.vox).T, order=1, mode="nearest")


# parameters: name -> (min, max, start)
PAR = {}
for n in rig.FN: PAR[n + "_a"] = (-12, 12, 0); PAR[n + "_1"] = (-14, 82, 20); PAR[n + "_2"] = (-10, 98, 20); PAR[n + "_3"] = (-8, 68, 12)
PAR.update(ring_m=(0, 7, 0), pinky_m=(0, 13, 0), t_z=(-38, 22, 0), t_y=(-22, 38, 0), t_x=(-40, 25, 0), t_2=(-12, 52, 0), t_3=(-14, 78, 0)); KEYS = list(PAR)


CAMS = json.load(open("Work/rifle/cams.json"))


def project(c, p, left):
    """file space mm -> pixels of the 1672 x 941 style picture (camera from Scripts/rifle/camsolve.py)"""
    from scipy.spatial.transform import Rotation
    M = Rotation.from_rotvec(c[1:4]).as_matrix(); q = (p * [1, -1, 1] if left else p) - [60, 0, 45] - np.array(c[4:7]); v = q @ M.T; return np.stack([v[:, 0] / v[:, 2] * c[0] + 836, v[:, 1] / v[:, 2] * c[0] + 470.5], 1)


def fk(q, Rw, tw):
    import pose_out
    d = pose_out.joints(q); h = rig.IDX["hand"]; R, H = rig.R0.copy(), rig.H0.copy(); R[h], H[h] = Rw, tw
    for i, p in enumerate(rig.PARENT):
        if i > h: R[i] = R[p] @ REL[i] @ d.get(rig.NAMES[i], EYE); H[i] = H[p] + R[p] @ OFF[i]
        elif i < h: R[i] = Rw; H[i] = tw + Rw @ (rig.H0[i] - rig.H0[h])
    return R, H


EYE = np.eye(3); REL = [EYE if p < 0 else rig.R0[p].T @ rig.R0[i] for i, p in enumerate(rig.PARENT)]; OFF = [np.zeros(3) if p < 0 else rig.R0[p].T @ (rig.H0[i] - rig.H0[p]) for i, p in enumerate(rig.PARENT)]


class Hand:
    def __init__(s):
        d = np.load("Work/hands/glove_cut.npz"); k = np.load("Work/hands/glove_skin.npz"); s.P, s.T, s.W, s.L = d["P"], d["T"], k["W"], k["L"]; s.p = T(s.P); s.N = rast.vnormals(s.p, torch.as_tensor(s.T.astype(np.int64), device=DEV)); s.reg = {}
        loc = np.einsum("vij,vi->vj", rig.R0[s.L], s.P - rig.H0[s.L]); ln = np.einsum("vij,vi->vj", rig.R0[s.L], np.asarray(s.N))
        for n in rig.FN + ["thumb"]:
            for i in (1, 2, 3):
                b = rig.IDX[f"{n}_0{i}"]; m = s.L == b; s.reg[f"{n}{i}"] = m & (ln[:, 2] < -.5); s.reg[f"{n}{i}r"] = m & (ln[:, 1] > .6); s.reg[f"{n}{i}u"] = m & (ln[:, 1] < -.6)
        s.reg["index_tip"] = (s.L == rig.IDX["index_03"]) & (loc[:, 0] > 8) & (loc[:, 0] < 19) & (ln[:, 2] < -.7); s.reg["thumb_tip"] = (s.L == rig.IDX["thumb_03"]) & (loc[:, 0] > 8) & (loc[:, 0] < 22) & (ln[:, 2] < -.7)
        s.reg["palm"] = (np.asarray(s.N)[:, 2] < -.6) & (s.P[:, 0] > 25) & (s.P[:, 0] < 95) & np.isin(s.L, [rig.IDX[k] for k in ("hand", "index_meta", "middle_meta", "ring_meta", "pinky_meta")]); s.reg["palm_mid"] = s.reg["palm"] & (s.P[:, 0] > 50) & (s.P[:, 0] < 86) & (s.P[:, 1] > -8) & (s.P[:, 1] < 26)
        s.reg["heel"] = (np.asarray(s.N)[:, 2] < -.5) & (s.P[:, 0] > 5) & (s.P[:, 0] < 45); s.reg["web"] = (np.linalg.norm(s.P - [66, 40, -2], axis=1) < 13); s.N = np.asarray(s.N)

    def skin(s, R, H, sub=None):
        W, P = (s.W, s.P) if sub is None else (s.W[sub], s.P[sub]); M = R @ np.transpose(rig.R0, (0, 2, 1)); t = H - np.einsum("bij,bj->bi", M, rig.H0); return np.einsum("vij,vj->vi", (W @ M.reshape(-1, 9)).reshape(-1, 3, 3), P) + W @ t


def solve(hand, F, spec, rounds=((2.5, 10), (.8, 14), (.25, 20))):
    if "init" in spec:                                                  # another pose turned about the vertical axis through the knob
        import pose_out
        src, ang, sh = spec["init"]; r0 = json.load(open("Work/hands/poses_raw.json"))[src]; Z = rig.rot((0, 0, 1), ang); k0 = pose_out.socket_frame("knob", SPEC[src]["state"])[1]; k1 = pose_out.socket_frame("knob", spec["state"])[1]; Rn = Z @ np.array(r0["R"]); spec.update(q=r0["q"], x=Rn[:, 0], z=Rn[:, 2], t=k1 + Z @ (np.array(r0["t"]) - k0) + sh, open=1.0, back=0.0)
    q0 = {k: float(np.clip(spec.get("q", {}).get(k, PAR[k][2]), PAR[k][0] + .1, PAR[k][1] - .1)) for k in KEYS}; lo = np.array([PAR[k][0] for k in KEYS] + [-1.2] * 3 + [-200.] * 3); hi = np.array([PAR[k][1] for k in KEYS] + [1.2] * 3 + [200.] * 3); Rw0 = rig.frame(spec["x"], spec["z"]); t0 = np.array(spec["t"], float); free = spec.get("free", 1.0)
    rng = np.random.default_rng(0); sub = np.nonzero(hand.P[:, 0] > -12)[0]; sub = np.sort(rng.choice(sub, 3600, replace=False)); reg = {r: np.nonzero(hand.reg[r][sub])[0] for r in {**spec["touch"], **spec.get("at", {})}}; sq = spec.get("squeeze", .5); radii = {n: rig.FINGERS[n]["r"] for n in rig.FN}; radii["thumb"] = rig.THUMB["r"]; tog = np.sqrt(spec.get("together", .002)); pr = np.sqrt(spec.get("prior", .0012)); digits = [n for n in (*rig.FN, "thumb")]; ts = np.linspace(0, 1, 5)[:, None]
    def unpack(x): q = dict(zip(KEYS, x)); w = x[-6:-3]; a = np.linalg.norm(w); return q, Rw0 @ (rig.rot(w, np.degrees(a)) if a > 1e-9 else EYE), t0 + x[-3:]
    soft = [1.0]
    def res(x):
        q, Rw, t = unpack(x); R, H = fk(q, Rw, t); p = hand.skin(R, H, sub); s = F(p); o = [np.maximum(-s - sq, 0) * .55 / np.sqrt(soft[0])]
        for r, wt in spec["touch"].items(): sr = np.sort(s[reg[r]]); k = max(5, int(.18 * len(sr))); o.append(np.maximum(sr[:k] + .25, 0) * np.sqrt(wt * .6 / k))
        for r, (tg, wt) in spec.get("at", {}).items(): o.append((p[reg[r]].mean(0) - tg) * np.sqrt(wt * .02))
        if "cam" in spec: J = np.stack([H[rig.IDX[k]] if not k.endswith("_tip") else H[rig.IDX[k[:-4]]] + R[rig.IDX[k[:-4]]][:, 0] * (rig.LEN[rig.IDX[k[:-4]]] - 6) for k in spec["cam"][1]]); o.append((project(CAMS[spec["cam"][0]], J, spec["side"] == "l") - np.array(list(spec["cam"][1].values()))).ravel() * np.sqrt(spec.get("camw", .004)))
        o.append([.063 * (q[n + "_3"] - .62 * q[n + "_2"]) for n in rig.FN] + [.055 * q[n + "_a"] for n in rig.FN]); o.append([tog * (q[a + k] - q[b + k]) for a, b in zip(rig.FN[:-1], rig.FN[1:]) for k in ("_1", "_2")]); o.append(pr * np.array([q[k] - q0[k] for k in KEYS])); o.append(x[-6:-3] * 3.7 / np.sqrt(free)); o.append(x[-3:] * .014 / np.sqrt(free)); seg = []
        for n in digits:
            for i in (1, 2, 3):
                if n == "thumb" and i == 1: continue
                b = rig.IDX[f"{n}_0{i}"]; e = rig.LEN[b] - (radii[n][3] if i == 3 else 0); a_ = 16. if i == 1 else 0.; seg.append((n, H[b] + R[b][:, 0] * (a_ + (e - a_) * ts), (radii[n][i - 1] + radii[n][i]) / 2))
        for i, (n1, a1, r1) in enumerate(seg):
            for n2, a2, r2 in seg[i + 1:]:
                if n1 != n2: o.append([max(r1 + r2 - 2.0 - np.sqrt(((a1[:, None] - a2[None]) ** 2).sum(-1).min()), 0) * .5])
        return np.concatenate([np.ravel(k) for k in o])
    bk = spec.get("back", 0.0); op = spec.get("open", .8); x = np.r_[[q0[k] * (op if k[-1] in "123" else 1) for k in KEYS], np.zeros(3), Rw0[:, 2] * bk]; x = np.clip(x, lo + 1e-3, hi - 1e-3); scale = np.r_[np.full(len(KEYS), 10.), np.full(3, .15), np.full(3, 8.)]; ds = np.r_[np.full(len(KEYS), .4), np.full(3, .006), np.full(3, .35)]
    for sf, n in rounds: soft[0] = sf; r = least_squares(res, x, bounds=(lo, hi), x_scale=scale, max_nfev=n, jac=lambda y, f0=None: np.stack([(res(np.clip(y + e, lo, hi)) - res(np.clip(y - e, lo, hi))) / np.maximum((np.clip(y + e, lo, hi) - np.clip(y - e, lo, hi)).sum(), 1e-9) for e in np.diag(ds)], 1)); x = r.x
    q, Rw, t = unpack(x); R, H = fk(q, Rw, t); p = hand.skin(R, H); s = F(p); near = np.abs(s) < 14; s[near] = F.exact(p[near]); s[~near] = 99; tch = {r: round(float(np.sort(s[hand.reg[r]])[:5].mean()), 2) for r in spec["touch"]}
    return dict(q={k: float(v) for k, v in q.items()}, R=Rw.tolist(), t=t.tolist(), deepest=round(float(-s.min()), 2), over1mm=int((s < -1).sum()), over2mm=int((s < -2).sum()), touch=tch, loss=float(r.cost)), p, s


GR = dict(x=(.93, 0.10, -.36), z=(0.05, -1, -.02))
SPEC = {
 "r_grip_along": dict(back=38, side="r", state=(0, 0), **GR, t=(-112, -26, 2), touch={"palm": 2, "middle2": 1, "middle3": 1, "ring2": 1, "ring3": 1, "pinky3": 1, "thumb3": 1.2, "index3": 1.0, "index2": .5, "web": .8}, at={"index_tip": ((78, -22, -11), 2.0)},
      q=dict(index_1=4, index_2=6, index_3=3, middle_1=48, middle_2=55, middle_3=30, ring_1=52, ring_2=55, ring_3=30, pinky_1=55, pinky_2=50, pinky_3=30, t_z=-6, t_y=12, t_2=18, t_3=25)),
 "r_grip_trigger": dict(back=38, side="r", state=(0, 0), **GR, t=(-112, -26, 2), touch={"palm": 2, "middle2": 1, "middle3": 1, "ring2": 1, "ring3": 1, "pinky3": 1, "thumb3": 1.2, "index_tip": 2, "web": .8}, at={"index_tip": ((62, -1, -36), 4.0)},
      q=dict(index_1=22, index_2=28, index_3=14, middle_1=48, middle_2=55, middle_3=30, ring_1=52, ring_2=55, ring_3=30, pinky_1=55, pinky_2=50, pinky_3=30, t_z=-6, t_y=12, t_2=18, t_3=25)),
 "r_run": dict(back=38, side="r", state=(0, 0), x=(.90, 0.12, -.42), z=(0.05, -1, .10), t=(-108, -30, -2), touch={"palm": 2, "middle2": 1, "middle3": 1, "ring2": 1, "ring3": 1, "pinky3": 1, "thumb3": 1.2, "index3": .8, "web": .6}, at={"index_tip": ((72, -20, -14), 2.0)},
      q=dict(index_1=10, index_2=10, index_3=6, middle_1=56, middle_2=60, middle_3=35, ring_1=58, ring_2=60, ring_3=35, pinky_1=60, pinky_2=56, pinky_3=34, t_z=-10, t_y=16, t_2=24, t_3=34)),
 "r_knob": dict(side="r", state=(0, 0), init=("r_knob_style09", -52, (4, -4, 2)), touch={"thumb_tip": 3, "index_tip": 2.5}, together=.0004, prior=.004, free=2),
 "r_knob_style09": dict(side="r", state=(RIG["bolt"]["turn_deg"] * .35, 0), x=(-.52, .80, .16), z=(-.15, -.28, .95), t=(108, -150, 31), touch={"thumb_tip": 3, "index3": 2.0}, at={"thumb_tip": ((50, -57, 23), 1.0)}, together=.0004, free=8,
      cam=("09", {"thumb_03_tip": (845, 562), "thumb_02": (1040, 610), "thumb_01": (1200, 655), "index_03_tip": (872, 415), "index_02": (1015, 385), "index_01": (1150, 405), "middle_01": (1235, 420), "hand": (1335, 685)}),
      q=dict(index_1=30, index_2=30, index_3=16, middle_1=50, middle_2=62, middle_3=34, ring_1=54, ring_2=66, ring_3=36, pinky_1=56, pinky_2=66, pinky_3=36, t_z=-4, t_y=2, t_2=8, t_3=8)),
 "r_bolt_palm": dict(back=35, side="r", state=(RIG["bolt"]["turn_deg"], 108.0), x=(.30, -.30, .90), z=(-.93, -.12, .30), t=(-95, -40, 2), touch={"palm_mid": 4}, at={"palm_mid": ((-79, -47, 67), .5)}, together=.004,
      q=dict(index_1=8, index_2=16, index_3=8, middle_1=10, middle_2=18, middle_3=10, ring_1=12, ring_2=20, ring_3=10, pinky_1=14, pinky_2=20, pinky_3=10, t_z=4, t_y=0, t_2=6, t_3=8)),
 "l_foreend": dict(back=30, side="l", state=(0, 0), x=(.62, .78, .02), z=(.03, .03, -1), t=(276, -60, -34), cam=("01", {"thumb_03_tip": (1018, 632), "thumb_02": (1022, 725)}), camw=.0003, open=.6, touch={"palm": 3, "index2": .8, "middle2": .8, "ring2": .8, "index3": 1, "middle3": 1, "ring3": 1, "pinky3": .8, "thumb3": 1.4, "thumb2": .8}, at={"palm": ((345, 0, -13), .6)},
      q=dict(index_1=36, index_2=38, index_3=18, middle_1=40, middle_2=40, middle_3=20, ring_1=42, ring_2=40, ring_3=20, pinky_1=44, pinky_2=40, pinky_3=20, t_z=2, t_y=2, t_2=6, t_3=6)),
 "l_run": dict(back=30, side="l", state=(0, 0), x=(.58, .80, .12), z=(.05, .12, -1), t=(280, -62, -26), touch={"palm": 3, "index2": .8, "middle2": .8, "ring2": .8, "index3": 1, "middle3": 1, "ring3": 1, "pinky3": .8, "thumb3": 1.4, "thumb2": .8}, at={"palm": ((345, 0, -13), .6)},
      q=dict(index_1=44, index_2=46, index_3=24, middle_1=46, middle_2=48, middle_3=26, ring_1=48, ring_2=48, ring_3=26, pinky_1=50, pinky_2=46, pinky_3=26, t_z=-4, t_y=10, t_2=16, t_3=18)),
 "r_cartridge": dict(back=10, side="r", state="cartridge", x=(-.10, .80, -.58), z=(.05, .60, .80), t=(34, -92, 74), touch={"thumb_tip": 3, "index_tip": 3, "middle3": 2.5}, at={"thumb_tip": ((30, -5, -5), 1.0), "index_tip": ((38, 3, 7), 1.0)}, together=.0004, free=6,
      q=dict(index_1=40, index_2=36, index_3=18, middle_1=44, middle_2=38, middle_3=20, ring_1=56, ring_2=64, ring_3=36, pinky_1=60, pinky_2=66, pinky_3=36, t_z=-12, t_y=14, t_2=16, t_3=14)),
 "r_press": dict(back=20, side="r", state=(RIG["bolt"]["turn_deg"], 108.0, "load"), x=(.45, .55, .55), z=(-.72, -.10, .66), t=(98, -112, 6), touch={"thumb_tip": 4}, at={"thumb_tip": ((146, -10, 45), 4.0)}, together=.001,
      q=dict(index_1=46, index_2=58, index_3=30, middle_1=50, middle_2=62, middle_3=34, ring_1=52, ring_2=64, ring_3=34, pinky_1=54, pinky_2=62, pinky_3=34, t_z=2, t_y=-4, t_2=2, t_3=4)),
}


def field_for(sp):
    if "init" in sp and "t" not in sp: sp = dict(sp, t=(0, -110, 10), x=(.5, .85, 0))
    if sp["state"] == "cartridge": V, N = cartridge(); return Field(V, N, (-80, -70, -70), (150, 70, 70), 1.0, .5), (V, N, np.full(len(V), 5))
    st = sp["state"]; V, N, m = rifle(st[0], st[1], sp["side"] == "l", load=len(st) > 2); c = np.array(sp["t"]) + np.array(sp["x"]) * 95; return Field(V, N, c - 120, c + 120, 2.2), (V, N, m)


COLS = np.array([[.6, .35, .2], [.2, .2, .2], [.4, .42, .5], [.2, .3, .6], [.2, .3, .6], [.85, .65, .3]])
def picture(name, p, hand, obj, views=None, size=(900, 640), width=300):
    V, N, m = obj; c = (p.min(0) + p.max(0)) / 2; hn = np.asarray(rast.vnormals(T(p), torch.as_tensor(hand.T.astype(np.int64), device=DEV))); k = (np.abs(V.mean(1) - c) < 260).all(1); V, N, m = V[k], N[k], m[k]
    P = np.concatenate([p, V.reshape(-1, 3)]); NN = np.concatenate([hn, N.reshape(-1, 3)]); TT = np.concatenate([hand.T, len(p) + np.arange(len(V) * 3).reshape(-1, 3)]); C = np.concatenate([np.full((len(p), 3), (.62, .42, .28)), np.repeat(COLS[m], 3, 0)])
    views = views or [((.35, .8, -.45), (0, 0, 1)), ((.1, -.9, -.4), (0, 0, 1)), ((.55, .15, -.8), (1, 0, .3)), ((-.75, .55, -.35), (0, 0, 1))]
    Image.fromarray(rast.sheet([rast.view(P, TT, d, u, c, width, size, N=NN, C=C, dev=DEV) for d, u in views], 2)).save(f"Work/hands/pose_{name}.png")


if __name__ == "__main__":
    hand = Hand(); f = "Work/hands/poses_raw.json"; out = json.load(open(f)) if os.path.exists(f) else {}
    for n in (sys.argv[1].split(",") if len(sys.argv) > 1 else SPEC):
        tm = time.time()
        for k in range(6):
            try: F, obj = field_for(SPEC[n]); r, p, s = solve(hand, F, SPEC[n]); break
            except (MemoryError, RuntimeError) as e: print("no memory, again", flush=True); time.sleep(12)
        r["side"] = SPEC[n]["side"]; out[n] = r; json.dump(out, open(f, "w"), indent=1); picture(n, p, hand, obj); print(n, "deepest", r["deepest"], "verts >1mm", r["over1mm"], ">2mm", r["over2mm"], r["touch"], "loss", round(r["loss"], 2), f"{time.time()-tm:.0f} s", flush=True)
