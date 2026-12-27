"""Skeleton of the hunter's arm: rest pose, joint conventions, forward kinematics (torch, batched), helper bones, arm IK.

Space: Unreal axes, centimetres. Rest pose: the hand joint is the origin, X = fingers, Z = back of the hand, Y completes the frame.
Bone frames: X toward the child, Z dorsal, Y = Z x X. A positive turn about Y closes a finger, on both hands.
The left arm is the mirror image of the right one (y -> -y), its frames are rebuilt by the same rule.
"""
from pathlib import Path

import numpy as np
import torch  # noqa

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "Assets/build/hands"
SCALE = 1.05          # adult hunter: hand length 19.5 cm without the glove
DEV = "cpu"           # the shared graphics card is slower for these small batches and its memory is needed by others
FINGERS = ("index", "middle", "ring", "pinky")


def names():
    """(name without side, source joint in the engine's template, parent)."""
    b = [("root", None, None), ("upperarm", "upperarm", "root"), ("upperarm_twist_01", "upperarm_twist_01", "upperarm"), ("upperarm_twist_02", "upperarm_twist_02", "upperarm"),
         ("lowerarm", "lowerarm", "upperarm"), ("lowerarm_twist_02", "lowerarm_twist_02", "lowerarm"), ("lowerarm_twist_01", "lowerarm_twist_01", "lowerarm"),
         ("hand", "hand", "lowerarm")]
    for f in FINGERS:
        b += [(f"{f}_metacarpal", f"{f}_metacarpal", "hand"), (f"{f}_01", f"{f}_01", f"{f}_metacarpal"), (f"{f}_02", f"{f}_02", f"{f}_01"), (f"{f}_03", f"{f}_03", f"{f}_02")]
    b += [("thumb_01", "thumb_01", "hand"), ("thumb_02", "thumb_02", "thumb_01"), ("thumb_03", "thumb_03", "thumb_02")]
    out = {("index", 1): "mcp", ("index", 2): "pip", ("index", 3): "dip"}
    for f in FINGERS:
        for k, (o, i) in {1: (f"{f}_01_mcp", f"{f}_01_palm"), 2: (f"{f}_02_pip", f"{f}_02_in"), 3: (f"{f}_02_dip", f"{f}_03_in")}.items():
            b += [(f"{f}_0{k}_half", f"{f}_0{k}_half", f"{f}_0{k}"), (f"{f}_0{k}_out", o, f"{f}_0{k}_half"), (f"{f}_0{k}_in", i, f"{f}_0{k}_half")]
    for k, (o, i) in {2: ("thumb_02_mcp", "thumb_02_in"), 3: ("thumb_03_pip", "thumb_03_in")}.items():
        b += [(f"thumb_0{k}_half", f"thumb_0{k}_half", f"thumb_0{k}"), (f"thumb_0{k}_out", o, f"thumb_0{k}_half"), (f"thumb_0{k}_in", i, f"thumb_0{k}_half")]
    return b


BONES = names()
NAME = [b[0] for b in BONES]
IDX = {n: i for i, n in enumerate(NAME)}
PARENT = np.array([-1 if b[2] is None else IDX[b[2]] for b in BONES])


def conv(p):
    """Template file (Y up, right-handed) -> Unreal axes."""
    p = np.asarray(p, float)
    return np.stack([p[..., 2], -p[..., 0], p[..., 1]], -1)


def _euler(e):
    (cx, cy, cz), (sx, sy, sz) = np.cos(e), np.sin(e)
    X = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Z @ Y @ X


def template():
    d = dict(np.load(BUILD / "body.npz"))
    J = [str(x) for x in d["joints"]]
    par, jt, jr = d["parent"], d["jt"].astype(float), np.radians(d["jr"].astype(float))
    G = np.zeros((len(J), 4, 4))
    for i in range(len(J)):
        L = np.eye(4)
        L[:3, :3], L[:3, 3] = _euler(jr[i]), jt[i]
        G[i] = L if par[i] == i else G[par[i]] @ L
    return d, J, par, G


class Rig:
    """side 'r' or 'l'. G0: rest matrices (n,4,4)."""

    def __init__(self, side="r"):
        self.side, self.sgn = side, (1.0 if side == "r" else -1.0)
        d, J, par, G = template()
        n = len(BONES)
        G0 = np.tile(np.eye(4), (n, 1, 1))
        for i, (nm, src, _) in enumerate(BONES):
            if src is None:
                continue
            M = G[J.index(src + "_r")]
            use = M
            if "_out" in nm or "_in" in nm:                    # frame of the joint, only the place is taken from the template
                use = G[J.index(nm[:nm.rindex("_")] + "_r")]
            x, z = -conv(use[:3, 0]), conv(use[:3, 1])
            G0[i, :3, :3] = np.stack([x, np.cross(z, x), z], 1)
            G0[i, :3, 3] = conv(M[:3, 3]) * SCALE
        A = np.linalg.inv(G0[IDX["hand"]])
        G0 = A @ G0
        G0[0] = np.eye(4)
        self.A = A
        self.src_index = {b[1] + "_r": i for i, b in enumerate(BONES) if b[1]}
        if side == "l":
            G0 = self.mirror(G0)
        self.G0 = G0
        self.L0 = np.stack([G0[i] if PARENT[i] < 0 else np.linalg.inv(G0[PARENT[i]]) @ G0[i] for i in range(n)])
        # rest angles of the hinge joints, so that poses can be written as absolute angles
        self.rest = {}
        for f in (*FINGERS, "thumb"):
            for k in (1, 2, 3):
                x = self.L0[IDX[f"{f}_0{k}"]][:3, 0]
                self.rest[f, k] = np.degrees(np.arctan2(-x[2], x[0]))
        self.tL0 = torch.tensor(self.L0, dtype=torch.float32, device=DEV)
        self.tInv = torch.tensor(np.linalg.inv(G0), dtype=torch.float32, device=DEV)
        self.len_upper = np.linalg.norm(G0[IDX["lowerarm"], :3, 3] - G0[IDX["upperarm"], :3, 3])
        self.len_lower = np.linalg.norm(G0[IDX["hand"], :3, 3] - G0[IDX["lowerarm"], :3, 3])

    @staticmethod
    def mirror(G):
        H = G.copy()
        m = np.array([1, -1, 1.0])
        H[:, :3, 3] *= m
        x, z = G[:, :3, 0] * m, G[:, :3, 2] * m
        H[:, :3, :3] = np.stack([x, np.cross(z, x), z], 2)
        return H

    # ---------------------------------------------------------------- mesh of the bare arm
    def skin(self):
        """Arm of the template in rest pose: P (n,3), quads, uv per corner, W (n, bones) dense."""
        d, J, par, G = template()
        P = conv(d["P"].astype(float)) * SCALE
        P = P @ self.A[:3, :3].T + self.A[:3, 3]
        # every joint of the template goes to the closest kept ancestor
        to = np.full(len(J), -1)
        for i in range(len(J)):
            k = i
            while J[k] not in self.src_index and par[k] != k:
                k = par[k]
            to[i] = self.src_index.get(J[k], -1)
        W = np.zeros((len(P), len(BONES) + 1))
        for c in range(d["wi"].shape[1]):
            np.add.at(W, (np.arange(len(P)), to[d["wi"][:, c]]), d["ww"][:, c])
        q, qt = d["fp"].reshape(-1, 4), d["ft"].reshape(-1, 4)
        arm = 1 - W[:, -1]
        keep = (arm[q] > 0.35).all(1)
        q, qt = q[keep], qt[keep]
        u, inv = np.unique(q, return_inverse=True)
        W = W[u, :-1]
        W /= W.sum(1, keepdims=True)
        P, q = P[u], inv.reshape(-1, 4)
        if self.side == "l":
            P = P * [1, -1, 1]
        else:                                                  # numeric normal cross(b-a, c-a) points outward on both sides
            q, qt = q[:, ::-1], qt[:, ::-1]
        return P, q, d["uv"][qt], W


# -------------------------------------------------------------------- pose parameters
# absolute joint angles in degrees; 'a' = spread toward the thumb side, 't' = roll (positive: finger pad turns toward the thumb side)
PARAMS = []
for _f in FINGERS:
    PARAMS += [f"{_f}_mc", f"{_f}_f1", f"{_f}_a1", f"{_f}_t1", f"{_f}_f2", f"{_f}_f3"]
PARAMS += ["thumb_f1", "thumb_a1", "thumb_t1", "thumb_f2", "thumb_a2", "thumb_f3"]
PI = {p: i for i, p in enumerate(PARAMS)}
LIMIT = {}
for _f, mc in zip(FINGERS, (2, 2, 8, 16)):
    LIMIT.update({f"{_f}_mc": (0, mc), f"{_f}_f1": (-15, 88), f"{_f}_a1": (-16, 16), f"{_f}_t1": (-8, 8), f"{_f}_f2": (2, 106), f"{_f}_f3": (0, 68)})
# the thumb is given relative to the relaxed rest pose of the template: f1 = across the palm, a1 = away from the palm plane, t1 = opposition roll
LIMIT.update({"thumb_f1": (-28, 42), "thumb_a1": (-30, 34), "thumb_t1": (-25, 38), "thumb_f2": (-8, 62), "thumb_a2": (-10, 10), "thumb_f3": (-18, 78)})
LO = np.array([LIMIT[p][0] for p in PARAMS], float)
HI = np.array([LIMIT[p][1] for p in PARAMS], float)


def params(**kw):
    """Vector of joint angles; missing ones are a relaxed hand. 'f1=..' style groups: curl=(f1,f2,f3) for all, index=(f1,f2,f3[,a1])..."""
    v = dict(index_mc=0, middle_mc=0, ring_mc=2, pinky_mc=5, thumb_f1=0, thumb_a1=0, thumb_t1=0, thumb_f2=14, thumb_a2=0, thumb_f3=16)
    for i, f in enumerate(FINGERS):
        v.update({f"{f}_f1": 24 + 3 * i, f"{f}_a1": (4, 0, -3, -7)[i], f"{f}_t1": 0, f"{f}_f2": 30 + 2 * i, f"{f}_f3": 14})
    for k, x in kw.items():
        if k in FINGERS:
            for s, y in zip(("f1", "f2", "f3", "a1", "t1"), x):
                v[f"{k}_{s}"] = y
        elif k == "thumb":
            for s, y in zip(("f1", "a1", "t1", "f2", "f3"), x):
                v[f"thumb_{s}"] = y
        else:
            v[k] = x
    return np.array([v[p] for p in PARAMS], float)


def rot(axis, a):
    c, s = torch.cos(a), torch.sin(a)
    o, z = torch.ones_like(a), torch.zeros_like(a)
    r = {"x": [o, z, z, z, c, -s, z, s, c], "y": [c, z, s, z, o, z, -s, z, c], "z": [c, -s, z, s, c, z, z, z, o]}[axis]
    return torch.stack(r, -1).reshape(*a.shape, 3, 3)


def rotvec(v):
    """Exponential map, (...,3) -> (...,3,3)."""
    a = torch.sqrt((v * v).sum(-1) + 1e-12)
    k = v / a[..., None]
    K = torch.zeros(*v.shape[:-1], 3, 3, device=v.device, dtype=v.dtype)
    K[..., 0, 1], K[..., 0, 2], K[..., 1, 0], K[..., 1, 2], K[..., 2, 0], K[..., 2, 1] = -k[..., 2], k[..., 1], k[..., 2], -k[..., 0], -k[..., 1], k[..., 0]
    E = torch.eye(3, device=v.device, dtype=v.dtype)
    return E + torch.sin(a)[..., None, None] * K + (1 - torch.cos(a))[..., None, None] * (K @ K)


def rigid(R, t):
    M = torch.zeros(*R.shape[:-2], 4, 4, device=R.device, dtype=R.dtype)
    M[..., :3, :3], M[..., :3, 3], M[..., 3, 3] = R, t, 1
    return M


# helper bones: how far (cm at 90 degrees) the knuckle side moves outward and the inner fold inward/backward: (out_z, in_z, in_x)
HELP = {"1": (0.10, 0.02, -0.10), "2": (0.16, 0.06, 0.02), "3": (0.10, 0.04, 0.02)}


def fk_hand(rig, q, H):
    """q (B, params) degrees, H (B,4,4) world matrix of the hand bone -> G (B, bones, 4, 4). Arm bones are left at the hand (see arm_ik)."""
    B = q.shape[0]
    r = torch.deg2rad(q)
    g = [None] * len(BONES)
    s = -rig.sgn                                               # spread toward the thumb is -Z turn on the right hand
    get = lambda n: r[:, PI[n]]
    L = rig.tL0
    g[IDX["hand"]] = H
    flex = {}
    for f in FINGERS:
        i = IDX[f"{f}_metacarpal"]
        g[i] = H @ L[i] @ rigid(rot("y", get(f"{f}_mc")), torch.zeros(B, 3, device=q.device))
        for k in (1, 2, 3):
            i = IDX[f"{f}_0{k}"]
            a = get(f"{f}_f{k}") - np.radians(rig.rest[f, k])
            R = rot("y", a)
            if k == 1:
                R = rot("z", s * get(f"{f}_a1")) @ R @ rot("x", s * get(f"{f}_t1"))
            g[i] = g[PARENT[i]] @ L[i] @ rigid(R, torch.zeros(B, 3, device=q.device))
            flex[f, k] = a
    for k in (1, 2, 3):
        i = IDX[f"thumb_0{k}"]
        a = get(f"thumb_f{k}") - (0 if k == 1 else np.radians(rig.rest["thumb", k]))
        R = rot("y", a)
        if k == 1:
            R = rot("z", s * get("thumb_a1")) @ R @ rot("x", s * get("thumb_t1"))
        if k == 2:
            R = rot("z", s * get("thumb_a2")) @ R
        g[i] = g[PARENT[i]] @ L[i] @ rigid(R, torch.zeros(B, 3, device=q.device))
        flex["thumb", k] = a
    for (f, k), a in flex.items():
        n = f"{f}_0{k}_half"
        if n not in IDX:
            continue
        i = IDX[n]
        g[i] = g[PARENT[i]] @ rigid(rot("y", -0.5 * a), torch.zeros(B, 3, device=q.device))
        oz, iz, ix = HELP[str(k)]
        b = torch.clamp(a / (np.pi / 2), -0.3, 1.3)
        z = torch.zeros_like(b)
        o, j = IDX[f"{f}_0{k}_out"], IDX[f"{f}_0{k}_in"]
        E = torch.eye(3, device=q.device).expand(B, 3, 3)
        g[o] = g[i] @ rigid(E, torch.stack([z, z, oz * b], -1)) @ L[o]
        g[j] = g[i] @ rigid(E, torch.stack([ix * b, z, iz * b], -1)) @ L[j]
    for i in range(len(BONES)):
        if g[i] is None:
            g[i] = H @ rig.tInv[IDX["hand"]] @ torch.tensor(rig.G0[i], dtype=q.dtype, device=q.device)
    return torch.stack(g, 1)


def arm_ik(rig, G, shoulder, pole):
    """Places upper arm, forearm and twist bones for the given hand (numpy, one frame at a time is enough: B frames looped in numpy).
    shoulder (B,3) wanted place of the shoulder; it is pulled toward the hand when the arm is too short. pole (B,3): direction of the elbow."""
    G = np.array(G, float)
    a, b = rig.len_upper, rig.len_lower
    hr = rig.G0[IDX["hand"]][:3, :3]
    for k in range(len(G)):
        H = G[k, IDX["hand"]]
        w, S, p = H[:3, 3], np.array(shoulder[k], float), np.array(pole[k], float)
        d = w - S
        L = np.linalg.norm(d)
        mx = (a + b) * 0.985
        if L > mx:                                            # soft pull of the shoulder
            S = w - d / L * mx
            d, L = w - S, mx
        e = d / L
        p = p - e * (p @ e)
        p /= np.linalg.norm(p)
        ca = np.clip((a * a + L * L - b * b) / (2 * a * L), -1, 1)
        E = S + e * a * ca + p * a * np.sqrt(1 - ca * ca)
        xu, xl = (E - S) / a, (w - E) / b
        # Z of the arm bones = side toward which the elbow bends (inner side of the elbow)
        def frame(x, z):
            z = z - x * (x @ z)
            z /= np.linalg.norm(z)
            return np.stack([x, np.cross(z, x), z], 1)
        n = -p
        Ru, Rl = frame(xu, n), frame(xl, n)
        # roll of the hand against the forearm, measured from the rest pose
        R0 = rig.G0[IDX["lowerarm"]][:3, :3].T @ hr
        Hz = H[:3, :3] @ R0.T                                  # orientation the forearm would have if nothing was twisted
        zt = Rl.T @ Hz[:, 2]
        tw = np.arctan2(-zt[1], zt[2])
        def put(n, R, t):
            M = np.eye(4)
            M[:3, :3], M[:3, 3] = R, t
            G[k, IDX[n]] = M
        put("upperarm", Ru, S)
        put("lowerarm", Rl, E)
        for nm, f in (("lowerarm_twist_02", 0.33), ("lowerarm_twist_01", 0.72)):
            c, s = np.cos(tw * f), np.sin(tw * f)
            X = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
            t = np.linalg.norm(rig.G0[IDX[nm]][:3, 3] - rig.G0[IDX["lowerarm"]][:3, 3])
            put(nm, Rl @ X, E + xl * t)
        for nm in ("upperarm_twist_01", "upperarm_twist_02"):
            t = np.linalg.norm(rig.G0[IDX[nm]][:3, 3] - rig.G0[IDX["upperarm"]][:3, 3])
            put(nm, Ru, S + xu * t)
        G[k, 0] = np.eye(4)
    return G


def lbs(rig, G, P, W):
    """G (B,bones,4,4) torch, P (n,3), W (n,bones) torch -> (B,n,3)."""
    M = G @ rig.tInv
    X = torch.einsum("bkij,nk->bnij", M[:, :, :3, :], W)
    return torch.einsum("bnij,nj->bni", X, torch.cat([P, torch.ones_like(P[:, :1])], 1))


if __name__ == "__main__":
    for s in "rl":
        r = Rig(s)
        P, q, uv, W = r.skin()
        print(s, len(BONES), "bones", P.shape, q.shape, "upper", round(r.len_upper, 2), "lower", round(r.len_lower, 2), P.min(0).round(1), P.max(0).round(1))
        print({k: round(float(v), 1) for k, v in r.rest.items()})
        for n in ("upperarm", "lowerarm", "hand", "index_01", "index_03", "thumb_01", "thumb_03"):
            print("  ", n, r.G0[IDX[n]][:3].round(2).tolist())
