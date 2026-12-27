"""First person poses solved from points clicked in the Astra pictures (References/rifle/fp_*). Prints FPose numbers for the hip field of view."""
import sys; sys.path[:0] = ["Scripts/fp"]
import numpy as np, json
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R
from preview import mat
rig = json.load(open("Source_Assets/rifle/rifle_rig.json"))["bones"]; ue = lambda n: np.array(rig[n]["pos"]) * [100, -100, 100]
def knob(l, t): q = R.from_rotvec([np.radians(66 * l), 0, 0]); return ue("shroud") + q.apply(ue("knob") - ue("shroud")) - [10.8 * t, 0, 0]
A = dict(muzzle=[81, 0, 4.5], sight=[80.4, 0, 6.6], oc=[-.3, 0, 8.78], top=[-.4, 0, 10.9], bot=[-.4, 0, 6.66], tur=[16.7, 0, 11.95], tang=[-2, 0, 3.2])
REF = dict(
 bolt=(dict(muzzle=(322, 362), sight=(334, 341), oc=(938, 435), top=(925, 340), bot=(935, 528), tur=(655, 304), knob=(1042, 540)), knob(1, 0)),
 case=(dict(muzzle=(778, 568), sight=(787, 549), oc=(1148, 595), top=(1140, 518), bot=(1148, 672), tur=(990, 505), knob=(1345, 678)), knob(1, 1)),
 raise_=(dict(muzzle=(815, 362), sight=(819, 351), oc=(1205, 543), top=(1185, 363), bot=(1205, 697), tur=(980, 330)), knob(0, 0)))
def solve(name, fov):
    pts, kn = REF[name]; f = 836 / np.tan(np.radians(fov / 2)); X = np.array([kn if k == "knob" else A[k] for k in pts]); Y = np.array(list(pts.values())) - [836, 470.5]
    def e(v): r, x = mat(v); p = X @ r.T + x; return (np.c_[p[:, 1], -p[:, 2]] * f / np.maximum(p[:, :1], 3) - Y).ravel()
    s = min((least_squares(e, [d, 5, 0, 5, y, -5], loss="soft_l1", f_scale=15) for d in (25, 40) for y in (-10, -35)), key=lambda s: s.cost); return s.x, e(s.x).reshape(-1, 2)
if __name__ == "__main__":
    for n in REF:
        for fov in (60, 66, 75): v, r = solve(n, fov); print(n, fov, v.round(2).tolist(), "px error", np.abs(r).max(1).round(0).tolist())
