"""Finds the camera of a reference picture from points of the rifle: camera position, rotation, field of view in rifle space.
The remaining errors show where the proportions of the model differ from the picture."""
import numpy as np

B = 5.6
S08 = [("muzzle", (84, 0, B), (1571, 167)), ("sight top", (82.2, 0, B + 2.45), (1551, 143)), ("knob", (7.45, 4.05, 2.25), (772, 474)), ("scope rear", (2, 0, 10.15), (627, 342)),
       ("scope front", (32.5, 0, 10.15), (1082, 240)), ("turret top", (17.8, 0, 13.5), (861, 221)), ("grip cap", (-3.1, 0, -6.75), (563, 684)), ("heel", (-25.6, 0, 3.55), (97, 628)),
       ("toe", (-25.6, 0, -9.3), (172, 886)), ("shroud end", (1.4, 0, B - 0.75), (628, 461)), ("guard bottom", (9.2, 0, -3.15), (775, 597)), ("fore tip", (50.8, 1.5, 3.7), (1327, 277)),
       ("ring joint", (26.3, 1.2, B + 1.0), (1045, 325)), ("nut rear", (12.6, 2.0, B + 1.98), (838, 352)), ("nut front", (23.0, 2.0, B + 1.98), (980, 313)), ("comb nose", (-6.5, 0, 4.35), (497, 512))]
S09 = [("knob", (7.45, 4.05, 2.25), (864, 497)), ("scope rear", (2, 0, 10.15), (618, 320)), ("turret top", (17.8, 0, 13.5), (988, 108)), ("scope front", (32.5, 0, 10.15), (1330, 160)),
       ("nut rear", (12.6, 2.0, B + 1.98), (967, 317)), ("nut front", (23.0, 2.0, B + 1.98), (1182, 261)), ("shroud end", (1.4, 0, B - 0.75), (612, 498)), ("grip cap", (-3.1, 0, -6.75), (497, 866)),
       ("comb nose", (-6.5, 0, 4.35), (395, 580)), ("guard bottom", (9.2, 0, -3.15), (840, 722)), ("fore tip", (50.8, 1.5, 3.7), (1655, 235))]
S01 = [("muzzle", (84, 0, B), (893, 562)), ("sight top", (82.2, 0, B + 2.45), (905, 548)), ("scope rear", (2, 0, 10.15), (1507, 618)), ("scope front", (32.5, 0, 10.15), (1135, 572)),
       ("turret top", (17.8, 0, 13.5), (1256, 515)), ("shroud end", (1.4, 0, B - 0.75), (1585, 822)), ("fore tip", (51, 0, 4.0), (985, 622)), ("nut front L", (23, -2.0, B + 1.98), (1181, 634)),
       ("nut rear L", (12.6, -2.0, B + 1.98), (1282, 662))]


def rot(pitch, yaw, roll):
    p, y, r = np.radians([pitch, yaw, roll])
    sp, cp, sy, cy, sr, cr = np.sin(p), np.cos(p), np.sin(y), np.cos(y), np.sin(r), np.cos(r)
    return np.array([[cp * cy, cp * sy, sp], [sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp], [-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp]])


def rotator(M):
    X, Y, Z = M
    p, y = np.degrees(np.arctan2(X[2], np.hypot(X[0], X[1]))), np.degrees(np.arctan2(X[1], X[0]))
    s = rot(p, y, 0)[1]
    return p, y, np.degrees(np.arctan2(Z @ s, Y @ s))


def project(c, P, W=1672, H=941):
    M = rot(*c[3:6])
    q = (np.asarray(P, float) - c[:3]) @ M.T
    f = W / 2 / np.tan(np.radians(c[6]) / 2)
    return np.stack([W / 2 + f * q[..., 1] / q[..., 0], H / 2 - f * q[..., 2] / q[..., 0]], -1)


def fit(pts, start, fov=None):
    from scipy.optimize import least_squares
    P, U = np.array([p[1] for p in pts], float), np.array([p[2] for p in pts], float)
    pr = (lambda c: [(c[6] - fov[0]) / fov[1]]) if fov else (lambda c: [0])
    r = least_squares(lambda c: np.concatenate([((project(c, P) - U) / 6).ravel(), pr(c)]), start, loss="soft_l1")
    return r.x, project(r.x, P) - U


if __name__ == "__main__":
    for n, S, st, fov in (("S08", S08, [-30, 60, 45, -30, -70, 0, 45], (45, 8)), ("S09", S09, [-20, 45, 30, -25, -55, 0, 45], (45, 8)), ("S01", S01, [-25, -12, 20, -10, 10, 0, 62], (62, 6))):
        best = min((fit(S, np.array(st) + np.random.default_rng(k).normal(size=7) * [15, 15, 10, 8, 15, 3, 3], fov) for k in range(12)), key=lambda t: np.abs(t[1]).sum())
        print(n, "cam", best[0].round(2).tolist())
        for s, e in zip(S, best[1]):
            print(f"   {s[0]:14s} {e[0]:7.1f} {e[1]:7.1f}")
