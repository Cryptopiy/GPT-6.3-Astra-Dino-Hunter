"""All undergrowth plants. python Scripts/plants/species.py [names or groups ...] [--atlas]   -> Source_Assets/plants/SM_*.dmesh + T_*.png
Every generator is deterministic (seeded by name). Low versions end with _Far."""
import os
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"): os.environ.setdefault(_k, "1")   # numpy threads eat gigabytes of commit memory
import sys, zlib, json, math
import numpy as np, cv2
from plantkit import *
from cutout import Sheet, flat_leaves, simple_leaves, zigzag_leaves, debug, WORK
import grassatlas
GOLD = 2.399963
R = "References/plants/"; F = "References/foliage_sheets/"
GREEN, STIPE, CHART, RUST = ((92, 112, 38), (140, 146, 66), .5, ((120, 70, 34), (160, 104, 58))), ((70, 44, 22), (128, 90, 50), 1.0, None), ((142, 168, 66), (186, 200, 104), .4, None), ((96, 52, 22), (170, 112, 60), .9, None)
TWIGG, TWIGB, BARK = ((112, 126, 52), (150, 146, 78), .5, ((130, 84, 52), (150, 104, 70))), ((86, 56, 36), (140, 100, 66), .8, None), ((88, 78, 66), (146, 134, 116), 1.2, None)
RED = ((150, 74, 52), (176, 110, 72), .5, None)
SHEETS = {
    "SwordFern": dict(png=R+"swordfern_pinnae.png", height=R+"swordfern_pinnae_H.png", strips=[GREEN, STIPE, CHART, RUST]),
    "LadyFern": dict(png=R+"ladyfern_pinnae.png", season=R+"ladyfern_pinnae_dead.png", strips=[GREEN, STIPE, CHART, RUST]),
    "Bracken": dict(png=R+"bracken_pinnae.png", season=R+"bracken_pinnae_dead.png", strips=[GREEN, STIPE, CHART, RUST]),
    "Blueberry": dict(png=F+"blueberry_twigs.png", twig=dict(solid=.9, area=700), palette=[(168, 34, 30), (196, 62, 34), (120, 24, 34), (206, 110, 48), (110, 104, 44)], strips=[TWIGG, TWIGB, ((44, 52, 84), (92, 104, 142), .5, None), RED]),
    "Maple": dict(png=F+"vine_maple_twigs.png", twig=dict(solid=.62, area=5200, region=(0, 0, 1, .49)), palette=[(204, 52, 26), (224, 96, 30), (232, 150, 44), (170, 34, 26), (176, 150, 48)], strips=[TWIGG, TWIGB, BARK, RED]),
    "Hazel": dict(png=F+"vine_maple_twigs.png", twig=dict(solid=.88, area=3500, region=(0, .49, 1, 1)), palette=[(222, 176, 48), (206, 148, 44), (170, 116, 48), (160, 160, 58), (232, 196, 80)], strips=[TWIGG, TWIGB, BARK, RED]),
    "Salal": dict(png=R+"leaves_salal.png", height=R+"leaves_salal_H.png", strips=[TWIGG, TWIGB, BARK, RED]),
    "Willow": dict(png=F+"willow_twigs.png", twig=dict(solid=.86, area=1100, green=7), palette=[(216, 190, 56), (196, 160, 48), (170, 164, 66), (226, 204, 92)], strips=[((132, 122, 58), (166, 142, 80), .5, None), ((112, 80, 44), (160, 122, 74), .7, None), BARK, RED]),
    "Rose": dict(png=R+"leaves_rose.png", palette=[(186, 120, 40), (196, 74, 40), (214, 164, 60), (140, 110, 50)], strips=[TWIGG, TWIGB, ((168, 48, 26), (206, 84, 40), .4, None), RED]),
    "Sorrel": dict(png=R+"sorrel_leaves.png", height=R+"sorrel_leaves_H.png", strips=[((150, 132, 88), (170, 160, 104), .4, None), GREEN, CHART, RED]),
    "Moss": dict(png=R+"moss_shoots.png", strips=[((58, 66, 18), (96, 104, 30), 1., None), ((52, 58, 16), (88, 92, 28), 1., None), CHART, RUST]),
    "Umbel": dict(png=R+"umbel_parts.png", bg="black", strips=[((104, 132, 56), (150, 164, 84), .5, None), GREEN, CHART, RED]),
    "Flowers": dict(png=R+"meadow_flowers.png", bg="black", strips=[((92, 120, 48), (138, 156, 76), .5, None), GREEN, CHART, RED]),
    "WhiteFlowers": dict(png=F+"white_flowers.png", bg="black", strips=[((130, 140, 80), (160, 170, 100), .4, None), GREEN, CHART, RED]),
    "Mushroom": dict(png=R+"mushroom_parts.png", strips=[((196, 180, 150), (222, 208, 180), .5, None), GREEN, CHART, RED]),
    "Litter": dict(png=F+"litter_pieces.png", strips=[((110, 62, 30), (168, 100, 52), .8, None), TWIGB, BARK, ((74, 46, 28), (150, 108, 70), 1.2, None)]),
}
RUSTY = [(150, 78, 36), (176, 104, 52), (124, 62, 32), (190, 132, 76)]; STRAWY = [(196, 160, 88), (176, 128, 66), (206, 178, 112), (150, 104, 56)]
if not (ROOT / SHEETS["LadyFern"]["png"]).exists(): SHEETS["LadyFern"].update(png=F+"bracken_green.png", season=None, palette=STRAWY, frond=dict(cols=(0, .43)))
else: SHEETS["LadyFern"]["palette"] = STRAWY
if not (ROOT / SHEETS["Bracken"]["png"]).exists(): SHEETS["Bracken"].update(png=F+"bracken_green.png", season=None, palette=RUSTY, frond=dict(cols=(.43, 1)))
else: SHEETS["Bracken"]["palette"] = RUSTY
def pinnae(n, rows, far):
    """near and small pinnae of the ferns, from the pinna sheets or cut off whole fronds"""
    if "frond" in SHEETS[n]:
        f = lambda k, e, r: leaves(n, 0, 0, "auto", eps=e, rib=r)[:k]
        return (f(26, 1.1, 5), f(40, 2.4, 2)) if not far else (f(26, 0, 0), f(40, 0, 0))
    return (leaves(n, rows, 2, "left", eps=5, rib=5), leaves(n, rows, 2, "left", eps=11, rib=2)) if not far else (leaves(n, rows, 2, "left", eps=0), leaves(n, rows, 2, "left", eps=0))
_S = {}
def sheet(n):
    if n not in _S: _S[n] = Sheet(n, SHEETS[n]["png"], **{k: v for k, v in SHEETS[n].items() if k != "png"})
    return _S[n]
_L = {}
def leaves(n, rows, cols, base, pick=None, **kw):
    k = (n, rows, cols, base, str(pick), str(sorted(kw.items())))
    if k not in _L:
        g = sheet(n).grid(rows, cols) if rows else [sheet(n).pieces]; ps = [p for i, r in enumerate(g) for j, p in enumerate(r) if pick is None or i in pick]
        _L[k] = simple_leaves(sheet(n), ps, base) if kw.get('eps') == 0 else flat_leaves(sheet(n), ps, base, **kw)
    return _L[k]
def rng_of(name): return np.random.default_rng(zlib.crc32(name.encode()))
def su(i, rep=1.0): return lambda u, v: Sheet.strip_uv(i, u, v, rep)
REG = {}
def reg(*names, **kw):
    def d(f):
        for n in names: REG[n] = (f, kw)
        return f
    return d

# ================================================================= ferns
def fern_frond(p, cv, rng, pin, n, Lp, prof, stipe, r0, beta=(1.5, .95), lift=.22, louvre=.25, droop=.45, tri=None, small=None, rnd=.5, miss=0., cs=(0, 1), age=0., pw=1.0, fold=.18):
    """pinnae along a rachis Curve; prof(s) relative pinna length on the blade, s 0 (lowest pinna) .. 1 tip"""
    p.tube(cv, lambda t: r0 * (1 - .78 * t), 0, su(cs[0]), sides=5, seg=min(len(cv.P) - 1, 16), rnd=rnd)
    s = np.linspace(0, 1, n) ** .92; ts = stipe + (1 - stipe) * s; P, T, N, S = cv.at(np.clip(ts, 0, .999))
    for i in range(n):
        for sd in (1, -1):
            if rng.random() < miss: continue
            L = Lp * prof(s[i]) * rng.normal(1, .05)
            if L < .004: continue
            b = beta[0] + (beta[1] - beta[0]) * s[i] ** 1.5 + rng.normal(0, .05)
            j = (.35 * sd) / n * (1 - stipe)             # slightly alternate
            q, tt, nn, ss = cv.at(min(ts[i] + j, .999)) if i else (P[i], T[i], N[i], S[i])
            d = unit(ss * sd * np.sin(b) + tt * np.cos(b) + nn * (lift + rng.normal(0, .07)) - UP * .12 * age)
            up = rot(nn, d, -sd * (louvre + rng.normal(0, .12)))
            f = pin if (L > Lp * .42 or small is None) else small
            p.leaf(f[rng.integers(len(f))], q, d, up, L, rng, droop=droop * rng.uniform(.6, 1.5) + age * .5, fold=fold * rng.uniform(.3, 1.6), curl=rng.uniform(0, .5) + age * .5, twist=rng.normal(0, .18 + .3 * age), wave=.012 + .02 * age,
                   width=(1 if sd < 0 else -1) * rng.uniform(.9, 1.1) * pw, rnd=np.clip(rnd + rng.normal(0, .06), 0, 1), flutter=.35 + .65 * s[i])

def scales(p, cv, rng, n, t1, L=(.006, .014), strip=3, w=.0009, rad=.004):
    """papery scales on stalks"""
    for _ in range(n):
        t = rng.random() ** 1.3 * t1; q, tt, nn, ss = cv.at(t); a = rng.uniform(0, 6.28); o = np.cos(a) * ss + np.sin(a) * nn
        d = unit(o * rng.uniform(.4, 1) + tt * rng.uniform(-.2, 1)); l = rng.uniform(*L); sd = np.cross(o, d); b = q + o * rad * .8
        v = np.array([b - sd * w, b + sd * w, b + d * l * .6 + sd * w * .7 + o * l * .08, b + d * l]); x = rng.random()
        p.add(v, np.array([[0, 1, 2], [0, 2, 3]]), Sheet.strip_uv(strip, np.array([.1, .9, .8, .5]), x + np.array([0, 0, .008, .015])), rnd=rng.random())

def crozier(p, O, az, h, r, rng, turns=2.4, lean=.12, pinn=True, half=0.0):
    """young curled frond: straight stem then a logarithmic spiral"""
    n = 30; stem = arch(O, az, np.pi / 2 - lean, h, -.12, n=9, rng=rng); e = unit(stem.T[-1]); f = unit(direction(az, 0) - e * (direction(az, 0) @ e)); R0 = r * rng.uniform(3.6, 4.6) * (1 + half)
    K = int(turns * 22); th = np.linspace(0, turns * 2 * np.pi, K); rad = R0 * np.exp(-th * .118); c = stem.P[-1] + f * R0
    sp = c - f * (rad * np.cos(th))[:, None] + e * (rad * np.sin(th))[:, None]
    P = np.concatenate([stem.P, sp[1:]]); cv = Curve(P, up=np.cross(e, f)); Lh = h / cv.L
    rr = lambda t: r * (1.12 - .25 * min(t / Lh, 1)) * (1 if t < Lh else max(.12, np.exp(-.118 * turns * 2 * np.pi * ((t - Lh) / (1 - Lh)) ** 1.45)))
    p.tube(cv, rr, 0, su(2), sides=8, seg=len(P) - 1, rnd=rng.random(), rings=cv.s[::1])
    scales(p, cv, rng, int(260 * h / .2) + 120, .97, L=(.003, .009), rad=r * .98, w=.00045); scales(p, cv, rng, int(60 * h / .2) + 16, .45, L=(.007, .015), rad=r, w=.0017)
    if pinn:                        # curled baby pinnae: small beads on both sides of the spiral
        for i in range(8, K - 4, 1):
            q = sp[i]; tan = unit(sp[i + 1] - sp[i - 1]); ax = np.cross(e, f)
            for sd in (1, -1):
                w = rad[i] * .27; o = q + ax * sd * (rr(cv.s[len(stem.P) + i - 1]) * .8) - unit(q - c) * w * .35; bead(p, o, unit(ax * sd - unit(q - c) * .8 + tan * .3), w * rng.uniform(.8, 1.2), 2, rng)
    return cv

def bead(p, o, d, r, strip, rng, sides=5, uvf=None):
    a = perp(d); b = np.cross(d, a); V = [o - d * r * .7]; U = [(.5, 0)]
    for h, w in ((-.15, .9), (.5, .7)):
        for k in range(sides): q = 2 * np.pi * k / sides; V.append(o + d * r * h + (a * np.cos(q) + b * np.sin(q)) * r * w); U.append((abs(2 * k / sides - 1), .3 + h * .3))
    V.append(o + d * r * .9); U.append((.5, 1)); T = []; m = len(V) - 1
    for k in range(sides):
        k2 = (k + 1) % sides; T += [[0, 1 + k2, 1 + k], [1 + k, 1 + k2, 1 + sides + k2], [1 + k, 1 + sides + k2, 1 + sides + k], [1 + sides + k, 1 + sides + k2, m]]
    U = np.array(U); x = rng.random(); p.add(np.array(V), np.array(T), Sheet.strip_uv(strip, U[:, 0], x + U[:, 1] * r * 2) if uvf is None else uvf(U), rnd=rng.random())

@reg("SM_SwordFern_Large_A", "SM_SwordFern_Large_B", "SM_SwordFern_Large_C", "SM_SwordFern_Med_A", "SM_SwordFern_Med_B", "SM_SwordFern_Small_A", "SM_SwordFern_Large_Far", "SM_SwordFern_Med_Far", slots=["SwordFern"])
def swordfern(name):
    rng = rng_of(name.replace("_Far", "_A")); p = Plant(name, ["SwordFern"]); far = name.endswith("Far")
    kw = dict(eps=5.2 if not far else 0, rib=4)
    pin = leaves("SwordFern", 8, 2, "left", pick=range(0, 7), **kw); sm = leaves("SwordFern", 8, 2, "left", pick=range(0, 7), eps=11 if not far else 0, rib=2)
    Lg = "Large" in name; Sm = "Small" in name; n = (22 if Lg else 15 if not Sm else 8) if not far else (14 if Lg else 10); L0 = 1.12 if Lg else .74 if not Sm else .42
    prof = lambda s: min(1, .62 + 1.9 * s) * (1 - s ** 2.6) ** .85 + .03
    a0 = rng.uniform(0, 6)
    for i in range(n):
        age = 1 - i / (n - 1)                                  # 1 = oldest, outermost
        el = 1.45 - .92 * age ** .9 + rng.normal(0, .08); L = L0 * rng.uniform(.8, 1.12) * (1 - .22 * (1 - age) ** 2)
        if i == n - 1 and not Sm: el, L = 1.4, L * .7
        dr = (1.15 + .55 * age) * rng.uniform(.75, 1.15) * (1.05 if Lg else .9)
        az = a0 + i * GOLD + rng.normal(0, .15); O = direction(az, 0) * rng.uniform(.015, .045) * (1.2 if Lg else .8)
        cv = arch(O - UP * .01, az, el, L, dr, n=16, power=1.9, sway=rng.normal(0, .25), rng=rng)
        zmin = cv.P[:, 2].min()
        if zmin < .03:                                         # rest on the ground instead of going through
            z = cv.P[:, 2]; cv = Curve(np.column_stack([cv.P[:, :2], np.where(z < .05, .03 + (z - .03) * .12 + .02 * rng.random(), z)]), up=cv.N[0])
        old = age > .86 and rng.random() < .5
        fern_frond(p, cv, rng, pin, int((52 if Lg else 40 if not Sm else 28) * (L / L0) ** .5 * (.5 if far else 1)), L * (.105 if Lg else .115), prof, .13, .0032 * L ** .5, tri=None, small=sm, rnd=.88 + .1 * rng.random() if old else rng.uniform(.05, .75), miss=.03 + .10 * age, age=.35 * age + .4 * old, pw=1.14 if not far else 1.9)
        if not far: scales(p, cv, rng, 26, .16, rad=.0035)
    if not far and not Sm:
        for k in range(3 if Lg else 2): O = direction(rng.uniform(0, 6), 0) * .03; crozier(p, O, rng.uniform(0, 6), rng.uniform(.08, .2), .0042, rng, pinn=True)
    p.save(ao_strength=.95, density=.8)

@reg("SM_LadyFern_A", "SM_LadyFern_B", "SM_LadyFern_C", "SM_LadyFern_Far", slots=["LadyFern"])
def ladyfern(name):
    rng = rng_of(name.replace("_Far", "_A")); p = Plant(name, ["LadyFern"]); far = name.endswith("Far")
    pin, sm = pinnae("LadyFern", 6, far)
    n = {"A": 13, "B": 10, "C": 7, "Far": 13}[name.split("_")[-1]]; L0 = {"A": .92, "B": .74, "C": .55, "Far": .92}[name.split("_")[-1]]; a0 = rng.uniform(0, 6)
    prof = lambda s: np.interp(s, [0, .12, .3, .5, .7, .88, 1], [.34, .62, .95, 1, .72, .3, .05])
    for i in range(n):
        age = 1 - i / (n - 1); L = L0 * rng.uniform(.78, 1.1); az = a0 + i * GOLD + rng.normal(0, .2)
        cv = arch(direction(az, 0) * rng.uniform(.01, .04) - UP * .01, az, 1.42 - .72 * age + rng.normal(0, .07), L, 1.05 * rng.uniform(.8, 1.35), n=16, power=1.7, sway=rng.normal(0, .3), rng=rng)
        fern_frond(p, cv, rng, pin, int(23 * (L / L0) ** .5 * (.6 if far else 1)), L * .155, prof, .2, .0030 * L ** .5, beta=(1.6, .9), lift=.12, louvre=.12, droop=.5, small=sm, rnd=rng.uniform(.05, .9), miss=.02, age=.25 * age, fold=.1, pw=1.0 if not far else 1.4)
        if not far: scales(p, cv, rng, 10, .18, rad=.003)
    if not far:
        for k in range(2): crozier(p, direction(rng.uniform(0, 6), 0) * .03, rng.uniform(0, 6), rng.uniform(.06, .16), .0035, rng)
    p.save(ao_strength=.9, density=.6)

@reg("SM_Bracken_A", "SM_Bracken_B", "SM_Bracken_C", "SM_Bracken_Group", "SM_Bracken_Far", slots=["Bracken"])
def bracken(name):
    rng = rng_of(name.replace("_Far", "_Group")); p = Plant(name, ["Bracken"]); far = name.endswith("Far"); k = name.split("_")[-1]
    pin, sm = pinnae("Bracken", 5, far)
    plants = {"A": [(0, 0, 1.0)], "B": [(0, 0, .72)], "C": [(0, 0, 1.25)]}.get(k) or [(rng.normal(0, .22), rng.normal(0, .22), rng.uniform(.6, 1.15)) for _ in range(5)]
    for x, y, H in plants:
        az = rng.uniform(0, 6.28); st = H * .52; stem = arch(np.array([x, y, -.01]), az, 1.5, st, .12, n=8, rng=rng); rn = rng.uniform(.1, .9)
        p.tube(stem, .0042 * H ** .5, .0032 * H ** .5, su(0), sides=6, rnd=rn)
        main = arch(stem.P[-1], az, 1.05, H * .62, 1.15 * rng.uniform(.8, 1.2), n=14, power=1.1, sway=rng.normal(0, .2), rng=rng); q0 = stem.P[-1]
        nn = main.N[0]; ss = main.S[0]
        for sd in (1, -1):                                       # the two big lower parts, tilted to the light
            for lv, (t, LL) in enumerate(((.03, H * .46), (.27, H * .33), (.47, H * .22))):
                q, tt, n2, s2 = main.at(t + .012 * sd); a2 = math.atan2(*(s2 * sd * .95 + tt * .5)[[1, 0]]) + rng.normal(0, .08)
                br = arch(q, a2, .32 + rng.normal(0, .1), LL * rng.uniform(.88, 1.1), .75 * rng.uniform(.7, 1.3), n=9, power=1.2, rng=rng); br.N = unit(br.N + n2 * .35)
                fern_frond(p, br, rng, pin, [12, 10, 8][lv] if not far else [7, 6, 5][lv], LL * .40, lambda s: np.interp(s, [0, .1, .5, 1], [.75, 1, .62, .06]), .08, .0024 * H ** .5, beta=(1.35, .85), lift=.05, louvre=.05, droop=.35, small=sm, rnd=rn, fold=.08, pw=1.0 if not far else 1.5)
        top = Curve(main.at(np.linspace(.5, 1, 8))[0], up=main.N[-1])
        fern_frond(p, top, rng, pin, 13 if not far else 8, H * .20, lambda s: np.interp(s, [0, .5, 1], [1, .5, .05]), .12, .0022 * H ** .5, beta=(1.35, .85), lift=.05, louvre=.05, droop=.35, small=sm, rnd=rn, fold=.08, pw=1.0 if not far else 1.5)
        p.tube(Curve(main.at(np.linspace(0, .55, 7))[0]), .0030 * H ** .5, .0022 * H ** .5, su(0), sides=5, rnd=rn)
    p.save(ao_strength=.85, density=.6, bend_h=1.1)

@reg("SM_Fiddleheads_A", "SM_Fiddleheads_B", slots=["SwordFern"])
def fiddle(name):
    rng = rng_of(name); p = Plant(name, ["SwordFern"])
    for k in range(6 if name.endswith("A") else 4):
        O = np.array([rng.normal(0, .035), rng.normal(0, .035), -.005]); crozier(p, O, rng.uniform(0, 6.28), [.24, .19, .12, .08, .15, .06][k] * rng.uniform(.9, 1.1), [.0065, .006, .005, .0045, .0055, .004][k], rng, turns=rng.uniform(2.1, 2.8), lean=rng.uniform(.03, .22), half=rng.uniform(0, .25))
    p.save(ao_strength=.8, density=1, bend_power=2)

# ================================================================= bushes
def grow_twig(p, O, az, el, L, r, rng, zig=.18, n=9, droop=.2, strip=1, sides=4, tip=.45):
    cv = arch(O, az, el, L, droop, n=n, power=1.2); P = cv.P.copy(); a = perp(cv.T[0]); s = np.cross(cv.T[0], a)
    z = np.where(np.arange(len(P)) % 2 == 0, 1, -1) * zig * L / n; z[0] = 0
    P += s[None] * z[:, None] + rng.normal(0, .02 * L / n * 3, P.shape) * (np.arange(len(P)) > 0)[:, None]; cv = Curve(P)
    p.tube(cv, r, r * tip, su(strip), sides=sides, rnd=rng.random()); return cv

def put_leaves(p, cv, fl, rng, n, L, t0=.15, arr="alt", ang=.95, flat=.6, droop=.5, fold=.25, up=UP, petiole=0., tipleaf=True, size=lambda s: 1, curl=.2, wave=.015, ps=None, width=1., axes_droop=None, rad=.001):
    ts = np.linspace(t0, .97, n)
    for i, t in enumerate(ts):
        q, T, N, S = cv.at(t); N = unit(N * (1 - flat) + perp(T, up) * flat); S = np.cross(N, T)
        for sd in ((1, -1) if arr == "opp" else ((1,) if i % 2 else (-1,))):
            a = ang * rng.uniform(.75, 1.25); d = unit(S * sd * np.sin(a) + T * np.cos(a) + N * rng.normal(.12, .16)); l = L * size(t) * rng.uniform(.72, 1.15); nr = unit(perp(d, N) + rng.normal(0, .16, 3)); o = q
            if petiole:
                pe = arch(q, math.atan2(d[1], d[0]), math.asin(np.clip(d[2] + .15, -1, 1)), petiole * rng.uniform(.6, 1.3), .5, n=3); p.tube(pe, rad, rad * .8, su(ps if ps is not None else 0), sides=3, rnd=.5, leafflag=1.0, pivot=q); o = pe.P[-1]; d = unit(d * [1, 1, .4] - UP * .12)
            f = fl[rng.integers(len(fl))]
            p.leaf(f, o, d, nr, l, rng, droop=droop * rng.uniform(.4, 1.6) if axes_droop is None else rng.uniform(*axes_droop, size=9), fold=fold * rng.uniform(.3, 1.7), curl=curl * rng.uniform(0, 2), twist=rng.normal(0, .22), wave=wave, width=width * (1 if rng.random() < .5 else -1) * rng.uniform(.92, 1.08))
    if tipleaf:
        q, T, N, S = cv.at(.999); p.leaf(fl[rng.integers(len(fl))], q, T, perp(T), L * size(1) * rng.uniform(.6, .9), rng, droop=droop, fold=fold, wave=wave)

def berries(p, q, rng, n, r=.0042, strip=2):
    for _ in range(n):
        d = unit(np.array([rng.normal(), rng.normal(), -abs(rng.normal()) - .6])); st = arch(q, math.atan2(d[1], d[0]), math.asin(d[2]) * .3, rng.uniform(.005, .012), 1.0, n=3); p.tube(st, .0004, .0004, su(0), sides=3)
        rr = r * rng.uniform(.75, 1.15); sphere(p, st.P[-1] - UP * rr * .8, rr, strip, rng, crown=True)

def sphere(p, c, r, strip, rng, crown=False, nu=8, nv=6, squash=.92, uvf=None):
    V, U = [], []
    for i in range(nv + 1):
        a = np.pi * i / nv; k = r * (np.sin(a)); z = -np.cos(a) * r * squash
        if crown and i == nv: z *= .72          # dimple with the calyx crown (the lower end hangs down)
        for j in range(nu + 1): b = 2 * np.pi * j / nu; V.append(c + np.array([k * np.cos(b), k * np.sin(b), -z])); U.append((abs(2 * j / nu - 1), i / nv * .02))
    T = []
    for i in range(nv):
        for j in range(nu): a = i * (nu + 1) + j; b, d, e = a + 1, a + nu + 1, a + nu + 2; T += [[a, d, e], [a, e, b]]
    U = np.array(U); x = rng.random(); V = np.array(V); T = np.array(T); nrm = unit(V - c)
    # orientation check
    f = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); g = V[T].mean(1) - c
    if (f * g).sum() < 0: T = T[:, [0, 2, 1]]
    p.add(V, T, Sheet.strip_uv(strip, U[:, 0], x + U[:, 1]) if uvf is None else uvf(U), N=nrm, rnd=rng.random())

@reg("SM_Blueberry_A", "SM_Blueberry_B", "SM_Blueberry_C", "SM_Blueberry_Far", "SM_Blueberry_Bare", slots=["Blueberry"])
def blueberry(name):
    base = name.replace("_Far", "_A").replace("_Bare", "_A"); rng = rng_of(base); p = Plant(name, ["Blueberry"]); far = name.endswith("Far"); bare = name.endswith("Bare")
    fl = leaves("Blueberry", 0, 0, "auto", eps=1.8 if not far else 0, rib=2)
    H, ns, sp = {"A": (.62, 15, .13), "B": (.45, 11, .11), "C": (.32, 9, .16)}[base[-1]]
    for i in range(ns):
        az = i * GOLD + rng.normal(0, .3); O = np.array([rng.normal(0, sp), rng.normal(0, sp), -.01]); h = H * rng.uniform(.6, 1.1)
        st = grow_twig(p, O, az, 1.38 - rng.uniform(0, .45), h * .62, .0028 * (h / .5) ** .5, rng, zig=.22, n=7, droop=.25, strip=1, sides=5, tip=.6)
        for k in range(rng.integers(4, 8)):
            t = .28 + .72 * (k + rng.random()) / 8 if k else .98; q, T, N, S = st.at(t); a2 = rng.uniform(0, 6.28); d = unit(T * .8 + (np.cos(a2) * S + np.sin(a2) * N) * .75 + UP * .2)
            b = grow_twig(p, q, math.atan2(d[1], d[0]), math.asin(d[2]), h * rng.uniform(.24, .42), .0015, rng, zig=.3, n=6, droop=.45, strip=0, sides=4)
            subs = [b]
            for m in range(rng.integers(1, 4) if not far else 1):
                q, T, N, S = b.at(rng.uniform(.25, .75)); a3 = rng.uniform(0, 6.28); d = unit(T + (np.cos(a3) * S + np.sin(a3) * N) * .8 + UP * .15); subs.append(grow_twig(p, q, math.atan2(d[1], d[0]), math.asin(d[2]), h * rng.uniform(.13, .24), .001, rng, zig=.3, n=5, droop=.4, strip=0, sides=3))
            for c in subs:
                if not bare: put_leaves(p, c, fl, rng, max(3, int(c.L / (.017 if not far else .034))), .031 if not far else .056, droop=.45, fold=.28, size=lambda t: .7 + .45 * np.sin(np.pi * min(t, 1)), curl=.25)
                if not bare and not far and rng.random() < .3: berries(p, c.at(rng.uniform(.4, .95))[0], rng, rng.integers(1, 4))
    p.save(ao_strength=.95, density=.8, bend_power=1.3)

@reg("SM_Salal_A", "SM_Salal_B", "SM_Salal_C", "SM_Salal_Far", slots=["Salal"])
def salal(name):
    rng = rng_of(name.replace("_Far", "_A")); p = Plant(name, ["Salal"]); far = name.endswith("Far")
    fl = leaves("Salal", 3, 4, "bottom", eps=4.0 if not far else 0, rib=4, grid=110)
    H, ns, sp = {"A": (.95, 13, .16), "B": (.65, 9, .15), "C": (.4, 7, .2)}[(name[-1] if not far else "A")]
    for i in range(ns):
        az = i * GOLD + rng.normal(0, .4); O = np.array([rng.normal(0, sp), rng.normal(0, sp), -.01]); h = H * rng.uniform(.65, 1.15)
        st = grow_twig(p, O, az, 1.3 - rng.uniform(0, .5), h, .0036, rng, zig=.2, n=10, droop=1.0 * rng.uniform(.5, 1.3), strip=1, sides=5, tip=.45)
        subs = [st]
        for k in range(rng.integers(2, 5)):
            q, T, N, S = st.at(rng.uniform(.3, .85)); a2 = rng.uniform(0, 6.28); d = unit(T * .8 + (np.cos(a2) * S + np.sin(a2) * N) * .8 + UP * .3); subs.append(grow_twig(p, q, math.atan2(d[1], d[0]), math.asin(d[2]), h * rng.uniform(.25, .5), .002, rng, zig=.25, n=6, droop=.6, strip=3, sides=4))
        for j, c in enumerate(subs): put_leaves(p, c, fl, rng, max(3, int(c.L * (.75 if j == 0 else 1) / (.034 if not far else .05))), .082 if not far else .1, t0=.28 if j == 0 else .15, droop=.55, fold=.22, curl=.45, wave=.02, flat=.8, petiole=.006, ps=3, rad=.0011, size=lambda t: 1.05 - .35 * t)
    p.save(ao_strength=.95, density=.8, bend_power=1.4)

def shrub(p, rng, H, nst, fl, leafL, kind, bare=False, far=False, spread=.2):
    """tall multi-stemmed shrub (vine maple, hazel): trunks -> branches in layers -> twigs with leaves"""
    tw = []
    for i in range(nst):
        az = i * GOLD + rng.normal(0, .4); O = np.array([np.cos(az), np.sin(az), 0]) * rng.uniform(.02, .12) - UP * .03; h = H * rng.uniform(.65, 1.05); r = .012 * (h / 2.5)
        st = grow_twig(p, O, az, 1.36 - rng.uniform(.0, spread * 2), h * 1.15, r, rng, zig=.05, n=12, droop=(.62 if kind == "maple" else .45) * rng.uniform(.6, 1.3), strip=2, sides=7 if not far else 4, tip=.25)
        nb = int((9 if kind == "maple" else 11) * h / 2.5) + 2
        for k in range(nb):
            t = .24 + .74 * (k + rng.random() * .8) / nb; q, T, N, S = st.at(min(t, .99)); a2 = k * 2.2 + rng.normal(0, .5); out = np.cos(a2) * np.array([1, 0, 0]) + np.sin(a2) * np.array([0, 1, 0])
            d = unit(T * .45 + out * .9 + UP * (.25 if kind == "maple" else .5)); L2 = h * (.42 * (1 - t) + .16) * rng.uniform(.75, 1.2)
            b = grow_twig(p, q, math.atan2(d[1], d[0]), math.asin(np.clip(d[2], -1, 1)), L2, r * .42, rng, zig=.12, n=8 if not far else 4, droop=.35, strip=1, sides=5 if not far else 3, tip=.35); tw.append((b, .35))
            for m in range(int(L2 / (.15 if kind == "maple" else .13) / (1.6 if far else 1)) + 1):
                q, T, N, S = b.at(rng.uniform(.2, .95)); sd = 1 if m % 2 else -1; S = unit(np.cross(UP, T)); d = unit(T * .8 + S * sd * .8 + UP * rng.normal(.1, .15))
                tw.append((grow_twig(p, q, math.atan2(d[1], d[0]), math.asin(np.clip(d[2], -1, 1)), rng.uniform(.10, .28) * (H / 3) ** .4, .0016, rng, zig=.14, n=5 if not far else 2, droop=.3, strip=1, sides=4 if not far else 3, tip=.5), .1))
    if bare: return
    for c, t0 in (tw if not far else tw[::2]):
        if kind == "maple": put_leaves(p, c, fl, rng, max(2, int(c.L * (1 - t0) / (.074 if not far else .15))), leafL, t0=t0 + .1, arr="opp", ang=1.05, flat=.9, axes_droop=None, droop=.5, fold=.12, curl=.15, wave=.03, petiole=.03 if not far else 0, ps=3, rad=.0008, size=lambda t: .75 + .4 * t)
        else: put_leaves(p, c, fl, rng, max(2, int(c.L * (1 - t0) / (.050 if not far else .11))), leafL, t0=t0 + .05, ang=.9, flat=.85, droop=.5, fold=.18, curl=.2, wave=.025, petiole=.008 if not far else 0, ps=1, rad=.0009, size=lambda t: .7 + .45 * t)

@reg("SM_VineMaple_A", "SM_VineMaple_B", "SM_VineMaple_C", "SM_VineMaple_A_Bare", "SM_VineMaple_B_Bare", "SM_VineMaple_C_Bare", "SM_VineMaple_Far", slots=["Maple"])
def vinemaple(name):
    b = name.replace("_Bare", "").replace("_Far", "_A"); rng = rng_of(b); p = Plant(name, ["Maple"]); far = "Far" in name
    fl = leaves("Maple", 0, 0, "auto", eps=3.2 if not far else 0, rib=3)
    H, n = {"A": (3.4, 6), "B": (2.5, 5), "C": (1.5, 4)}[b[-1]]
    shrub(p, rng, H, n, fl, .085 if not far else .17, "maple", bare="Bare" in name, far=far, spread=.17); p.save(ao_strength=.75, density=.7, bend_power=1.3)

@reg("SM_Hazel_A", "SM_Hazel_B", "SM_Hazel_A_Bare", "SM_Hazel_B_Bare", "SM_Hazel_Far", slots=["Hazel"])
def hazel(name):
    b = name.replace("_Bare", "").replace("_Far", "_A"); rng = rng_of(b); p = Plant(name, ["Hazel"]); far = "Far" in name
    fl = leaves("Hazel", 0, 0, "auto", eps=3.2 if not far else 0, rib=2)
    H, n = {"A": (3.0, 8), "B": (1.7, 5)}[b[-1]]
    shrub(p, rng, H, n, fl, .085 if not far else .16, "hazel", bare="Bare" in name, far=far, spread=.16); p.save(ao_strength=.75, density=.7, bend_power=1.3)

@reg("SM_Willow_A", "SM_Willow_B", "SM_Willow_C", "SM_Willow_A_Bare", "SM_Willow_B_Bare", "SM_Willow_C_Bare", "SM_Willow_Far", slots=["Willow"])
def willow(name):
    b = name.replace("_Bare", "").replace("_Far", "_A"); rng = rng_of(b); p = Plant(name, ["Willow"]); far = "Far" in name; bare = "Bare" in name
    fl = leaves("Willow", 0, 0, "auto", eps=2.2 if not far else 0, rib=2); H, n = {"A": (2.7, 22), "B": (1.9, 16), "C": (1.2, 11)}[b[-1]]
    for i in range(n):
        az = i * GOLD + rng.normal(0, .4); O = direction(az, 0) * rng.uniform(.02, .2) * (H / 2.5) - UP * .03; h = H * rng.uniform(.6, 1.05); r = .008 * (h / 2.5) ** .8
        st = grow_twig(p, O, az, 1.45 - rng.uniform(.0, .55), h * 1.1, r, rng, zig=.03, n=12, droop=.75 * rng.uniform(.5, 1.4), strip=1, sides=5, tip=.2); rods = [(st, .4)]
        for k in range(int(9 * h / 2.5) + 3):
            q, T, N, S = st.at(rng.uniform(.18, .92)); a2 = rng.uniform(0, 6.28); d = unit(T * 1. + (np.cos(a2) * S + np.sin(a2) * N) * .55 + UP * .2)
            rods.append((grow_twig(p, q, math.atan2(d[1], d[0]), math.asin(np.clip(d[2], -1, 1)), h * rng.uniform(.16, .38), r * .35, rng, zig=.05, n=7, droop=.5, strip=0, sides=4, tip=.35), .08))
        if not bare:
            for c, t0 in rods: put_leaves(p, c, fl, rng, max(3, int(c.L * (1 - t0) / (.025 if not far else .055))), .062 if not far else .1, t0=t0, ang=.7, flat=.35, droop=.55, fold=.25, curl=.2, wave=.012, size=lambda t: .65 + .5 * np.sin(np.pi * np.clip(t, 0, .9)), width=1.0 if not far else 1.4)
    p.save(ao_strength=.75, density=.7, bend_power=1.3)

@reg("SM_WildRose_A", "SM_WildRose_B", "SM_WildRose_Hips", "SM_WildRose_Bare", "SM_WildRose_Far", slots=["Rose"])
def rose(name):
    k = name.split("_")[-1]; rng = rng_of("SM_WildRose_" + ("B" if k == "B" else "A")); p = Plant(name, ["Rose"]); far = k == "Far"; g = sheet("Rose").grid(4)
    fl = flat_leaves(sheet("Rose"), g[0] + g[1], "bottom", eps=4.5 if not far else 24, rib=0); bl = flat_leaves(sheet("Rose"), g[2], "centre", eps=3, axes=5) if len(g[2]) else []
    H, n = (.75, 7) if k == "B" else (1.1, 9)
    for i in range(n):
        az = i * GOLD + rng.normal(0, .4); O = direction(az, 0) * rng.uniform(.01, .14) - UP * .02; h = H * rng.uniform(.7, 1.1)
        st = grow_twig(p, O, az, 1.5 - rng.uniform(0, .4), h * 1.05, .0038, rng, zig=.06, n=11, droop=1.0 * rng.uniform(.5, 1.3), strip=1, sides=5, tip=.3)
        for _ in range(28 if not far else 0):                      # thorns
            q, T, N, S = st.at(rng.uniform(.05, .8)); a = rng.uniform(0, 6.28); o = np.cos(a) * S + np.sin(a) * N; b = np.cross(o, T) * .0012; v = np.array([q + o * .002 - T * .002, q + o * .002 + b, q + o * .009, q + o * .002 + T * .002]); p.add(v, np.array([[0, 1, 2], [1, 3, 2], [3, 0, 2]]), Sheet.strip_uv(3, np.full(4, .5), rng.random() + np.arange(4) * .003))
        subs = [(st, .3)]
        for _ in range(int(7 * h)):
            q, T, N, S = st.at(rng.uniform(.25, .9)); a2 = rng.uniform(0, 6.28); d = unit(T * .7 + (np.cos(a2) * S + np.sin(a2) * N) * .8 + UP * .35); subs.append((grow_twig(p, q, math.atan2(d[1], d[0]), math.asin(np.clip(d[2], -1, 1)), h * rng.uniform(.14, .3), .0017, rng, zig=.16, n=6, droop=.4, strip=0, sides=4), .1))
        for c, t0 in subs:
            if k != "Bare": put_leaves(p, c, fl, rng, max(2, int(c.L * (1 - t0) / (.036 if not far else .055))), .078 if not far else .1, t0=t0, ang=.95, flat=.7, droop=.7, fold=.1, curl=.1, wave=.02)
            q, T, N, S = c.at(.999)
            if k in "AB" and bl and rng.random() < .22:
                w = unit(T * .5 + UP * .9 + rng.normal(0, .2, 3)); p.leaf(bl[rng.integers(len(bl))], q + w * .008, perp(w, S), w, .023, rng, droop=-.45, fold=.15, wave=.03)
            if k in ("Hips", "Bare") and rng.random() < .5: sphere(p, q - UP * .004, .0055, 2, rng, squash=1.15)
    p.save(ao_strength=.85, density=.7, bend_power=1.3)

# ================================================================= herbs
@reg("SM_Sorrel_A", "SM_Sorrel_B", "SM_Sorrel_C", "SM_Sorrel_Far", slots=["Sorrel", "WhiteFlowers"])
def sorrel(name):
    k = name.split("_")[-1]; rng = rng_of(name.replace("_Far", "_A")); far = k == "Far"; p = Plant(name, ["Sorrel", "WhiteFlowers"])
    fl = leaves("Sorrel", 3, 3, "centre", eps=2.6 if not far else 10, axes=3, grid=0 if far else 120)
    n, R0 = {"A": (84, .25), "B": (52, .18), "C": (26, .12), "Far": (44, .25)}[k]; pts = []
    for i in range(n * 6):
        if len(pts) >= n: break
        q = rng.normal(0, R0 * .55, 2); r = rng.uniform(.021, .036) if not far else .036
        if all(np.hypot(*(q - a[0])) > (r + a[1]) * .62 for a in pts): pts.append((q, r))
    for q, r in pts:
        hh = rng.uniform(.05, .13) * (1.15 - .5 * np.hypot(*q) / R0); lean = rng.normal(0, .02, 2); O = np.array([*(q * .8 - lean), -.005])
        st = Curve(np.array([O, O + (np.array([*q, hh]) - O) * [.35, .35, .5], [*q, hh]])); p.tube(st, .0009, .0007, su(0), sides=4 if not far else 3, seg=4 if not far else 2)
        w = unit(np.array([*(q / R0 * .35 + rng.normal(0, .16, 2)), 1])); f = fl[rng.integers(len(fl))]; a = rng.uniform(0, 6.28); d = perp(w, direction(a, 0))
        dr = rng.uniform(.25, .75, 3) if rng.random() < .8 else rng.uniform(1.0, 1.7, 3); p.leaf(f, st.P[-1], d, w, r, rng, droop=dr, fold=rng.uniform(.1, .32), wave=.02, flutter=1)
    if not far and "WhiteFlowers" in SHEETS and (ROOT / SHEETS["WhiteFlowers"]["png"]).exists() and k != "C":
        bl = white_blossoms()
        for _ in range({"A": 5, "B": 3}[k]):
            q = rng.normal(0, R0 * .45, 2); hh = rng.uniform(.10, .16); st = arch(np.array([*q, 0]), rng.uniform(0, 6), 1.45, hh, .35, n=6, rng=rng); p.tube(st, .0006, .0005, su(0), sides=4)
            w = unit(st.T[-1] + UP * .5); p.leaf(bl[rng.integers(len(bl))], st.P[-1], perp(w, unit(rng.normal(size=3))), w, .011, rng, droop=-.5, fold=.2, wave=.03, slot=1)
    p.save(ao_strength=.95, density=1.0, bend_power=1.4)

def white_blossoms():
    s = sheet("WhiteFlowers"); c = [q for q in s.pieces if .75 < q.w / q.h < 1.33 and q.cy < s.S * .30 and q.area > .45 * q.w * q.h]
    return flat_leaves(s, c or s.pieces[:4], "centre", eps=3, axes=5)

@reg("SM_WhiteFlowers_A", "SM_WhiteFlowers_B", slots=["WhiteFlowers", "Sorrel"])
def whiteflowers(name):
    """wood anemone like: whorl of leaves (sorrel sheet) under one nodding white blossom"""
    rng = rng_of(name); p = Plant(name, ["WhiteFlowers", "Sorrel"]); bl = white_blossoms(); fl = leaves("Sorrel", 3, 3, "centre", eps=4, axes=3)
    for i in range(16 if name[-1] == "A" else 8):
        q = rng.normal(0, .13 if name[-1] == "A" else .08, 2); h = rng.uniform(.08, .17); st = arch(np.array([*q, -.005]), rng.uniform(0, 6.28), 1.45, h, .5 * rng.random(), n=7, rng=rng); p.tube(st, .0009, .0006, su(0), sides=4)
        o, T, N, S = st.at(.62)
        for k in range(3):
            a = 2.09 * k + rng.normal(0, .2); d = unit(np.cos(a) * N + np.sin(a) * S + T * .35); pe = arch(o, math.atan2(d[1], d[0]), math.asin(np.clip(d[2], -1, 1)), .012, .3, n=3); p.tube(pe, .0006, .0005, su(0), sides=3)
            w = unit(T + d * -.15); p.leaf(fl[rng.integers(9)], pe.P[-1], d, perp(d, T), .014, rng, droop=rng.uniform(.3, .8, 3), fold=.25, slot=1)
        w = unit(st.T[-1] + UP * .4 + rng.normal(0, .2, 3)); p.leaf(bl[rng.integers(len(bl))], st.P[-1], perp(w, S), w, rng.uniform(.012, .018), rng, droop=-.55, fold=.15, wave=.03)
    p.save(ao_strength=.8, density=1)

@reg("SM_Horsetail_A", "SM_Horsetail_B", "SM_Horsetail_Far", slots=["Moss"])
def horsetail(name):
    rng = rng_of(name.replace("_Far", "_A")); far = name.endswith("Far"); p = Plant(name, ["Moss"]); n = 9 if not name.endswith("B") else 4
    for i in range(n):
        O = np.array([*rng.normal(0, .12, 2), -.01]); H = rng.uniform(.22, .5); st = arch(O, rng.uniform(0, 6.28), 1.48, H, .25 * rng.random(), n=10, rng=rng); r = .0019 * (H / .4) ** .5
        p.tube(st, r, r * .35, su(2), sides=6, rnd=.4); m = int(H / .026); rn = rng.uniform(.1, .8)
        for j in range(1, m):
            t = .12 + .86 * j / m; q, T, N, S = st.at(t); w = r * (1.25 - .7 * t)
            if not far: p.tube(Curve(np.array([q - T * .0035, q + T * .0012])), w * 1.25, w * 1.5, su(3), sides=6, seg=1, rnd=.1)
            L = .075 * np.sin(np.pi * (.18 + .80 * t)) ** .8 * rng.uniform(.9, 1.1) * (H / .4) ** .5; nb = 11 if not far else 6
            for k in range(nb):
                a = 2 * np.pi * (k + j * .5) / nb + rng.normal(0, .08); d = unit(np.cos(a) * N + np.sin(a) * S + T * .55); b = arch(q + d * w * .8, math.atan2(d[1], d[0]), math.asin(np.clip(d[2], -1, 1)), L * rng.uniform(.8, 1.1), .55 + rng.normal(0, .15), n=4 if not far else 2)
                p.ribbon(b, lambda t: (.0007 if not far else .0013) * (1 - t * .6), su(2), nw=2 if not far else 1, fold=.9, rnd=rn, flutter=.7)
    p.save(ao_strength=.6, density=.6, bend_power=1.4)

@reg("SM_Umbel_A", "SM_Umbel_B", "SM_Umbel_C", "SM_Umbel_Far", slots=["Umbel"])
def umbel(name):
    """cow parsley: hollow ribbed stem, forked, white compound umbels, ferny leaves"""
    k = name.split("_")[-1]; rng = rng_of(name.replace("_Far", "_A")); far = k == "Far"; p = Plant(name, ["Umbel"]); s = sheet("Umbel"); lv = [q for q in s.pieces if q.cy > s.S * .56 and q.area > 9000]
    lf = flat_leaves(s, lv, "bottom", eps=2.6 if not far else 10, rib=6 if not far else 1)
    # single umbellets: cut out of the umbels by removing the thin rays
    from scipy import ndimage as ndi
    from cutout import Piece
    m = s.mask.copy(); m[int(s.S * .55):] = 0; m = ndi.binary_opening(ndi.binary_closing(m, iterations=3), iterations=4); lab, c = ndi.label(m); ps = []
    for i, sl in enumerate(ndi.find_objects(lab)):
        q = lab[sl] == i + 1
        if 700 < q.sum() < 12000 and .5 < q.shape[0] / q.shape[1] < 2: ps.append(Piece(np.pad(q & s.mask[sl], 2), sl[1].start - 2, sl[0].start - 2))
    up = [q for q in ps if q.cy < s.S * .33]; um = flat_leaves(s, up, "centre", eps=2.2 if not far else 5, axes=6 if not far else 3)
    H = {"A": 1.0, "B": .75, "C": .55, "Far": 1.0}[k]; tops = []
    main = arch(np.array([0, 0, -.01]), rng.uniform(0, 6), 1.5, H, .12, n=14, rng=rng); p.tube(main, .0038 * H ** .5, .0018, su(0), sides=7 if not far else 4); tops.append(main)
    for t in ([.52, .68, .82] if k != "C" else [.6]):
        q, T, N, S = main.at(t + rng.normal(0, .02)); a = rng.uniform(0, 6.28); d = unit(T + (np.cos(a) * N + np.sin(a) * S) * .75); b = arch(q, math.atan2(d[1], d[0]), math.asin(np.clip(d[2], -1, 1)), H * rng.uniform(.28, .46), -.45, n=8, rng=rng); p.tube(b, .0021, .0012, su(0), sides=5 if not far else 3); tops.append(b)
        p.leaf(lf[rng.integers(len(lf))], q, unit(d - T * .5), perp(unit(d - T * .5), T), .13 * H, rng, droop=.7, fold=.1)
    for a in range(5 if not far else 3): q = arch(direction(a * GOLD, 0) * .012, a * GOLD + rng.normal(0, .3), rng.uniform(.5, 1.2), rng.uniform(.08, .2), .3, n=4); p.tube(q, .0018, .0012, su(0), sides=4); p.leaf(lf[rng.integers(len(lf))], q.P[-1], q.T[-1], q.N[-1], rng.uniform(.2, .34) * H ** .5, rng, droop=.9, fold=.12, wave=.02)
    for b in tops:
        R0 = rng.uniform(.048, .066) * (1 if b is main else .82); o, T = b.P[-1], b.T[-1]; w = unit(T + UP * .7); a0 = perp(w); b0 = np.cross(w, a0); nr = 13 if not far else 7
        for j in range(nr + (6 if not far else 1)):
            inner = j >= nr; a = 2 * np.pi * j / (nr if not inner else 6) + rng.normal(0, .12); rr = R0 * (rng.uniform(.88, 1.08) if not inner else rng.uniform(.35, .55)); e = o + (a0 * np.cos(a) + b0 * np.sin(a)) * rr + w * (R0 * .72 - rr * rr / R0 * .42)
            ray = Curve(np.array([o, o + (e - o) * .5 + w * -.004 + (e - o) * [0, 0, .06], e])); p.tube(ray, .0005, .0004, su(0), sides=3, seg=2)
            nw = unit(w * 1.5 + unit(e - o) * .8); f = um[rng.integers(len(um))]; r = .0165 * rng.uniform(.85, 1.15) * (1 if not far else 1.7)
            p.leaf(f, e + nw * .002, perp(nw, a0), nw, r, rng, droop=rng.uniform(.6, 1.0, 6 if not far else 3), fold=.25, wave=.10, flutter=.8)
    p.save(ao_strength=.6, density=.6, bend_power=1.4)

@reg("SM_Harebell_A", "SM_Harebell_B", "SM_Daisy_A", "SM_Daisy_B", "SM_Aster_A", "SM_Aster_B", slots=["Flowers"])
def meadowflower(name):
    kind = name.split("_")[1]; rng = rng_of(name); p = Plant(name, ["Flowers"]); g = sheet("Flowers").grid(4); n = 9 if name.endswith("A") else 5
    lf = flat_leaves(sheet("Flowers"), g[3], "bottom", eps=3, rib=3); row = {"Harebell": 0, "Aster": 1, "Daisy": 2}[kind]; H = {"Harebell": .32, "Aster": .16, "Daisy": .42}[kind]; R0 = {"Harebell": .02, "Aster": .014, "Daisy": .021}[kind]
    fl = None if kind == "Harebell" else flat_leaves(sheet("Flowers"), g[row], "centre", eps=2.6, axes=10 if kind == "Daisy" else 5)
    pc = max(g[0], key=lambda q: q.area) if kind == "Harebell" else None
    for i in range(n):
        O = np.array([*rng.normal(0, .07 if kind != "Aster" else .05, 2), -.005]); az = rng.uniform(0, 6.28); st = arch(O, az, 1.45, H * rng.uniform(.6, 1.1), .3 if kind != "Harebell" else .55, n=9, rng=rng); p.tube(st, .0011 if kind != "Harebell" else .0007, .0006, su(0), sides=5)
        for j in range(4 if i % 2 else 7):
            a = j * GOLD; low = j > 1; o = O + UP * .01 if low else st.at(.2 + .22 * j)[0]; d = direction(a, rng.uniform(.3, 1.0)); p.leaf(lf[rng.integers(len(lf))], o, d, perp(d), rng.uniform(.03, .065) * (1 if low else .7), rng, droop=.7, fold=.25, width=.8)
        if kind != "Harebell":
            w = unit(st.T[-1] + UP * .4 + rng.normal(0, .25, 3)); ff = fl[rng.integers(len(fl))]; p.leaf(ff, st.P[-1], perp(w), w, R0 * rng.uniform(.85, 1.1), rng, droop=float(rng.uniform(-.25, .5)) * np.ones(10 if kind == "Daisy" else 5), fold=.08, wave=.05)
        else:
            for t in (1.0, .8, .62)[:rng.integers(1, 4)]:
                q, T, N, S = st.at(min(t, .999)); d = unit(N * rng.normal(0, 1) + S * rng.normal(0, 1) + T * .4); pe = arch(q, math.atan2(d[1], d[0]), .5, .02, 1.6, n=5); p.tube(pe, .0005, .0004, su(0), sides=4); bell(p, pe.P[-1], unit(pe.T[-1] - UP * .5), R0, pc, rng)
    p.save(ao_strength=.6, density=.7, bend_power=1.4)

def bell(p, o, d, L, pc, rng):
    """harebell: lathe of 5 petals; colour from the side view picture"""
    s = sheet("Flowers"); a = perp(d); b = np.cross(d, a); nu = 15; tv = np.array([0, .12, .35, .6, .82, 1.0]); rv = np.array([.08, .30, .40, .42, .50, .74]); V, U = [], []
    x0, x1 = pc.x0 + pc.w * .32, pc.x0 + pc.w * .68; y0, y1 = pc.y0 + pc.h * .72, pc.y0 + pc.h * .42
    # the bell part of the cell: widest rows of the mask
    for t, r in zip(tv, rv):
        for j in range(nu + 1):
            q = 2 * np.pi * j / nu; lobe = .5 + .5 * np.cos(5 * q); tt = t * (1 + .22 * (lobe - .5) * t ** 3); rr = r * (1 + .16 * lobe * t ** 4); V.append(o + d * L * tt + (a * np.cos(q) + b * np.sin(q)) * rr * L * .62); u = abs(2 * ((j / nu * 2.5) % 1) - 1); U.append((u, t))
    U = np.array(U); m = pc.mask; ys = np.nonzero(m.sum(1) > .55 * m.sum(1).max())[0]; yy0, yy1 = ys.min(), ys.max(); mid = m[(yy0 + yy1) // 2]; xs = np.nonzero(mid)[0]; cx = xs.mean(); hw = (xs.max() - xs.min()) / 2 * .7
    up = pc.cy < 0; uv = s.uv(pc.x0 + cx + (U[:, 0] - .5) * hw * 1.4, pc.y0 + yy1 + (yy0 - yy1) * (.05 + .85 * U[:, 1])); T = []
    for i in range(len(tv) - 1):
        for j in range(nu): e = i * (nu + 1) + j; T += [[e, e + 1, e + nu + 2], [e, e + nu + 2, e + nu + 1]]
    p.add(np.array(V), np.array(T), uv, leaf=1, rnd=rng.random(), flutter=.6, pivot=o)

# ================================================================= grasses (one shared atlas)
def blade(p, O, az, el, L, w, droop, rng, col, seg=7, rnd=None, power=1.6, twist=0., nw=2, fold=.35):
    cv = arch(O, az, el, L, droop, n=seg, power=power, sway=rng.normal(0, .35), rng=rng); sh = lambda t: w * (.55 + .45 * min(t / .25, 1)) * (1 - max(t - .35, 0) / .65) ** .75 if t < .999 else 0.
    p.ribbon(cv, sh, grassatlas.guv(col), nw=nw, fold=fold, rnd=rng.random() if rnd is None else rnd, flutter=.6, twist=twist, roll=rng.normal(0, .5)); return cv

def tuft(p, rng, n, H, w, cols, R0, spread=.55, droop=1.2, seg=7, center=(0, 0), nw=2):
    for i in range(n):
        a = rng.uniform(0, 6.28); r = R0 * rng.random() ** .6; O = np.array([center[0] + r * np.cos(a), center[1] + r * np.sin(a), -.008]); a2 = a + rng.normal(0, .7); L = H * rng.uniform(.45, 1.15) * 1.12
        blade(p, O, a2, 1.5 - rng.random() ** 1.2 * spread * (.5 + r / R0), L, w * rng.uniform(.7, 1.25), droop * rng.uniform(.3, 1.5), rng, cols[rng.integers(len(cols))], seg=seg, twist=rng.normal(0, .8), nw=nw)

def spikelet(p, o, d, n, L, w, col, rng, rnd):
    """small folded husk, 2 facets each side"""
    s = np.cross(n, d); V = np.array([o, o + d * L * .4 + s * w - n * w * .5, o + d * L * .45 + n * w * .9, o + d * L * .4 - s * w - n * w * .5, o + d * L]); T = np.array([[0, 1, 2], [0, 2, 3], [1, 4, 2], [2, 4, 3]])
    p.add(V, T, grassatlas.guv(col)(np.array([.5, .95, .5, .05, .5]), np.array([0, .4, .45, .4, 1.])), leaf=1, rnd=rnd, flutter=1, pivot=o)

def head(p, cv, t0, kind, rng, far=False):
    """seed head on the last part of a culm"""
    rn = rng.random(); L = cv.L * (1 - t0)
    if kind == "plume":            # Calamagrostis / rye like, dense, silky, nodding (Style/03)
        for i in range(170 if not far else 22):
            t = t0 + (1 - t0) * (i + rng.random()) / (170 if not far else 22); s = (t - t0) / (1 - t0); q, T, N, S = cv.at(min(t, .999)); a = i * GOLD; o = np.cos(a) * N + np.sin(a) * S; sp = np.interp(s, [0, .25, .7, 1], [.55, 1, .7, .15])
            d = unit(T + o * .40 * sp); b = q + o * .0008 + d * L * .17 * sp * rng.random(); spikelet(p, b, unit(d + rng.normal(0, .14, 3)), perp(d, o), (.0095 if not far else .024) * rng.uniform(.8, 1.3), .00125 if not far else .0036, 12 + (i % 3 == 0), rng, rn)
    elif kind == "panicle":        # bent grass / fescue: open whorls of hair-thin branches
        for j in range(8 if not far else 4):
            t = t0 + (1 - t0) * (j / (8 if not far else 4)) ** .9; q, T, N, S = cv.at(min(t, .99)); Lb = L * .42 * (1 - .75 * j / 8)
            for k in range(4 if not far else 3):
                a = 1.57 * k + j * .8 + rng.normal(0, .3); o = np.cos(a) * N + np.sin(a) * S; d = unit(T * .8 + o * .75); b = arch(q, math.atan2(d[1], d[0]), math.asin(np.clip(d[2], -1, 1)), Lb * rng.uniform(.6, 1.1), .5, n=3); p.ribbon(b, lambda t: .00022, grassatlas.guv(10), nw=1, rnd=rn, flutter=.9)
                for m in range(6 if not far else 2): x, T2, N2, S2 = b.at(.35 + .62 * m / 6 + .05 * rng.random()); d2 = unit(T2 + (N2 * rng.normal(0, 1) + S2 * rng.normal(0, 1)) * .6); spikelet(p, x, d2, perp(d2), .0045 if not far else .012, .0008 if not far else .002, 13 - (m % 2), rng, rn)
    elif kind == "timothy":
        for i in range(120 if not far else 24): t = t0 + (1 - t0) * i / (120 if not far else 24); q, T, N, S = cv.at(min(t, .999)); a = i * GOLD; o = np.cos(a) * N + np.sin(a) * S; r = .0028 * np.sin(np.pi * np.clip((t - t0) / (1 - t0) * .9 + .06, 0, 1)) ** .4; d = unit(T * .7 + o); spikelet(p, q + o * r * .5, d, perp(d), .0036 if not far else .008, .0009 if not far else .0025, 13, rng, rn)
    elif kind == "sedge":
        for j in range(3):
            t = 1 - .13 * j; q, T, N, S = cv.at(min(t, .999)); a = rng.uniform(0, 6.28); d = unit(T + (np.cos(a) * N + np.sin(a) * S) * .8); b = arch(q, math.atan2(d[1], d[0]), math.asin(np.clip(d[2], -1, 1)), .045, 1.3, n=6); p.ribbon(b, lambda t: .0003, grassatlas.guv(10), nw=1, rnd=rn)
            for i in range(26 if not far else 8): x, T2, N2, S2 = b.at(.45 + .55 * i / 26); a = i * GOLD; o = np.cos(a) * N2 + np.sin(a) * S2; spikelet(p, x + o * .0012, unit(T2 + o * .5), perp(unit(T2 + o * .5), o), .0042, .0011, 14, rng, rn)

def culm(p, O, az, el, H, r, droop, rng, kind, frac, bl=2, far=False, w=.0022):
    cv = arch(O, az, el, H, droop, n=18, power=3.2, sway=rng.normal(0, .2), rng=rng); t0 = 1 - frac
    p.tube(cv, lambda t: r * (1 - .65 * t), 0, lambda u, v: grassatlas.guv(10)(u, np.clip(v, 0, 1)), sides=4 if not far else 3, seg=16 if not far else 5, rnd=rng.random(), vrep=1.0, leafflag=0)
    for i in range(bl):
        q, T, N, S = cv.at(rng.uniform(.12, .62)); a = rng.uniform(0, 6.28); blade(p, q, a, rng.uniform(.8, 1.25), H * rng.uniform(.16, .32), w, rng.uniform(.5, 1.7), rng, rng.integers(0, 6), seg=6 if not far else 3, nw=2 if not far else 1)
    head(p, cv, t0, kind, rng, far)

@reg("SM_GrassForest_A", "SM_GrassForest_B", "SM_GrassForest_C", "SM_GrassForest_Far", slots=["Grass"])
def grassforest(name):
    rng = rng_of(name.replace("_Far", "_A")); k = name.split("_")[-1]; p = Plant(name, ["Grass"]); far = k == "Far"
    n, H, r = {"A": (46, .27, .035), "B": (30, .19, .03), "C": (64, .22, .11), "Far": (16, .28, .05)}[k]; tuft(p, rng, n, H, .0017 if not far else .0036, [0, 1, 2, 3, 4, 5], r, spread=.75, droop=1.5, seg=10 if not far else 3, nw=2 if not far else 1)
    p.save(ao_strength=.9, density=.9, normal_up=.35, bend_power=1.4)

@reg("SM_GrassShort_A", "SM_GrassShort_B", slots=["Grass"])
def grassshort(name):
    """lawn-like patch 60 x 60 cm that closes the ground between bigger plants"""
    rng = rng_of(name); p = Plant(name, ["Grass"]); n = 300 if name[-1] == "A" else 190
    for i in range(n): q = rng.uniform(-.32, .32, 2); H = .085 * (1 + .5 * np.sin(q[0] * 13 + 1) * np.sin(q[1] * 11)); a = rng.uniform(0, 6.28); blade(p, np.array([*q, -.006]), a, 1.5 - .7 * rng.random(), H * rng.uniform(.5, 1.5), .0014, rng.uniform(.3, 1.8), rng, rng.integers(0, 6), seg=4, nw=1)
    p.save(ao_strength=.9, density=.9, normal_up=.45)

def meadow(name, H, kinds, nb, nc, w=.0021, R0=.13, frac=(.18, .24), droop=1.1):
    rng = rng_of(name.replace("_Far", "_A")); far = name.endswith("Far"); p = Plant(name, ["Grass"])
    if far: nb, nc, w = nb // 4, max(3, nc // 2), w * 2.2
    for i in range(nb):
        a = rng.uniform(0, 6.28); r = R0 * rng.random() ** .55; O = np.array([r * np.cos(a), r * np.sin(a), -.008]); blade(p, O, a + rng.normal(0, .9), 1.52 - rng.random() ** 1.4 * .5, H * rng.uniform(.35, .8), w * rng.uniform(.7, 1.3), rng.uniform(.2, 1.9), rng, rng.integers(0, 6), seg=9 if not far else 3, twist=rng.normal(0, 1.2), nw=2 if not far else 1)
    for i in range(nc):
        a = rng.uniform(0, 6.28); r = R0 * rng.random() ** .55; O = np.array([r * np.cos(a), r * np.sin(a), -.008]); k = kinds[rng.integers(len(kinds))]; f = rng.uniform(*frac) * (1.5 if k == "panicle" else .5 if k == "timothy" else 1)
        culm(p, O, a + rng.normal(0, .8), 1.53 - .16 * rng.random(), H * rng.uniform(.75, 1.1), .0011, (droop if k == "plume" else .35 if k == "timothy" else .55) * rng.uniform(.6, 1.3), rng, k, f, bl=2, far=far, w=w)
    p.save(ao_strength=.85, density=.8, normal_up=.3, bend_power=1.5)

@reg("SM_MeadowPlume_A", "SM_MeadowPlume_B", "SM_MeadowPlume_C", "SM_MeadowPlume_Far", slots=["Grass"])
def meadowplume(name): k = name.split("_")[-1]; H, nb, nc = {"A": (.95, 70, 12), "B": (.75, 54, 8), "C": (1.1, 44, 6), "Far": (.95, 70, 12)}[k]; meadow(name, H, ["plume"], nb, nc, w=.0026)
@reg("SM_MeadowFine_A", "SM_MeadowFine_B", "SM_MeadowFine_C", "SM_MeadowFine_Far", slots=["Grass"])
def meadowfine(name): k = name.split("_")[-1]; H, nb, nc = {"A": (.55, 76, 10), "B": (.42, 64, 6), "C": (.62, 50, 9), "Far": (.55, 76, 10)}[k]; meadow(name, H, ["panicle", "panicle", "timothy"], nb, nc, w=.0016, frac=(.2, .3))
@reg("SM_MeadowBlades_A", "SM_MeadowBlades_B", slots=["Grass"])
def meadowblades(name): rng = rng_of(name); p = Plant(name, ["Grass"]); tuft(p, rng, 80 if name[-1] == "A" else 60, .5 if name[-1] == "A" else .34, .0022, [0, 1, 2, 3, 4, 5], .15, spread=.6, droop=1.4, seg=8); p.save(ao_strength=.9, density=.9, normal_up=.35)

@reg("SM_Sedge_A", "SM_Sedge_B", "SM_Sedge_Far", slots=["Grass"])
def sedge(name):
    rng = rng_of(name.replace("_Far", "_A")); far = name.endswith("Far"); p = Plant(name, ["Grass"]); H = .72 if not name.endswith("B") else .5
    tuft(p, rng, (64 if name[-1] != "B" else 40) if not far else 18, H, .0028 if not far else .006, [6, 7, 8, 9], .07, spread=.55, droop=1.35, seg=9 if not far else 4, nw=2 if not far else 1)
    for i in range(6 if not far else 0): a = rng.uniform(0, 6.28); culm(p, np.array([.05 * np.cos(a), .05 * np.sin(a), -.01]), a, 1.42, H * rng.uniform(.85, 1.1), .0013, .7, rng, "sedge", .05, bl=0)
    p.save(ao_strength=.9, density=.8, normal_up=.25, bend_power=1.5)

@reg("SM_Reed_A", "SM_Reed_B", "SM_Reed_C", "SM_Reed_Far", slots=["Grass"])
def reed(name):
    """rush/reed stand for shallow water; stems continue 35 cm below the origin"""
    rng = rng_of(name.replace("_Far", "_A")); far = name.endswith("Far"); k = name.split("_")[-1]; p = Plant(name, ["Grass"]); n, H, R0 = {"A": (64, 1.0, .24), "B": (36, .8, .18), "C": (22, 1.2, .2), "Far": (18, 1.0, .22)}[k]
    for i in range(n):
        a = rng.uniform(0, 6.28); r = R0 * rng.random() ** .6; O = np.array([r * np.cos(a), r * np.sin(a), -.35]); h = H * rng.uniform(.55, 1.1) + .35; broken = rng.random() < .08
        if rng.random() < .45:
            cv = arch(O, a, 1.52 - .15 * rng.random(), h, .2 + (1.6 if broken else 0) * rng.random(), n=8, power=3, rng=rng); p.tube(cv, lambda t: .0024 * (1 - .75 * t), 0, lambda u, v: grassatlas.guv(11)(u, np.clip(v, 0, 1)), sides=5 if not far else 3, seg=7 if not far else 3, vrep=1., rnd=rng.random(), leafflag=1.)
        else: blade(p, O, a + rng.normal(0, .8), 1.53 - .14 * rng.random(), h, .0042 if not far else .006, rng.uniform(.15, 1.0), rng, rng.integers(6, 10), seg=9 if not far else 3, power=3.0, twist=rng.normal(0, 1.4), nw=2 if not far else 1)
    p.save(ao_strength=.6, density=.6, normal_up=.2, bend_power=1.6)

# ================================================================= moss
def moss_shoots(eps, pick): return leaves("Moss", 4, 6, "bottom", eps=13, rib=1, pick=pick, close=4) if eps < 10 else zigzag_leaves(sheet("Moss"), [p for i in pick for p in sheet("Moss").grid(4, 6)[i]], rows=4)
def moss_on(p, rng, n, surf, L, fl, jitter=.6, lie=.5):
    """surf(rng) -> point, normal, depth 0..1; shoots stand on the surface, tips turned over"""
    for i in range(n):
        o, nr, e = surf(rng); a = rng.uniform(0, 6.28); t = perp(nr, direction(a, .1)); s = np.cross(nr, t); d = unit(nr * (1 - lie * rng.random()) + t * rng.uniform(.25, 1.0) * jitter); l = L * rng.uniform(.6, 1.2) * (.55 + .45 * e)
        p.leaf(fl[rng.integers(len(fl))], o - nr * l * .18, d, unit(nr - t * .3 + s * rng.normal(0, .4)), l, rng, droop=rng.uniform(.5, 1.6), fold=.35, curl=.4, twist=rng.normal(0, .7), wave=.03, flutter=.15, leafflag=0.)

@reg("SM_MossCushion_A", "SM_MossCushion_B", "SM_MossCushion_C", "SM_MossCarpet_A", "SM_MossCarpet_B", "SM_MossCarpet_C", "SM_MossCarpet_Far", slots=["Moss"])
def moss(name):
    rng = rng_of(name.replace("_Far", "_A")); far = name.endswith("Far"); p = Plant(name, ["Moss"]); cush = "Cushion" in name; k = name.split("_")[-1]
    fl = moss_shoots(16, [0, 1, 2] if k != "C" else [2, 3]); A, B, H = {"A": (.17, .13, .075), "B": (.10, .09, .055), "C": (.24, .15, .07)}[k] if cush else {"A": (.34, .28, .03), "B": (.24, .2, .025), "C": (.42, .2, .03), "Far": (.34, .28, .03)}[k]
    ph = rng.uniform(0, 6.28, 6); lob = lambda a: 1 + .16 * np.sin(2 * a + ph[0]) + .12 * np.sin(3 * a + ph[1]) + .07 * np.sin(5 * a + ph[2])
    f = lambda x, y: H * (np.clip(1 - ((x / A) ** 2 + (y / B) ** 2) / lob(np.arctan2(y / B, x / A)) ** 2, 0, 1) ** (.55 if cush else .45) * (1 + .28 * np.sin(x * 34 / (1 + 3 * A) + ph[3]) * np.sin(y * 41 / (1 + 3 * A) + ph[4])))
    # base body, dark, just under the shoots
    m, q = (9, 26) if not far else (3, 10); V = [[0, 0, float(f(0, 0)) * .82]]; U = [[.5, .5]]
    for i in range(1, m + 1):
        for j in range(q): a = 2 * np.pi * j / q; r = (i / m) ** .8 * .985; x, y = A * lob(a) * r * np.cos(a), B * lob(a) * r * np.sin(a); V.append([x, y, float(f(x, y)) * .82 - .02 * (i == m)]); U.append([abs(2 * j / q - 1), i / m * .1])
    T = [[0, 1 + j, 1 + (j + 1) % q] for j in range(q)]
    for i in range(m - 1):
        for j in range(q): a, b = 1 + i * q + j, 1 + i * q + (j + 1) % q; T += [[a, a + q, b + q], [a, b + q, b]]
    p.add(np.array(V), np.array(T), Sheet.strip_uv(1, np.array(U)[:, 0], np.array(U)[:, 1]), leaf=0, rnd=.4)
    def surf(r):
        a = r.uniform(0, 6.28); s = r.random() ** .5 * .99; x, y = A * lob(a) * s * np.cos(a), B * lob(a) * s * np.sin(a); h = .004; g = np.array([(f(x - h, y) - f(x + h, y)) / 2 / h, (f(x, y - h) - f(x, y + h)) / 2 / h, 1.]); g[:2] = np.clip(g[:2], -2.5, 2.5); return np.array([x, y, float(f(x, y)) * .9]), unit(g), float(np.clip((1 - s) * 4, 0, 1))
    area = np.pi * A * B * (1.35 if cush else 1.0)
    if not far: moss_stars(p, rng, int(area * (30000 if cush else 21000)), surf, .017 if cush else .021, lie=.45 if cush else .7)
    else: moss_on(p, rng, int(area * (26000 if cush else 15000) * (1 if not far else .02)), surf, .019 if cush else .022 if not far else .09, fl, lie=.55 if cush else .8)
    p.save(ao_strength=.9, density=.5, normal_up=.25, ground_ao=.35)

def moss_stars(p, rng, n, surf, L, lie=.5, m=10):
    """feather and star moss of real leaflets: every shoot carries m narrow spikes (1 triangle each) round its tip"""
    o, nr, e = (np.array(x) for x in zip(*[surf(rng) for _ in range(n)])); a = rng.uniform(0, 6.28, n); t = np.stack([np.cos(a), np.sin(a), np.full(n, .1)], 1); t = unit(t - nr * (t * nr).sum(1, keepdims=True)); s = np.cross(nr, t)
    d = unit(nr * (1 - lie * rng.random(n))[:, None] + t * rng.uniform(.1, .9, n)[:, None] * lie * 1.2); l = L * rng.uniform(.6, 1.25, n) * (.5 + .5 * e); x = unit(np.cross(d, t + 1e-3)); y = np.cross(d, x); rnd = rng.random(n)
    k = np.arange(m); h = .30 + .70 * (k + .5) / m; az = k * GOLD + a[:, None]; side = np.cos(az)[..., None] * x[:, None] + np.sin(az)[..., None] * y[:, None]; up = (.45 + .9 * h ** 3)[None, :, None]; dd = unit(d[:, None] * up + side * (1.0 - .55 * h ** 3)[None, :, None])
    b = o[:, None] - nr[:, None] * .003 + d[:, None] * (l[:, None] * h)[..., None]; ln = (l[:, None] * .52 * rng.uniform(.75, 1.25, (n, m)) * (1.15 - .4 * h))[..., None]; w = ln * .105; c = unit(np.cross(dd, d[:, None] + side * .3)); V = np.stack([b - c * w, b + c * w, b + dd * ln], 2).reshape(-1, 3); q = len(V) // 3
    N = np.repeat(unit(d[:, None] * .8 + side * .5 + nr[:, None] * .5).reshape(-1, 3), 3, 0); st = np.where(rng.random((n, m)) < .30 + .45 * h, 2, 0).reshape(-1); v = rng.random(q); U = np.zeros((q * 3, 2))
    for i in (0, 2):
        j = np.repeat(st == i, 3); U[j] = Sheet.strip_uv(i, np.tile([.2, .8, .5], q)[j], (np.repeat(v, 3) + np.tile([0, 0, .03], q))[j], 1.)
    p.add(V, np.arange(q * 3).reshape(-1, 3), U, N=N, leaf=0, rnd=np.repeat(rnd, m * 3), flutter=np.tile([0, 0, .2], q), pivot=np.repeat(o, m * 3, 0))

@reg("SM_MossDrape_A", "SM_MossDrape_B", slots=["Moss"])
def mossdrape(name):
    """hanging moss for logs and branches: origin at the top edge, falls along -Z, back side towards -X"""
    rng = rng_of(name); p = Plant(name, ["Moss"]); fl = moss_shoots(8, [0, 1]); W, H = (.22, .24) if name[-1] == "A" else (.12, .3)
    for i in range(520 if name[-1] == "A" else 330):
        y = rng.uniform(-W, W); e = H * (1 - (y / W) ** 2) * (.7 + .3 * np.sin(y * 50 + 1)); z = -rng.random() ** 1.2 * e; o = np.array([.012 * rng.random(), y, z]); d = unit(np.array([.35 * rng.random(), rng.normal(0, .3), -1 if z < -.02 else rng.uniform(-.6, .4)]))
        p.leaf(fl[rng.integers(len(fl))], o, d, unit(np.array([1, rng.normal(0, .4), .1])), .045 * rng.uniform(.6, 1.3), rng, droop=.3, fold=.3, curl=.4, twist=rng.normal(0, .6), leafflag=0, flutter=.4)
    P = p.arrays()["P"]; p.save(ao_strength=.7, density=.4, ground_ao=0)

# ================================================================= litter and mushrooms
def litter_pieces():
    s = sheet("Litter"); g = {}; S = s.S
    for q in s.pieces:
        r = q.cy / S; c = q.cx / S; k = "needle" if r < .14 and q.w < 40 else "clump" if r < .14 else "twig" if r < .32 else "cone" if r < .52 else "hemlock" if r < .63 and c < .30 else "scale" if r < .63 else "hazel" if r < .82 and c < .38 else "maple" if r < .82 else "fern"
        g.setdefault(k, []).append(q)
    return s, g
_LP = {}
def lit(kind, eps=3, base="bottom", rib=2):
    s, g = litter_pieces()
    if (kind, eps) not in _LP: _LP[(kind, eps)] = flat_leaves(s, g[kind], base, eps=eps, rib=rib)
    return _LP[(kind, eps)]

def cone(p, o, d, L, rng):
    """Douglas fir cone: scales in a spiral with three-pointed bracts"""
    sc = lit("scale", 5); a = perp(d); b = np.cross(d, a); n = 52
    for i in range(n):
        t = (i + .5) / n; r = L * .23 * np.sin(np.pi * (.10 + .84 * t)) ** .7; q = i * GOLD; e = a * np.cos(q) + b * np.sin(q); c = o + d * L * (t - .5) * .94 + e * r * .35
        dd = unit(e * .8 + d * .75); p.leaf(sc[i % len(sc)], c, dd, unit(d * -.6 + e), L * .24 * (.7 + .5 * np.sin(np.pi * t)), rng, droop=-.7, fold=-.3, wave=.0, leafflag=0, flutter=0, rnd=rng.random(), width=1.1)
        if i % 2 == 0: br = arch(c + e * r * .4, math.atan2(dd[1], dd[0]), math.asin(np.clip(dd[2], -1, 1)), L * .22, -.5, n=2); p.ribbon(br, lambda t: L * .014 * (1 - t), su(0), nw=1, leafflag=0, flutter=0)
    p.tube(Curve(np.array([o - d * L * .46, o, o + d * L * .44])), L * .13, L * .07, su(1), sides=6, seg=2)

def lay(p, f, rng, xy, L, z=.004, tilt=.18, **kw):
    a = rng.uniform(0, 6.28); w = unit(np.array([*rng.normal(0, tilt, 2), 1])); p.leaf(f, np.array([*xy, z]), perp(w, direction(a, 0)), w, L, rng, leafflag=0, flutter=0, **kw)

def twig3(p, rng, xy, L, r, z=None, strip=1):
    a = rng.uniform(0, 6.28); O = np.array([*xy, (z if z is not None else r * .8)]) - direction(a, 0) * L / 2; cv = arch(O, a, rng.normal(.02, .05), L, rng.normal(0, .15), n=6, sway=rng.normal(0, .5), rng=rng); P = cv.P; P[:, 2] = np.clip(P[:, 2], r * .4, r * 1.5 + .012); cv = Curve(P); p.tube(cv, r, r * .5, su(strip), sides=5)
    for _ in range(rng.integers(0, 4)): q, T, N, S = cv.at(rng.uniform(.2, .9)); d = unit(T + S * rng.choice([-1, 1]) * .9 + UP * .15); p.tube(arch(q, math.atan2(d[1], d[0]), .08, L * rng.uniform(.1, .3), .15, n=3, rng=rng), r * .5, r * .22, su(strip), sides=4)

@reg("SM_Litter_Conifer_A", "SM_Litter_Conifer_B", "SM_Litter_Leaves_A", "SM_Litter_Leaves_B", "SM_Litter_Twigs_A", "SM_Litter_Twigs_B", "SM_Cone_A", "SM_Cone_B", "SM_Cones_Group", slots=["Litter"])
def litter(name):
    rng = rng_of(name); p = Plant(name, ["Litter"]); xy = lambda s=.42: rng.uniform(-s, s, 2) * np.sqrt(rng.random())  # denser in the middle, no hard border
    if "Conifer" in name:
        for i in range(420 if name[-1] == "A" else 260):
            q = xy(.6); a = rng.uniform(0, 6.28); L = rng.uniform(.016, .03); cv = arch(np.array([*q, .002 + .006 * rng.random()]), a, rng.normal(.05, .15), L, .4 * rng.random(), n=2); p.ribbon(cv, lambda t: .0007, su(0 if rng.random() < .7 else 3), nw=1, leafflag=0, flutter=0, rnd=rng.random())
        for i in range(7): lay(p, lit("fern", 5)[rng.integers(5, len(lit("fern", 5)))], rng, xy(.5), rng.uniform(.05, .09), droop=.4, fold=.1, wave=.03)
        for i in range(5): twig3(p, rng, xy(.5), rng.uniform(.06, .22), rng.uniform(.0012, .003))
        if name[-1] == "A": cone(p, np.array([*xy(.3), .016]), direction(rng.uniform(0, 6.28), .1), .065, rng)
    elif "Leaves" in name:
        for i in range(34 if name[-1] == "A" else 18):
            mp = rng.random() < .55; f = lit("maple", 4) if mp else lit("hazel", 4); lay(p, f[rng.integers(len(f))], rng, xy(.6), rng.uniform(.06, .12) if mp else rng.uniform(.04, .075), z=.006 + .012 * rng.random(), tilt=.25, droop=rng.uniform(-1., 1.2), fold=rng.uniform(-.1, .5), curl=rng.uniform(-.9, .9), wave=.05, twist=rng.normal(0, .5))
        for i in range(6): twig3(p, rng, xy(.5), rng.uniform(.06, .2), rng.uniform(.001, .0025))
    elif "Twigs" in name:
        for i in range(13 if name[-1] == "A" else 7): twig3(p, rng, xy(.7), rng.uniform(.1, .5), rng.uniform(.0018, .006), strip=int(rng.choice([1, 2, 3])))
    elif name == "SM_Cones_Group":
        for i in range(5): cone(p, np.array([*xy(.3), .017]), direction(rng.uniform(0, 6.28), rng.normal(0, .15)), rng.uniform(.05, .075), rng)
    else: cone(p, np.array([0, 0, .017]), direction(.3, .08), .07 if name[-1] == "A" else .055, rng)
    p.save(ao_strength=.8, density=1, bend_h=100., ground_ao=.4)

@reg("SM_Mushroom_Bolete_A", "SM_Mushroom_Bolete_B", "SM_Mushroom_Small_A", slots=["Mushroom"])
def mushroom(name):
    rng = rng_of(name); p = Plant(name, ["Mushroom"]); g = sheet("Mushroom").grid(4); s = sheet("Mushroom"); small = "Small" in name
    for i in range(1 if name.endswith("Bolete_A") else 3 if not small else 9):
        q = rng.normal(0, .001 if name.endswith("Bolete_A") else .05 if not small else .045, 2); R0 = rng.uniform(.03, .05) if not small else rng.uniform(.007, .014); H = R0 * (1.5 if not small else 3.0) * rng.uniform(.8, 1.2); st = arch(np.array([*q, -.01]), rng.uniform(0, 6), 1.5, H, .25 * rng.random(), n=6, rng=rng); r = R0 * (.32 if not small else .13)
        p.tube(st, lambda t: r * (1.35 - .5 * t + .15 * (t - .5) ** 2), 0, su(0), sides=12, seg=6, rnd=rng.random(), vrep=.05)
        cap = (g[0] if not small else g[3])[rng.integers(4)]; gill = g[1][rng.integers(4)]; w = unit(st.T[-1] + UP); a = perp(w); b = np.cross(w, a); c = st.P[-1]; nu, nv = 22, 8; hump = .55 if not small else .75
        for side, pc in ((1, cap), (0, gill)):
            V, U = [], []; ph = rng.uniform(0, 6.28)
            for iv in range(nv + 1):
                t = iv / nv
                for ju in range(nu): 
                    an = 2 * np.pi * ju / nu; rr = R0 * t * (1 + .04 * np.sin(3 * an + ph)); z = R0 * hump * (1 - t ** 2.2) if side else R0 * (.06 * (1 - t ** 2) + .10 * np.sin(np.pi * t)); z += -R0 * .10 * (t > .99) * side
                    V.append(c + (a * np.cos(an) + b * np.sin(an)) * rr + w * (z - R0 * .05)); U.append(s.uv(pc.x0 + pc.w / 2 + np.cos(an) * t * pc.w * .465, pc.y0 + pc.h / 2 - np.sin(an) * t * pc.h * .465))
            T = [];
            for iv in range(nv):
                for ju in range(nu):
                    e, f2 = iv * nu + ju, iv * nu + (ju + 1) % nu; t2 = [[e, e + nu, f2 + nu], [e, f2 + nu, f2]]
                    T += t2 if side else [x[::-1] for x in t2]
            p.add(np.array(V), np.array(T), np.array(U), leaf=0, rnd=rng.random(), pivot=c)
    p.save(ao_strength=.6, density=.5, bend_h=2.)

# ================================================================= closed ground cover: patches of about 1.3 m, thin at the rim so that neighbours grow into each other
def rose_leaves(eps): g = sheet("Rose").grid(4); return flat_leaves(sheet("Rose"), g[0] + g[1], "bottom", eps=eps, rib=0)      # the sheet also holds flowers and hips
def spots(rng, n, R0, k=.62):
    """places in a round patch, dense in the middle, clumped"""
    c = R0 * .8 * np.sqrt(rng.random((max(6, n // 26), 1))) * np.stack([np.cos(q := rng.uniform(0, 6.28, max(6, n // 26))), np.sin(q)], 1)
    a = rng.uniform(0, 6.28, n); q = (R0 * rng.random(n) ** k)[:, None] * np.stack([np.cos(a), np.sin(a)], 1); m = rng.random(n) < .55; q[m] = (c[rng.integers(len(c), size=n)] + rng.normal(0, .055, (n, 2)))[m]; return q

@reg("SM_TurfMeadow_A", "SM_TurfMeadow_B", "SM_TurfMeadow_C", "SM_TurfMeadow_Far", slots=["Grass"])
def turfmeadow(name):
    k = name.split("_")[-1]; far = k == "Far"; rng = rng_of(name.replace("_Far", "_A")); p = Plant(name, ["Grass"]); n, H, w, nc = {"A": (820, .50, .0026, 9), "B": (900, .36, .0023, 5), "C": (700, .62, .0031, 12), "Far": (150, .52, .0080, 8)}[k]
    wave = rng.uniform(0, 6.28, 2)
    for q in spots(rng, n, .72):
        r = np.hypot(*q); h = H * rng.uniform(.45, 1.15) * (1.08 - .35 * (r / .72) ** 2) * (1 + .18 * np.sin(q[0] * 7 + wave[0]) * np.sin(q[1] * 6 + wave[1])); a = rng.uniform(0, 6.28)
        blade(p, np.array([*q, -.02]), a, 1.52 - rng.random() ** 1.3 * .75, h * 1.12, w * rng.uniform(.65, 1.4), rng.uniform(.25, 2.0), rng, rng.integers(0, 6) if rng.random() < .93 else 15, seg=(6 if h > .3 else 5) if not far else 3, twist=rng.normal(0, 1.0), nw=1)
    kinds = ["panicle", "panicle", "timothy", "plume"]
    for i in range(nc):
        q = spots(rng, 1, .6)[0]; kd = kinds[rng.integers(4)]; culm(p, np.array([*q, -.02]), rng.uniform(0, 6.28), 1.53 - .18 * rng.random(), H * rng.uniform(1.15, 1.75), .0011 if not far else .002, .6 * rng.uniform(.6, 1.4), rng, kd, rng.uniform(.18, .26) * (1.4 if kd == "panicle" else .5 if kd == "timothy" else 1), bl=2 if not far else 0, far=True if kd != "plume" or far else False, w=w)
    p.save(ao_strength=.9, density=.75, normal_up=.45, bend_power=1.5, ground_ao=.7)

@reg("SM_TurfShort_A", "SM_TurfShort_B", "SM_TurfShort_Far", slots=["Grass", "Sorrel", "Rose"])
def turfshort(name):
    """low sward of forest edges, aspen slopes and banks: fine short grass with small herbs and trefoil leaves"""
    k = name.split("_")[-1]; far = k == "Far"; rng = rng_of(name.replace("_Far", "_A")); p = Plant(name, ["Grass", "Sorrel", "Rose"]); n, H, w = {"A": (780, .17, .0019), "B": (640, .24, .0022), "Far": (150, .19, .0070)}[k]
    for q in spots(rng, n, .66):
        h = H * rng.uniform(.4, 1.25); blade(p, np.array([*q, -.015]), rng.uniform(0, 6.28), 1.5 - rng.random() * .8, h, w * rng.uniform(.7, 1.3), rng.uniform(.3, 2.0), rng, rng.integers(0, 6), seg=4 if not far else 2, twist=rng.normal(0, .8), nw=1)
    so, ro = leaves("Sorrel", 3, 3, "centre", eps=10, axes=3), rose_leaves(9)
    for q in spots(rng, 46 if not far else 22, .6):
        h = rng.uniform(.03, .11); w2 = unit(np.array([*rng.normal(0, .22, 2), 1])); d = perp(w2, direction(rng.uniform(0, 6.28), 0)); O = np.array([*q, h])
        if rng.random() < .6: p.leaf(so[rng.integers(len(so))], O, d, w2, rng.uniform(.012, .022) * (1.5 if far else 1), rng, droop=rng.uniform(.2, .8, 3), fold=.2, wave=.02, slot=1)
        else:
            for j in range(4): dd = direction(j * 1.6 + q[0] * 50, .35); p.leaf(ro[rng.integers(len(ro))], O, dd, perp(dd), rng.uniform(.045, .08), rng, droop=.7, fold=.25, wave=.02, slot=2)
    p.save(ao_strength=.9, density=.7, normal_up=.5, bend_power=1.4, ground_ao=.7)

@reg("SM_Herbs_A", "SM_Herbs_B", "SM_Herbs_C", "SM_Herbs_Far", slots=["Rose", "Hazel", "Maple"])
def herbs(name):
    """knee-low broad leaved layer: herbs, seedlings of maple and hazel; closes the ground of woods and edges"""
    k = name.split("_")[-1]; far = k == "Far"; rng = rng_of(name.replace("_Far", "_A")); p = Plant(name, ["Rose", "Hazel", "Maple"]); n, H, R0, mix = {"A": (74, .20, .62, (.62, .92)), "B": (54, .30, .55, (.35, .85)), "C": (90, .12, .6, (.8, .97)), "Far": (46, .20, .62, (.62, .92))}[k]
    e = 9 if not far else 16; ro, ha, ma = rose_leaves(e), leaves("Hazel", 0, 0, "bottom", eps=e, rib=2), leaves("Maple", 0, 0, "bottom", eps=e + 3, rib=2)
    for q in spots(rng, n, R0, .55):
        u = rng.random(); sl = 0 if u < mix[0] else 1 if u < mix[1] else 2; fl = (ro, ha, ma)[sl]; h = H * rng.uniform(.35, 1.25); st = arch(np.array([*q, -.01]), rng.uniform(0, 6.28), 1.45, h, .4 * rng.random(), n=5, rng=rng); p.tube(st, .0011, .0006, su(0), sides=3, seg=3, slot=sl)
        L = (rng.uniform(.06, .105), rng.uniform(.045, .08), rng.uniform(.045, .085))[sl] * (1.35 if far else 1); m = (3, 2, 2)[sl] if not far else 1; a0 = rng.uniform(0, 6.28)
        for j in range(m):
            o = st.at(min(.999, .45 + .55 * (j + 1) / m))[0]
            for sd in range(2 if sl else 3): d = direction(a0 + j * 1.45 + sd * (3.14 if sl else 2.1), rng.uniform(.05, .5)); p.leaf(fl[rng.integers(len(fl))], o, d, unit(perp(d) + rng.normal(0, .14, 3)), L * rng.uniform(.7, 1.15), rng, droop=rng.uniform(.2, .9), fold=rng.uniform(.05, .35), curl=.2, twist=rng.normal(0, .25), wave=.02, slot=sl)
    p.save(ao_strength=.9, density=.8, normal_up=.35, bend_power=1.4, ground_ao=.6)

@reg("SM_ForestMat_A", "SM_ForestMat_B", "SM_ForestMat_C", slots=["Litter"])
def forestmat(name):
    """a layer of fallen needles, bark flakes, twigs, cone scales and old leaves, 1.4 m"""
    k = name[-1]; rng = rng_of(name); p = Plant(name, ["Litter"]); nn, nt, nl, nf = {"A": (950, 16, 7, 8), "B": (620, 24, 14, 5), "C": (780, 11, 26, 3)}[k]; sc = lit("scale", 6)
    for q in spots(rng, nn, .72, .55):
        cv = arch(np.array([*q, .002 + .010 * rng.random() ** 2]), rng.uniform(0, 6.28), rng.normal(.04, .2), rng.uniform(.022, .042), .5 * rng.random(), n=2); p.ribbon(cv, lambda t: .00105, su(0 if rng.random() < .75 else 3), nw=1, leafflag=0, flutter=0, rnd=rng.random())
    for q in spots(rng, 60, .7): lay(p, sc[rng.integers(len(sc))], rng, q, rng.uniform(.010, .022), z=.004, tilt=.35, droop=.3, fold=.1, wave=.02)
    for q in spots(rng, nl, .7): mp = rng.random() < .6; f = lit("maple", 5) if mp else lit("hazel", 5); lay(p, f[rng.integers(len(f))], rng, q, rng.uniform(.045, .10) if mp else rng.uniform(.04, .07), z=.007 + .008 * rng.random(), tilt=.25, droop=rng.uniform(-.8, 1.), fold=rng.uniform(-.1, .4), curl=rng.uniform(-.8, .8), wave=.05, twist=rng.normal(0, .4))
    for q in spots(rng, nf, .6): f = lit("fern", 6); lay(p, f[rng.integers(5, len(f))], rng, q, rng.uniform(.06, .12), z=.006, droop=.4, fold=.1, wave=.03)
    for q in spots(rng, nt, .66): twig3(p, rng, q, rng.uniform(.08, .42), rng.uniform(.0014, .0052), strip=int(rng.choice([1, 2, 3])))
    if k != "C": cone(p, np.array([*spots(rng, 1, .4)[0], .016]), direction(rng.uniform(0, 6.28), .1), .065, rng)
    p.save(ao_strength=.8, density=1, bend_h=100., ground_ao=.35)

@reg("SM_Roots_A", "SM_Roots_B", slots=["Litter"])
def roots(name):
    """tree roots laid bare by feet: they rise out of the ground and dive again, 1.5 - 2.5 m"""
    rng = rng_of(name); p = Plant(name, ["Litter"])
    def root(O, a, L, r, dep):
        n = 26; t = np.linspace(0, 1, n); h = a + np.cumsum(rng.normal(0, .16, n)) * .55; d = np.stack([np.cos(h), np.sin(h)], 1) * L / n; q = O + np.concatenate([[[0, 0]], np.cumsum(d, 0)[:-1]])
        ph = rng.uniform(0, 6.28, 3); z = r * (.15 + .75 * np.sin(t * 5.5 + ph[0]) + .4 * np.sin(t * 13 + ph[1])) - r * 2.4 * np.abs(2 * t - 1) ** 6; cv = Curve(np.column_stack([q, z])); w = .9 + .16 * np.sin(t * 23 + ph[2])
        p.tube(cv, lambda x: r * float(np.interp(x, t, w)) * (1 - .55 * x), 0, su(int(rng.choice([1, 2, 2]))), sides=9, seg=52, vrep=L / .4, rnd=rng.random())
        for _ in range(3 if dep else 0): i = rng.integers(4, n - 6); root(q[i], h[i] + rng.choice([-1, 1]) * rng.uniform(.4, .9), L * rng.uniform(.25, .5), r * rng.uniform(.3, .55), dep - 1)
    for i in range(3 if name[-1] == "A" else 2): root(rng.normal(0, .22, 2) - [.9, 0], rng.normal(0, .35), rng.uniform(1.6, 2.4), rng.uniform(.014, .027), 1)
    p.save(ao_strength=.6, density=1, bend_h=100., ground_ao=.5)

if __name__ == "__main__":
    av = [a for a in sys.argv[1:] if not a.startswith("--")]; names = [n for n in REG if not av or any(n == a or n.startswith("SM_" + a) or n.startswith(a) for a in av)]
    done = set(); rep = {}
    import time
    for n in names:
        for k in range(4):
            try: REG[n][0](n); done |= set(REG[n][1]["slots"]); break
            except Exception as e:
                if "--raise" in sys.argv: raise
                print("FAILED", n, type(e).__name__, str(e)[:300], flush=True)
                if not isinstance(e, (MemoryError, SystemError, cv2.error)): break
                time.sleep(15)                              # the PC was out of memory: again
    if "--atlas" in sys.argv:
        for d in sorted(done):
            if d == "Grass": grassatlas.build()
            elif (ROOT / SHEETS[d]["png"]).exists(): sheet(d).atlas()
            print("atlas", d, flush=True)
