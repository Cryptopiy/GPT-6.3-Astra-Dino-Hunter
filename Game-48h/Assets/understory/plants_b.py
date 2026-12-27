"""Herbs, moss, grass and litter."""
from plants_a import *


# ------------------------------------------------------------------ low plants
def flat_piece(pl, q, p, nrm, size, cut, h, flex, rnd, season, flower, curl=.3, cup=0.0, wide=1.0):
    """Radial piece (three-part leaf, flower) fixed at its centre p; the rim droops by curl."""
    r = pl.rng
    V, T = q.cut(*cut)
    a = r.uniform(0, TAU)
    x, y = (V[:, 0] - q.w / 2) / q.h * size * wide, (V[:, 1] - q.h / 2) / q.h * size
    n = unit(nrm)
    e1 = unit(np.cross(n, [math.cos(a), math.sin(a), .3]))
    e2 = np.cross(n, e1)
    d = np.hypot(x, y)
    z = -curl * d * d / (size / 2) + cup * d + .06 * d * np.cos(np.arctan2(y, x) * 3 + 1.57)
    P = p + np.outer(x, e1) + np.outer(y, e2) + np.outer(z, n)
    pl.add(P, T, q.uv(V), h, flex, rnd, season, r.random(), p, flower)


def stalk_leaf(pl, at, fam, o, h, size, stem="stem_green", tilt=.35, cut=(16, 0, 60), r0=.07, flower=False, curl=.3, cup=.0, bend=.5, flex=.6, season=1.0):
    """A flat compound leaf or flower on a thin stalk."""
    r = pl.rng
    az = r.uniform(0, TAU)
    c = arc(o, az, math.radians(r.uniform(68, 88)), h, r.uniform(.1, bend), 6)
    rnd = r.uniform(.02, .98)
    pl.tube(c, r0, r0 * .7, at.p[stem], 3, 4, 0, 1, flex, rnd, .6)
    p = c.p[-1]
    nrm = unit(UP + azel(az, 0) * tilt * r.uniform(.2, 1.4) + r.normal(0, .12, 3))
    flat_piece(pl, pick(r, fam), p, nrm, size * r.uniform(.8, 1.15), cut, 1.0, flex, rnd, season, flower, curl, cup)
    return p


@plant("SM_Sorrel_A", "SM_Sorrel_B")
def sorrel(name, at):
    k = "AB".index(name[-1])
    pl = Plant(name, 400 + k)
    r = pl.rng
    R, n, nf = [(26, 92, 8), (15, 38, 3)][k]
    fam = at.group("sorrel")
    for i in range(n):
        d = R * math.sqrt((i + .5) / n) * r.uniform(.9, 1.1)
        o = azel(i * 2.39996, 0) * d + r.normal(0, .8, 3) * [1, 1, 0] - UP
        stalk_leaf(pl, at, fam, o, r.uniform(4, 11.5) * (1.1 - .35 * d / R), r.uniform(3.6, 6.4), cut=(8, 0, 105), curl=r.uniform(.15, .42), tilt=.5, cup=.05)
    for i in range(nf):
        o = azel(r.uniform(0, TAU), 0) * R * .85 * math.sqrt(r.random()) - UP
        stalk_leaf(pl, at, at.group("osorrel"), o, r.uniform(11, 15.5), 2.2, tilt=.9, cut=(12, 0, 60), r0=.05, flower=True, curl=-.25, season=0)
    return pl, dict(soft=.2, ao_cell=1.4, ao_floor=.2)


@plant("SM_Clover_A")
def clover(name, at):
    pl = Plant(name, 410)
    r = pl.rng
    for i in range(105):
        d = 18 * math.sqrt((i + .5) / 105)
        o = azel(i * 2.39996, 0) * d + r.normal(0, .8, 3) * [1, 1, 0] - UP
        stalk_leaf(pl, at, at.group("clover"), o, r.uniform(3, 8.5), r.uniform(2.8, 4.2), cut=(14, 0, 120), curl=.15, tilt=.4, bend=.7)
    for i in range(6):
        o = azel(r.uniform(0, TAU), 0) * 15 * math.sqrt(r.random()) - UP
        c = arc(o, r.uniform(0, TAU), 1.45, r.uniform(10, 15), .2, 5)
        rnd = r.uniform(.02, .98)
        pl.tube(c, .07, .06, at.p["stem_green"], 3, 4, 0, 1, .6, rnd, .6)
        p = c.p[-1]
        for j in range(80):
            dd = azel(j * 2.4, math.asin(1 - 1.65 * (j + .5) / 80))
            pl.blade(at.p["petal_white"], Curve([p + dd * .2, p + dd * .6, p + unit(dd + UP * .25) * .95], UP if abs(dd[2]) < .9 else [1, 0, 0]), .50, 1, h0=1, h1=1, flex=.6, rnd=rnd, season=0, flower=True)
    return pl, dict(soft=.2, ao_cell=1.4, ao_floor=.22)


@plant("SM_Bunchberry_A")
def bunchberry(name, at):
    pl = Plant(name, 420)
    r = pl.rng
    for i in range(24):
        d = 17 * math.sqrt((i + .5) / 24)
        o = azel(i * 2.39996, 0) * d + r.normal(0, 1, 3) * [1, 1, 0] - UP
        p = stalk_leaf(pl, at, at.group("bunch"), o, r.uniform(6, 11), r.uniform(7.5, 10.5), "stem_red", cut=(14, 0, 80), curl=r.uniform(.15, .4), tilt=.25, bend=.15, r0=.09)
        if r.random() < .6:
            stalk_leaf(pl, at, at.group("obunch"), p, r.uniform(1.5, 2.6), 3.4, cut=(14, 0, 70), curl=.1, tilt=.2, bend=.1, r0=.05, flower=True, season=0)
    return pl, dict(soft=.2, ao_cell=1.6, ao_floor=.22)


@plant("SM_Herb_A", "SM_Herb_B", "SM_Herb_C")
def herbs(name, at):
    k = "ABC".index(name[-1])
    pl = Plant(name, 430 + k)
    r = pl.rng
    if k == 0:
        fam = at.group("plantain")
        for i in range(17):
            az = i * 2.39996
            f = i / 17
            pl.leaf(pick(r, fam), azel(az, 0) * .7 - UP * .6, azel(az, math.radians(74 - 58 * f + r.normal(0, 5))), azel(az + math.pi, math.radians(20 + 55 * f)), r.uniform(11, 18), (14, 5, 0), wide=.95,
                    curl=r.uniform(.5, 1.1), fold=.22, h=0, hgrow=1, flex=.4, rnd=r.uniform(.02, .98))
        for i in range(5):
            c = arc((0, 0, -.5), r.uniform(0, TAU), 1.4, r.uniform(20, 28), .35, 7)
            rnd = r.uniform(.02, .98)
            pl.tube(c, .09, .07, at.p["stem_green"], 3, 6, 0, 1, .6, rnd, .6)
            p, t = c.p[-1], c.t[-1]
            pl.tube(Curve([p, p + t * .5, p + t * 1.4, p + t * 2.2]), .36, .12, at.p["seed_brown"], 6, 4, 1, 1, .6, rnd, 0)
            for j in range(16):
                a = j * 2.4
                b = unit(np.cross(t, [math.cos(a), math.sin(a), .1]))
                q0 = p + t * r.uniform(.5, 1.0)
                pl.blade(at.p["petal_white"], Curve([q0 + b * .3, q0 + b * .7, q0 + b * .95 + UP * .1]), .10, 1, h0=1, h1=1, flex=.6, rnd=rnd, season=0, flower=True)
    else:
        fam = at.group("strawb" if k == 1 else "violet")
        R, n = (15, 20) if k == 1 else (12, 24)
        for i in range(n):
            az = i * 2.39996
            d = R * math.sqrt((i + .5) / n) * .5
            h = r.uniform(3, 9) * (1.15 - .5 * i / n)
            c = arc(azel(az, 0) * d * .6 - UP, az, math.radians(r.uniform(50, 80)), h * 1.2, .5, 6)
            rnd = r.uniform(.02, .98)
            pl.tube(c, .08, .06, at.p["stem_green"], 3, 4, 0, .8, .5, rnd, .7)
            L = r.uniform(6.5, 9.5) if k == 1 else r.uniform(5, 7.5)
            pl.leaf(pick(r, fam), c.p[-1], azel(az + r.normal(0, .3), .1), unit(UP + azel(az, 0) * .25 + r.normal(0, .12, 3)), L, (8, 5, 80), curl=r.uniform(.4, .8), fold=.15, h=.8, hgrow=.2, flex=.5, rnd=rnd)
        if k == 1:
            for i in range(4):
                p = azel(r.uniform(0, TAU), 0) * r.uniform(5, 11)
                pl.tube(Curve([p * .3 - UP, p * .7 + UP * 6, p + UP * 3.6]), .06, .05, at.p["stem_red"], 3, 5, 0, .5, .4, .5, 0)
                ball(pl, at.p["berry_red"], p + UP * 3.1, .62, .5, .5, p + UP * 3.6, flat=1.15)
    return pl, dict(soft=.2, ao_cell=1.5, ao_floor=.22)


@plant("SM_Buttercup_A", "SM_Buttercup_B", "SM_Daisy_A")
def cups(name, at):
    k = ["SM_Buttercup_A", "SM_Buttercup_B", "SM_Daisy_A"].index(name)
    pl = Plant(name, 450 + k)
    r = pl.rng
    H, nst = [(33, 7), (21, 6), (17, 8)][k]
    fl = at.group("butter" if k < 2 else "daisy")
    fam = at.group("strawb" if k < 2 else "plantain")
    for i in range(12 if k < 2 else 16):
        az = i * 2.39996
        if k < 2:
            c = arc(azel(az, 0) * .8 - UP, az, math.radians(r.uniform(35, 75)), r.uniform(5, 10), .5, 5)
            rnd = r.uniform(.02, .98)
            pl.tube(c, .08, .06, at.p["stem_green"], 3, 4, 0, .5, .5, rnd, .7)
            pl.leaf(pick(r, fam), c.p[-1], azel(az, .1), unit(UP + azel(az, 0) * .3), r.uniform(4.5, 6.5), (15, 4, 80), curl=.6, fold=.15, h=.4, flex=.5, rnd=rnd)
        else:
            pl.leaf(pick(r, fam), azel(az, 0) * .5 - UP * .4, azel(az, r.uniform(.2, .9)), azel(az + math.pi, .9), r.uniform(3.5, 6), (24, 3, 0), wide=1.3, curl=.6, h=.0, hgrow=.4, flex=.4, rnd=r.uniform(.02, .98))
    for i in range(nst):
        o = azel(r.uniform(0, TAU), 0) * r.uniform(0, 3) - UP
        h = H * r.uniform(.7, 1.08)
        p = stalk_leaf(pl, at, fl, o, h, 2.5 if k < 2 else 2.6, cut=(11, 0, 55), tilt=.7, r0=.09, flower=True, curl=-.55 if k < 2 else -.05, bend=.35, season=0)
        if k < 2 and r.random() < .7:      # side branch with a flower and a cut leaf
            q = o + (p - o) * .6
            stalk_leaf(pl, at, fl, q, h * .33, 2.0, cut=(14, 0, 60), tilt=.9, r0=.06, flower=True, curl=-.6, bend=.4, season=0)
            pl.leaf(pick(r, fam), q, azel(r.uniform(0, TAU), .7), UP, r.uniform(2.5, 4), (24, 3, 0), wide=.7, curl=.5, h=.6, flex=.5)
    return pl, dict(soft=.2, ao_cell=1.6, ao_floor=.25)


@plant("SM_Yarrow_A", "SM_Yarrow_B")
def yarrow(name, at):
    k = "AB".index(name[-1])
    pl = Plant(name, 470 + k)
    r = pl.rng
    H, n = [(54, 5), (38, 4)][k]
    fam, hd = at.group("yarleaf"), at.group("yarhead")
    for i in range(18):
        az = i * 2.39996
        pl.leaf(pick(r, fam), azel(az, 0) * r.uniform(.3, 2) - UP * .5, azel(az, r.uniform(.35, 1.2)), azel(az + math.pi, .8), r.uniform(9, 15), (26, 4, 0), wide=.95, curl=r.uniform(.5, 1.1), fold=.25, h=0, hgrow=.5, flex=.5,
                rnd=r.uniform(.02, .98))
    for i in range(n):
        o = azel(i * 2.4, 0) * r.uniform(.5, 3) - UP
        c = arc(o, r.uniform(0, TAU), 1.45, H * r.uniform(.78, 1.05), r.uniform(.05, .3), 9)
        rnd = r.uniform(.02, .98)
        pl.tube(c, .17, .12, at.p["stem_green"], 4, 7, 0, 1, .6, rnd, .7)
        for j, s in enumerate(np.linspace(.12, .85, 8)):
            p, t, _ = (q[0] for q in c.at(np.array([s])))
            az = j * 2.4 + i
            pl.leaf(pick(r, fam), p, azel(az, .7), unit(UP - azel(az, 0) * .4), 9 * (1.05 - .7 * s), (32, 3, 0), wide=.9, curl=.7, fold=.25, h=s, flex=.6, rnd=rnd)
        top = c.p[-1]
        R = r.uniform(2.6, 3.8)
        nrm = unit(UP + r.normal(0, .15, 3))
        for j in range(8):                 # rays of the umbel
            q = top + azel(j * 2.4, 0) * R * .62 * math.sqrt((j + .5) / 8) + UP * 1.4
            pl.tube(Curve([top - UP * .8, (top + q) / 2 - UP * .1, q]), .07, .05, at.p["stem_green"], 3, 2, 1, 1, .6, rnd, .7)
        flat_piece(pl, pick(r, hd), top + UP * 1.75, nrm, R * 2, (13, 0, 70), 1.0, .6, rnd, 0, True, curl=.22)
        for j in range(26):                # little florets give the head its uneven top
            q = top + azel(j * 2.4, 0) * R * .95 * math.sqrt((j + .5) / 26) + UP * (1.95 - .5 * (j + .5) / 26 + r.normal(0, .08))
            flat_piece(pl, pick(r, at.group("osorrel")), q, nrm + r.normal(0, .25, 3), .75, (34, 0, 0), 1.0, .6, rnd, 0, True, curl=.0)
    return pl, dict(soft=.15, ao_cell=2.0, ao_floor=.28)


@plant("SM_Lupine_A", "SM_Lupine_B")
def lupine(name, at):
    k = "AB".index(name[-1])
    pl = Plant(name, 480 + k)
    r = pl.rng
    H, n, nl = [(74, 4, 20), (50, 2, 13)][k]
    fam, fl = at.group("lupleaf"), at.group("lupfl")
    for i in range(nl):
        az = i * 2.39996
        o = azel(az, 0) * r.uniform(.5, 4) - UP
        c = arc(o, az, math.radians(r.uniform(48, 80)), H * r.uniform(.22, .55), r.uniform(.2, .6), 7)
        rnd = r.uniform(.02, .98)
        pl.tube(c, .14, .09, at.p["stem_green"], 3, 5, 0, .55, .6, rnd, .7)
        flat_piece(pl, pick(r, fam), c.p[-1], unit(UP + azel(az, 0) * .45 + r.normal(0, .15, 3)), r.uniform(9, 13.5), (13, 0, 62), .6, .6, rnd, 1.0, False, curl=.12, cup=.22)
    for i in range(n):
        o = azel(i * 2.4 + 1, 0) * r.uniform(.5, 3.5) - UP
        c = arc(o, r.uniform(0, TAU), 1.48, H * r.uniform(.8, 1.05), r.uniform(.02, .2), 12)
        rnd = r.uniform(.02, .98)
        pl.tube(c, .22, .09, at.p["stem_green"], 5, 11, 0, 1, .45, rnd, .5)
        nw = 17
        for w in range(nw):
            f = w / (nw - 1)
            s = .56 + .44 * f ** .95
            p, t, nn = (q[0] for q in c.at(np.array([s])))
            size = 1.95 * (1 - .75 * f ** 2.2)
            m = 7 if f < .75 else 5
            for j in range(m):
                a = j * TAU / m + w * .45 + r.normal(0, .12)
                b = unit(np.cross(t, [math.cos(a), math.sin(a), 0.01]))
                d = unit(b + t * (.25 + 1.4 * f ** 2) + r.normal(0, .08, 3))
                for sd in (-1, 1):        # two shells of the pea flower
                    pl.leaf(pick(r, fl), p + b * .12, d, unit(np.cross(d, t) * sd + b * .3), size * r.uniform(.9, 1.1), (34, 0, 60), curl=-.1, cup=-.25, h=s, flex=.45, rnd=rnd, season=0, flower=True, mirror=sd > 0)
    return pl, dict(soft=.15, ao_cell=2.2, ao_floor=.3)


# ------------------------------------------------------------------ moss
def shoot(pl, q, o, d, n, L, r, m=15):
    """One moss shoot: small pointed leaves around a bent axis, one triangle each, coloured by the scan of a real shoot."""
    n = unit(n - d * np.dot(n, d))
    b = np.cross(d, n)
    f = (np.arange(m) + .5) / m
    a = np.arange(m) * 2.39996 + r.uniform(0, 6)
    out = np.outer(np.cos(a), b) + np.outer(np.sin(a), n)
    bend = r.uniform(.05, .5) * L
    P0 = o + np.outer(f * L, d) - np.outer(bend * f * f, UP)
    ln = L * .34 * (1.05 - .55 * f) * r.uniform(.8, 1.2, m)
    dirs = unit(out * (1.0 - .45 * f)[:, None] + d * (.55 + .7 * f)[:, None])
    side = unit(np.cross(dirs, out + d * .3))
    w = ln * .20
    P = np.stack([P0 + side * w[:, None], P0 - side * w[:, None], P0 + dirs * ln[:, None]], 1).reshape(-1, 3)
    N = unit(np.repeat(np.cross(side, dirs), 3, 0))
    N *= np.sign((N * np.repeat(d + out * .4, 3, 0)).sum(1, keepdims=True) + 1e-9)
    x = .5 + .30 * np.cos(a)[:, None] * np.array([.25, .25, 1.0])
    y = np.clip((.22 + .60 * f)[:, None] + np.array([-.02, .02, .10]), .1, .97)
    T = np.arange(3 * m).reshape(-1, 3)
    flip = (np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]) * N[T[:, 0]]).sum(1) < 0
    T[flip] = T[flip][:, ::-1]
    pl.add(P, T, q.uv(np.column_stack([x.ravel() * q.w, y.ravel() * q.h])), 0, 0, r.uniform(.02, .98), 1.0, r.random(), None, N=unit(N + unit(d) * .5))


@plant("SM_Moss_A", "SM_Moss_B", "SM_Moss_C")
def moss(name, at):
    k = "ABC".index(name[-1])
    pl = Plant(name, 500 + k)
    r = pl.rng
    R, H, n = [(23, 9, 1300), (12.5, 6, 460), (34, 4.2, 1900)][k]
    ph = r.uniform(0, TAU, 5)

    def hgt(x, y):
        a = np.arctan2(y, x)
        rim = 1 + .16 * np.sin(2 * a + ph[0]) + .10 * np.sin(3 * a + ph[1]) + .06 * np.sin(5 * a + ph[2])
        d = np.clip(np.hypot(x, y) / (R * rim), 0, 1)
        return H * (1 - d ** 2.4) ** .8 * (1 + .22 * np.sin(x * .28 + ph[3]) * np.cos(y * .24 + ph[4])) - .8
    # dark body so that nothing shines through
    ang = np.linspace(0, TAU, 41)[:-1]
    V = np.array([[0, 0]] + [[R * 1.02 * i / 17 * math.cos(a), R * 1.02 * i / 17 * math.sin(a)] for i in range(1, 18) for a in ang])
    P = np.column_stack([V, hgt(V[:, 0], V[:, 1]) - 1.1])
    T = Delaunay(V + np.random.default_rng(0).normal(0, 1e-3, V.shape)).simplices
    q = at.p["moss3"]
    ar = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])[:, 2]
    T[ar < 0] = T[ar < 0][:, ::-1]
    uv = q.uv(np.column_stack([q.w * (.5 + .12 * np.sin(V[:, 0] * .9)), q.h * (.60 + .10 * np.cos(V[:, 1] * .9))]))
    pl.add(P, T, uv, 0, 0, .5, .6, .3)
    pl.parts[-1]["dark"] = .30
    fam = at.group("moss")
    brush = [q for q in fam if q.w < 150]
    for i in range(n):
        d0 = math.sqrt((i + .5) / n) * R * 1.05
        a = i * 2.39996
        x, y = d0 * math.cos(a) + r.normal(0, .5), d0 * math.sin(a) + r.normal(0, .5)
        z = hgt(x, y)
        if z < -.55:
            continue
        nn = unit(np.array([-(hgt(x + .6, y) - z) / .6, -(hgt(x, y + .6) - z) / .6, 1.0]))
        out = unit(np.array([x, y, 0.01]))
        dd = unit(nn * r.uniform(.8, 1.3) + out * r.uniform(.1, .7) + r.normal(0, .32, 3))
        shoot(pl, pick(r, brush), np.array([x, y, z - .8]), dd, unit(nn + out * .5 + r.normal(0, .3, 3)), r.uniform(1.7, 3.3), r)
    return pl, dict(soft=.45, center=(0, 0, -R * .6), ao_cell=1.0, ao_floor=.16, ao_gain=.8)


# ------------------------------------------------------------------ grass
def kink(c, s, bend, az):
    i = max(2, int(s * len(c.p)))
    ax = np.array([-math.sin(az), math.cos(az), 0])
    p0 = c.p[i].copy()
    c.p[i + 1:] = rot(c.p[i + 1:] - p0, ax, bend) + p0
    c.t[i + 1:] = rot(c.t[i + 1:], ax, bend)
    c.n[i + 1:] = rot(c.n[i + 1:], ax, bend)


def tuft(pl, at, fam, n, L, W, rad, el, sag, segs=5, flex=.8, fold=.25, season=1.0, wind=None, lmin=.45, hard=0.0, wob=.06, twist=.6):
    r = pl.rng
    for i in range(n):
        f = (i + .5) / n
        az = i * 2.39996 + r.normal(0, .3)
        o = azel(az, 0) * rad * math.sqrt(f) * r.uniform(.6, 1.1) - UP * 1.5
        e = math.radians(el[0] + (el[1] - el[0]) * f + r.normal(0, 5))
        ln = L * (lmin + (1 - lmin) * r.random() ** .7)
        a = az + r.normal(0, .5)
        if wind is not None and r.random() < .6:
            a = wind + r.normal(0, .75)
        c = arc(o, a, e, ln, math.radians(r.uniform(*sag)) * (.6 + .8 * f), 9, r.uniform(1.4, 2.4), wob, r)
        if hard and r.random() < hard:       # broken blade
            kink(c, r.uniform(.35, .7), r.uniform(.7, 1.7), a + r.normal(0, .5))
        c.p[1:, 2] = np.maximum(c.p[1:, 2], .4)
        pl.blade(pick(r, fam), c, W * r.uniform(.6, 1.15), segs, fold, 0, ln / L, flex, r.uniform(.02, .98), season, r.normal(0, twist))


def panicle(pl, at, c, L, n, col, rnd, wind, open_=.5, size=.62, h0=.85):
    """Feathery seed head: drooping side threads with small spikelets."""
    r = pl.rng
    q = at.p[col]
    s0 = 1 - L / c.length
    for i in range(n):
        f = (i + .5) / n
        p, t, nn = (x[0] for x in c.at(np.array([s0 + (1 - s0) * f])))
        a = i * 2.39996
        b = unit(np.cross(t, [math.cos(a), math.sin(a), .1]))
        reach = L * .20 * open_ * (1 - f) ** .7 * r.uniform(.25, 1.1) + .12
        d = unit(t + b * .55 * open_ + azel(wind, 0) * .35 + r.normal(0, .15, 3))
        o = p + d * reach + b * reach * .25 - UP * reach * .10
        e = unit(d + azel(wind, 0) * .2 - UP * .25 + r.normal(0, .2, 3))
        ln = size * r.uniform(1.0, 1.7)
        side = unit(np.cross(e, r.normal(0, 1, 3)))
        w = size * .25
        P = np.array([o, o + e * ln * .42 + side * w, o + e * ln * .42 - side * w, o + e * ln * 1.25])
        V = np.array([[.5, .03], [.9, .4], [.1, .4], [.5, .97]]) * [q.w, q.h]
        N = unit(np.cross(e, side))
        N = N if N[2] >= 0 else -N
        T = np.array([[0, 1, 2], [2, 1, 3]])
        if np.dot(np.cross(P[1] - P[0], P[2] - P[0]), N) < 0:
            T = T[:, ::-1]
        pl.add(P, T, q.uv(V), h0 + (1 - h0) * f, 1.0, rnd, 1.0, r.random(), None, N=np.tile(unit(N + UP * .5 + b * .4), (4, 1)))


def heads(pl, at, n, H, wind, col="seed_green", rad=5, sag=(25, 60), PL=17, nsp=70, open_=.5, dead=False, size=.62, stem="stem_green", broken=0.0):
    r = pl.rng
    for i in range(n):
        o = azel(i * 2.4, 0) * rad * math.sqrt((i + .5) / n) - UP * 1.5
        a = wind + r.normal(0, .55)
        ln = H * r.uniform(.78, 1.08)
        c = arc(o, a, math.radians(r.uniform(78, 90)), ln, math.radians(r.uniform(*sag)), 14, 3.0, .03, r)
        if broken and r.random() < broken:
            kink(c, r.uniform(.3, .6), r.uniform(.8, 1.6), a)
            c.p[1:, 2] = np.maximum(c.p[1:, 2], .5)
        rnd = r.uniform(.02, .98)
        pl.tube(c, .13, .05, at.p[stem], 3, 9, 0, 1, 1.0, rnd, 1.0)
        L = PL * r.uniform(.75, 1.15)
        panicle(pl, at, c, L, int(nsp * L / PL), col, rnd, a, open_, size)
        for s in (.25, .45):                # one or two leaves on the stem
            p = c.at(np.array([s]))[0][0]
            pl.blade(pick(r, at.group("straw" if dead else "blade")), arc(p, r.uniform(0, TAU), 1.2, ln * .28, 1.3, 7), .5, 4, .2, s, min(1, s + .25), 1.0, rnd, 1.0)


@plant("SM_GrassTuft_A", "SM_GrassTuft_B", "SM_GrassTuft_C", "SM_GrassTuftDead_A")
def grass_tuft(name, at):
    dead = "Dead" in name
    k = 3 if dead else "ABC".index(name[-1])
    pl = Plant(name, 600 + k)
    n, L, W, rad, sag = [(46, 27, .55, 4, (35, 100)), (74, 38, .6, 7, (40, 110)), (50, 17, .28, 6, (20, 80)), (56, 30, .45, 6, (70, 150))][k]
    tuft(pl, at, at.group("straw" if dead else "blade"), n, L, W, rad, (86, 48) if not dead else (70, 25), sag, 5, hard=.3 if dead else .03)
    return pl, dict(soft=.55, ao_cell=2.0, ao_floor=.25)


@plant("SM_Sedge_A", "SM_Sedge_B", "SM_SedgeDead_A")
def sedge(name, at):
    dead = "Dead" in name
    k = 2 if dead else "AB".index(name[-1])
    pl = Plant(name, 620 + k)
    n, L, W, rad = [(95, 52, .75, 7), (110, 72, .85, 9), (105, 60, .7, 9)][k]
    tuft(pl, at, at.group("straw" if dead else "blade"), n, L, W, rad, (87, 52) if not dead else (72, 24), (40, 125) if not dead else (80, 160), 6, hard=.22 if dead else .02, fold=.3)
    if not dead:
        r = pl.rng
        for i in range(7):
            c = arc(azel(i * 2.4, 0) * 3 - UP, i * 2.4, 1.4, L * r.uniform(.8, 1.05), r.uniform(.4, .9), 9)
            rnd = r.uniform(.02, .98)
            pl.tube(c, .12, .06, at.p["stem_green"], 3, 7, 0, 1, .8, rnd, 1)
            for s in (.78, .88, .97):
                p, t, _ = (q[0] for q in c.at(np.array([s])))
                pl.tube(Curve([p, p + t * .8, p + t * 1.7 - UP * .15, p + t * 2.4 - UP * .5]), .28, .08, at.p["seed_brown"], 5, 3, s, s, .8, rnd, 0)
    return pl, dict(soft=.5, ao_cell=2.6, ao_floor=.22)


@plant("SM_MeadowGrass_A", "SM_MeadowGrass_B", "SM_MeadowGrass_C", "SM_MeadowGrass_D", "SM_MeadowGrassDead_A", "SM_MeadowGrassDead_B")
def meadow(name, at):
    dead = "Dead" in name
    k = (4 if name.endswith("A") else 5) if dead else "ABCD".index(name[-1])
    pl = Plant(name, 640 + k)
    n, L, nh, H, rad = [(130, 62, 13, 108, 15), (120, 52, 12, 86, 14), (150, 60, 0, 0, 16), (90, 64, 10, 124, 12), (110, 54, 10, 90, 15), (140, 52, 0, 0, 17)][k]
    tuft(pl, at, at.group("straw" if dead else "blade"), n, L, .62, rad, (88, 58) if not dead else (76, 26), (30, 95) if not dead else (75, 155), 5, 1.0, .2, wind=0.0, hard=.3 if dead else .02, lmin=.4)
    if nh:
        heads(pl, at, nh, H, 0.0, "seed" if dead else "seed_green", rad * .8, PL=(19, 15, 0, 25, 14)[k], nsp=(170, 140, 0, 220, 90)[k], open_=(.75, .6, 0, .95, .6)[k], sag=(45, 105), size=.90, dead=dead, broken=.45 if dead else 0)
    return pl, dict(soft=.55, ao_cell=3.0, ao_floor=.25)


@plant("SM_BunchGrass_A", "SM_BunchGrass_B")
def bunch(name, at):
    k = "AB".index(name[-1])
    pl = Plant(name, 660 + k)
    L = (66, 46)[k]
    tuft(pl, at, at.group("blade")[:4] + at.group("straw") * 2, (150, 120)[k], L, .34, (6, 5)[k], (88, 44), (35, 110), 5, .9, .0, hard=.05)
    heads(pl, at, (9, 7)[k], L * 1.25, 0.0, "seed", (5, 4)[k], (20, 50), (10, 8)[k], 60, .35, dead=True, size=.8)
    return pl, dict(soft=.55, ao_cell=2.6, ao_floor=.22)


@plant("SM_Reed_A", "SM_Reed_B", "SM_ReedDead_A", "SM_ReedDead_B")
def reed(name, at):
    dead = "Dead" in name
    k = "AB".index(name[-1])
    pl = Plant(name, 680 + k + 2 * dead)
    r = pl.rng
    H = (132, 96)[k]
    fam = sorted(at.group("straw" if dead else "blade"), key=lambda q: -q.w)[:5]
    tuft(pl, at, fam, (68, 80)[k], H, 1.9, 17, (89, 72) if not dead else (86, 58), (15, 135) if not dead else (30, 150), 7, .55, .30, hard=.38 if dead else .02, lmin=.55, twist=.9)
    for i in range((9, 7)[k]):
        a = r.uniform(0, TAU)
        c = arc(azel(i * 2.4, 0) * 14 * math.sqrt((i + .5) / 9) - UP * 2, a, 1.5, H * r.uniform(.85, 1.1), r.uniform(.05, .3), 9)
        if dead and r.random() < .35:
            kink(c, r.uniform(.35, .65), r.uniform(.8, 1.7), a)
        rnd = r.uniform(.02, .98)
        pl.tube(c, .28, .14, at.p["stem_green"], 4, 8, 0, 1, .5, rnd, 1)
        panicle(pl, at, c, 13, 45, "seed" if dead else "seed_brown", rnd, a, .45, .75)
    return pl, dict(soft=.4, ao_cell=4, ao_floor=.22)


# ------------------------------------------------------------------ litter
def lay(pl, q, x, y, L, r, cut, tilt=.22, curl=.5, fold=.1, z=.35):
    k = len(pl.parts)
    pl.leaf(q, (x, y, 0), azel(r.uniform(0, TAU), r.normal(0, tilt * .5)), unit(UP + r.normal(0, tilt, 3)), L, cut, curl=r.normal(0, curl), fold=r.normal(fold, fold), twist=r.normal(0, curl * .6), h=0, flex=0,
            rnd=r.uniform(.02, .98), season=.35, mirror=bool(r.integers(2)))
    P = pl.parts[k]["P"]
    P[:, 2] += z - np.percentile(P[:, 2], 12)


@plant("SM_AspenLeaf_A", "SM_AspenLeaves_A", "SM_AspenLeaves_B", "SM_BrownLeaves_A")
def fallen(name, at):
    k = ["SM_AspenLeaf_A", "SM_AspenLeaves_A", "SM_AspenLeaves_B", "SM_BrownLeaves_A"].index(name)
    pl = Plant(name, 700 + k)
    r = pl.rng
    if k < 3:
        fam = at.group("agold") * 3 + at.group("abrown")
        n, R = [(1, 0), (74, 40), (26, 45)][k]
        cut, size = (15, 0, 75), (5.2, 8.0)
    else:
        fam = at.group("omaple") + at.group("oval") * 2 + at.group("ored") + at.group("abrown")[2:]
        n, R, cut, size = 30, 36, (16, 0, 80), (6, 11)
    for i in range(n):
        d = R * math.sqrt((i + .5) / n)
        a = i * 2.39996
        q = pick(r, fam)
        j = r.normal(0, 3, 2) * (n > 1)
        lay(pl, q, d * math.cos(a) + j[0], d * math.sin(a) + j[1], r.uniform(*size) * (.55 if q.name.startswith("ored") else 1), r, cut, .25, .55, .10, .30 + r.random() ** 3)
    return pl, dict(soft=.0, ao_cell=2.0, ao_floor=.5)


def stick(pl, at, o, az, L, rad, bark, sides=5, el=0.0, wob=.12, thin=.35, drop=True):
    r = pl.rng
    n = max(4, min(14, int(L / 5) + 3))
    d = azel(az, el)
    pts = [np.array(o, float)]
    for i in range(n - 1):
        d = unit(d + r.normal(0, wob, 3) * [1, 1, .5])
        if drop:
            d[2] *= .8
        pts.append(pts[-1] + d * L / (n - 1))
    P = np.array(pts)
    if drop:
        P[:, 2] = np.maximum(P[:, 2], rad * .4)
    c = Curve(P)
    pl.tube(c, rad, max(.05, rad * thin), at.p[bark], sides, n - 1, 0, 0, 0, r.uniform(.02, .98), 0, vlen=L)
    if rad > .6 and drop:
        e, t = c.p[0], -c.t[0]
        pl.tube(Curve([e, e + t * rad * .3, e + t * rad * .7]), rad, .05, at.p[bark], sides, 2, 0, 0, 0, .5, 0)
    if thin > .3 and rad > .6:         # closed broken end
        e, t = c.p[-1], c.t[-1]
        pl.tube(Curve([e, e + t * rad * .5, e + t * rad * 1.1]), rad * thin, .03, at.p[bark], sides, 2, 0, 0, 0, .5, 0)
    return c


@plant("SM_Litter_A", "SM_Litter_B")
def litter(name, at):
    k = "AB".index(name[-1])
    pl = Plant(name, 720 + k)
    r = pl.rng
    nd = at.group("needle")

    def spot():
        d, a = 42 * math.sqrt(r.random()), r.uniform(0, TAU)
        return np.array([d * math.cos(a), d * math.sin(a), 0])
    for i in range((460, 120)[k]):
        o = spot() + UP * (.12 + .35 * r.random() ** 2)
        az = r.uniform(0, TAU)
        c = Curve([o, o + azel(az, r.normal(0, .12)) * 1.3, o + azel(az + r.normal(0, .25), r.normal(0, .15)) * 2.7])
        pl.blade(pick(r, nd), c, .20, 2, h1=0, flex=0, rnd=r.uniform(.02, .98), season=0, taper=lambda s: np.array([.6, 1.0, .25]))
    for i in range((9, 24)[k]):
        ln = r.uniform(6, (16, 26)[k])
        stick(pl, at, spot() + UP * .25, r.uniform(0, TAU), ln, r.uniform(.10, .30 + .012 * ln), "bark_twig", 4)
    for i in range((14, 46)[k]):
        ball(pl, at.p["bark_crumb"], spot() + UP * .1, r.uniform(.3, 1.1), 0, .5, None, 5, 3, .45, flower=False)
        P = pl.parts[-1]["P"]
        c = P.mean(0)
        P[:] = c + (P - c) * r.uniform(.6, 1.5, 3)
    return pl, dict(soft=0, ao_cell=2, ao_floor=.6)


@plant("SM_DeadBranch_A", "SM_DeadBranch_B", "SM_DeadBranch_C")
def branch(name, at):
    k = "ABC".index(name[-1])
    pl = Plant(name, 740 + k)
    r = pl.rng
    L, rad, bark = [(180, 2.6, "bark_dead"), (110, 1.4, "bark_dead"), (60, .45, "bark_twig")][k]
    c = stick(pl, at, (-L / 2, 0, rad * .5), 0, L, rad, bark, 8 if k == 0 else 6, wob=.13, thin=.36)

    def sidetwigs(c, rad, L, lev):
        m = (9, 7, 9)[k] if lev == 0 else 3
        for i in range(m):
            s = r.uniform(.18, .97)
            p, t, _ = (q[0] for q in c.at(np.array([s])))
            az = math.atan2(t[1], t[0]) + (-1) ** i * math.radians(r.uniform(28, 70))
            ln = L * r.uniform(.12, .42) * (1.15 - .6 * s) * (.25 if r.random() < .3 else 1)
            rr = rad * (1 - .6 * s) * r.uniform(.35, .6)
            q = stick(pl, at, p, az, ln, rr, bark, 5 if lev == 0 else 4, el=r.uniform(-.1, .75), wob=.17, thin=.25, drop=False)
            if lev < (2 if k == 0 else 1):
                sidetwigs(q, rr, ln, lev + 1)
    sidetwigs(c, rad, L, 0)
    for q in pl.parts:
        q["P"][:, 2] = np.where(q["P"][:, 2] < .1, .1 + (q["P"][:, 2] - .1) * .2, q["P"][:, 2])
    return pl, dict(soft=0, ao_cell=4, ao_floor=.6)


def cone(pl, at, o, axis, L, r):
    """Douglas fir cone: spiral of scales with three-pointed bracts."""
    q = at.p["cone0"]
    t = unit(axis)
    s1 = unit(np.cross(t, UP + [0.01, .02, 0]))
    s2 = np.cross(t, s1)
    pl.tube(Curve([o + t * L * .07, o + t * L * .5, o + t * L * .97]), L * .035, L * .04, at.p["seed_brown"], 6, 3, 0, 0, 0, .5, 0)
    n = 58
    for i in range(n):
        f = (i + .5) / n
        a = i * 2.39996
        b = s1 * math.cos(a) + s2 * math.sin(a)
        R = L * .245 * math.sin(min(1, f * 1.15 + .10) * math.pi) ** .62 if f < .78 else L * .245 * (.62 - (f - .78) * 1.6)
        p = o + t * L * (f * .93) + b * R * .25
        d = unit(b * (1.0 - .35 * f) + t * (.55 + .8 * f))
        ln = R * .92 + .3
        V = np.array([[-.32, 0], [.32, 0], [-.62, .55], [.62, .55], [-.36, .93], [.36, .93], [0, 1.04], [0, .5]])
        nrm = unit(t * .9 - b * .4)
        nrm = unit(nrm - d * np.dot(nrm, d))
        e = np.cross(d, nrm)
        w = L * .19 * (.55 + .55 * math.sin(f * math.pi))
        z = -.35 * (V[:, 0] ** 2) + .10 * V[:, 1] ** 2
        P = p + np.outer(V[:, 0] * w, e) + np.outer(V[:, 1] * ln, d) + np.outer(z * w, nrm)
        T = np.array([[0, 1, 7], [0, 7, 2], [1, 3, 7], [2, 7, 4], [3, 5, 7], [4, 7, 6], [7, 5, 6]])
        fn = np.cross(P[T[0, 1]] - P[T[0, 0]], P[T[0, 2]] - P[T[0, 0]])
        if np.dot(fn, nrm) < 0:
            T = T[:, ::-1]
        uv = q.uv(np.column_stack([q.w * (.5 + .22 * V[:, 0]), q.h * np.clip(.2 + .6 * f + .07 * (V[:, 1] - .5), .08, .92)]))
        pl.add(P, T, uv, 0, 0, .5, 0, r.random(), None)
        if f < .9:                         # the bract
            m = p + d * ln * .62 - nrm * .03
            pl.blade(at.p["scale"], Curve([m, m + d * ln * .3 + t * .05, m + d * ln * .5 + t * .2], nrm), .24, 2, h1=0, flex=0, season=0)


@plant("SM_Cone_A", "SM_ConeGroup_A")
def cones(name, at):
    pl = Plant(name, 760)
    r = pl.rng
    for x, y in [(0, 0)] if name == "SM_Cone_A" else [(-22, 6), (4, -17), (15, 14), (-4, 22), (26, -6)]:
        L = r.uniform(6.2, 8.2)
        d = azel(r.uniform(0, TAU), r.normal(0, .08))
        cone(pl, at, np.array([x, y, L * .20]) - d * L / 2, d, L, r)
    return pl, dict(soft=0, ao_cell=.8, ao_floor=.35)
