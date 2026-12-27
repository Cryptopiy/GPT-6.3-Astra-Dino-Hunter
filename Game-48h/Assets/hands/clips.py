"""First-person clips of the hunter's arms and the rifle: key poses, splines, contact solving, export (format: Docs/HANDS.md).

    python Assets/hands/clips.py [clip names] [--rough]     # --rough: without the contact solver (seconds instead of minutes)
Every clip is cached in Assets/build/hands/clips/<name>.npz; anims.json and anims.bin are written from all cached clips.
"""
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np
from scipy.interpolate import Akima1DInterpolator, PchipInterpolator

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "solver")]
import contact as C  # noqa: E402
import fields as FL  # noqa: E402
import grips as GR  # noqa: E402
import rig as RG  # noqa: E402
import view as VW  # noqa: E402
from contact import ten  # noqa: E402

FPS = 60
OUT = RG.BUILD / "clips"
GAME = RG.ROOT / "DinoHunter/Content/RifleData"
SCALARS = ["bolt_lift", "bolt_slide", "trigger", "cocked", "follower", "safety", "mag_ring", "cart_visible", "case_visible", "cam_pitch", "cam_yaw", "cam_roll"]
I4 = np.eye(4)

# ------------------------------------------------------------------ rifle in camera space: x y z pitch yaw roll
CARRY = np.array([29.0, 20.3, -15.3, -0.3, -8.9, 0.5])
AIM = np.array([7.0, 0.0, -10.15, 0.0, 0.0, 0.0])
LOAD = np.array([31.0, 9.5, -14.0, 4.0, -28.0, -40.0])         # turned on its side: the open action looks at the eye
SHOW = np.array([33.0, 13.5, -15.5, 3.0, -31.0, -14.0])
GAZE = (-6.5, 5.0, 1.2)                                       # eye at the ammunition pocket while the hand is there: camera pitch, yaw, roll
RUN = np.array([25.0, 13.0, -25.0, 34.0, -46.0, -14.0])
BASE = dict(carry=CARRY, aim=AIM, load=LOAD, run=RUN)
RIGHT = dict(carry="grip_carry", aim="grip_trigger", load="pocket", run="grip_carry")
SHOULDER = dict(carry=((-6, 19, -24), (6, -14, -26)), aim=((-4, 18, -20), (8, -14, -24)), load=((-6, 20, -25), (6, -15, -27)), run=((-6, 19, -25), (2, -15, -28)))
POLE = dict(carry=((-0.15, 0.55, -1.0), (-0.1, -0.6, -1.0)), aim=((-0.1, 0.75, -0.8), (0.0, -0.35, -1.0)), load=((-0.1, 0.7, -0.9), (-0.1, -0.6, -1.0)), run=((-0.2, 0.7, -0.9), (-0.1, -0.7, -0.9)))


SHOWN = (-100, 0, 0)     # turn of the hand that lets the eye see the brass between the fingers


def mat6(v):
    v = np.atleast_2d(v)
    M = np.tile(np.eye(4), (len(v), 1, 1))
    for i, x in enumerate(v):
        M[i, :3, :3], M[i, :3, 3] = VW.euler(*x[3:6]), x[:3]
    return M


def curve(keys, ts, kind="smooth"):
    """keys [(t, value or vector)], flat at both ends. 'smooth': Akima (arcs, little overshoot), 'mono': no overshoot at all."""
    t = np.array([k[0] for k in keys], float)
    v = np.array([np.atleast_1d(np.asarray(k[1], float)) for k in keys])
    if len(t) == 1:
        return np.repeat(v, len(ts), 0)
    e = 0.12
    t2 = np.concatenate([[t[0] - 2 * e, t[0] - e], t, [t[-1] + e, t[-1] + 2 * e]])
    v2 = np.concatenate([v[:1], v[:1], v, v[-1:], v[-1:]])
    f = PchipInterpolator(t2, v2) if kind == "mono" else Akima1DInterpolator(t2, v2, method="makima")
    return f(np.clip(ts, t[0], t[-1]))


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * x * (x * (6 * x - 15) + 10)


def quat(R):
    """(n,3,3) -> x y z w"""
    R = np.asarray(R, float)
    q = np.empty((len(R), 4))
    m = R
    tr = m[:, 0, 0] + m[:, 1, 1] + m[:, 2, 2]
    c = np.stack([m[:, 0, 0], m[:, 1, 1], m[:, 2, 2], tr], 1).argmax(1)
    for k in range(4):
        s = np.nonzero(c == k)[0]
        if not len(s):
            continue
        a = m[s]
        if k == 3:
            r = np.sqrt(1 + tr[s]) * 2
            q[s] = np.stack([(a[:, 2, 1] - a[:, 1, 2]) / r, (a[:, 0, 2] - a[:, 2, 0]) / r, (a[:, 1, 0] - a[:, 0, 1]) / r, r / 4], 1)
        else:
            i, j, l = k, (k + 1) % 3, (k + 2) % 3
            r = np.sqrt(1 + a[:, i, i] - a[:, j, j] - a[:, l, l]) * 2
            x = np.empty((len(s), 4))
            x[:, i], x[:, j], x[:, l], x[:, 3] = r / 4, (a[:, j, i] + a[:, i, j]) / r, (a[:, l, i] + a[:, i, l]) / r, (a[:, l, j] - a[:, j, l]) / r
            q[s] = x
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def unquat(q):
    x, y, z, w = (q / np.linalg.norm(q, axis=1, keepdims=True)).T
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], 1).reshape(-1, 3, 3)


def chain(q):
    q = q.copy()
    for i in range(1, len(q)):
        if (q[i] * q[i - 1]).sum() < 0:
            q[i] *= -1
    return q


def rvec(deg):
    v = np.radians(np.asarray(deg, float))
    a = np.linalg.norm(v)
    if a < 1e-9:
        return np.eye(3)
    k = v / a
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def blend_matrix(keys, ts):
    """keys [(t, 4x4)] -> (n,4,4), position and rotation splines."""
    p = curve([(t, M[:3, 3]) for t, M in keys], ts)
    q = chain(quat(np.stack([M[:3, :3] for _, M in keys])))
    R = unquat(curve([(k[0], x) for k, x in zip(keys, q)], ts))
    r = np.tile(np.eye(4), (len(ts), 1, 1))
    r[:, :3, :3], r[:, :3, 3] = R, p
    return r


class Poses:
    """Named hand poses in rifle space, with small edits."""

    def __init__(self):
        self.g = GR.load()
        # hand at the ammunition pocket on the right hip, given in camera space of the loading state
        H = C.frame((0.10, -0.25, -0.96), (0.35, 0.93, -0.05), (-4.0, 25.0, -36.0))
        self.g["pocket"] = (np.linalg.inv(mat6(LOAD)[0]) @ H, RG.params(index=(34, 44, 22, 1), middle=(40, 48, 24, 0), ring=(52, 56, 28, -2), pinky=(56, 54, 26, -5), thumb=(10, 0, 12, 18, 18)))

        # half way between the pocket and the rifle: outside of the stock, below the picture
        M = np.eye(4)
        M[:3, :3], M[:3, 3] = H[:3, :3], (17.0, 30.0, -14.0)
        W = np.linalg.inv(mat6(LOAD)[0]) @ M
        half = lambda A, B: unquat(np.sum(chain(quat(np.stack([A, B]))), 0, keepdims=True))[0]
        Rin = self.g["round_hold"][0][:3, :3] @ rvec(SHOWN)
        In, Out = W.copy(), W.copy()
        In[:3, :3], Out[:3, :3] = half(self.g["pocket"][0][:3, :3], Rin), half(self.g["pocket"][0][:3, :3], self.g["round_press"][0][:3, :3])
        self.g["way_in"] = (In, self.g["round_hold"][1])
        self.g["way_out"] = (Out, (self.g["pocket"][1] + self.g["round_press"][1]) / 2)

    def get(self, name, dp=(0, 0, 0), dr=(0, 0, 0), dq=None, open_=0.0):
        """dp: shift in rifle space; dr: turn in the hand frame (degrees); dq: {param: degrees}; open_ 0..1 opens the fingers."""
        H, q = self.g[name]
        H, q = H.copy(), q.copy()
        H[:3, 3] += np.array(dp, float)
        H[:3, :3] = H[:3, :3] @ rvec(dr)
        if open_:
            rel = RG.params(index=(16, 24, 11, 4), middle=(18, 26, 12, 0), ring=(20, 28, 13, -3), pinky=(20, 28, 13, -7), thumb=(-10, 2, 0, 10, 10))
            q = q + (np.minimum(q, rel) - q) * open_
            for p in ("thumb_f1", "thumb_a1", "thumb_t1"):
                i = RG.PI[p]
                q[i] = q[i] + (rel[i] - q[i]) * open_
        for k, v in (dq or {}).items():
            q[RG.PI[k]] += v
        return H, q


class Clip:
    def __init__(self, name, T, base="carry", to=None, loop=False):
        self.name, self.T, self.loop, self.base, self.to = name, T, loop, base, to or base
        self.n = int(round(T * FPS)) + (0 if loop else 1)
        self.t = np.arange(self.n) / FPS
        self.S = {k: np.zeros(self.n) for k in SCALARS}
        self.S["cocked"][:] = 1
        self.events, self.pads_r, self.pads_l = [], [], []
        self.R = np.repeat(BASE[base][None], self.n, 0).astype(float)      # rifle, 6 numbers per frame
        self.kr, self.kl = None, None
        self.cart_keys, self.case = None, None
        self.cart = np.tile(I4, (self.n, 1, 1))
        self.casem = np.tile(I4, (self.n, 1, 1))
        w = smooth(np.linspace(0, 1, self.n)) if self.to != self.base else np.zeros(self.n)
        self.w_state = w

    # -- authoring
    def rifle(self, keys):
        """keys [(t, state name or 6-vector, optional 6 offsets)]"""
        k = [(x[0], (BASE[x[1]] if isinstance(x[1], str) else np.array(x[1], float)) + (np.array(x[2], float) if len(x) > 2 else 0)) for x in keys]
        self.R = curve(k, self.t)

    def scalar(self, name, keys, kind="mono"):
        self.S[name] = curve(keys, self.t, kind)[:, 0]

    def ev(self, t, name, **k):
        self.events.append(dict(t=round(float(t), 4), name=name, **k))

    def right(self, keys):
        """keys [(t, (H, q), attach 0/1)]: attach = the hand follows the knob of the bolt."""
        self.kr = keys

    def left(self, keys):
        self.kl = keys

    def pad(self, side, names, t0, t1, w=1.0, part=None, fade=0.05):
        for n in names.split():
            (self.pads_r if side == "r" else self.pads_l).append((n, part, t0, t1, w, fade))

    # -- evaluation
    def knob(self):
        M = FL.bolt_tf(self.S["bolt_lift"], self.S["bolt_slide"], "cpu").numpy()
        return np.einsum("nij,j->ni", M[:, :3, :3], GR.K0) + M[:, :3, 3]

    def hand_track(self, keys, lag=True):
        ts = self.t
        kt = np.array([k[0] for k in keys])
        kn = self.knob()
        att = np.array([float(k[2]) if len(k) > 2 else 0.0 for k in keys])
        kf = np.clip(np.round(kt * FPS).astype(int), 0, self.n - 1)
        off = [(k[0], k[1][0][:3, 3] - a * kn[f]) for k, a, f in zip(keys, att, kf)]
        a = np.interp(ts, kt, att)
        a = a * a * (3 - 2 * a)
        pos = curve(off, ts) + a[:, None] * kn
        q = chain(quat(np.stack([k[1][0][:3, :3] for k in keys])))
        H = np.tile(np.eye(4), (self.n, 1, 1))
        H[:, :3, :3], H[:, :3, 3] = unquat(curve([(t, x) for t, x in zip(kt, q)], ts)), pos
        Q = np.zeros((self.n, len(RG.PARAMS)))
        for i, p in enumerate(RG.PARAMS):
            d = {"index": 0.0, "middle": 0.010, "ring": 0.020, "pinky": 0.028, "thumb": -0.008}[p.split("_")[0]] if lag and len(keys) > 1 else 0
            Q[:, i] = curve([(k[0], k[1][1][i]) for k in keys], np.clip(ts - d, kt[0], kt[-1]))[:, 0]
        return H, Q

    def refine(self, hands, F, it):
        """Contact solving of both hands over the whole clip."""
        out = {}
        st = C.state(self.n, lift=self.S["bolt_lift"], slide=self.S["bolt_slide"], trig=self.S["trigger"])
        vis = self.S["cart_visible"] > 0.5
        rep_all = {}
        for side, keys, pads in (("r", self.kr, self.pads_r), ("l", self.kl, self.pads_l)):
            H, Q = self.hand_track(keys)
            if it:
                P = {}
                for n, part, t0, t1, w, fd in pads:
                    e = np.minimum(np.clip((self.t - t0) / fd + 1, 0, 1), np.clip((t1 - self.t) / fd + 1, 0, 1)) if not (t0 <= 0 and t1 >= self.T - 1e-6) else np.ones(self.n)
                    key = n + (f"@{part}" if part else "")
                    d = P.setdefault(key, dict(w=np.zeros(self.n), part=part))
                    d["w"] = np.maximum(d["w"], w * e)
                s2 = {k: v for k, v in st.items() if not k.startswith("_")}
                if side == "r" and vis.any():
                    far = self.cart.copy()
                    far[~vis, :3, 3] = (0, 200, 0)
                    s2["cart"] = ten(far)
                static = len(keys) == 1
                if static:                                    # one pose for the whole clip
                    s1 = {k: v[:1] for k, v in s2.items() if not k.startswith("_")}
                    P1 = {k: dict(w=v["w"][:1], part=v["part"]) for k, v in P.items()}
                    H1, Q1, rep = C.solve(hands[side], F, H[:1], Q[:1], s1, P1, it=it, sig_t=0.5, sig_r=5, sig_q=8)
                    H, Q = np.repeat(H1, self.n, 0), np.repeat(Q1, self.n, 0)
                else:
                    H, Q, rep = C.solve(hands[side], F, H, Q, s2, P, it=it, sig_t=0.35, sig_r=4.0, sig_q=7.0, smooth=1.0)
                worst = {}
                for k, v in P.items():
                    act = v["w"] > 0.97 * max(v["w"].max(), 1e-6)
                    if act.any():
                        worst[k] = round(float(rep[k][act[:len(rep[k])]].max()), 2)
                rep_all[side] = dict(pen=round(float(rep["pen_mm"].max()), 2), gap=worst)
            out[side] = (H, Q)
        self.hands, self.report = out, rep_all
        return out

    def bake(self, hands):
        """Local transforms of everything -> (n, stride) float32."""
        M = mat6(self.R)
        blocks = [np.concatenate([chain(quat(M[:, :3, :3])), M[:, :3, 3]], 1), np.stack([self.S[k] for k in SCALARS], 1)]
        for X in (self.cart, self.casem):
            blocks.append(np.concatenate([chain(quat(X[:, :3, :3])), X[:, :3, 3]], 1))
        w = self.w_state[:, None]
        self.world = {}
        for i, side in enumerate("rl"):
            H, Q = self.hands[side]
            rig = hands[side].rig
            W = M @ H
            G = RG.fk_hand(rig, ten(Q), ten(W)).cpu().numpy()
            sh = np.array(SHOULDER[self.base][i], float) * (1 - w) + np.array(SHOULDER[self.to][i], float) * w
            po = np.array(POLE[self.base][i], float) * (1 - w) + np.array(POLE[self.to][i], float) * w
            G = RG.arm_ik(rig, G, sh, po)
            self.world[side] = G
            L = np.empty((self.n, len(RG.BONES), 7))
            for b in range(len(RG.BONES)):
                X = G[:, b] if RG.PARENT[b] < 0 else np.linalg.inv(G[:, RG.PARENT[b]]) @ G[:, b]
                L[:, b, :4], L[:, b, 4:] = chain(quat(X[:, :3, :3])), X[:, :3, 3]
            blocks.append(L.reshape(self.n, -1))
        return np.concatenate(blocks, 1).astype(np.float32)


# ------------------------------------------------------------------ building blocks
FORE = "index3 index2 middle3 middle2 ring3 ring2 pinky3 palm_top palm_mid thumb3"
GRIPP = "middle2 middle3 ring3 pinky3 palm_mid"
PINCH = "index3 thumb3"


def wave(t, T, k=1, ph=0.0):
    return np.sin(2 * np.pi * (k * t / T + ph))


def hold_left(c, P, name="fore"):
    c.left([(0, P.get(name))])
    c.pad("l", FORE, 0, c.T)


def bolt_open(c, P, t0, k=1.0, grip="grip_trigger", keep=None):
    """Lift and pull. t0: the hand leaves the grip; k: time scale. Returns hand keys, lift keys, slide keys, time of the end of the pull."""
    a = lambda x: t0 + x * k
    hand = [(a(0.0), P.get(grip)), (a(0.085), P.get(grip, dp=(1.4, 2.0, 0.3), dr=(0, -6, 4), open_=0.55)), (a(0.175), P.get("knob_closed", dp=(-1.1, 1.5, -0.7), open_=0.45), 0.6), (a(0.25), P.get("knob_closed"), 1),
            (a(0.30), P.get("knob_closed"), 1), (a(0.43), P.get("knob_lifted"), 1), (a(0.47), P.get("knob_lifted"), 1), (a(0.655), P.get("knob_back"), 1)]
    lift = [(a(0.27), 0), (a(0.33), 0.10), (a(0.40), 0.75), (a(0.445), 1.0)]
    slide = [(a(0.40), 0), (a(0.45), 0.025), (a(0.50), 0.14), (a(0.565), 0.58), (a(0.635), 0.985), (a(0.655), 1.0)]
    c.ev(a(0.285), "bolt_up")
    c.ev(a(0.455), "bolt_back")
    c.ev(a(0.605), "case_out", vel=[-55, 210, 150], spin=[260, -900, 700])
    c.ev(a(0.65), "bolt_stop")
    c.pad("r", PINCH, a(0.25), a(0.655))
    return hand, lift, slide, a(0.655)


def bolt_close(c, P, t0, k=1.0, grip="grip_trigger", feed=True):
    """Push and lock, then back to the grip. t0: start of the push."""
    a = lambda x: t0 + x * k
    hand = [(a(0.0), P.get("knob_back"), 1), (a(0.05), P.get("knob_forward", dp=(-10.0, 0, 0)), 1), (a(0.225), P.get("knob_forward"), 1), (a(0.265), P.get("knob_forward", dp=(-0.2, -0.3, 0.8), dr=(6, 3, 0)), 1), (a(0.375), P.get("knob_down"), 1),
            (a(0.41), P.get("knob_down"), 1), (a(0.50), P.get(grip, dp=(1.0, 1.6, 0.8), dr=(0, -4, 3), open_=0.5)), (a(0.62), P.get(grip))]
    lift = [(a(0.235), 1.0), (a(0.28), 0.86), (a(0.345), 0.12), (a(0.38), 0.0)]
    slide = [(a(0.02), 1.0), (a(0.07), 0.86), (a(0.125), 0.50), (a(0.16), 0.34), (a(0.215), 0.02), (a(0.24), 0.0)]
    if feed:
        c.ev(a(0.12), "round_in")
    c.ev(a(0.225), "bolt_forward")
    c.ev(a(0.375), "bolt_down")
    c.ev(a(0.62), "hand_back")
    c.pad("r", "thumb3", a(0.05), a(0.41))
    c.pad("r", "index3", a(0.05), a(0.41), 0.6)
    return hand, lift, slide, a(0.62)


def bolt_rifle(t_lift, t_stop, t_push, t_lock, k=1.0, amp=1.0):
    """How the rifle answers the hand: small, always late, with a settle. [(t, 6 offsets)]"""
    A = lambda *v: np.array(v, float) * amp
    return [(t_lift - 0.05, A(0, 0, 0, 0, 0, 0)), (t_lift + 0.09, A(0.1, -0.25, 0.25, 0.3, 0.25, -2.0)), (t_lift + 0.17, A(-0.1, -0.1, 0.1, 0.5, 0.2, -0.8)), (t_stop, A(-0.9, 0.12, -0.12, 1.3, 0.6, 0.5)), (t_stop + 0.07 * k, A(-0.5, 0.05, -0.1, 0.8, 0.4, 0.2)),
            (t_push + 0.12, A(0.25, 0.1, -0.1, -0.4, -0.1, 0.3)), (t_push + 0.235, A(0.75, 0.05, -0.2, -0.9, -0.3, 0.8)), (t_lock, A(0.15, 0.2, -0.45, -0.5, -0.4, 2.0)), (t_lock + 0.12, A(0, -0.03, 0.08, 0.15, 0.05, -0.35)), (t_lock + 0.26, A(0, 0, 0, 0, 0, 0))]


def feed_track(c, t0, t1):
    """A round of the magazine is pushed into the chamber while the bolt goes home."""
    s = np.nonzero((c.t >= t0) & (c.t <= t1))[0]
    c.S["cart_visible"][s] = 1
    base = 24.0 - 0.13 - 10.0 * c.S["bolt_slide"]
    x = np.maximum(13.0, base)
    u = np.clip((x - 13.0) / 7.0, 0, 1)
    for i in s:
        M = np.eye(4)
        M[:3, 3] = (x[i], 0.56 * (1 - smooth(u[i])), 5.6 - 1.68 * (1 - smooth(u[i])) + 0.0)
        M[:3, :3] = VW.euler(5.0 * np.sin(np.pi * min(u[i] * 1.2, 1)), 0, 0)
        c.cart[i] = M


def case_track(c, t0, t1):
    """The fired case sits on the bolt face until the ejector throws it."""
    s = np.nonzero((c.t >= t0) & (c.t < t1))[0]
    c.S["case_visible"][s] = 1
    for i in range(c.n):
        c.casem[i, :3, 3] = (24.0 - 0.13 - 10.0 * c.S["bolt_slide"][i], 0, 5.6)


def add(c, keys, kind="smooth"):
    c.R = c.R + curve(keys, c.t, kind)


def breathe(c, amp=1.0, T=None):
    """Slow weight and breath, periodic over T; fades at both ends of clips that are not loops."""
    T = T or c.T
    t = c.t
    w = np.ones(c.n) if c.loop else np.minimum(smooth(t / 0.4), smooth((c.T - t) / 0.4))
    w0 = np.zeros((c.n, 6))
    w0[:, 2] = 0.32 * (1 - np.cos(2 * np.pi * 2 * t / T)) * 0.5 + 0.10 * wave(t, T)
    w0[:, 1] = 0.20 * wave(t, T) + 0.05 * wave(t, T, 3)
    w0[:, 0] = 0.10 * (1 - np.cos(2 * np.pi * t / T))
    w0[:, 3] = 0.42 * (1 - np.cos(2 * np.pi * 2 * (t / T))) * 0.5 + 0.12 * wave(t, T, 3)
    w0[:, 4] = 0.28 * wave(t, T) - 0.10 * wave(t, T, 2)
    w0[:, 5] = 0.55 * wave(t, T) + 0.12 * wave(t, T, 3)
    c.R = c.R + w0 * w[:, None] * amp


# ------------------------------------------------------------------ the clips
def idle(P):
    c = Clip("idle", 6.0, "carry", loop=True)
    breathe(c)
    hold_left(c, P)
    g = P.get("grip_carry")
    # the index finger taps and lies down again, the little finger eases its hold for a moment
    c.right([(0, g), (2.2, g), (2.6, P.get("grip_carry", dq=dict(index_f1=-5, index_f2=7, index_f3=3))), (3.1, g), (4.0, P.get("grip_carry", dq=dict(pinky_f1=-6, pinky_f2=-5, ring_f1=-2.5))), (4.7, g), (6.0, g)])
    c.pad("r", GRIPP, 0, c.T)
    return c


def walk(P):
    c = Clip("walk", 1.10, "carry", loop=True)
    t, T = c.t, c.T
    w = np.zeros((c.n, 6))
    w[:, 2] = -0.85 * np.cos(2 * np.pi * 2 * t / T) + 0.22 * wave(t, T, 4, 0.1) + 0.12 * wave(t, T, 1, 0.3)
    w[:, 1] = 1.15 * wave(t, T, 1, 0.02) + 0.16 * wave(t, T, 3, 0.1)
    w[:, 0] = 0.35 * wave(t, T, 2, 0.12)
    w[:, 3] = 1.05 * wave(t, T, 2, 0.32) + 0.20 * wave(t, T, 1, 0.1)
    w[:, 4] = 1.10 * wave(t, T, 1, -0.10)
    w[:, 5] = 1.90 * wave(t, T, 1, -0.16)
    w -= w[:1]
    c.R = c.R + w
    c.ev(0.06, "step")
    c.ev(0.61, "step")
    hold_left(c, P)
    c.right([(0, P.get("grip_carry"))])
    c.pad("r", GRIPP, 0, c.T)
    return c


def run(P):
    c = Clip("run", 0.70, "run", loop=True)
    t, T = c.t, c.T
    w = np.zeros((c.n, 6))
    w[:, 2] = -1.7 * np.cos(2 * np.pi * 2 * t / T) + 0.3 * wave(t, T, 4)
    w[:, 1] = 2.4 * wave(t, T, 1, 0.02)
    w[:, 0] = 1.0 * wave(t, T, 2, 0.15)
    w[:, 3] = 2.6 * wave(t, T, 2, 0.30)
    w[:, 4] = 3.2 * wave(t, T, 1, -0.10)
    w[:, 5] = 3.6 * wave(t, T, 1, -0.18)
    w -= w[:1]
    c.R = c.R + w
    c.ev(0.04, "step")
    c.ev(0.39, "step")
    hold_left(c, P)
    c.right([(0, P.get("grip_carry"))])
    c.pad("r", GRIPP, 0, c.T)
    return c


def run_in(P):
    c = Clip("run_in", 0.42, "carry", "run")
    c.rifle([(0, "carry"), (0.10, "carry", (0.4, 0.5, -1.0, -1.5, 1.0, 1.0)), (0.33, "run", (0.5, -0.5, 1.2, 2.5, -2.0, -1.5)), (0.42, "run")])
    hold_left(c, P)
    c.right([(0, P.get("grip_carry"))])
    c.pad("r", GRIPP, 0, c.T)
    return c


def run_out(P):
    c = Clip("run_out", 0.50, "run", "carry")
    c.rifle([(0, "run"), (0.28, "carry", (0.2, 1.0, -1.6, -3.0, 2.0, 1.5)), (0.40, "carry", (0, -0.2, 0.4, 0.8, -0.5, -0.4)), (0.50, "carry")])
    hold_left(c, P)
    c.right([(0, P.get("grip_carry"))])
    c.pad("r", GRIPP, 0, c.T)
    return c


def raise_(P):
    c = Clip("raise", 0.55, "carry", "aim")
    c.rifle([(0, "carry"), (0.07, "carry", (0.5, 0.4, -0.7, -1.4, 0.6, 1.2)), (0.24, (17.5, 8.6, -11.0, 3.0, -3.6, -3.5)), (0.36, "aim", (0.9, 0.25, 0.35, 0.9, 0.5, -1.2)), (0.44, "aim", (-0.35, -0.05, -0.12, -0.35, -0.15, 0.4)), (0.55, "aim")])
    c.ev(0.10, "cloth")
    c.ev(0.38, "shoulder")
    hold_left(c, P)
    c.right([(0, P.get("grip_carry")), (0.16, P.get("grip_carry", dq=dict(thumb_f1=-8, thumb_a1=8, index_f1=-4))), (0.30, P.get("grip_ready", dq=dict(thumb_f1=-6, thumb_a1=5))), (0.38, P.get("grip_ready")), (0.55, P.get("grip_trigger"))])
    c.pad("r", "middle2 middle3 ring3 pinky3", 0, c.T)
    return c


def lower(P):
    c = Clip("lower", 0.50, "aim", "carry")
    c.rifle([(0, "aim"), (0.06, "aim", (0.5, 0.05, 0.25, 0.4, 0, -0.4)), (0.27, (20.0, 12.2, -13.4, -2.0, -6.0, 3.0)), (0.38, "carry", (-0.2, 0.3, -0.55, -0.9, 0.5, 0.8)), (0.50, "carry")])
    c.ev(0.08, "cloth")
    hold_left(c, P)
    c.right([(0, P.get("grip_trigger")), (0.12, P.get("grip_ready")), (0.26, P.get("grip_ready", dq=dict(thumb_f1=-8, thumb_a1=6))), (0.42, P.get("grip_carry")), (0.50, P.get("grip_carry"))])
    c.pad("r", "middle2 middle3 ring3 pinky3", 0, c.T)
    return c


def aim_hold(P):
    c = Clip("aim_hold", 5.0, "aim", loop=True)
    breathe(c, 0.28)
    hold_left(c, P)
    g = P.get("grip_trigger")
    c.right([(0, g)])
    c.pad("r", GRIPP + " index3", 0, c.T)
    return c


def recoil(c, k=1.0):
    """Shove into the shoulder, the muzzle climbs a moment later, falls through its old place and settles; the eye follows with a delay."""
    add(c, [(0, np.zeros(6)), (0.035, np.array([-2.9, 0.08, 0.20, 1.5, 0.25, -0.8]) * k), (0.095, np.array([-2.3, 0.26, 0.85, 4.6, 0.85, -1.9]) * k), (0.17, np.array([-1.1, 0.20, 0.70, 3.9, 0.70, -1.2]) * k),
            (0.31, np.array([0.30, 0.02, 0.05, 0.9, 0.05, 0.25]) * k), (0.43, np.array([0.22, -0.05, -0.28, -0.75, -0.18, 0.45]) * k), (0.60, np.array([-0.04, -0.01, -0.02, 0.10, 0.03, -0.10]) * k), (0.80, np.zeros(6))])
    c.scalar("cam_pitch", [(0, 0), (0.05, 1.0 * k), (0.12, 2.3 * k), (0.20, 1.9 * k), (0.40, 0.45 * k), (0.56, -0.16 * k), (0.80, 0)], "smooth")
    c.scalar("cam_yaw", [(0, 0), (0.10, 0.45 * k), (0.28, 0.24 * k), (0.52, -0.05 * k), (0.80, 0)], "smooth")
    c.scalar("cam_roll", [(0, 0), (0.06, -0.80 * k), (0.17, 0.42 * k), (0.36, -0.14 * k), (0.60, 0)], "smooth")


def fire(P):
    c = Clip("fire", 0.90, "aim")
    recoil(c)
    c.scalar("trigger", [(0, 0), (0.02, 1), (0.20, 1), (0.34, 0)])
    c.S["cocked"][1:] = 0
    c.ev(0, "shot")
    c.ev(0.42, "settle")
    hold_left(c, P)
    g = P.get("grip_trigger")
    c.right([(0, g), (0.09, P.get("grip_trigger", dp=(-0.12, 0, 0.10), dq=dict(middle_f2=3, ring_f2=4, pinky_f2=5))), (0.3, g), (0.9, g)])
    c.pad("r", "middle2 middle3 ring3 pinky3 index3", 0, c.T)
    return c


def fire_carry(P):
    c = Clip("fire_carry", 1.05, "carry")
    recoil(c, 1.25)
    c.R += np.roll(np.zeros_like(c.R), 0)
    c.scalar("trigger", [(0, 0), (0.02, 1), (0.22, 1), (0.36, 0)])
    c.S["cocked"][1:] = 0
    c.ev(0, "shot")
    c.ev(0.45, "settle")
    hold_left(c, P)
    c.right([(0, P.get("grip_carry")), (1.05, P.get("grip_carry"))])
    c.pad("r", "middle2 middle3 ring3 pinky3", 0, c.T)
    return c


def bolt_cycle(c, P, t0, k, grip, amp, hold=0.03, fired=True, feed=True, base_keys=None):
    h1, l1, s1, stop = bolt_open(c, P, t0, k, grip)
    push = stop + hold
    h2, l2, s2, end = bolt_close(c, P, push, k, grip, feed)
    c.right(([(0, P.get(grip))] if t0 > 0 else []) + h1 + h2[1:] + ([(c.T, P.get(grip))] if c.T > end + 1e-3 else []))
    c.scalar("bolt_lift", l1 + l2)
    c.scalar("bolt_slide", s1 + s2)
    if fired:
        c.scalar("cocked", [(0, 0), (t0 + 0.28 * k, 0), (t0 + 0.42 * k, 1)])
        case_track(c, 0, t0 + 0.605 * k)
    if feed:
        feed_track(c, push + 0.05 * k, push + 0.40 * k)
    add(c, bolt_rifle(t0 + 0.28 * k, stop, push, push + 0.375 * k, k, amp))
    c.pad("r", "middle3 ring3 pinky3", -1, t0 - 0.02)
    c.pad("r", "middle3 ring3 pinky3", end, c.T + 1)
    c.scalar("cam_pitch", [(t0 + 0.3 * k, 0), (stop, 0.35 * amp), (push + 0.2 * k, -0.25 * amp), (push + 0.5 * k, 0)], "smooth")
    c.scalar("cam_roll", [(t0 + 0.27 * k, 0), (t0 + 0.38 * k, -0.45 * amp), (stop, 0.1 * amp), (push + 0.33 * k, 0.5 * amp), (push + 0.6 * k, 0)], "smooth")
    return stop, push, end


def bolt_aim(P):
    c = Clip("bolt_aim", 1.36, "aim")
    hold_left(c, P)
    bolt_cycle(c, P, 0.0, 1.0, "grip_trigger", 0.8)
    return c


def bolt_carry(P):
    c = Clip("bolt_carry", 1.50, "carry")
    hold_left(c, P)
    c.rifle([(0, "carry"), (0.22, "carry", (-1.0, -2.2, 1.6, 2.2, -3.0, -7.0)), (0.75, "carry", (-1.0, -2.0, 1.5, 2.0, -3.0, -6.5)), (1.10, "carry", (-0.5, -1.2, 0.8, 1.0, -1.5, -3.0)), (1.38, "carry", (0, 0.1, -0.15, -0.25, 0.1, 0.5)), (1.50, "carry")])
    bolt_cycle(c, P, 0.06, 1.0, "grip_carry", 1.6)
    return c


def reload_start(P):
    c = Clip("reload_start", 1.45, "carry", "load")
    hold_left(c, P)
    c.rifle([(0, "carry"), (0.10, "carry", (0.4, 0.4, -0.6, -1.0, 0.8, 1.0)), (0.42, "load", (0.6, -0.4, 0.5, 1.2, -1.5, -2.0)), (0.58, "load", (0, 0.05, -0.1, -0.2, 0.3, 0.4)), (1.45, "load")])
    h, l, s, stop = bolt_open(c, P, 0.24, 1.0, "grip_carry")
    c.right([(0, P.get("grip_carry"))] + h + [(stop + 0.05, P.get("knob_back"), 1), (stop + 0.17, P.get("knob_back", dp=(-1.5, 3.5, -0.5), open_=0.5), 0.3), (1.24, P.get("way_out")), (1.45, P.get("pocket"))])
    c.scalar("bolt_lift", l)
    c.scalar("bolt_slide", s)
    c.scalar("cocked", [(0, 1)])
    look(c, [(0, (0, 0, 0)), (0.20, (0, 0, 0)), (0.55, (-3.8, -0.6, -0.8)), (stop + 0.05, (-4.4, -0.6, -0.5)), (1.38, GAZE), (1.45, GAZE)])
    add(c, [(k[0], k[1]) for k in bolt_rifle(0.52, stop, stop + 0.2, stop + 0.4)[:5]] + [(stop + 0.25, np.zeros(6))])
    return c


def look(c, keys):
    """The eye follows the work of the hand: camera pitch, yaw, roll in degrees."""
    v = curve(keys, c.t)
    for i, n in enumerate(("cam_pitch", "cam_yaw", "cam_roll")):
        c.S[n] = c.S[n] + v[:, i]


def load_base(c):
    c.S["bolt_lift"][:] = 1
    c.S["bolt_slide"][:] = 1


def reload_round(P):
    c = Clip("reload_round", 1.88, "load")
    load_base(c)
    hold_left(c, P)
    Hh, qh = P.get("round_hold")
    He, qe = P.get("round_enter")
    ch, ce = np.linalg.inv(Hh) @ GR.GRIPS["round_hold"]["cart"], np.linalg.inv(He) @ GR.GRIPS["round_enter"]["cart"]
    t_h, t_e, t_p0, t_p1 = 0.64, 0.83, 1.01, 1.17
    pk = P.get("pocket")
    c.right([(0, pk), (0.10, P.get("pocket", dp=(0, 0, 0), dq=dict(index_f1=6, middle_f1=6, thumb_f1=5))), (0.19, P.get("way_in")), (0.33, P.get("round_hold", dp=(-4.0, 5.5, -9.5), dr=SHOWN)), (0.49, P.get("round_hold", dp=(-2.0, 2.0, -3.0), dr=SHOWN)), (t_h, (Hh, qh)), (t_e, (He, qe)), (t_e + 0.07, P.get("round_enter", dp=(0.3, 0.6, 1.0), dq=dict(thumb_f1=-10, thumb_f3=-8, index_f1=-6, middle_f1=-6))),
             (t_p0, P.get("round_press", dp=(0, 0, 0.95))), (t_p1, P.get("round_press")), (t_p1 + 0.05, P.get("round_press")), (t_p1 + 0.17, P.get("round_press", dp=(-1.0, 3.0, 2.0), open_=0.5)), (t_p1 + 0.45, P.get("way_out")), (1.88, pk)])
    H, _ = c.hand_track(c.kr)
    # cartridge: in the fingers, handed over to the lips of the magazine, pressed down
    path = [(t_e, GR.GRIPS["round_enter"]["cart"]), (t_e + 0.09, GR.cart_at((12.95, 0.62, 5.35), (1, -0.01, -0.03))), (t_p0, GR.cart_at((13.0, 0.56, 4.98), (1, 0, -0.01))), (t_p1 - 0.02, GR.cart_at((13.0, 0.56, 3.86), (1, 0, 0))), (t_p1 + 0.04, GR.cart_at((13.0, 0.56, 3.92), (1, 0, 0)))]
    B = blend_matrix(path, c.t)
    for i, t in enumerate(c.t):
        if t < t_e:
            u = smooth((t - t_h) / (t_e - t_h)) if t > t_h else 0.0
            X = blend_matrix([(0, ch), (1, ce)], np.array([u]))[0]
            c.cart[i] = H[i] @ X
        else:
            c.cart[i] = B[i]
    vis = (c.t > 0.08) & (c.t <= t_p1 + 0.04)
    c.S["cart_visible"][vis] = 1
    c.hand_cart = (t_h, t_e)
    c.scalar("follower", [(0, 0), (t_p0 - 0.03, 0), (t_p1 - 0.02, 1.08), (t_p1 + 0.04, 1.0), (t_p1 + 0.045, 0.0)])
    add(c, [(0.6, np.zeros(6)), (t_e + 0.02, (0.05, -0.1, -0.12, -0.2, 0.2, 0.5)), (t_p0, (0, 0, -0.05, 0, 0, 0.1)), (t_p1 - 0.02, (0.05, -0.2, -0.55, -0.9, 0.3, 1.6)), (t_p1 + 0.12, (0, 0.05, 0.12, 0.2, 0, -0.3)), (t_p1 + 0.28, np.zeros(6))])
    # the left hand carries the rifle alone while the right one is in the pocket; the round is pressed against it
    add(c, [(0, np.zeros(6)), (0.16, (0.2, 0.1, -0.55, -1.5, 0.5, 1.4)), (0.40, (0.1, 0.0, -0.25, -0.6, 0.2, 0.5)), (0.66, np.zeros(6)), (1.56, np.zeros(6)), (1.70, (0.05, 0, 0.15, 0.4, 0, -0.4)), (1.88, np.zeros(6))])
    look(c, [(0, GAZE), (0.10, GAZE), (0.50, (-4.6, 1.6, 0.0)), (t_e, (-6.0, -1.2, -0.6)), (t_p0, (-6.3, -1.5, -0.8)), (t_p1 - 0.02, (-7.0, -1.4, -0.9)), (t_p1 + 0.14, (-6.0, -1.0, -0.5)), (1.78, GAZE), (1.88, GAZE)])
    c.ev(0.06, "pocket")
    c.ev(t_e, "round_touch")
    c.ev(t_p1 - 0.02, "click")
    c.ev(t_p1 + 0.04, "round_in")
    c.pad("r", "index3 middle3 thumb3", 0.16, t_e, 1.0, "cart")
    c.pad("r", "thumb3", t_p0, t_p1 + 0.04, 1.4, "cart")
    return c


def reload_end(P):
    c = Clip("reload_end", 1.40, "load", "carry")
    hold_left(c, P)
    c.rifle([(0, "load"), (0.62, "load", (0.1, -0.1, 0.1, 0.2, 0, 0.3)), (0.80, "load", (0.2, 0.3, -0.3, -0.4, 0.8, 1.2)), (1.16, "carry", (-0.2, 0.4, -0.7, -1.2, 0.8, 1.2)), (1.28, "carry", (0, -0.1, 0.12, 0.2, -0.1, -0.2)), (1.40, "carry")])
    h, l, s, end = bolt_close(c, P, 0.42, 1.0, "grip_carry")
    look(c, [(0, GAZE), (0.32, (-5.0, 0.2, 0)), (0.66, (-5.2, -0.8, -0.5)), (0.84, (-4.2, -0.4, 0.2)), (1.18, (0.35, 0.1, 0)), (1.40, (0, 0, 0))])
    c.right([(0, P.get("pocket")), (0.10, P.get("way_out")), (0.24, P.get("knob_back", dp=(-1.0, 3.2, -1.5), open_=0.55), 0.4), (0.36, P.get("knob_back"), 1)] + h + [(1.40, P.get("grip_carry"))])
    c.scalar("bolt_lift", [(0, 1)] + l)
    c.scalar("bolt_slide", [(0, 1)] + s)
    c.pad("r", PINCH, 0.36, 0.44)
    feed_track(c, 0.47, 0.82)
    add(c, bolt_rifle(0.0, 0.1, 0.42, 0.795)[5:])
    return c


def inspect(P):
    c = Clip("inspect", 5.2, "carry")
    hold_left(c, P)
    c.rifle([(0, "carry"), (0.12, "carry", (0.3, 0.3, -0.6, -1, 0.6, 1)), (0.70, (31, 9.5, -13.0, 10, -38, -26)), (1.05, (31, 9.2, -13.2, 9, -37, -24)), (1.75, (32, 10.5, -13.8, 6, -31, 22)), (2.10, (32, 10.8, -13.6, 5, -32, 14)), (2.55, SHOW, (-3, -2.5, 2.5, 5, -3, -8)),
             (3.45, SHOW, (-4.2, -3.2, 3.4, 7, -4, -13)), (4.05, SHOW, (-1, -0.5, 0.5, 1, -1, -2)), (4.75, "carry", (-0.2, 0.4, -0.6, -1, 0.7, 1)), (4.95, "carry", (0, -0.1, 0.15, 0.25, -0.1, -0.2)), (5.2, "carry")])
    h1, l1, s1, stop = bolt_open(c, P, 1.95, 1.15, "grip_carry")
    c.events = [e for e in c.events if e["name"] != "case_out"]
    h2, l2, s2, end = bolt_close(c, P, 3.55, 1.1, "grip_carry", feed=False)
    c.right([(0, P.get("grip_carry"))] + h1 + [(stop + 0.25, P.get("knob_back"), 1), (3.3, P.get("knob_back", dq=dict(middle_f1=-4, ring_f1=-5, pinky_f1=-6)), 1)] + h2 + [(5.2, P.get("grip_carry"))])
    c.scalar("bolt_lift", l1 + l2)
    c.scalar("bolt_slide", s1 + s2)
    c.pad("r", PINCH, stop - 0.05, 3.57)
    add(c, bolt_rifle(1.95 + 0.32, stop, 3.55, 3.55 + 0.41, 1.1, 0.8))
    return c


def dry_fire(P):
    c = Clip("dry_fire", 0.40, "aim")
    add(c, [(0, np.zeros(6)), (0.03, (0.05, 0.02, -0.08, -0.22, 0.05, 0.25)), (0.09, (0, 0, 0.03, 0.08, 0, -0.08)), (0.2, np.zeros(6))])
    c.scalar("trigger", [(0, 0), (0.03, 1), (0.20, 1), (0.34, 0)])
    c.S["cocked"][1:] = 0
    c.ev(0.017, "click")
    hold_left(c, P)
    c.right([(0, P.get("grip_trigger")), (0.4, P.get("grip_trigger"))])
    c.pad("r", "middle2 middle3 ring3 pinky3 index3", 0, c.T)
    return c


def dry_fire_carry(P):
    c = dry_fire(P)
    d = Clip("dry_fire_carry", 0.40, "carry")
    d.S, d.events = c.S, c.events
    d.R = d.R + (c.R - AIM) * 1.5
    hold_left(d, P)
    d.right([(0, P.get("grip_carry"))])
    d.pad("r", GRIPP, 0, d.T)
    return d


def scope_check(P):
    c = Clip("scope_check", 2.6, "carry")
    hold_left(c, P)
    c.rifle([(0, "carry"), (0.10, "carry", (0.3, 0.2, -0.5, -0.8, 0.5, 0.8)), (0.60, (30, 13.5, -14.0, 3, -19, -9)), (1.1, (30, 13.2, -13.9, 3.4, -19.5, -10)), (1.6, (30, 13.4, -14.0, 3, -19, -9)), (2.2, "carry", (-0.2, 0.3, -0.5, -0.8, 0.5, 0.8)), (2.6, "carry")])
    r = P.get("scope_ring")
    c.right([(0, P.get("grip_carry")), (0.20, P.get("grip_carry", dp=(1.5, 3.0, 2.0), open_=0.5)), (0.52, P.get("scope_ring", dp=(-0.8, 1.6, 0.4), open_=0.4)), (0.66, r), (0.80, r), (1.12, P.get("scope_ring", dp=(0, -0.5, 0.45), dr=(-16, 0, 0))), (1.28, P.get("scope_ring", dp=(0, -0.5, 0.45), dr=(-16, 0, 0))),
             (1.52, r), (1.62, r), (1.80, P.get("scope_ring", dp=(-1.0, 2.2, -0.6), open_=0.5)), (2.15, P.get("grip_carry", dp=(0.8, 1.5, 0.8), open_=0.45)), (2.36, P.get("grip_carry")), (2.6, P.get("grip_carry"))])
    c.scalar("mag_ring", [(0.80, 0), (1.12, 0.12), (1.28, 0.12), (1.52, 0)])
    c.pad("r", "index3 middle3 thumb3", 0.68, 1.60)
    c.ev(0.82, "ring")
    return c


ALL = dict(idle=idle, walk=walk, run=run, run_in=run_in, run_out=run_out, aim_hold=aim_hold, fire=fire, fire_carry=fire_carry, bolt_aim=bolt_aim, bolt_carry=bolt_carry, reload_start=reload_start, reload_round=reload_round,
           reload_end=reload_end, inspect=inspect, dry_fire=dry_fire, dry_fire_carry=dry_fire_carry, scope_check=scope_check, lower=lower, **{"raise": raise_})


def export():
    files = [OUT / f"{n}.npz" for n in ALL if (OUT / f"{n}.npz").exists()]
    nb = len(RG.BONES)
    lay = {"rifle": 0, "scalars": 7, "cart": 7 + len(SCALARS), "case": 14 + len(SCALARS), "arm_r": 21 + len(SCALARS), "arm_l": 21 + len(SCALARS) + nb * 7}
    stride = lay["arm_l"] + nb * 7
    doc = {"version": 1, "fps": FPS, "stride": stride, "bin": "anims.bin", "bones_r": [n if n == "root" else n + "_r" for n in RG.NAME], "bones_l": [n if n == "root" else n + "_l" for n in RG.NAME], "parent": RG.PARENT.tolist(),
           "layout": lay, "scalars": SCALARS, "states": {"carry": "idle", "aim": "aim_hold", "load": "reload_round", "run": "run"}, "clips": {}}
    first, data = 0, []
    for f in files:
        z = np.load(f, allow_pickle=True)
        d, m = z["data"], json.loads(str(z["meta"]))
        assert d.shape[1] == stride, (f, d.shape, stride)
        doc["clips"][f.stem] = {"first": first, "frames": len(d), **m}
        first += len(d)
        data.append(d)
    data = np.concatenate(data)
    assert np.isfinite(data).all()
    for folder in (RG.BUILD, GAME):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "anims.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
        data.tofile(folder / "anims.bin")
    print(f"{len(files)} clips, {first} frames, {first / FPS:.1f} s, {data.nbytes / 2**20:.1f} MB")


def main():
    names = [a for a in sys.argv[1:] if not a.startswith("--")] or list(ALL)
    rough = "--rough" in sys.argv
    OUT.mkdir(parents=True, exist_ok=True)
    P, hands = Poses(), {s: C.Hand(s) for s in "rl"}
    F = None if rough else FL.Fields()
    for n in names:
        t = time.time()
        c = ALL[n](P)
        c.refine(hands, F, 0 if rough else 160)
        d = c.bake(hands)
        ev = sorted(c.events, key=lambda e: e["t"])
        np.savez_compressed(OUT / f"{n}.npz", data=d, meta=json.dumps({"loop": c.loop, "from": c.base, "to": c.to, "events": ev, "blend_in": 0.0, "blend_out": 0.0}), report=json.dumps(c.report),
                            Hr=c.hands["r"][0], Qr=c.hands["r"][1], Hl=c.hands["l"][0], Ql=c.hands["l"][1])
        print(f"{n:15s} {c.n:4d} frames {time.time() - t:5.1f} s  {json.dumps(c.report)}", flush=True)
    export()


if __name__ == "__main__":
    main()
