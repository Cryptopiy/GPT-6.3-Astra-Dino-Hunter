"""Right hand of Style/09 solved freely: finger angles, place and turn of the hand so that index finger and thumb hold the ball of the closed bolt, the joints lie where the picture has them and nothing goes into the rifle.
-> Work/fp/still_hand.png (picture beside preview), with "write" Content/Data/fp/still.json. Replaces still_hand.py (which only turned the pinch of the clip)."""
import sys, json; sys.path[:0] = ["Scripts/fp", "Tools"]
import numpy as np, cv2, preview
from grasp import *
F = [1, -1, 1]                                                            # file mm <-> rifle space of Unreal cm
cam = json.load(open("Work/fp/still_cam.json"))["09"]; M = np.array(cam["R"]); T = np.array(cam["t"]); foc = 836 / np.tan(np.radians(cam["fov"] / 2))
def px(x): q = (np.atleast_2d(x) * F / 10) @ M.T + T; return np.c_[q[:, 1] / q[:, 0], -q[:, 2] / q[:, 0]] * foc + [836, 470.5]
view = lambda f, r, u_: u((M.T @ np.array([f, r, u_], float)) * F)          # direction given as away, right, up in the picture -> file space
KN0 = KNOB; print("ball at", px(KN0).round(), "distance", ((KN0 * F / 10) @ M.T + T)[0].round(1))
WANT = dict(hand=(1375, 610, 1.), index_01=(1180, 425, 1.2), index_02=(1010, 400, 1.2), index_03=(925, 415, .8), thumb_02=(1085, 610, 1.), thumb_03=(960, 585, 1.), middle_01=(1255, 420, .5), middle_02=(1090, 470, .3))
NM = list(LIM); LO = np.array([LIM[k][0] for k in NM], float); HI = np.array([LIM[k][1] for k in NM], float)
NAT = dict(index_a=0, index_1=38, index_2=38, index_3=16, middle_a=0, middle_1=52, middle_2=62, middle_3=30, ring_a=0, ring_1=58, ring_2=66, ring_3=32, pinky_a=0, pinky_1=60, pinky_2=62, pinky_3=30, ring_m=3, pinky_m=6, t_z=-10, t_y=8, t_x=-10, t_2=12, t_3=18)
q0 = np.array([NAT.get(k, 0) for k in NM], float); JI = [rig.NAMES.index(k) for k in WANT]; JW = np.array([v[:2] for v in WANT.values()]); JG = np.array([v[2] for v in WANT.values()])[:, None]
B.state(0, 0); ARM = view(-.45, .75, -.5) * 268                     # the forearm goes on to the right, down and towards the eye
def run(fore, dors, dI, dT, fix=1.):
    fore = u(fore); z = u(dors - fore * (dors @ fore)); R0_ = np.stack([fore, np.cross(z, fore), z], 1); 
    base = Pose(R0_, np.zeros(3), dict(zip(NM, q0)), ARM); d = G.vertices(base, "r", np.r_[PI, PT]); P0 = KN0 - (d[:len(PI)].mean(0) + d[len(PI):].mean(0)) / 2
    def pose(x): W = P0 + x[:3] * 10; return Pose(Rot.from_rotvec(x[3:6]).as_matrix() @ R0_, W, dict(zip(NM, np.clip(q0 + x[6:] * 20, LO, HI))), W + ARM)
    def res(x, pen=1.5):
        p = pose(x); d = G.vertices(p, "r", np.r_[PI, PT]); a, b = d[:len(PI)].mean(0), d[len(PI):].mean(0); H = frames(p)[1]
        g = B.gap(G.vertices(p, "r", SUB), limit=6)[:, 0]; q = q0 + x[6:] * 20
        return np.r_[(a - KN0 - dI * 12.6) * .5, (b - KN0 - dT * 12.6) * .5, ((px(H[JI]) - JW) / 28 * JG).ravel() * fix, x[6:] * .5, np.maximum(0, q - HI) * .3, np.maximum(0, LO - q) * .3, np.sort(np.minimum(0, g + .6))[:80] * pen]
    s = least_squares(lambda x: res(x, .3), np.zeros(6 + len(NM)), diff_step=2e-3, max_nfev=25); s = least_squares(res, s.x, diff_step=2e-3, max_nfev=40); return s.cost, pose(s.x)
if __name__ == "__main__":
    out = []
    for dI, dT in ((view(.45, .35, .8), view(-.35, .1, -.9)), (view(.7, .5, .45), view(-.6, -.1, -.75)), (view(.2, .8, .6), view(-.2, -.4, -.9))):
        for f, r in ((view(.25, -1, .05), view(-.75, .1, .65)), (view(.55, -.8, 0), view(-.5, 0, .85))):
            c_, p = run(f, r, dI, dT); H = frames(p)[1]; g = B.gap(G.vertices(p, "r", G.sample), limit=9); i = g[:, 0].argmin(); out.append((c_, p))
            print(round(c_, 1), "deepest", round(float(-g[i, 0]), 2), rig.NAMES[lab[i]], "px off", dict(zip(WANT, np.linalg.norm(px(H[JI]) - JW, axis=1).round().astype(int).tolist())), "pads", [round(float(g[lab == ip(n), 0].min()), 1) for n in ("index_03", "thumb_03")], flush=True)
    out.sort(key=lambda o: o[0]); kit = preview.Kit(); ref = cv2.imread("Style/09.png"); ims = [cv2.resize(ref, (1003, 565))[..., ::-1]]
    import pickle; pickle.dump([(c_, p.R, p.P, p.fingers) for c_, p in out], open("Work/fp/still_grasp.pkl", "wb"))
    for c_, p in out[:3]:
        key = np.array(local(p, False)); hand = [key[:3], preview.R.from_quat(key[3:-5].reshape(-1, 4)), key[-5:]]
        ims.append(kit.view((M, T), "turn", 0, fov=cam["fov"], size=(1003, 565), hand=hand, fit=(0, 0)))
        if p is out[0][1]: json.dump(dict(right=[round(float(x), 5) for x in key]), open("Work/fp/still_new.json", "w"))
    cv2.imwrite("Work/fp/still_hand.png", np.vstack([np.hstack(ims[:2]), np.hstack(ims[2:4])])[..., ::-1])
    if "write" in sys.argv: json.dump(json.load(open("Work/fp/still_new.json")), open("Content/Data/fp/still.json", "w"))
