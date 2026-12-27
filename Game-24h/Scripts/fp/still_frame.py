"""The layout of the still life in its own frame (from the camera of Style/08): Work/fp/still_frame.json, Work/fp/still_rifle.npz (collider)."""
import sys, json; sys.path[:0] = ["Scripts/fp", "Tools"]
import numpy as np, dmesh
from scipy.spatial.transform import Rotation as R
TABLE_VIEW = 18.          # degrees between the view and the table top
d = json.load(open("Work/fp/still_cam.json")); a = np.radians(-TABLE_VIEW); L = np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])
M8, t8 = np.array(d["08"]["R"]), np.array(d["08"]["t"]); W = L @ M8; o = L @ t8                      # rifle -> table axes, eye at 0
m = dmesh.load("Source_Assets/rifle/rifle.dmesh"); P = m["P"] * [100, -100, 100]; z0 = (P @ W.T)[:, 2].min() + o[2]
O = np.array([o[0], o[1], z0]); rp = o - O                                                              # still frame: x forward, y right, z up, cm
def cam(M, t): Rc = W @ M.T; return Rc, rp - Rc @ t                                                    # camera axes and eye in the still frame
if __name__ == "__main__":
    out = dict(rifle=dict(pos=rp.tolist(), quat=R.from_matrix(W).as_quat().tolist()), cams={})
    for n in d: Rc, e = cam(np.array(d[n]["R"]), np.array(d[n]["t"])); out["cams"][n] = dict(pos=e.tolist(), quat=R.from_matrix(Rc).as_quat().tolist(), fov=d[n]["fov"]); print(n, "eye", e.round(1), "looks", Rc[:, 0].round(3), "up", Rc[:, 2].round(3))
    ax = W[:2, 0] / np.linalg.norm(W[:2, 0]); out["axis"] = ax.tolist()
    # along the barrel (0 = receiver ring), away from the player: + ; metres
    out["bumps"] = [[.30, .03, .28, .09, .085, 0], [.02, .07, .20, .10, .066, 8], [.22, .21, .33, .12, .145, 3], [.43, .24, .16, .10, .150, -20], [.02, .22, .15, .10, .120, 15]]
    out["sheet"] = [-.20, .60, -.085, .39]; out["excess"] = [1.42, 1.52]
    # hem panel that comes out under the grip, then the pocket flap on it: along, away, length, width, turn, bend
    out["flaps"] = [[-.10, -.115, .30, .36, -24, .30], [.085, -.120, .30, .150, -7, .8]]
    out["gloves"] = [dict(mesh="glove_a", pos=[14, 35.0, 6.4], rot=[-14, -149, 3], flip=1), dict(mesh="glove_b", pos=[19, 43.5, 1.0], rot=[-1, -160, 0], flip=-1)]
    json.dump(out, open("Work/fp/still_frame.json", "w"), indent=1)
    # collider: loops round the stock and the scope, metres, right handed (y left)
    def tube(mask, xs, grow=0.):
        V, T = [], []; n = 16; th = np.linspace(0, 2 * np.pi, n, endpoint=False)
        for x in xs:
            q = P[mask & (np.abs(P[:, 0] - x) < 1.6)]; lo, hi = q.min(0), q.max(0); c = (lo + hi) / 2; h = (hi - lo) / 2 + grow
            for t in th: k = (np.abs(np.cos(t)) ** .55 * np.sign(np.cos(t)), np.abs(np.sin(t)) ** .55 * np.sign(np.sin(t))); V.append([x, c[1] + h[1] * k[0], c[2] + h[2] * k[1]])
        k = len(xs)
        for i in range(k - 1):
            for j in range(n): a_, b_ = i * n + j, i * n + (j + 1) % n; T += [(a_, a_ + n, b_ + n), (a_, b_ + n, b_)]
        for i in (0, (k - 1) * n):
            for j in range(1, n - 1): T.append((i, i + j, i + j + 1) if i else (i, i + j + 1, i + j))
        return np.array(V), np.array(T)
    mat = np.zeros(len(P), int); 
    for i, n in enumerate(m["materials"]): mat[np.unique(m["T"][m["MAT"] == i])] = i
    wood = mat == m["materials"].index("M_Rifle_Wood"); sc = (mat == m["materials"].index("M_Rifle_Scope")) & (P[:, 0] > -1) & (P[:, 0] < 33) & (P[:, 2] > 5.8); me = (mat == m["materials"].index("M_Rifle_Metal")); pad = P[:, 0] < -27
    parts = [tube(wood | pad, np.r_[-29.5, np.arange(-27, 50, 3.), 51]), tube(me & (np.abs(P[:, 1]) < 2), np.arange(50, 81, 5.)), tube(sc, np.arange(0, 33, 3.))]
    V = np.concatenate([p[0] for p in parts]); off = np.cumsum([0] + [len(p[0]) for p in parts]); T = np.concatenate([p[1] + k for p, k in zip(parts, off)]); V = V @ W.T + rp
    np.savez("Work/fp/still_rifle.npz", P=(V * [.01, -.01, .01]).astype(np.float32), T=T); print("collider", V.min(0).round(1), V.max(0).round(1), len(T)); print("barrel axis", ax.round(3))
