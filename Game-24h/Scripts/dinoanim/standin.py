"""Stand-in dinosaurs for animation work: rig.json (contract Docs/DINO_RIG.md) + body.dmesh (lofted tubes, smooth weights).

    python Scripts/dinoanim/standin.py [species ...]      -> Work/anim/standin/<species>/{rig.json,body.dmesh}

Only for testing movement before the sculptor's animals exist. File space: metres, X forward, Y left, Z up.
"""
import json, os, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
import dmesh

# side view joints (x, z); lateral y separately. r = (half width, half height) of the body at trunk stations
SP = {}
SP["triceratops"] = dict(mass=7500, quad=True,
    hips=(0, 2.38), spine=[(.45, 2.5), (.92, 2.58), (1.42, 2.56), (1.92, 2.46)], neck=[(2.46, 2.30), (2.74, 2.25), (3.02, 2.23)], head=(3.3, 2.24),
    jaw=(3.55, 1.80), eye=(4.05, 2.26, .36), snout=(5.05, 1.62), mouth=(4.86, 1.38), throat=(2.95, 1.7), belly=(.95, 1.55), tail0=(-.40, 2.36), tip=(-3.44, 1.46), tail_drop=.25,
    hind=[(0, 2.38, .48), (.26, 1.34, .56), (-.22, .50, .52), (-.06, .15, .52), (.24, .04, .54)],
    fore=[(2.05, 2.25, .42), (2.38, 1.76, .52), (2.06, 1.14, .62), (2.20, .44, .54), (2.32, .14, .54), (2.60, .04, .56)],
    trunk=[(-.75, 2.18, .42, .46), (-.3, 2.12, .62, .74), (.2, 2.05, .85, .98), (.9, 1.98, 1.02, 1.08), (1.6, 1.98, .98, 1.05), (2.15, 2.0, .80, .88), (2.6, 2.02, .58, .62), (3.1, 2.05, .42, .5)],
    headr=[(3.1, 2.1, .36, .46), (3.6, 2.06, .40, .46), (4.05, 1.98, .36, .42), (4.5, 1.84, .24, .34), (4.85, 1.70, .13, .24), (5.05, 1.55, .05, .1)], jawr=[(3.5, 1.72, .26, .12), (4.1, 1.56, .22, .11), (4.6, 1.46, .12, .08), (4.78, 1.42, .05, .04)],
    legr=[.52, .38, .24, .24, .22], armr=[.40, .36, .27, .20, .20, .19], tailr=.38, frill=True)
SP["trex"] = dict(mass=7800, quad=False,
    hips=(0, 3.15), spine=[(.5, 3.24), (1.05, 3.32), (1.6, 3.38), (2.15, 3.40)], neck=[(2.68, 3.46), (2.98, 3.56), (3.28, 3.66), (3.56, 3.72)], head=(3.84, 3.72),
    jaw=(4.0, 3.45), eye=(4.45, 3.86, .28), snout=(5.25, 3.42), mouth=(5.08, 3.24), throat=(3.2, 3.1), belly=(1.0, 2.5), tail0=(-.6, 3.16), tip=(-6.8, 2.75), tail_drop=-.35,
    hind=[(0, 3.12, .44), (.62, 1.95, .52), (.06, .85, .42), (.40, .15, .42), (.95, .05, .46)],
    fore=[(2.2, 3.08, .40), (2.45, 2.78, .48), (2.28, 2.46, .50), (2.52, 2.30, .46), (2.68, 2.22, .44), (2.86, 2.14, .42)],
    trunk=[(-.8, 3.08, .46, .58), (-.2, 3.02, .62, .78), (.5, 2.98, .72, .88), (1.2, 2.95, .76, .92), (1.8, 3.02, .70, .82), (2.35, 3.18, .54, .64), (2.85, 3.38, .40, .52), (3.35, 3.52, .36, .48), (3.8, 3.62, .34, .46)],
    headr=[(3.7, 3.72, .32, .40), (4.1, 3.80, .38, .38), (4.5, 3.76, .32, .34), (4.95, 3.62, .22, .28), (5.2, 3.52, .13, .18)], jawr=[(3.95, 3.40, .30, .14), (4.5, 3.32, .25, .12), (4.95, 3.26, .17, .09), (5.15, 3.26, .08, .05)],
    legr=[.56, .34, .20, .17, .13], armr=[.2, .15, .09, .07, .06, .03], tailr=.50)
SP["gallimimus"] = dict(mass=440, quad=False,
    hips=(0, 1.74), spine=[(.22, 1.78), (.46, 1.81), (.72, 1.83), (.98, 1.84)], neck=[(1.20, 1.87), (1.36, 1.96), (1.49, 2.12), (1.58, 2.31), (1.64, 2.51), (1.70, 2.69)], head=(1.79, 2.83),
    jaw=(1.85, 2.77), eye=(1.93, 2.86, .06), snout=(2.18, 2.74), mouth=(2.16, 2.70), throat=(1.5, 1.95), belly=(.45, 1.52), tail0=(-.25, 1.75), tip=(-3.5, 1.62), tail_drop=-.12,
    hind=[(0, 1.72, .15), (.42, 1.22, .19), (.0, .62, .14), (.19, .075, .14), (.42, .02, .15)],
    fore=[(.95, 1.70, .15), (1.08, 1.60, .19), (.95, 1.34, .20), (1.18, 1.20, .17), (1.33, 1.13, .16), (1.50, 1.06, .15)], fingers=3,
    trunk=[(-.35, 1.70, .12, .15), (-.1, 1.68, .20, .24), (.2, 1.66, .24, .28), (.55, 1.66, .25, .28), (.9, 1.72, .20, .23), (1.15, 1.83, .12, .15), (1.34, 1.95, .085, .10), (1.48, 2.12, .07, .08), (1.57, 2.31, .062, .07), (1.63, 2.51, .058, .064), (1.70, 2.69, .055, .06), (1.80, 2.82, .055, .06)],
    headr=[(1.74, 2.82, .06, .065), (1.86, 2.85, .075, .075), (1.96, 2.83, .06, .06), (2.08, 2.79, .035, .035), (2.18, 2.76, .018, .015)], jawr=[(1.84, 2.77, .05, .025), (2.0, 2.745, .035, .02), (2.17, 2.73, .014, .01)],
    legr=[.19, .11, .055, .042, .03], armr=[.08, .06, .035, .03, .025, .01], tailr=.13)
SP["parasaurolophus"] = dict(mass=3200, quad=True,
    hips=(0, 2.35), spine=[(.42, 2.46), (.88, 2.54), (1.34, 2.52), (1.78, 2.40)], neck=[(2.15, 2.28), (2.42, 2.32), (2.66, 2.44), (2.86, 2.60)], head=(3.04, 2.74),
    jaw=(3.12, 2.60), eye=(3.24, 2.78, .13), snout=(3.80, 2.42), mouth=(3.74, 2.34), throat=(2.45, 2.0), belly=(.9, 1.75), tail0=(-.45, 2.34), tip=(-4.9, 1.95), tail_drop=-.15,
    hind=[(0, 2.32, .34), (.40, 1.42, .42), (-.12, .58, .34), (.08, .12, .34), (.40, .03, .36)],
    fore=[(1.72, 2.1, .28), (2.02, 1.66, .36), (1.76, 1.12, .40), (1.92, .48, .32), (1.98, .12, .32), (2.14, .03, .33)],
    trunk=[(-.65, 2.24, .28, .42), (-.2, 2.12, .44, .66), (.35, 2.02, .56, .76), (.95, 1.98, .60, .78), (1.5, 2.02, .50, .66), (1.95, 2.12, .34, .44), (2.3, 2.22, .24, .30), (2.6, 2.36, .20, .25), (2.85, 2.55, .17, .22), (3.04, 2.70, .15, .20)],
    headr=[(2.95, 2.70, .13, .19), (3.2, 2.68, .15, .20), (3.45, 2.56, .11, .14), (3.65, 2.47, .13, .09), (3.8, 2.42, .10, .05)], jawr=[(3.1, 2.56, .11, .08), (3.4, 2.44, .09, .07), (3.7, 2.37, .09, .04), (3.77, 2.36, .06, .02)],
    legr=[.40, .26, .14, .14, .12], armr=[.22, .17, .11, .08, .08, .07], tailr=.36, crest=True)
SP["deinonychus"] = dict(mass=75, quad=False,
    hips=(0, .82), spine=[(.10, .835), (.21, .855), (.33, .875), (.44, .89)], neck=[(.54, .91), (.60, .97), (.64, 1.05), (.69, 1.12)], head=(.75, 1.17),
    jaw=(.78, 1.14), eye=(.85, 1.19, .045), snout=(1.07, 1.11), mouth=(1.05, 1.085), throat=(.6, .93), belly=(.2, .72), tail0=(-.12, .82), tip=(-2.25, .90), tail_drop=-.03,
    hind=[(0, .80, .085), (.20, .55, .11), (-.02, .25, .08), (.09, .045, .08), (.20, .015, .085)],
    fore=[(.42, .82, .08), (.50, .77, .10), (.36, .66, .12), (.55, .60, .11), (.66, .56, .10), (.76, .52, .09)], fingers=3, sickle=True,
    trunk=[(-.16, .80, .065, .08), (-.04, .79, .10, .12), (.10, .78, .115, .135), (.26, .79, .115, .135), (.42, .83, .095, .115), (.53, .89, .07, .085), (.60, .97, .055, .065), (.65, 1.06, .05, .058), (.72, 1.14, .05, .055)],
    headr=[(.70, 1.15, .05, .055), (.79, 1.175, .06, .058), (.88, 1.16, .048, .05), (.98, 1.135, .032, .035), (1.06, 1.12, .018, .02)], jawr=[(.77, 1.13, .045, .02), (.9, 1.105, .035, .016), (1.04, 1.095, .015, .01)],
    legr=[.095, .06, .03, .026, .02], armr=[.05, .04, .026, .022, .016, .006], tailr=.075)
SP["pachycephalosaurus"] = dict(mass=410, quad=False,
    hips=(0, 1.32), spine=[(.2, 1.35), (.42, 1.38), (.64, 1.40), (.86, 1.41)], neck=[(1.05, 1.43), (1.16, 1.50), (1.25, 1.59), (1.33, 1.68)], head=(1.42, 1.74),
    jaw=(1.47, 1.68), eye=(1.57, 1.75, .09), snout=(1.86, 1.60), mouth=(1.84, 1.56), throat=(1.2, 1.4), belly=(.4, 1.1), tail0=(-.22, 1.32), tip=(-2.55, 1.12), tail_drop=-.06,
    hind=[(0, 1.30, .16), (.29, .84, .20), (-.02, .36, .15), (.12, .07, .15), (.30, .02, .16)],
    fore=[(.82, 1.27, .14), (.94, 1.16, .17), (.84, .98, .18), (.98, .88, .16), (1.06, .83, .15), (1.15, .78, .14)],
    trunk=[(-.3, 1.28, .14, .17), (-.08, 1.25, .22, .27), (.2, 1.22, .28, .32), (.5, 1.22, .28, .32), (.8, 1.29, .22, .25), (1.02, 1.40, .14, .17), (1.17, 1.52, .11, .13), (1.3, 1.65, .10, .12)],
    headr=[(1.3, 1.70, .10, .12), (1.45, 1.78, .13, .15), (1.58, 1.76, .12, .14), (1.72, 1.67, .07, .08), (1.85, 1.61, .035, .04)], jawr=[(1.45, 1.65, .09, .04), (1.65, 1.60, .06, .03), (1.82, 1.58, .025, .015)],
    legr=[.20, .12, .065, .055, .04], armr=[.09, .06, .04, .03, .025, .01], tailr=.17)
SP["ankylosaurus"] = dict(mass=6000, quad=True,
    hips=(0, 1.42), spine=[(.45, 1.50), (.92, 1.54), (1.40, 1.50), (1.88, 1.38)], neck=[(2.30, 1.24), (2.50, 1.18), (2.70, 1.12)], head=(2.90, 1.08),
    jaw=(3.0, .92), eye=(3.18, 1.08, .24), snout=(3.62, .86), mouth=(3.56, .78), throat=(2.6, .85), belly=(.95, .80), tail0=(-.45, 1.38), tip=(-3.6, .75), tail_drop=.05,
    hind=[(0, 1.38, .55), (.24, .82, .66), (-.10, .32, .62), (.04, .10, .62), (.28, .03, .64)],
    fore=[(1.85, 1.22, .55), (2.08, .98, .66), (1.86, .62, .74), (1.98, .28, .68), (2.08, .09, .68), (2.28, .03, .70)],
    trunk=[(-.8, 1.30, .45, .34), (-.3, 1.22, .85, .55), (.3, 1.15, 1.12, .66), (.95, 1.12, 1.22, .70), (1.6, 1.10, 1.08, .62), (2.1, 1.06, .74, .48), (2.5, 1.05, .44, .34), (2.85, 1.02, .34, .28)],
    headr=[(2.8, 1.03, .32, .26), (3.1, 1.02, .34, .25), (3.4, .95, .26, .20), (3.62, .87, .14, .10)], jawr=[(2.98, .86, .26, .10), (3.3, .80, .2, .08), (3.56, .79, .1, .05)],
    legr=[.38, .28, .20, .20, .18], armr=[.30, .26, .20, .17, .17, .16], tailr=.30, club=True)

SEG = 16


def build(name):
    s = SP[name]; bones = []; ix = {}
    def add(n, parent, p):
        ix[n] = len(bones); bones.append({"name": n, "parent": ix[parent] if parent else -1, "pos": [float(x) for x in p], "quat": [1, 0, 0, 0]})
    mid = lambda xz: (xz[0], 0, xz[1])
    add("root", None, (0, 0, 0)); add("hips", "root", mid(s["hips"]))
    p = "hips"
    for i, q in enumerate(s["spine"]): add(f"spine_{i+1:02d}", p, mid(q)); p = f"spine_{i+1:02d}"
    for i, q in enumerate(s["neck"]): add(f"neck_{i+1:02d}", p, mid(q)); p = f"neck_{i+1:02d}"
    add("head", p, mid(s["head"])); add("jaw", "head", mid(s["jaw"]))
    ex, ez, ey = s["eye"]
    for sd, sg in (("l", 1), ("r", -1)):
        add(f"eye_{sd}", "head", (ex, sg * ey, ez)); add(f"lid_{sd}", "head", (ex, sg * ey, ez))
    add("throat", f"neck_{max(1, len(s['neck'])//2):02d}", mid(s["throat"]))
    markers = {"snout": [s["snout"][0], 0, s["snout"][1]], "mouth": [s["mouth"][0], 0, s["mouth"][1]], "tail_tip": [s["tip"][0], 0, s["tip"][1]], "nostril": [s["snout"][0] - .05, 0, s["snout"][1] + .05]}
    mb = {"snout": "head", "mouth": "head", "tail_tip": "tail_10", "nostril": "head"}
    for sd, sg in (("l", 1), ("r", -1)):
        for n, pn, q in zip(("shoulder", "upperarm", "lowerarm", "hand", "finger"), ("spine_04", "shoulder", "upperarm", "lowerarm", "hand"), s["fore"]):
            add(f"{n}_{sd}", pn if n == "shoulder" else f"{pn}_{sd}", (q[0], sg * q[2], q[1]))
        q = s["fore"][5]; markers[f"fingertip_{sd}"] = [q[0], sg * q[2], q[1]]; mb[f"fingertip_{sd}"] = f"finger_{sd}"
        if not s["quad"]:
            f = s["fore"][4]
            for k in range(2, s.get("fingers", 2) + 1): add(f"finger{k}_{sd}", f"hand_{sd}", (f[0] - .01 * k, sg * (f[2] - .02 * s["hips"][1] / 1.7 * (k - 1)), f[1]))
    add("belly", "spine_02", mid(s["belly"]))
    t0, t1 = np.array(s["tail0"]), np.array(s["tip"]); p = "hips"; tail = []
    for i in range(11):
        t = i / 10; q = t0 + (t1 - t0) * t; q = (q[0], q[1] + s["tail_drop"] * 4 * t * (1 - t) * .5); tail.append(q)
        if i < 10: add(f"tail_{i+1:02d}", p, mid(q)); p = f"tail_{i+1:02d}"
    for sd, sg in (("l", 1), ("r", -1)):
        for n, pn, q in zip(("thigh", "shin", "foot", "toes"), ("hips", "thigh", "shin", "foot"), s["hind"]):
            add(f"{n}_{sd}", pn if n == "thigh" else f"{pn}_{sd}", (q[0], sg * q[2], q[1]))
        q = s["hind"][4]; markers[f"toetip_{sd}"] = [q[0], sg * q[2], q[1]]; mb[f"toetip_{sd}"] = f"toes_{sd}"
        q = s["hind"][3]; markers[f"heel_{sd}"] = [q[0] - .1 * s["hips"][1] / 2.4, sg * q[2], 0]; mb[f"heel_{sd}"] = f"foot_{sd}"
        if s.get("sickle"): q = s["hind"][3]; add(f"sickle_{sd}", f"foot_{sd}", (q[0], sg * (q[2] - .025), q[1] + .02))

    P, T, M, WB, WW = [], [], [], [], []; mats = ["Body", "Head", "Eye", "Horn", "LegL", "LegR"]
    def tube(st, mat, cap=True):
        """st: list of (pos3, half width, half height, [(bone, w)..])"""
        C = np.array([x[0] for x in st], float); base = sum(len(x) for x in P); n = len(st)
        D = np.gradient(C, axis=0); D /= np.linalg.norm(D, axis=1, keepdims=True) + 1e-9
        ring = []
        for i in range(n):
            u = np.array([0, 1., 0]); u -= D[i] * D[i].dot(u); u /= np.linalg.norm(u); v = np.cross(D[i], u)
            a = np.linspace(0, 2 * np.pi, SEG, endpoint=False)
            ring.append(C[i] + np.cos(a)[:, None] * u * st[i][1] + np.sin(a)[:, None] * v * st[i][2])
        V = np.concatenate(ring + ([C[:1] - D[:1] * st[0][1] * .5, C[-1:] + D[-1:] * st[-1][1] * .5] if cap else []))
        P.append(V)
        tr = []
        for i in range(n - 1):
            for k in range(SEG):
                a, b, c, d = i * SEG + k, i * SEG + (k + 1) % SEG, (i + 1) * SEG + k, (i + 1) * SEG + (k + 1) % SEG
                tr += [(a, b, d), (a, d, c)]
        if cap:
            for k in range(SEG): tr += [(n * SEG, (k + 1) % SEG, k), (n * SEG + 1, (n - 1) * SEG + k, (n - 1) * SEG + (k + 1) % SEG)]
        T.append(np.array(tr) + base); M.append(np.full(len(tr), mats.index(mat)))
        for i in list(range(n) for _ in [0])[0]:
            b = [ix[x] for x, _ in st[i][3]][:4]; w = [x for _, x in st[i][3]][:4]
            for _ in range(SEG): WB.append(b + [0] * (4 - len(b))); WW.append(w + [0] * (4 - len(w)))
        if cap:
            for i in (0, n - 1):
                b = [ix[x] for x, _ in st[i][3]][:4]; w = [x for _, x in st[i][3]][:4]; WB.append(b + [0] * (4 - len(b))); WW.append(w + [0] * (4 - len(w)))
    def chainw(x, chain):  # chain: list of (bone, start x) with x decreasing or increasing, smooth blend between bone centres
        xs = np.array([c[1] for c in chain]); o = np.argsort(xs); xs = xs[o]; names = [chain[i][0] for i in o]
        if x <= xs[0]: return [(names[0], 1.)]
        if x >= xs[-1]: return [(names[-1], 1.)]
        i = int(np.searchsorted(xs, x)) - 1; t = (x - xs[i]) / (xs[i + 1] - xs[i]); t = t * t * (3 - 2 * t)
        return [(names[i], 1 - t), (names[i + 1], t)]
    def dens(st, k):  # resample stations
        a = np.array(st, float); t = np.linspace(0, len(a) - 1, (len(a) - 1) * k + 1)
        from scipy.interpolate import PchipInterpolator
        return PchipInterpolator(np.arange(len(a)), a)(t)
    # trunk + neck: bone segment centres
    seq = ["hips"] + [f"spine_{i+1:02d}" for i in range(4)] + [f"neck_{i+1:02d}" for i in range(len(s["neck"]))] + ["head"]
    pos = [np.array(bones[ix[b]]["pos"]) for b in seq]
    cen = [(b, (pos[i][0] + pos[i + 1][0]) / 2 if i + 1 < len(seq) else pos[i][0] + .1 * s["hips"][1] / 2) for i, b in enumerate(seq)]; cen[0] = ("hips", 0.); cen = [("tail_01", s["tail0"][0] * 2.0)] + cen
    tube([((x, 0, z), hw, hh, chainw(x, cen)) for x, z, hw, hh in dens(s["trunk"], 4)], "Body")
    # tail
    tc = [("hips", 0.)] + [(f"tail_{i+1:02d}", (tail[i][0] + tail[i + 1][0]) / 2) for i in range(10)]
    st = []
    for t in np.linspace(0, 1, 31):
        i = min(int(t * 10), 9); f = t * 10 - i; q = np.array(tail[i]) * (1 - f) + np.array(tail[i + 1]) * f; r = s["tailr"] * ((1 - t) ** .8 * .94 + .06)
        st.append(((q[0], 0, q[1]), r * .85, r, chainw(q[0], tc)))
    tube(st, "Body")
    if s.get("club"): tube([((tail[10][0] + d, 0, tail[10][1]), r, r * .55, [("tail_10", 1.)]) for d, r in ((.35, .06), (.2, .2), (0, .33), (-.2, .28), (-.32, .1))], "Horn")
    hw = lambda b: [(b, 1.)]
    tube([((x, 0, z), a, b, hw("head")) for x, z, a, b in dens(s["headr"], 3)], "Head"); tube([((x, 0, z), a, b, hw("jaw")) for x, z, a, b in dens(s["jawr"], 3)], "Head")
    for sd, sg in (("l", 1), ("r", -1)):
        r = max(.018, s["eye"][2] * .2); tube([((ex + d * r, sg * (ey + .01), ez), r * w, r * w, hw(f"eye_{sd}")) for d, w in ((-.9, .4), (-.5, .85), (0, 1), (.5, .85), (.9, .4))], "Eye")
        for part, ch, rr, bn in ((s["hind"], None, s["legr"], ("thigh", "shin", "foot", "toes")), (s["fore"][1:] if s["quad"] else s["fore"][1:], None, s["armr"][1:], ("upperarm", "lowerarm", "hand", "finger"))):
            J = np.array([(q[0], sg * q[2], q[1]) for q in part]); st = []
            for i in range(4):
                for f in np.linspace(0, 1, 7)[(0 if i == 0 else 1):]:
                    c = J[i] * (1 - f) + J[i + 1] * f; r = rr[i] * (1 - f) + rr[i + 1] * f
                    b = bn[i] + "_" + sd; w = [(b, 1.)]
                    if f > .7 and i < 3: t = (f - .7) / .6; w = [(b, 1 - t), (bn[i + 1] + "_" + sd, t)]
                    if f < .3 and i > 0: t = (.3 - f) / .6; w = [(b, 1 - t), (bn[i - 1] + "_" + sd, t)]
                    if i == 0 and f < .3 and bn[0] == "thigh": w = [(b, .6 + f), ("hips", .4 - f)]
                    if i == 0 and f < .3 and bn[0] == "upperarm": w = [(b, .6 + f), ("shoulder_" + sd, .4 - f)]
                    wide = 1. if i < 3 else 1.25
                    if i == 3: r = min(r, c[2] * 1.0 + .0)
                    st.append((c, r * wide, r * (1.25 if i == 0 and f < .6 else 1), w))
            tube(st, "LegL" if sg > 0 else "LegR")
        if s.get("frill"):
            a = np.array([4.0, sg * .22, 2.42]); d = np.array([.95, sg * .14, .42])
            tube([(a + d * t + np.array([0, 0, .10 * t * t]), .11 * (1 - t) + .01, .11 * (1 - t) + .01, hw("head")) for t in np.linspace(0, 1, 7)], "Horn")
        if s.get("sickle"):
            q = s["hind"][3]; tube([((q[0] + .07 * t, sg * (q[2] - .028), q[1] + .03 + .045 * np.sin(t * 2.6)), .008 * (1 - t) + .002, .008 * (1 - t) + .002, hw(f"sickle_{sd}")) for t in np.linspace(0, 1, 6)], "Horn")
    if s.get("frill"):
        tube([((4.62 + .10 * t, 0, 2.02 + .34 * t), .07 * (1 - t) + .01, .09 * (1 - t) + .01, hw("head")) for t in np.linspace(0, 1, 5)], "Horn")
        tube([((3.62 - .5 * t, 0, 2.28 + .62 * t), .34 + .42 * np.sin(np.pi * (t * .75 + .1)), .07 + .05 * (1 - t), hw("head")) for t in np.linspace(0, 1, 9)], "Head")
    if s.get("crest"): tube([((3.2 - 1.05 * t, 0, 2.92 + .42 * np.sin(t * 1.9)), .07 * (1 - .5 * t), .10 * (1 - .45 * t), hw("head")) for t in np.linspace(0, 1, 10)], "Horn")
    P = np.concatenate(P); T = np.concatenate(T); M = np.concatenate(M); WB = np.array(WB); WW = np.array(WW, float)
    out = ROOT / "Work/anim/standin" / name; out.mkdir(parents=True, exist_ok=True)
    # orientation check: signed volume must be positive
    vol = np.einsum("ij,ij->i", P[T[:, 0]], np.cross(P[T[:, 1]], P[T[:, 2]])).sum()
    if vol < 0: T = T[:, ::-1]
    uv = np.stack([P[:, 0] * .25, P[:, 2] * .25], 1)
    dmesh.save(str(out / "body.dmesh"), P, T, UV0=uv, MAT=M, materials=mats, bones=bones, BI=WB, BW=WW, name=name)
    json.dump({"species": name, "mass_kg": s["mass"], "bones": bones, "markers": markers, "marker_bones": mb}, open(out / "rig.json", "w"), indent=1)
    print(name, len(P), "verts", len(T), "tris", len(bones), "bones")


if __name__ == "__main__":
    for n in sys.argv[1:] or SP: build(n)
