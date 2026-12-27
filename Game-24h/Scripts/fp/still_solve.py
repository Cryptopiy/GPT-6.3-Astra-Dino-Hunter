"""Camera of Style/08 and Style/09 solved against the real rifle: python Scripts/fp/still_solve.py -> Work/fp/still_08.png (overlay), Work/fp/still_cam.json (camera in rifle space, cm)."""
import sys, json; sys.path[:0] = ["Scripts/fp", "Tools"]
import numpy as np, cv2
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R
from preview import Kit
from solve_ref import knob
K = Kit(); r = K.rifle; mats = r["materials"]
V = lambda n: r["P"][np.unique(r["T"][r["MAT"] == mats.index(n)])]
w = V("M_Rifle_Wood"); m = V("M_Rifle_Metal"); s = V("M_Rifle_Scope")
if __name__ == "__main__":

    b = w[w[:, 0] < w[:, 0].min() + 1.2]; print("butt", b.min(0), b.max(0)); f = w[w[:, 0] > w[:, 0].max() - 1]; print("fore", f.mean(0))
    g = s[s[:, 0] > s[:, 0].max() - .6]; print("objective", g.min(0), g.max(0)); g = w[(w[:, 0] > -18) & (w[:, 0] < 0)]; i = g[:, 2].argmin(); print("grip cap", g[i])
    p = s[s[:, 0] < -27]; print("pad", p.min(0), p.max(0)); h = p[p[:, 2] > 2.2]; t = p[p[:, 2] < -8.7]; print("heel", h[h[:, 0].argmin()], "toe", t[t[:, 0].argmin()])
    o = s[(s[:, 2] > 4.8) & (s[:, 0] < 50)]; print("scope", o.min(0), o.max(0)); a = o[o[:, 0] > o[:, 0].max() - .3]; print("obj rim", a.min(0), a.max(0)); a = o[o[:, 0] < o[:, 0].min() + .3]; print("oc rim", a.min(0), a.max(0))
    PT = dict(knob=knob(0, 0), oc_l=[-.3, -2.1, 8.78], oc_r=[-.3, 2.1, 8.78], oc_t=[-.3, 0, 10.9], oc_b=[-.3, 0, 6.66], tur=[16.7, 0, 12.1], muzzle=[81, 0, 4.5], sight=[80.4, 0, 6.6], heel=h[h[:, 0].argmin()], toe=t[t[:, 0].argmin()], fore=[51.6, 0, 3.4], tang=[-2, 0, 3.2], ot=[-.8, 0, 11.1], ob=[-.8, 0, 6.45], obj_b=[32.4, 0, 6.58], obj_t=[31.3, 0, a[:, 2].max()])
    PIC = {"08": dict(knob=(772, 475), oc_l=(592, 330), oc_r=(668, 372), oc_t=(630, 287), tur=(860, 220), muzzle=(1571, 170), sight=(1537, 146), heel=(95, 628), toe=(170, 888), fore=(1326, 275), oc_b=(630, 402), obj_t=(1090, 200)),
           "09": dict(knob=(860, 494), ot=(610, 210), ob=(640, 406), tur=(990, 108), fore=(1658, 200), obj_t=(1295, 92), obj_b=(1325, 235))}
    out = {}
    for n, P in PIC.items():
        X = np.array([PT[k] for k in P], float); Y = np.array(list(P.values()), float) - [836, 470.5]; best = None
        if n == "08":
            def e(v): q = X @ R.from_rotvec(v[:3]).as_matrix().T + v[3:6]; f = 836 / np.tan(np.radians(v[6]) / 2); return (np.c_[q[:, 1], -q[:, 2]] * f / np.maximum(q[:, :1], 3) - Y).ravel()
            hi, lo = [80], [20]
        else:
            def e(v): q = X @ R.from_rotvec(v[:3]).as_matrix().T + v[3:6]; f = 836 / np.tan(np.radians(v[6]) / 2); return (np.c_[q[:, 1], -q[:, 2]] * f / np.maximum(q[:, :1], 3) - Y).ravel()
        for yaw in (30, 60): 
            for pit in (-10, -40):
                for fv in (35, 50):
                    c = R.from_euler("ZYX", [yaw, pit, 20], degrees=True).as_rotvec()
                    if n == "08": fv = 50
                    else: fv = 42
                    s_ = least_squares(e, [*c, 90, 0, 0, fv], bounds=([-9] * 3 + [5, -200, -200, fv - .5], [9] * 3 + [400, 200, 200, fv + .5]), loss="soft_l1", f_scale=10)
                    if best is None or s_.cost < best.cost: best = s_
        v = best.x; M = R.from_rotvec(v[:3]).as_matrix(); print(n, "fov %.1f" % v[6], "eye in rifle", (-M.T @ v[3:6]).round(1), "err", dict(zip(P, np.abs(e(v).reshape(-1, 2)).max(1).round(0))))
        out[n] = dict(R=M.tolist(), t=v[3:6].tolist(), fov=v[6]); img = K.view((M, v[3:6]), fov=v[6], size=(1672, 941)); ref = cv2.imread(f"Style/{n}.png")[..., ::-1]; img = np.asarray(img)[..., :3]; mix = np.concatenate([ref, (ref * .4 + img * .6).astype(np.uint8)], 1)
        cv2.imwrite(f"Work/fp/still_{n}.png", cv2.resize(mix, None, fx=.6, fy=.6, interpolation=cv2.INTER_AREA)[..., ::-1])
    json.dump(out, open("Work/fp/still_cam.json", "w"))
