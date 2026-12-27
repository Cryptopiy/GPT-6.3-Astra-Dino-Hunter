"""poses_raw.json (solver) -> Source_Assets/hands/poses.json, and posed arms for pictures: python pose_out.py posed name[,name]"""
import sys, json, numpy as np
sys.path.insert(0, "Tools"); import rig, assemble
from scipy.spatial.transform import Rotation as Ro
RIG = json.load(open("Source_Assets/rifle/rifle_rig.json")); S = np.diag([1., -1, 1]); RAW = "Work/hands/poses_raw.json"
Y = lambda a: rig.rot((0, 1, 0), a); Z = lambda a: rig.rot((0, 0, 1), a); X = lambda a: rig.rot((1, 0, 0), a)
# where the elbow is, rifle space mm (right hand space for the left arm: y mirrored back below)
ELBOW = {"r_grip_along": (-330, -165, -150), "r_grip_trigger": (-330, -165, -150), "r_run": (-310, -190, -140), "r_knob": (-190, -300, -110), "r_bolt_palm": (-250, -190, -160), "r_press": (-90, -290, -150), "r_cartridge": (10, -330, -90), "l_foreend": (40, -120, -165), "l_run": (60, -160, -160)}
SOCKET = {"r_grip_along": "grip_r", "r_grip_trigger": "grip_r", "r_run": "grip_r", "r_knob": "knob", "r_knob_style09": "knob", "r_bolt_palm": "knob", "r_press": "mag_top", "l_foreend": "support_l", "l_run": "support_l", "r_cartridge": "cartridge"}
NOTE = {"r_grip_along": "right hand on the pistol grip, index finger straight along the wood above the guard", "r_grip_trigger": "same grip, index finger pad on the trigger", "r_knob": "thumb and bent index finger pinch the closed bolt knob, forearm from behind and right (first person)",
        "r_knob_style09": "the pinch of Style/09: knob lifted 23 degrees, forearm from the right side", "r_bolt_palm": "open palm pushes the drawn back, turned up bolt forward", "r_press": "thumb presses a cartridge down into the magazine, bolt open", "r_cartridge": "cartridge between thumb, index and middle finger; transform relative to cartridge.dmesh",
        "l_foreend": "left hand under the fore-end as in Style/01", "l_run": "left hand closed tighter around the fore-end", "r_run": "tighter pistol grip for running", "relaxed": "hanging relaxed hand, no object"}


def joints(q):
    d = {}
    for n in rig.FN: d[n + "_01"] = Z(q[n + "_a"]) @ Y(q[n + "_1"]); d[n + "_02"] = Y(q[n + "_2"]); d[n + "_03"] = Y(q[n + "_3"])
    d["ring_meta"] = Y(q["ring_m"]); d["pinky_meta"] = Y(q["pinky_m"]); d["thumb_01"] = Z(q["t_z"]) @ Y(q["t_y"]) @ X(q["t_x"]); d["thumb_02"] = Y(q["t_2"]); d["thumb_03"] = Y(q["t_3"]); return d


RELAX = dict(index_a=2, index_1=10, index_2=16, index_3=8, middle_a=0, middle_1=15, middle_2=22, middle_3=11, ring_a=-1, ring_1=19, ring_2=26, ring_3=13, pinky_a=-3, pinky_1=22, pinky_2=28, pinky_3=14, ring_m=1, pinky_m=3, t_z=-10, t_y=6, t_x=-4, t_2=6, t_3=10)


def socket_frame(name, st):
    """position and rotation of a rifle socket for the bolt state (turn degrees, travel mm)"""
    if name == "cartridge": return np.eye(3), np.zeros(3)
    p = np.array(RIG["bones"][name]["pos"]) * 1000; R = np.eye(3)
    if name == "knob": c = np.array(RIG["bones"]["shroud"]["pos"]) * 1000; R = X(st[0]); p = R @ (p - c) + c - [st[1], 0, 0]
    return R, p


def full(name, raw, elbow=None):
    """world frames (rifle space, right hand space) of all bones"""
    r = raw[name]; Rw, t = np.array(r["R"]), np.array(r["t"]); d = joints(r["q"]); e = np.array(ELBOW[name] if elbow is None else elbow, float); f = t - e; f /= np.linalg.norm(f); h = Rw[:, 0]; c = np.clip(f @ h, -1, 1); lim = np.cos(np.radians(58))
    if c < lim: ax = np.cross(h, f); ax /= np.linalg.norm(ax); f = rig.rot(ax, 58) @ h
    RL = rig.frame(f, Rw[:, 2]); H, R = rig.H0.copy(), rig.R0.copy(); ih = rig.IDX["hand"]; R[ih], H[ih] = Rw, t
    for n in ("lowerarm", "forearm_twist"): i = rig.IDX[n]; R[i] = RL; H[i] = t + RL @ rig.H0[i]
    i = rig.IDX["upperarm"]; sh = np.array([-330., -150, 40]) if name != "r_cartridge" else np.array([-250., -260, 60]); u = H[rig.IDX["lowerarm"]] - sh; u /= np.linalg.norm(u)
    if u @ f < np.cos(np.radians(75)): ax = np.cross(f, u); ax /= np.linalg.norm(ax); u = rig.rot(ax, 75) @ f
    R[i] = rig.frame(u, RL[:, 2]); H[i] = H[rig.IDX["lowerarm"]] - R[i][:, 0] * rig.LEN[i]
    for i, p in enumerate(rig.PARENT):
        if i > ih: R[i] = R[p] @ rig.R0[p].T @ rig.R0[i] @ d.get(rig.NAMES[i], np.eye(3)); H[i] = H[p] + R[p] @ (rig.R0[p].T @ (rig.H0[i] - rig.H0[p]))
    return R, H


def write():
    import pose; raw = json.load(open(RAW)); out = {}
    raw["relaxed"] = dict(q=RELAX, side="r")
    for n, r in raw.items():
        side = r["side"]; m = (lambda A: S @ A @ S) if side == "l" else (lambda A: A); v = (lambda a: S @ a) if side == "l" else (lambda a: a); d = joints(r["q"]); J = {}
        for b, D in d.items():
            i = rig.IDX[b]; Rl = rig.R0[rig.PARENT[i]].T @ rig.R0[i]; J[f"{b}_{side}"] = dict(delta_quat=[round(x, 6) for x in assemble.quat(m(D))], local_quat=[round(x, 6) for x in assemble.quat(m(Rl @ D))])
        o = dict(note=NOTE.get(n, ""), side=side, mirror_ok=n == "relaxed", angles_deg={k: round(x, 2) for k, x in r["q"].items()}, joints=J)
        if "R" in r:
            st = pose.SPEC[n]["state"]; o["rifle_state"] = dict(bolt_turn_deg=0, bolt_travel_m=0) if st == "cartridge" else dict(bolt_turn_deg=round(st[0], 2), bolt_travel_m=st[1] / 1000); st = (0, 0) if st == "cartridge" else st; R, H = full(n, raw) if n in ELBOW else full(n, raw, style_elbow(raw))
            ih = rig.IDX["hand"]; Rs, ps = socket_frame(SOCKET[n], st); Rh, th = m(R[ih]), v(H[ih]); o["socket"] = SOCKET[n]; o["hand_in_socket"] = dict(pos=np.round(Rs.T @ (th - ps) / 1000, 6).tolist(), quat=assemble.quat(Rs.T @ Rh)); o["hand_in_rifle" if SOCKET[n] != "cartridge" else "hand_in_cartridge"] = dict(pos=np.round(th / 1000, 6).tolist(), quat=assemble.quat(Rh))
            il = rig.IDX["lowerarm"]; o["elbow_in_rifle"] = np.round(v(H[il]) / 1000, 4).tolist(); o["wrist_bend_deg"] = round(float(np.degrees(np.arccos(np.clip(R[ih][:, 0] @ R[il][:, 0], -1, 1)))), 1); o["contact_mm"] = dict(deepest=r["deepest"], verts_deeper_1mm=r["over1mm"], touch=r["touch"])
        out[n] = o
    json.dump(dict(units="metres, file space (right handed, +X muzzle, +Y left, +Z up), quaternions w x y z", rule="bone local rotation = local_quat = rest_local * delta_quat; +Y rotation curls", poses=out), open(assemble.SA + "poses.json", "w"), indent=1); print("poses.json", list(out))


def style_elbow(raw):
    """Style/09: the forearm leaves the picture at the lower right, a little towards the camera"""
    import pose; c = pose.CAMS["09"]; M = Ro.from_rotvec(c[1:4]).as_matrix(); d = np.array([.80, .56, -.22]); return np.array(raw["r_knob_style09"]["t"]) + 268 * (M.T @ (d / np.linalg.norm(d)))


def posed(names):
    import skin; raw = json.load(open(RAW)); parts = [np.load(f"Work/hands/part_{k}.npz") for k in ("glove", "sleeve")]; f = "Work/hands/correctives.npz"; import os; cor = np.load(f) if os.path.exists(f) else None
    for n in names:
        R, H = full(n, raw, style_elbow(raw) if n == "r_knob_style09" else None); left = raw[n]["side"] == "l"; P, N, T, UV, M, o = [], [], [], [], [], 0
        for k, p in enumerate(parts):
            q = p["P"].copy()
            if k == 0 and cor is not None:
                for c in cor.files: q += cor[c][p["src"]] * weight(c, raw[n]["q"])
            a, b = skin.lbs(q, p["W"], (R, H), p["N"]); P.append(a); N.append(b); T.append(p["T"] + o); UV.append(p["UV"]); M.append(np.full(len(p["T"]), k)); o += len(a)
        P, N, T = np.concatenate(P) / 1000, np.concatenate(N), np.concatenate(T)
        if left: P, N, T = P * [1, -1, 1], N * [1, -1, 1], T[:, ::-1]
        np.savez(f"Work/hands/posed_{n}.npz", P=P.astype(np.float32), N=N.astype(np.float32), T=T.astype(np.int32), UV=np.concatenate(UV), MAT=np.concatenate(M)); print("posed", n)


def weight(c, q):
    """corrective name -> weight from the joint angles (the same rule is in Docs/HANDS.md)"""
    k = c.replace("fix_", "")
    if k == "thumb": return float(np.clip(q["t_3"] / 70, 0, 1))
    return float(np.clip(q[k + "_2"] / 92, 0, 1))


if __name__ == "__main__": write() if sys.argv[1] == "write" else posed(sys.argv[2].split(","))
