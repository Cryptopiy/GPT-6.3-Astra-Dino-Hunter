"""Closed grass of the open country: patches of mixed species, umbels, small shrubs. All grass leans toward +X, the scatter turns it into the wind."""
from plants_b import *


def sward_patch(pl, at, R, n, L, W, lean=.62, straw=.06, el=(62, 88), sag=(25, 95), segs=4, low=.38, clump=.5, flex=1.0):
    """Blades over a disc: single blades and small clumps, uneven height, most of them bent with the wind."""
    r = pl.rng
    fam, dry = at.group("blade"), at.group("straw")
    ph = r.uniform(0, TAU, 4)
    roots = [azel(i * 2.39996, 0) * R * math.sqrt((i + .5) / (n // 9)) * r.uniform(.93, 1.07) for i in range(n // 9)]
    for i in range(n):
        if r.random() < clump:
            o = roots[int(r.integers(len(roots)))] + r.normal(0, 2.4, 3) * [1, 1, 0]
        else:
            o = azel(i * 2.39996, 0) * R * math.sqrt((i + .5) / n) + r.normal(0, 3, 3) * [1, 1, 0]
        d = min(1.0, np.hypot(o[0], o[1]) / R)
        tall = (.80 + .20 * math.sin(o[0] * .055 + ph[0]) * math.cos(o[1] * .06 + ph[1])) * (1 - .30 * d ** 3)
        ln = L * tall * (low + (1 - low) * r.random() ** .8)
        a = r.normal(0, .75) if r.random() < lean else r.uniform(0, TAU)
        e = math.radians(r.uniform(*el))
        c = arc(o - UP * 1.5, a, e, ln, math.radians(r.uniform(*sag)), 8, r.uniform(1.5, 2.6), .07, r)
        c.p[1:, 2] = np.maximum(c.p[1:, 2], .4)
        old = r.random() < straw
        pl.blade(pick(r, dry if old else fam), c, W * r.uniform(.6, 1.2), segs, .22, 0, min(1, ln / L), flex, r.uniform(.02, .98), 1.0, r.normal(0, .6))


def golden_heads(pl, at, n, H, R, col="seed", PL=14, nsp=60, size=.95, open_=.42, sag=(35, 85)):
    """Slender arched stems with silky pale heads (References/world/meadow_summer.png)."""
    r = pl.rng
    for i in range(n):
        o = azel(i * 2.39996 + r.normal(0, .3), 0) * R * math.sqrt((i + .5) / n) - UP * 1.5
        a = r.normal(0, .38)
        ln = H * r.uniform(.72, 1.06)
        c = arc(o, a, math.radians(r.uniform(76, 90)), ln, math.radians(r.uniform(*sag)), 12, 2.8, .03, r)
        rnd = r.uniform(.02, .98)
        pl.tube(c, .13, .06, at.p["stem_green"], 3, 7, 0, 1, 1.0, rnd, 1.0)
        L = PL * r.uniform(.7, 1.15)
        panicle(pl, at, c, L, int(nsp * L / PL), col, rnd, a, open_, size)
        p = c.at(np.array([.35]))[0][0]
        pl.blade(pick(r, at.group("blade")), arc(p, r.normal(0, 1.2), 1.1, ln * .30, 1.3, 6), .5, 3, .2, .35, .6, 1.0, rnd, 1.0)


def low_leaves(pl, at, fam, n, R, h, size, cut):
    r = pl.rng
    for i in range(n):
        o = azel(i * 2.39996, 0) * R * math.sqrt((i + .5) / n) + r.normal(0, 4, 3) * [1, 1, 0] - UP
        stalk_leaf(pl, at, at.group(fam), o, r.uniform(*h), r.uniform(*size), cut=cut, curl=.2, tilt=.45, bend=.6)


@plant("SM_Sward_A", "SM_Sward_B", "SM_Sward_C", "SM_Sward_D", "SM_SwardDead_A", "SM_SwardDead_B")
def sward(name, at):
    dead = "Dead" in name
    k = "AB".index(name[-1]) + 4 if dead else "ABCD".index(name[-1])
    pl = Plant(name, 800 + k)
    if k == 0:       # tall, many heads
        sward_patch(pl, at, 92, 540, 64, .62, straw=.10, segs=5)
        golden_heads(pl, at, 19, 88, 82, PL=18, nsp=95, size=1.0)
        low_leaves(pl, at, "clover", 26, 70, (6, 14), (3, 4.5), (14, 0, 90))
    elif k == 1:     # leafy, green, a few heads
        sward_patch(pl, at, 92, 560, 54, .70, straw=.05, sag=(30, 110))
        golden_heads(pl, at, 6, 76, 80, "seed_green", 13, 80, .85, .6)
        low_leaves(pl, at, "clover", 34, 80, (6, 16), (3, 4.5), (14, 0, 90))
    elif k == 2:     # fine fescue, straw heads, dry places
        sward_patch(pl, at, 86, 640, 46, .36, straw=.32, sag=(20, 80), segs=3)
        golden_heads(pl, at, 24, 66, 80, "seed", 11, 44, .85, .32, (30, 80))
    elif k == 3:     # knee-high herbs and grass, low
        sward_patch(pl, at, 88, 420, 38, .60, straw=.08)
        low_leaves(pl, at, "clover", 70, 80, (6, 20), (3.4, 5.0), (12, 0, 90))
        low_leaves(pl, at, "strawb", 26, 80, (8, 18), (6, 10), (9, 5, 80))
    else:            # winter: straw, laid over
        r = pl.rng
        fam = at.group("straw")
        for i in range((430, 380)[k - 4]):
            o = azel(i * 2.39996, 0) * 88 * math.sqrt((i + .5) / 430) + r.normal(0, 4, 3) * [1, 1, 0]
            ln = (56, 36)[k - 4] * r.uniform(.4, 1)
            c = arc(o - UP * 1.5, r.normal(0, .9), math.radians(r.uniform(35, 84)), ln, math.radians(r.uniform(50, 150)), 8, 1.8, .08, r)
            if r.random() < .25:
                kink(c, r.uniform(.35, .7), r.uniform(.7, 1.6), r.normal(0, .8))
            c.p[1:, 2] = np.maximum(c.p[1:, 2], .4)
            pl.blade(pick(r, fam), c, .55 * r.uniform(.6, 1.2), 4, .2, 0, 1, .8, r.uniform(.02, .98), 1.0, r.normal(0, .6))
        if k == 4:
            golden_heads(pl, at, 15, 74, 80, "seed", 11, 40, .85, .35, (30, 100))
    return pl, dict(soft=.55, ao_cell=5.0, ao_floor=.22, center=(0, 0, -60))


@plant("SM_Turf_A", "SM_Turf_B", "SM_TurfDead_A")
def turf(name, at):
    """Short grass with clover and herbs: camp, paths, shores, the floor of the aspen grove."""
    k = 2 if "Dead" in name else "AB".index(name[-1])
    pl = Plant(name, 820 + k)
    if k == 2:
        r = pl.rng
        for i in range(900):
            o = azel(i * 2.39996, 0) * 62 * math.sqrt((i + .5) / 900) + r.normal(0, 3, 3) * [1, 1, 0]
            c = arc(o - UP, r.normal(0, 1.2), math.radians(r.uniform(25, 80)), 21 * r.uniform(.4, 1), math.radians(r.uniform(40, 130)), 6, 1.8, .08, r)
            c.p[1:, 2] = np.maximum(c.p[1:, 2], .3)
            pl.blade(pick(r, at.group("straw")), c, .42 * r.uniform(.6, 1.2), 3, .2, 0, 1, .4, r.uniform(.02, .98), 1.0, r.normal(0, .5))
    else:
        L, n = [(15, 2300), (25, 1700)][k]
        sward_patch(pl, at, (60, 64)[k], n, L, (.46, .52)[k], lean=.25, straw=.10, el=(42, 88), sag=(15, 90), segs=2, low=.35, clump=.45, flex=.5)
        low_leaves(pl, at, "clover", (90, 60)[k], 58, (2.5, 8), (2.4, 3.8), (15, 0, 110))
        low_leaves(pl, at, "violet", (10, 16)[k], 62, (3, 8), (4, 6), (9, 5, 80))
        if k == 0:
            low_leaves(pl, at, "strawb", 12, 62, (3, 8), (4.5, 7), (10, 5, 80))
    return pl, dict(soft=.5, ao_cell=3.5, ao_floor=.25, center=(0, 0, -50))


@plant("SM_Umbel_A", "SM_Umbel_B")
def umbel(name, at):
    """White umbels above the grass: cow parsnip."""
    k = "AB".index(name[-1])
    pl = Plant(name, 840 + k)
    r = pl.rng
    H, n = [(88, 5), (62, 4)][k]
    fam, hd, fl = at.group("yarleaf"), at.group("yarhead"), at.group("osorrel")
    for i in range(10):
        az = i * 2.39996
        c = arc(azel(az, 0) * r.uniform(1, 4) - UP, az, math.radians(r.uniform(35, 70)), r.uniform(16, 30), .7, 6)
        rnd = r.uniform(.02, .98)
        pl.tube(c, .22, .12, at.p["stem_green"], 4, 5, 0, .4, .5, rnd, .7)
        for s, sd in ((.55, -1), (.6, 1), (.8, -1), (.85, 1), (1, 0)):
            p, t, _ = (q[0] for q in c.at(np.array([s])))
            pl.leaf(pick(r, fam), p, unit(t + np.cross(UP, t) * sd * 1.2), UP + r.normal(0, .15, 3), r.uniform(10, 16), (26, 4, 0), wide=1.35, curl=.6, fold=.15, h=.4, flex=.6, rnd=rnd)
    for i in range(n):
        o = azel(i * 2.4, 0) * r.uniform(1, 6) - UP
        c = arc(o, r.normal(0, .9), 1.42, H * r.uniform(.72, 1.05), r.uniform(.05, .35), 9)
        rnd = r.uniform(.02, .98)
        pl.tube(c, .30, .17, at.p["stem_green"], 5, 7, 0, 1, .7, rnd, .7)
        R = r.uniform(5.2, 8.0)
        nrm = unit(c.t[-1] + UP + r.normal(0, .12, 3))
        e1 = unit(np.cross(nrm, [.3, 1, .1]))
        e2 = np.cross(nrm, e1)
        top = c.p[-1]
        for j in range(17):
            a, d = j * 2.39996, math.sqrt((j + .5) / 17)
            q = top + (e1 * math.cos(a) + e2 * math.sin(a)) * R * d + nrm * (4.6 - 1.7 * d * d + r.normal(0, .15))
            pl.tube(Curve([top, top + (q - top) * .55 + nrm * .5, q]), .07, .045, at.p["stem_green"], 3, 2, 1, 1, .7, rnd, .7)
            flat_piece(pl, pick(r, hd), q, unit(nrm + r.normal(0, .15, 3)), R * .50, (20, 0, 70), 1.0, .7, rnd, 0, True, curl=.25)
            for m in range(5):
                b = m * 2.4 + j
                flat_piece(pl, pick(r, fl), q + (e1 * math.cos(b) + e2 * math.sin(b)) * R * .13 + nrm * .22, nrm + r.normal(0, .25, 3), .8, (34, 0, 0), 1.0, .7, rnd, 0, True, curl=0)
    return pl, dict(soft=.15, ao_cell=3.0, ao_floor=.3)
