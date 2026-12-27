"""Pinch of the bolt knob: thumb pad behind and below the ball, bent index finger in front and above it (References/rifle/fp_bolt_lift.png).
Solves r_knob against the triangles of ball, lever, shroud and stock for the closed, lifting, lifted and drawn bolt, writes Scripts/fp/knob.json (read by perform.py)."""
import sys; sys.path[:0] = ["Scripts/fp"]
from perform import *
import perform, contact as c, preview
from scipy.optimize import least_squares
G, B = c.Glove(), c.Rifle(); FN = [k for k in read("r_knob").fingers]
LIM = {}
for n in ("index", "middle", "ring", "pinky"): LIM.update({n + "_a": (-12, 12), n + "_1": (-14, 80), n + "_2": (0, 98), n + "_3": (0, 62)})
LIM.update(ring_m=(0, 7), pinky_m=(0, 13), t_z=(-38, 22), t_y=(-22, 38), t_x=(-40, 25), t_2=(-8, 50), t_3=(-10, 70))
lab = G.labels[G.sample]; ip = lambda n: rig.NAMES.index(n)
def pad(bone, at, w):                                                             # middle of the pulp: under side of the last bone
    i = ip(bone); q = (G.p[G.sample] - rig.H0[i]) @ rig.R0[i]; k = np.where((lab == i) & (np.abs(q[:, 0] - at) < 6) & (q[:, 2] < -3) & (np.abs(q[:, 1]) < 5))[0]; return G.sample[k]
PI, PT = pad("index_03", 13, 5), pad("thumb_03", 15, 5); print("pads", len(PI), len(PT))
keep = np.isin(lab, [ip(n) for n in rig.NAMES if n.startswith(("index", "thumb", "middle", "hand", "ring"))]); SUB = G.sample[keep][::3]
u = lambda v: np.array(v, float) / np.linalg.norm(v)
def solve(start, dI, dT, fore, want, iters=60, wp=1.0):
    names = FN; x0 = np.zeros(6 + len(names)); lo = np.array([LIM[k][0] for k in names]); hi = np.array([LIM[k][1] for k in names]); q0 = np.array([want.get(k, start.fingers[k]) for k in names])
    def pose(x):
        return Pose(Rot.from_rotvec(x[3:6]).as_matrix() @ start.R, start.P + x[:3] * 10, dict(zip(names, np.clip(q0 + x[6:] * 20, lo, hi))), start.E)
    k0 = KNOB; states = [(0, 0), (.35, 0), (.7, 0), (1, 0), (1, .5), (1, 1)]
    def res(x):
        p = pose(x); r = [x[:3] * .02, x[3:6] * .25, x[6:] * .35, np.maximum(0, q0 + x[6:] * 20 - hi) * .2, np.maximum(0, lo - q0 - x[6:] * 20) * .2]
        d = G.vertices(p, "r", np.r_[PI, PT]); a, b = d[:len(PI)].mean(0), d[len(PI):].mean(0)
        r += [(a - (KN1 + dI * 12.1)) * .55, (b - (KN1 + dT * 12.1)) * .55, (p.R[:, 0] - fore) * 3.0]
        for l, t in states:                                                        # knob() turns the hand by 19 of the 66 degrees
            m = X(-19 * (l - 1)); K = HINGE + X(-66 * l) @ (KNOB - HINGE); sh = p.moved(K - KN1 - [108 * t, 0, 0], KN1, m); B.state(l, t); v = G.vertices(sh, "r", SUB); g = B.gap(v, limit=6)[:, 0]
            w = np.minimum(0, g + .5); s = np.sort(w)[:60]; r.append(s * wp)
        return np.concatenate([np.ravel(z) for z in r])
    s = least_squares(res, x0, diff_step=2e-3, max_nfev=iters, x_scale=1.0); p = pose(s.x); return p, s
KN1 = HINGE + X(-66) @ (KNOB - HINGE)
def pinch(want, soft=.5):
    """closed ring of thumb and index finger around a free ball in the space of the hand: both pads on it, nothing inside it. Returns pose and ball centre"""
    e = np.array([-200., -200, 0]); names = ["index_a", "index_1", "index_2", "index_3", "middle_1", "middle_2", "t_z", "t_y", "t_x", "t_2", "t_3"]; q0 = dict(read("r_knob").fingers); q0.update(want); a0 = np.array([q0[k] for k in names]); LO = np.array([LIM[k][0] for k in names]); HI = np.array([LIM[k][1] for k in names])
    def pose(x): q = dict(q0); q.update(zip(names, np.clip(x, LO, HI))); return Pose(np.eye(3), np.zeros(3), q, e)
    def res(z):
        x, C = z[:-3] * 20, z[-3:] * 10; q = pose(x); d = G.vertices(q, "r", np.r_[PI, PT]); a, b = d[:len(PI)].mean(0), d[len(PI):].mean(0); v = np.linalg.norm(G.vertices(q, "r", SUB) - C, axis=1)
        return np.r_[(np.linalg.norm(a - C) - 12.4), (np.linalg.norm(b - C) - 12.4), (u(a - C) + u(b - C)) * 5, (x - a0) * .05, np.maximum(0, x - HI) * .5, np.maximum(0, LO - x) * .5, np.sort(np.minimum(0, v - 12.3 + soft))[:60] * 1.5]
    d = G.vertices(pose(a0), "r", np.r_[PI, PT]); s = least_squares(res, np.r_[a0 / 20, (d[:len(PI)].mean(0) + d[len(PI):].mean(0)) / 20], diff_step=3e-3); x = s.x[:-3] * 20; print("ring", dict(zip(names, map(int, x.round()))), "cost", round(s.cost, 1), "ball", (s.x[-3:] * 10).round(0)); return pose(x), s.x[-3:] * 10
CURL = dict(index_a=0, index_1=46, index_2=44, index_3=20, middle_1=58, middle_2=58, middle_3=28, middle_a=0, ring_1=64, ring_2=62, ring_3=30, pinky_1=64, pinky_2=60, pinky_3=30, t_z=-6, t_y=6, t_x=-12, t_2=14, t_3=22)
def report(p, full=True):
    o = []
    for l, t in [(0, 0), (.25, 0), (.5, 0), (.75, 0), (1, 0), (1, .5), (1, 1)]:
        m = X(-19 * (l - 1)); K = HINGE + X(-66 * l) @ (KNOB - HINGE); q = p.moved(K - KN1 - [108 * t, 0, 0], KN1, m); B.state(l, t); g = B.gap(G.vertices(q, "r", G.sample), limit=9); i = g[:, 0].argmin()
        o.append((l, t, round(float(-g[i, 0]), 2), B.name(int(g[i, 4])), rig.NAMES[lab[i]], "pads", [round(float(g[lab == ip(n), 0].min()), 1) for n in ("index_03", "index_02", "thumb_03", "middle_02")]))
    return o
def pictures(kit, p, views=((1, 0), (1, 1), (0, 0))):
    ims = []
    for l, t in views:
        m = X(-19 * (l - 1)); K = HINGE + X(-66 * l) @ (KNOB - HINGE); q = p.moved(K - KN1 - [108 * t, 0, 0], KN1, m); key = np.array(local(q, False)); hand = [key[:3], preview.R.from_quat(key[3:-5].reshape(-1, 4)), key[-5:]]; kk = np.array([K[0] - 108 * t, -K[1], K[2]]) / 10
        ims.append(kit.view(preview.look(kk + [-28, -6, 16], kk), lift=l, travel=t, hand=hand, fit=(0, 0), fov=36, size=(640, 480)))
        if t: ims.append(kit.view([33, 4.5, -1.5, 6.5, -24, -4], lift=1, travel=1, hand=hand, fit=(1, 1), size=(640, 480)))
    return ims
def turned(p, ball, fore, roll):
    z = np.array([0, 0, 1.]); z = u(z - fore * (z @ fore)); M = Rot.from_rotvec(fore * np.radians(roll)).as_matrix() @ np.stack([fore, np.cross(z, fore), z], 1); return Pose(M, KN1 - M @ ball, p.fingers, read("r_knob").E)
def depth(p, states=((0, 0), (.5, 0), (1, 0), (1, 1)), ids=None):
    o = []
    for l, t in states:
        m = X(-19 * (l - 1)); K = HINGE + X(-66 * l) @ (KNOB - HINGE); q = p.moved(K - KN1 - [108 * t, 0, 0], KN1, m); B.state(l, t); g = B.gap(G.vertices(q, "r", SUB if ids is None else ids), limit=9)[:, 0]; o.append(-np.minimum(0, g + .5).sum())
    return o
if __name__ == "__main__":
    kit = preview.Kit(); ims = []; res = []
    for name, want in dict(A=CURL, B=dict(CURL, index_1=30, index_2=58, index_3=18, t_z=-14, t_y=0, middle_1=40), C=dict(CURL, index_1=56, index_2=34, index_3=14, t_y=16, t_2=8, t_3=14, middle_1=66)).items():
        p, ball = pinch(want)
        for yaw in (50, 65, 80, 95):                                                 # fingers point left; 90 = square to the barrel, less = forearm from behind
            for pit in (-25, -5, 15, 35):
                f = np.array([np.cos(np.radians(yaw)) * np.cos(np.radians(pit)), np.sin(np.radians(yaw)) * np.cos(np.radians(pit)), np.sin(np.radians(pit))])
                for roll in range(-60, 61, 15): q = turned(p, ball, f, roll); d = depth(q); res.append((sum(d), name, yaw, pit, roll, [round(x) for x in d], q))
    res.sort(key=lambda r: r[0]); print(*[r[:6] for r in res[:14]], sep="\n")
    for r in res[:1] + [next(x for x in res if x[1] == n) for n in "ABC" if n != res[0][1]]: print(r[:6]); ims += pictures(kit, r[6])
    preview.sheet(ims, "Work/fp/pv5.png", 4); import pickle; pickle.dump([(r[:6], r[6]) for r in res[:40]], open("Work/fp/grasps.pkl", "wb"))
