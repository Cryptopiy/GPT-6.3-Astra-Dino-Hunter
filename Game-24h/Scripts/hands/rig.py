"""Skeleton of the hunter's arms. Everything in millimetres in the frame of the RIGHT hand:
origin = wrist joint, +X to the finger tips, +Y to the thumb, +Z out of the back of the hand.
Bone frames: +X along the bone to the tip, +Z out of the back, so a POSITIVE rotation about +Y curls.
The left arm is the mirror image (y -> -y) with the same bone axis rule."""
import numpy as np

D = np.pi / 180
# length PP, MP, DP(to the tip) ; joint position ; spread (yaw) ; rest flexion MCP, PIP, DIP ; radii base, PIP, DIP, tip ; roll
FINGERS = {
    "index":  dict(L=(45, 26.5, 25), mcp=(91, 28.5, 1.0), yaw=8.0,  flex=(7, 13, 8), r=(12.3, 11.8, 11.1, 10.1), roll=4),
    "middle": dict(L=(50, 30.5, 26), mcp=(94, 5.0, 3.0),  yaw=0.5,  flex=(7, 13, 8), r=(12.5, 12.0, 11.3, 10.3), roll=0),
    "ring":   dict(L=(46, 28.5, 26), mcp=(88, -17.5, 1.5), yaw=-8.0, flex=(8, 14, 8), r=(12.0, 11.5, 10.8, 9.9), roll=-4),
    "pinky":  dict(L=(37, 21.5, 23), mcp=(79, -38, -3.0), yaw=-18.0, flex=(9, 15, 9), r=(11.0, 10.4, 9.7, 8.9), roll=-9),
}
FN = list(FINGERS)
META = {"index": (16, 12.5, 0), "middle": (15, 3.5, 2), "ring": (14, -6.5, 1), "pinky": (13, -15.5, -2)}
THUMB = dict(cmc=(20, 24, -11), dir=(0.70, 0.62, -0.34), up=(-0.25, 0.62, 0.75), L=(45, 35, 30), flex=(8, 12), r=(14.2, 13.4, 13.0, 11.3))
ELBOW, TWIST, SHOULDER = -268.0, -120.0, -560.0


def rot(axis, deg):
    a = np.asarray(axis, float); a = a / np.linalg.norm(a); t = deg * D
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K


def frame(x, up):
    x = np.asarray(x, float); x = x / np.linalg.norm(x)
    z = np.asarray(up, float); z = z - x * (z @ x); z /= np.linalg.norm(z)
    return np.stack([x, np.cross(z, x), z], 1)


def rest_right():
    """ordered list of (name, parent, R(3x3), head(3), length)"""
    B = []
    I = np.eye(3)
    B.append(("upperarm", None, I, np.array([SHOULDER, 0, 0.]), ELBOW - SHOULDER))
    B.append(("lowerarm", "upperarm", I, np.array([ELBOW, 0, 0.]), -ELBOW))
    B.append(("forearm_twist", "lowerarm", I, np.array([TWIST, 0, 0.]), -TWIST))
    B.append(("hand", "lowerarm", I, np.zeros(3), 90.0))
    t = THUMB
    R = frame(t["dir"], t["up"]); p = np.array(t["cmc"], float)
    B.append(("thumb_01", "hand", R, p, t["L"][0]))
    p = p + R[:, 0] * t["L"][0]; R = R @ rot((0, 1, 0), t["flex"][0])
    B.append(("thumb_02", "thumb_01", R, p, t["L"][1]))
    p = p + R[:, 0] * t["L"][1]; R = R @ rot((0, 1, 0), t["flex"][1])
    B.append(("thumb_03", "thumb_02", R, p, t["L"][2]))
    for n, f in FINGERS.items():
        a, b = np.array(META[n], float), np.array(f["mcp"], float)
        B.append((n + "_meta", "hand", frame(b - a, (0, 0, 1)), a, np.linalg.norm(b - a)))
        R = rot((0, 0, 1), f["yaw"]) @ rot((1, 0, 0), f["roll"]); p = b; par = n + "_meta"
        for i in range(3):
            R = R @ rot((0, 1, 0), f["flex"][i])
            B.append((f"{n}_0{i+1}", par, R, p, f["L"][i])); par = f"{n}_0{i+1}"
            p = p + R[:, 0] * f["L"][i]
    return B


BONES = rest_right()
NAMES = [b[0] for b in BONES]
IDX = {n: i for i, n in enumerate(NAMES)}
PARENT = [(-1 if b[1] is None else IDX[b[1]]) for b in BONES]
R0 = np.stack([b[2] for b in BONES]); H0 = np.stack([b[3] for b in BONES]); LEN = np.array([b[4] for b in BONES])


def fk(delta=None, root=None):
    """delta: {bone: 3x3 local rotation applied after the rest rotation (in the bone's own frame)}.
    Returns world R (n,3,3), head (n,3); the chain hangs on the rest upper arm (or root=(R,t) of the hand)."""
    delta = delta or {}
    R, H = R0.copy(), H0.copy()
    for i, p in enumerate(PARENT):
        if p < 0: continue
        Rl = R0[p].T @ R0[i]; hl = R0[p].T @ (H0[i] - H0[p])
        R[i] = R[p] @ Rl @ np.asarray(delta.get(NAMES[i], np.eye(3))); H[i] = H[p] + R[p] @ hl
    return R, H
