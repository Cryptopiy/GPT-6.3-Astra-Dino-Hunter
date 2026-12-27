"""Right hand of Style/09: the pinch of the closed bolt turned about the ball until it looks like the picture, nothing inside the rifle. -> Work/fp/still_hand.png, Content/Data/fp/still.json (key of the right arm in rifle space)."""
import sys, json, os; sys.path[:0] = ["Scripts/fp", "Tools"]
import numpy as np, cv2
from scipy.optimize import least_squares, differential_evolution
from scipy.spatial.transform import Rotation as R
from preview import Kit
from solve_ref import knob
import contact as c
K = Kit(); B = c.Rifle(); B.state(0, 0, 0, None)
cam = json.load(open("Work/fp/still_cam.json"))["09"]; M = np.array(cam["R"]); t = np.array(cam["t"]); f = 836 / np.tan(np.radians(cam["fov"] / 2))
pr = lambda X: (lambda q: np.c_[q[:, 1] / q[:, 0], -q[:, 2] / q[:, 0]] * f + [836, 470.5])(np.atleast_2d(X) @ M.T + t)
KN = knob(0, 0); P0, Q0, mo = K.key("turn", 0); Q0 = [Q0[i] for i in range(23)]
Up = Q0[0]; Lo = Up * Q0[1]; Ha = Lo * Q0[3]; Wr = P0 + Up.apply([29.2, 0, 0]) + Lo.apply([26.8, 0, 0])
j = {n: K.nm.index(n + "_r") for n in ("hand", "index_01", "index_02", "middle_01", "pinky_01", "thumb_02")}
GI = np.unique(K.arms["T"][K.arms["MAT"] == 0]); GI = GI[K.arms["P"][GI, 1] > 0]; GS = GI[::9]
data = json.load(open("Source_Assets/hands/poses.json"))
def make(v):
    """v: turn of the hand about the ball (3), extra curl middle, ring, pinky (deg), slide of the pinch on the ball is not needed"""
    q = R.from_rotvec(v[:3]); H = q * Ha; W = q.apply(Wr - KN) + KN
    # forearm goes on where the sleeve of the picture goes: down right in the view
    e = np.array(EL); fo = W - e; fo /= np.linalg.norm(fo)
    ha = H.apply([1, 0, 0]); a = np.degrees(np.arccos(np.clip(fo @ ha, -1, 1)))
    ax = np.cross(fo, ha); n = np.linalg.norm(ax); L = R.from_rotvec(ax / max(n, 1e-9) * -np.radians(a)) * H   # twist follows the hand
    E = W - L.apply([26.8, 0, 0]); u = L.apply([1, 0, 0]); d = u * .8 + M.T @ np.array([-.3, -.1, .5]); d /= np.linalg.norm(d); up0 = L; ax = np.cross(u, d); n = np.linalg.norm(ax); U = R.from_rotvec(ax / max(n, 1e-9) * np.arctan2(n, u @ d)) * L
    Q = list(Q0); Q[0] = U; Q[1] = U.inv() * L; Q[2] = R.identity(); Q[3] = L.inv() * H
    for k, i in (("middle", 0), ("ring", 1), ("pinky", 2)):
        for s, g in (("_01", 1.), ("_02", .8), ("_03", .5)): b = NB.index(k + s); Q[b] = Q[b] * R.from_euler("y", CS * v[3 + i] * g, degrees=True)
    if len(v) > 6:
        for b, x in (("index_01", v[6]), ("index_02", v[7]), ("index_03", v[8])): i = NB.index(b); Q[i] = Q[i] * R.from_euler("y", CS * x, degrees=True)
        i = NB.index("index_01"); Q[i] = Q[i] * R.from_euler("z", v[9], degrees=True)
    return [E - U.apply([29.2, 0, 0]), R.concatenate(Q), mo], a
NB = K.data["bones"]; CS = 1.; PW = float(os.environ.get("PW", 2.2))
L0 = K.key("support", 0)
def joints(key):
    P, Q, _ = key; n = len(K.nm); A = {}; X = {}
    A["root"] = R.identity(); 
    for i, b in enumerate(NB):
        k = K.nm.index(b + "_r"); p = K.par[k]; pn = K.nm[p]
        if i == 0: A[b + "_r"] = Q[0]; X[b + "_r"] = np.array(P); continue
        A[b + "_r"] = A[pn] * Q[i]; X[b + "_r"] = X[pn] + A[pn].apply(K.R0[p].inv().apply(K.H0[k] - K.H0[p]))
    return X
WANT = dict(hand=(1385, 640), middle_01=(1250, 430), index_01=(1180, 415), index_02=(1005, 390), pinky_01=(1330, 520), thumb_02=(1010, 595)); WG = dict(hand=1, middle_01=.7, index_01=1, index_02=1, pinky_01=.3, thumb_02=1)
EL = KN + M.T @ np.array([-24., 30, -17])        # elbow wish in rifle space: to the player, right, down
def cost(v, full=False):
    key, wrist = make(v); X = joints(key); e = [np.linalg.norm(pr(X[n + "_r"])[0] - WANT[n]) / 60 * WG[n] for n in WANT]
    V = K_skin(key); g = B.gap(np.float32(V * [10, -10, 10]), limit=9)[:, 0]; pen = np.clip(-g - 1.2, 0, None)
    s = sum(x * x for x in e) + PW * np.sort(pen)[-30:].mean() ** 2 + (max(0, wrist - 38) / 8) ** 2 + (np.abs(v[3:]) / 45).sum() * .1 + (0 if len(v) < 7 else (np.linalg.norm(X['index_03_r'] - TIP) / 1.2) ** 2 * 2)
    return (s, e, float(-g.min()), wrist) if full else s
def K_skin(key):
    global WS
    P, N = K.skin(key, L0); return P[GS]
TIP = KN + np.array([1.9, .5, 1.6])      # end joint of the index finger: before and above the ball, on the lever
if __name__ == "__main__":
    for s in (1.,):
        CS = s
    c0 = [.053, -.102, -.97, 39, 28, 15.]; B0 = [(x - .45, x + .45) for x in c0[:3]] + [(0, 48)] * 3 + [(-45, 35), (-45, 30), (-35, 30), (-18, 18)]
    res = differential_evolution(cost, B0 if os.environ.get('NEAR') else [(-3.1, 3.1)] * 3 + [(-10, 40)] * 3, maxiter=int(os.environ.get("IT", 28)), popsize=7, seed=3, polish=False); v = res.x; print(v.round(3), cost(v, True))
    key = make(v)[0]; img = K.view((M, t), "turn", 0, fov=cam["fov"], size=(1672, 941), hand=key); ref = cv2.imread("Style/09.png"); cv2.imwrite("Work/fp/still_hand.png", cv2.resize(np.hstack([ref, img[..., ::-1]]), None, fx=.6, fy=.6, interpolation=cv2.INTER_AREA))
    json.dump(dict(right=[round(float(x), 5) for x in np.r_[key[0], key[1].as_quat().ravel(), mo]]), open("Content/Data/fp/still.json", "w"))
