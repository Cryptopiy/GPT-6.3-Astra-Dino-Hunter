"""Grips: start poses, contact pads and rifle state of every hand pose. python Assets/hands/solver/grips.py [names] -> Assets/build/hands/grips.npz"""
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import contact as C  # noqa: E402
import fields as FL  # noqa: E402
import rig as RG  # noqa: E402
from contact import frame  # noqa: E402

P = RG.params
OUT = RG.BUILD / "grips.npz"
K0 = np.array([7.45, 4.05, 2.25])


def knob(lift, slide):
    M = FL.bolt_tf([lift], [slide], "cpu")[0].numpy()
    return M[:3, :3] @ K0 + M[:3, 3]


def kn(lift, slide, off, x, z, roll_with=0.6):
    """Hand start pose near the knob: off = wrist from the knob, given for the closed bolt; turns partly with the lift."""
    a = np.radians(60 * lift * roll_with)
    R = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    return frame(R @ np.array(x, float), R @ np.array(z, float), knob(lift, slide) + R @ np.array(off, float))


def cart_at(base, axis, up=(0, 0, 1)):
    x = np.array(axis, float)
    x /= np.linalg.norm(x)
    return frame(x, up, base)


def G(side, H, q, pads, **k):
    return dict(side=side, H=H, q=q, pads=pads, **k)


grip_pads = dict(middle2=.8, middle3=1.2, ring2=.6, ring3=1.2, pinky2=.4, pinky3=1.1, palm_mid=1, palm_top=.7, heel_ulnar=.4)
kq = dict(index=(38, 58, 28, 2), middle=(48, 62, 30, 0), ring=(56, 66, 32, -2), pinky=(60, 62, 30, -6), thumb=(6, 4, 12, 22, 26))


def kat(lift, slide, off):
    """Contact point on the ball, given for the closed bolt; stays on the same side of the hand while the handle turns up."""
    a = np.radians(60 * lift * 0.6)
    R = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    o = np.array(off, float)
    return tuple(knob(lift, slide) + R @ (o / np.linalg.norm(o) * 1.16))


def kp(lift, slide):
    """Index finger bent around the front of the ball, thumb behind and above it, middle finger under it."""
    return {"index3": (1.2, kat(lift, slide, (0.80, 0.35, -0.15)), "bolt"), "thumb3": (1.2, kat(lift, slide, (-0.75, 0.55, 0.40)), "bolt"), "middle3": (.5, kat(lift, slide, (0.45, 0.3, -0.85)), "bolt")}


KX, KZ, KO = (0.55, -0.68, 0.42), (0.74, 0.62, -0.10), (-5.2, 9.0, -2.8)


def FH(x):
    return np.array([[.73, .57, .38, x], [.60, -.80, .05, -5.9], [.34, .19, -.92, -3.0], [0, 0, 0, 1.0]])


FQ = P(index=(44, 52, 24, 6), middle=(46, 54, 26, 0), ring=(48, 55, 27, -4), pinky=(48, 52, 26, -8), thumb=(-2, -8, 0, 8, 6))
FP = {"index2": .5, "middle2": .5, "ring2": .5, "palm_top": 1, "palm_mid": .6, "thumb2": .5, "web": .4}

# a cartridge between the thumb (right side) and two fingers (on top)
CH, CE = cart_at((9.0, 9.6, 8.2), (0.93, -0.30, -0.20)), cart_at((12.1, 2.5, 6.95), (0.965, -0.215, -0.15))
CP = cart_at((13.0, 0.56, 4.08), (1, 0, 0))
CQ = dict(index=(44, 44, 20, 0), middle=(48, 44, 20, 0), ring=(62, 62, 30, -2), pinky=(66, 60, 28, -6), thumb=(16, 4, 14, 18, 16))


def cp(M):
    at = lambda *v: tuple(M[:3, :3] @ np.array(v, float) + M[:3, 3])
    return {"index3": (1.2, at(4.6, -0.20, 0.64), "cart"), "middle3": (1, at(2.6, -0.15, 0.66), "cart"), "thumb3": (1.3, at(2.9, 0.64, -0.10), "cart")}


GRIPS = {
    # right hand on the pistol grip
    "grip_carry": G("r", frame((0.91, -0.22, -0.35), (0.22, 0.95, 0.10), (-8.3, 3.9, 3.4)), P(index=(30, 18, 8, 6), middle=(56, 66, 34, 0), ring=(60, 70, 36, -2), pinky=(60, 66, 34, -6), thumb=(-4, -4, 0, 10, 12)),
                    {**grip_pads, "index3": (1, (12.3, 2.85, 1.7)), "index2": .3, "thumb3": (1, (1.0, 1.5, 4.3)), "web": (.6, (-2.0, 1.2, 4.2))}, again=True),
    "grip_ready": G("r", None, dict(thumb=(26, -14, 18, 24, 26)), {**grip_pads, "index3": (1, (12.3, 2.85, 1.7)), "index2": .3, "thumb3": (1.2, (1.6, -1.9, 3.0)), "web": (.6, (-1.6, 0.3, 4.2))}, base="grip_carry"),
    "grip_trigger": G("r", None, dict(index=(36, 50, 22, 2), thumb=(26, -14, 18, 24, 26)), {**grip_pads, "index3": (1.5, (9.35, 0.1, -0.95), "trigger"), "thumb3": (1.2, (1.6, -1.9, 3.0)), "web": (.6, (-1.6, 0.3, 4.2))}, base="grip_carry"),
    # the bolt
    "knob_closed": G("r", kn(0, 0, KO, KX, KZ), P(**kq), kp(0, 0), lift=0),
    "knob_lifted": G("r", kn(1, 0, KO, KX, KZ), P(**kq), kp(1, 0), lift=1),
    "knob_back": G("r", kn(1, 1, KO, KX, KZ), P(**kq), kp(1, 1), lift=1, slide=1),
    "knob_forward": G("r", kn(1, 0, (-7.8, 6.2, -1.2), (0.86, -0.42, 0.28), (0.30, 0.86, 0.35)), P(index=(30, 44, 22, 4), middle=(38, 50, 24, 0), ring=(46, 55, 26, -2), pinky=(50, 52, 25, -6), thumb=(4, 0, 4, 12, 14)), {"index3": (.8, kat(1, 0, (0.2, 0.5, 0.85)), "bolt"), "thumb3": (1.3, kat(1, 0, (-0.95, 0.25, 0.05)), "bolt")}, lift=1),
    "knob_down": G("r", kn(0, 0, (-6.8, 5.4, 4.2), (0.80, -0.25, -0.52), (0.42, 0.62, 0.62)), P(index=(26, 38, 18, 4), middle=(30, 42, 20, 0), ring=(38, 46, 22, -2), pinky=(42, 46, 22, -6), thumb=(6, -2, 6, 16, 16)), {"index3": (.9, kat(0, 0, (0.45, 0.55, 0.6)), "bolt"), "thumb3": (1.2, kat(0, 0, (-0.70, 0.35, 0.65)), "bolt")}, lift=0),
    "knob_style09": G("r", frame((-0.80, -0.50, 0.30), (0.05, 0.42, 0.90), K0 + [9.2, 7.0, -3.2]), P(index=(30, 36, 18, 2), middle=(48, 58, 28, 0), ring=(56, 62, 30, -2), pinky=(58, 60, 30, -6), thumb=(6, 2, 10, 14, 18)),
                      {"index3": (1.0, tuple(K0 + [0.75, 0.1, 0.95]), "bolt"), "thumb3": (1.2, tuple(K0 + [-0.75, 0.75, -0.50]), "bolt")}, lift=0),
    # cartridges
    "round_hold": G("r", frame((0.62, -0.70, -0.35), (0.30, -0.20, 0.93), (3.2, 15.5, 9.8)), P(**CQ), cp(CH), lift=1, slide=1, cart=CH),
    "round_enter": G("r", frame((0.70, -0.62, -0.36), (0.34, -0.16, 0.92), (4.6, 9.6, 9.6)), P(**CQ), cp(CE), lift=1, slide=1, cart=CE),
    "round_press": G("r", frame((0.66, -0.66, 0.05), (0.10, 0.18, 0.98), (7.6, 7.6, 7.2)), P(index=(44, 66, 32, 4), middle=(50, 68, 32, 0), ring=(56, 70, 34, -2), pinky=(58, 66, 32, -6), thumb=(4, -10, 10, 10, 12)),
                     {"thumb_tip": (1.6, (15.2, 0.6, CP[2, 3] + 0.70), "cart"), "index3": .2}, lift=1, slide=1, cart=CP),
    # scope
    "scope_ring": G("r", frame((0.62, -0.72, 0.30), (0.45, 0.62, 0.64), (2.0, 9.5, 8.6)), P(index=(34, 40, 18, 2), middle=(38, 42, 20, 0), ring=(48, 50, 24, -2), pinky=(54, 52, 26, -6), thumb=(16, 0, 14, 18, 18)),
                    {"index3": (1, (9.55, 0.4, 12.1)), "middle3": (.6, (10.6, 0.9, 11.8)), "thumb3": (1, (9.3, 1.2, 8.5))}),
    # left hand under the fore-end
    "fore": G("l", FH(34.0), FQ, {**FP, "thumb3": (1.2, (44.5, -1.9, 4.2)), "index3": (1, (41.5, 1.9, 4.3)), "middle3": (1, (39.3, 2.0, 4.2)), "ring3": (1, (37.0, 2.0, 4.0)), "pinky3": (.8, (35.0, 2.1, 3.6))}),
    "fore_mid": G("l", FH(22.0), FQ, {**FP, "thumb3": (1.2, (32.5, -2.3, 3.9)), "index3": (1, (29.5, 2.3, 4.0)), "middle3": (1, (27.3, 2.4, 3.9)), "ring3": (1, (25.0, 2.5, 3.7)), "pinky3": (.8, (23.0, 2.5, 3.3))}),
}


def solve_grips(names, hands, F, it=300, have=None):
    """Grips with a "base" start from the finished pose of that grip."""
    res = dict(have or {})
    late = [k for k in names if "base" in GRIPS[k]]
    if late and len(late) < len(names):
        res = solve_grips([k for k in names if k not in late], hands, F, it, res)
        return solve_grips(late, hands, F, it, res)
    for k in late:
        g = GRIPS[k]
        H, q = res[g["base"]]
        q = q.copy()
        for f, v in g["q"].items():
            for s_, x in zip(("f1", "a1", "t1", "f2", "f3") if f == "thumb" else ("f1", "f2", "f3", "a1", "t1"), v):
                q[RG.PI[f"{f}_{s_}"]] = x
        GRIPS[k] = {**g, "H": H, "q": q}
    for k in names:                                            # a good earlier pose is the best start
        if GRIPS[k].get("again") and k in res:
            GRIPS[k] = {**GRIPS[k], "H": res[k][0], "q": res[k][1], "base": k}
    for side in "rl":
        n = [k for k in names if GRIPS[k]["side"] == side]
        for with_cart in (False, True):
            g = [k for k in n if ("cart" in GRIPS[k]) == with_cart]
            if not g:
                continue
            B = len(g)
            st = C.state(B, lift=[GRIPS[k].get("lift", 0) for k in g], slide=[GRIPS[k].get("slide", 0) for k in g])
            if with_cart:
                st["cart"] = C.ten(np.stack([GRIPS[k]["cart"] for k in g]))
            pads = {}
            for i, k in enumerate(g):
                for p, v in GRIPS[k]["pads"].items():
                    v = v if isinstance(v, tuple) else (v,)
                    key = p + ("@" + v[2] if len(v) > 2 else "")
                    d = pads.setdefault(key, dict(w=np.zeros(B), at=np.zeros((B, 3)), wat=np.zeros(B), part=v[2] if len(v) > 2 else None))
                    d["w"][i] = v[0]
                    if len(v) > 1 and v[1] is not None:
                        d["at"][i], d["wat"][i] = v[1], 1.0
            H, q, rep = C.solve(hands[side], F, np.stack([GRIPS[k]["H"] for k in g]), np.stack([GRIPS[k]["q"] for k in g]), st, pads, it=it, sig_t=np.array([0.5 if "base" in GRIPS[k] else 3.0 for k in g]), sig_r=np.array([4.0 if "base" in GRIPS[k] else 18.0 for k in g]), sig_q=16.0)
            for i, k in enumerate(g):
                res[k] = (H[i], q[i])
                RES.append(k)
                print(f"{k:13s} pen {rep['pen_mm'][i]:.2f} | " + "  ".join(f"{p} {rep[p][i]:.2f}" for p in pads if pads[p]["w"][i] > 0), flush=True)
            save({**(load() if OUT.exists() else {}), **{k: res[k] for k in g}})
    return res


RES = []


def save(r):
    tmp = OUT.with_suffix(".tmp.npz")
    np.savez(tmp, **{"H_" + k: v[0] for k, v in r.items()}, **{"q_" + k: v[1] for k, v in r.items()}, key=json.dumps(KEYS | {k: key(k) for k in RES}))
    tmp.replace(OUT)


def key(k):
    """Grips are solved again only when their definition or the shapes changed."""
    g = GRIPS0[k]
    f = [int((RG.BUILD / n).stat().st_mtime) for n in ("rifle_field.npz", f"proxy_{g['side']}.npz") if (RG.BUILD / n).exists()]
    return hashlib.md5((repr(g) + (key(g["base"]) if "base" in g else "") + repr(f)).encode()).hexdigest()


def load():
    with np.load(OUT) as z:
        return {k[2:]: (z[k], z["q_" + k[2:]]) for k in z.files if k.startswith("H_")}


GRIPS0 = {k: dict(v) for k, v in GRIPS.items()}
KEYS = {}
if OUT.exists():
    with np.load(OUT) as _z:
        KEYS = json.loads(str(_z["key"])) if "key" in _z.files else {}

if __name__ == "__main__":
    names = sys.argv[1:] or [k for k in GRIPS if KEYS.get(k) != key(k)]
    print("to solve:", names, flush=True)
    if names:
        F = FL.Fields()
        hands = {s: C.Hand(s) for s in "rl"}
        t = time.time()
        solve_grips(names, hands, F, 450, load() if OUT.exists() else {})
        print("seconds", round(time.time() - t))
