"""Ferns, croziers and shrubs."""
from leaflib import *
from plantlib import *

REG = {}
TAU = 2 * math.pi


def plant(*names):
    def deco(f):
        for n in names:
            REG[n] = f
        return f
    return deco


def pick(rng, L):
    return L[int(rng.integers(len(L)))]


def floor_clamp(pl, z=0.5):
    """Parts below the ground are laid on it with a little unevenness."""
    for q in pl.parts:
        P = q["P"]
        m = (P[:, 2] < z) & (np.hypot(P[:, 0], P[:, 1]) > 6)
        P[m, 2] = z + .5 + .45 * np.sin(P[m, 0] * .35) * np.cos(P[m, 1] * .31) - .5 * np.exp((P[m, 2] - z) / 6)


# ------------------------------------------------------------------ sword fern
def frond_sword(pl, at, az, el, length, sag, pairs=34, width=9.0, dead=0.0, young=False, O=(0, 0, 0), roll=0.0, fine=1.0, side=0.0, wob=0.05, season=1.0, stalk=0.13):
    r = pl.rng
    rnd = r.uniform(.02, .98)
    c = arc(O, az, el, length, sag * 1.12, 18, 1.6, wob, r, side)
    if roll:
        c.n = unit(np.array([rot(n, t, roll * s) for n, t, s in zip(c.n, c.t, c.s)]))
    pl.tube(c, 0.36 * length / 95, 0.07, at.p["stem_brown" if dead > .5 else "stem_fern"], 5, 13, 0, 1, .55, rnd, .0 if dead > .5 else .8)
    S = at.group("sword")
    fam = [S[2], S[7]] if young else [S[i] for i in (0, 1, 3, 4, 5, 6, 8)]
    for i in range(pairs):
        s0 = stalk + (1 - stalk) * (i + .5) / pairs
        u = (s0 - stalk) / (1 - stalk)
        # outline of the frond: quickly to full width, long even taper, fine tip
        w = max(.55, width * min(1, .52 + 2.6 * u) * (1 - max(0, u - .30) / .70) ** .66)
        for sd in (-1, 1):
            s = s0 + (r.uniform(-.25, .25) + .25 * sd) * (1 - stalk) / pairs
            p, t, n = (q[0] for q in c.at(np.array([s])))
            if dead and r.random() < .10 * dead:
                continue
            b = np.cross(t, n) * sd
            a = math.radians(12 + 30 * u ** 1.5 + r.normal(0, 3))
            lift = r.normal(.10, .08) - .35 * dead * r.random()
            d = unit(b * math.cos(a) + t * math.sin(a) + n * lift)
            nn = unit(n + b * r.normal(0.0, .10) + t * r.normal(.12, .08))
            L = w * r.uniform(.93, 1.05) * (1 - .15 * dead)
            cut = (13, 3, 0) if L > .55 * width and fine > .9 else (20, 3, 0) if L > .3 * width else (30, 0, 0)
            pl.leaf(pick(r, fam), p, d, nn, L, cut, wide=1.5 if not dead else 1.25, curl=r.normal(.35, .16) + 1.5 * dead * r.uniform(.4, 1.3), power=1.3,
                    fold=r.normal(.12, .06) + .55 * dead * r.random(), twist=r.normal(0, .18) + dead * r.normal(0, .8), mirror=sd > 0, h=s, flex=.55, rnd=rnd, season=season)


def fern_scales(pl, at, n, rad, hmin=1.5, hmax=7):
    """Brown scales and old leaf bases at the crown."""
    r = pl.rng
    for _ in range(n):
        az = r.uniform(0, TAU)
        o = azel(az, 0) * r.uniform(0, rad) + UP * r.uniform(-2, 1)
        c = arc(o, az, r.uniform(.7, 1.4), r.uniform(hmin, hmax), r.uniform(0, 1.2), 5)
        pl.blade(at.p["scale"], c, r.uniform(.3, .7), 2, h0=0, h1=.05, flex=.2, season=0)


@plant("SM_SwordFern_A", "SM_SwordFern_B", "SM_SwordFern_C", "SM_SwordFern_D", "SM_SwordFern_E")
def sword_fern(name, at):
    k = "ABCDE".index(name[-1])
    pl = Plant(name, 100 + k)
    r = pl.rng
    L, n, ndead, nyoung, pairs, wid = [(108, 31, 3, 3, 38, 12.0), (84, 24, 2, 3, 34, 10.0), (54, 15, 0, 11, 26, 7.0), (98, 21, 7, 1, 36, 11.5), (142, 38, 5, 3, 46, 15.0)][k]
    for i in range(n):
        f = (i + .5) / n                       # 0 inner upright, 1 outer flat
        az = i * 2.39996 + r.normal(0, .22)
        el = math.radians(88 - 52 * f ** .9 + r.normal(0, 4))
        ln = L * (0.86 + .16 * math.sin(f * 3.0)) * r.uniform(.82, 1.06)
        sag = math.radians(40 + 66 * f + r.normal(0, 10))
        o = azel(az, 0) * r.uniform(1.0, 3.5) + UP * -1.5
        young = i < nyoung
        small = young and k != 2
        frond_sword(pl, at, az, el, ln * (.72 if small else 1), sag * (.75 if young else 1), pairs, wid * (.86 if small else 1), 0, young, o, r.normal(0, .5), side=r.normal(0, .22))
    for i in range(ndead):
        az = r.uniform(0, TAU)
        frond_sword(pl, at, az, math.radians(r.uniform(18, 32)), L * r.uniform(.6, .85), math.radians(r.uniform(45, 75)), pairs - 8, wid * .85, 1.0, False, azel(az, 0) * 2, r.normal(0, .8), fine=.5, season=2.0)
    floor_clamp(pl)
    fern_scales(pl, at, 40 if k != 2 else 18, 4)
    return pl, dict(soft=.30, center=(0, 0, L * .12))


@plant("SM_SwordFernDead_A", "SM_SwordFernDead_B", "SM_SwordFernDead_C", "SM_SwordFernDead_D")
def sword_dead(name, at):
    k = "ABCD".index(name[-1])
    pl = Plant(name, 140 + k)
    r = pl.rng
    if k > 1:                  # brown, but still arching out of the snow (References/world/forest_winter.png)
        L, n, wid = [(108, 22, 10.5), (78, 17, 8.5)][k - 2]
        for i in range(n):
            az = i * 2.39996 + r.normal(0, .25)
            f = (i + .5) / n
            frond_sword(pl, at, az, math.radians(80 - 38 * f + r.normal(0, 5)), L * r.uniform(.8, 1.05), math.radians(74 + 42 * f + r.normal(0, 10)), 30, wid, .45, False, azel(az, 0) * r.uniform(1, 4),
                        r.normal(0, .6), fine=.8, season=2.0, side=r.normal(0, .3), wob=.07)
        floor_clamp(pl)
        fern_scales(pl, at, 40, 4)
        return pl, dict(soft=.25)
    L, n, wid = [(92, 19, 8.6), (64, 14, 6.6)][k]
    for i in range(n):
        az = i * 2.39996 + r.normal(0, .3)
        f = (i + .5) / n
        el = math.radians(66 - 42 * f + r.normal(0, 7))
        sag = math.radians(92 + 34 * (1 - f) + r.normal(0, 14))
        frond_sword(pl, at, az, el, L * r.uniform(.75, 1.05), sag, 26, wid * .88, .8, False, azel(az, 0) * r.uniform(1, 4), r.normal(0, .8), fine=.6, season=2.0, side=r.normal(0, .5), wob=.10)
    floor_clamp(pl)
    fern_scales(pl, at, 40, 4)
    return pl, dict(soft=.25)


# ------------------------------------------------------------------ lady fern, bracken
def frond_lace(pl, at, az, el, length, sag, pairs=21, width=15.0, shape="lady", dead=0.0, O=(0, 0, 0), side=0.0, roll=0.0, stalk=.2, season=1.0, coarse=1.0, droop=.5, wob=.05):
    r = pl.rng
    rnd = r.uniform(.02, .98)
    c = arc(O, az, el, length, sag, 16, 1.4, wob, r, side)
    if roll:
        c.n = unit(np.array([rot(n, t, roll * s) for n, t, s in zip(c.n, c.t, c.s)]))
    pl.tube(c, .34 * length / 80, .06, at.p["stem_brown" if dead > .5 else "stem_fern"], 5, 11, 0, 1, .6, rnd, .0 if dead > .5 else .9)
    F = at.group("lady")
    u = ((np.arange(pairs) + .3) / pairs) ** (.92 if shape == "lady" else .80)
    for i, v in enumerate(u):
        s0 = stalk + (1 - stalk) * v
        if shape == "lady":
            w = width * min(1, .45 + 1.9 * v) * (1 - max(0, v - .32) / .68) ** .85
        else:                       # bracken: broad triangle
            w = width * (1 - v) ** .95 * (1 if i else .92)
        w = max(w, .9)
        for sd in (-1, 1):
            s = min(1, s0 + sd * .12 / pairs)
            p, t, n = (q[0] for q in c.at(np.array([s])))
            if dead and r.random() < .08 * dead:
                continue
            b = np.cross(t, n) * sd
            a = math.radians((14 if shape == "lady" else 24) + 26 * v ** 1.4 + r.normal(0, 3))
            d = unit(b * math.cos(a) + t * math.sin(a) + n * (r.normal(.12, .06) - .4 * dead * r.random()))
            nn = unit(n + b * r.normal(0, .10) + t * r.normal(.10, .08))
            L = w * r.uniform(.93, 1.06)
            e = 18 if L > .62 * width else 36 if L > .35 * width else 60
            pl.leaf(pick(r, F), p, d, nn, L, (e * coarse, 4 if e < 20 else 3 if e < 50 else 0, 0), wide=1.25 if shape == "lady" else 1.55, curl=r.normal(droop, .15) + dead * r.uniform(.3, 1.6), power=1.4,
                    fold=r.normal(.10, .05) + dead * .5 * r.random(), twist=r.normal(0, .15) + dead * r.normal(0, .6), mirror=bool(r.integers(2)), h=s, flex=.65, rnd=rnd, season=season, wave=.10)
    p, t, n = (q[0] for q in c.at(np.array([.985])))
    pl.leaf(pick(r, F), p, t, n, max(3.0, width * .28), (22, 0, 0), wide=1.1, curl=.4, h=1, flex=.65, rnd=rnd, season=season)


@plant("SM_LadyFern_A", "SM_LadyFern_B", "SM_LadyFern_C")
def lady(name, at):
    k = "ABC".index(name[-1])
    pl = Plant(name, 200 + k)
    r = pl.rng
    L, n, pairs, wid = [(96, 11, 23, 15.5), (72, 9, 20, 12.5), (46, 7, 16, 9.0)][k]
    for i in range(n):
        f = (i + .5) / n
        az = i * 2.39996 + r.normal(0, .25)
        frond_lace(pl, at, az, math.radians(82 - 34 * f + r.normal(0, 4)), L * r.uniform(.8, 1.06), math.radians(40 + 45 * f + r.normal(0, 9)), pairs, wid, "lady", O=azel(az, 0) * r.uniform(.5, 2.5) - UP,
                   side=r.normal(0, .25), roll=r.normal(0, .4), coarse=1.0 if k < 2 else 1.3)
    fern_scales(pl, at, 16, 2.5)
    return pl, dict(soft=.30)


@plant("SM_LadyFernDead_A")
def lady_dead(name, at):
    pl = Plant(name, 210)
    r = pl.rng
    for i in range(8):
        az = i * 2.39996 + r.normal(0, .3)
        frond_lace(pl, at, az, math.radians(r.uniform(28, 62)), r.uniform(48, 78), math.radians(r.uniform(75, 115)), 17, 11, "lady", dead=.9, O=azel(az, 0) * 2, side=r.normal(0, .6), roll=r.normal(0, 1), season=2.0, coarse=1.4, wob=.12)
    floor_clamp(pl)
    return pl, dict(soft=.25)


@plant("SM_Bracken_A", "SM_Bracken_B", "SM_Bracken_C", "SM_BrackenDead_A")
def bracken(name, at):
    dead = "Dead" in name
    k = 3 if dead else "ABC".index(name[-1])
    pl = Plant(name, 230 + k)
    r = pl.rng
    H, n, wid = [(98, 5, 29), (74, 5, 24), (54, 4, 18), (66, 5, 22)][k]
    a0 = r.uniform(0, TAU)
    for i in range(n):
        az = a0 + i * TAU / n + r.normal(0, .35)
        o = azel(az, 0) * r.uniform(1, 5) - UP * 2
        el = math.radians((84 if i == 0 else r.uniform(46, 70)) if not dead else r.uniform(50, 80))
        frond_lace(pl, at, az, el, H * r.uniform(.78, 1.15), math.radians(r.uniform(14, 48) if not dead else r.uniform(80, 125)), 12, wid * r.uniform(.85, 1.1), "bracken", dead=.8 if dead else .06, O=o,
                   side=r.normal(0, .4), roll=r.normal(0, .5), stalk=.34, season=2.0 if dead else 1.0, coarse=.95, droop=.55, wob=.06)
    if dead:
        floor_clamp(pl)
    return pl, dict(soft=.28)


# ------------------------------------------------------------------ fiddleheads
@plant("SM_Crozier_A", "SM_Crozier_B", "SM_Crozier_C")
def crozier(name, at):
    k = "ABC".index(name[-1])
    pl = Plant(name, 260 + k)
    r = pl.rng
    for i, h in enumerate([(17, 13, 8.5, 6), (23, 9), (45, 36, 24, 15, 11)][k]):
        az = r.uniform(0, TAU)
        o = azel(i * 2.2 + r.uniform(0, .6), 0) * (2.2 + 1.2 * i) - UP
        lean = r.uniform(.05, .22)
        R0 = .085 * h + .45                       # radius of the roll
        turns = 2.3
        th = np.linspace(0, 1, 46)
        m = 10
        pts = [np.array([lean * h * (q ** 1.6) - .06 * h * math.sin(q * 3.1), 0, q * h]) for q in np.linspace(0, 1, m)]
        top = pts[-1]
        d0 = unit(pts[-1] - pts[-2])
        c0 = top + np.array([d0[2], 0, -d0[0]]) * R0
        a0 = math.atan2(top[2] - c0[2], top[0] - c0[0])
        for q in th[1:]:
            a = a0 - q * turns * TAU
            pts.append(c0 + np.array([math.cos(a), 0, math.sin(a)]) * R0 * (1 - .80 * q ** .85))
        P = np.array(pts)
        P[:, 1] += np.concatenate([np.zeros(m), th[1:] * R0 * .16])
        P = np.stack([P[:, 0] * math.cos(az) - P[:, 1] * math.sin(az), P[:, 0] * math.sin(az) + P[:, 1] * math.cos(az), P[:, 2]], -1) + o
        c = Curve(P, azel(az + math.pi, 0))
        rnd = r.uniform(.02, .98)
        r0 = min(.030 * h + .14, .013 * h + .42)
        pl.tube(c, r0, r0 * .42, at.p["crozier"], 7, 52, 0, .55, .25, rnd, .9, taper=1.6, vlen=30)
        yaxis = np.array([-math.sin(az), math.cos(az), 0])
        F = at.group("lady")
        for s in np.linspace(.42, .985, 34):      # folded leaflets on both sides of the spiral
            p, t, n = (q[0] for q in c.at(np.array([s])))
            for sd in (-1, 1):
                pl.leaf(pick(r, F), p + yaxis * sd * r0 * .5, unit(yaxis * sd * .8 + t * .7 - n * .1), n, R0 * r.uniform(.62, .85), (60, 0, 0), wide=1.7, curl=2.3, fold=.3, h=.5, flex=.2, rnd=rnd)
        for s in r.uniform(.02, .75, int(26 * h)):   # hairs and papery scales
            p, t, n = (q[0] for q in c.at(np.array([s])))
            b = np.cross(t, n)
            a = r.uniform(0, TAU)
            d = n * math.cos(a) + b * math.sin(a)
            brown = r.random() < .25 + .4 * (1 - s)
            q = Curve([p + d * r0 * .7, p + d * (r0 + .22) + t * .1, p + d * (r0 + .34) + t * r.uniform(-.1, .4)], t)
            pl.blade(at.p["scale" if brown else "hair"], q, .11 if brown else .035, 1, h0=s * .5, h1=s * .5, flex=.2, rnd=rnd, season=0)
    fern_scales(pl, at, 22, 5, 1, 3.5)
    return pl, dict(soft=.1, ao_cell=1.2, ao_floor=.35)


# ------------------------------------------------------------------ shrubs
def twig_leaves(pl, at, c, fam, size, gap, h, flex, rnd, start=.1, opposite=False, layer=.0, cut=(12, 3, 0), curl=.35, jit=.25, wide=1.0, up=.35, angle=55):
    """Leaves along a twig, alternate or opposite, turned to the light. layer 0..1: how flat the spray lies."""
    r = pl.rng
    n = max(2, int(c.length * (1 - start) / gap))
    for i in range(n + 1):
        s = start + (1 - start) * i / n
        p, t, nn = (q[0] for q in c.at(np.array([min(s, 1)])))
        flat = unit(np.cross(UP, t) if abs(t[2]) < .95 else np.cross([1, .2, 0], t))
        for sd in ((-1, 1) if opposite else ((-1) ** i,)):
            spiral = r.uniform(0, TAU)
            free = np.cross(t, flat) * math.sin(spiral) + flat * math.cos(spiral)
            b = unit(flat * sd * layer + free * (1 - layer))
            a = math.radians(angle + r.normal(0, 9)) if i < n else math.radians(12)
            d = unit(t * math.cos(a) + b * math.sin(a) + UP * r.normal(up * .4, .12))
            nrm = unit(UP * 1.0 + d * -.2 + r.normal(0, jit, 3))
            L = size * r.uniform(.72, 1.12) * (1 if i < n * .8 else .8)
            pl.leaf(pick(r, fam), p, d, nrm, L, cut, wide=wide, curl=r.normal(curl, .15), power=1.2, fold=r.normal(.14, .08), twist=r.normal(0, .2), h=h, flex=flex, rnd=rnd, mirror=bool(r.integers(2)))


def bush(pl, at, stems, H, bark, r0, order, leafer, kids, zig=.10, lean=(8, 35), basew=4.0, updir=.25, kid_len=.5, start=.25, sides=6):
    """Recursive shrub. leafer(curve, h, rnd) puts the leaves on the outer two orders."""
    r = pl.rng
    q = at.p[bark]

    def grow(o, d, L, rad, lev, rnd):
        n = 9 if lev == 0 else 6 if lev < order else 4
        p, pts = np.array(o, float), [np.array(o, float)]
        dd = unit(d)
        for _ in range(n - 1):
            dd = unit(dd + r.normal(0, zig, 3) + UP * (updir * (.25 if lev == 0 else .10) - .10 * lev))
            p = p + dd * L / (n - 1)
            pts.append(p)
        c = Curve(pts)
        hz = np.clip(np.array([pts[0][2], pts[-1][2]]) / H, 0, 1)
        rr = max(rad * (.30 if lev < order else .5), .05)
        pl.tube(c, rad, rr, q if rad > .16 else at.p["stem_red" if bark == "bark_shrub" else bark], sides if lev == 0 else 4 if lev < order else 3, n - 1 if lev < order else 3, hz[0], hz[1], .5, rnd, 0)
        if lev >= order:
            leafer(c, float(hz.mean()), rnd)
            return
        for i in range(kids[lev]):
            s = start + (1 - start) * (i + r.uniform(.2, .8)) / kids[lev]
            pp, t, _ = (x[0] for x in c.at(np.array([s])))
            a = i * 2.4 + r.uniform(-.5, .5)
            sidev = unit(np.cross(t, UP + r.normal(0, .1, 3)))
            up2 = np.cross(sidev, t)
            b = sidev * math.cos(a) + up2 * math.sin(a) * .7
            ang = math.radians(r.uniform(32, 62))
            grow(pp, t * math.cos(ang) + b * math.sin(ang) + UP * updir * .5, L * kid_len * (1.15 - .55 * s) * r.uniform(.8, 1.2), max(.06, (rad + (rr - rad) * s) * .62), lev + 1, rnd if lev else r.uniform(.02, .98))
        if lev == order - 1:
            leafer(c, float(hz[1]), rnd)

    for i in range(stems):
        az = i * 2.39996 + r.uniform(-.4, .4)
        f = (i + .5) / stems
        el = math.radians(90 - (lean[0] + (lean[1] - lean[0]) * f + r.normal(0, 4)))
        L = H * r.uniform(.78, 1.05) / max(.6, math.sin(el))
        grow(azel(az, 0) * basew * math.sqrt(f) - UP * 2, azel(az, el), L, r0 * r.uniform(.7, 1.1), 0, r.uniform(.02, .98))


def same_twigs(pl, f):
    """Runs f with a copy of the random state: the bare winter bush gets exactly the branches of the leafy one."""
    st = pl.rng.bit_generator.state
    f()
    pl.rng.bit_generator.state = st
    pl.rng.random(3)


def buds(pl, at, c, n, h, rnd):
    r = pl.rng
    for s in r.uniform(.1, 1, n):
        p, t, nn = (q[0] for q in c.at(np.array([s])))
        d = unit(t + r.normal(0, .6, 3))
        pl.blade(at.p["scale"], Curve([p, p + d * .25, p + d * .55]), .22, 1, h0=h, h1=h, flex=.4, rnd=rnd, season=0)


@plant("SM_Huckleberry_A", "SM_Huckleberry_B", "SM_Huckleberry_C", "SM_HuckleberryBare_A", "SM_HuckleberryBare_B", "SM_HuckleberryBare_C")
def huckleberry(name, at):
    k = "ABC".index(name[-1])
    pl = Plant(name, 300 + k)
    bare = "Bare" in name
    fam = at.group("huck")
    H = (74, 128, 235)[k]

    def leafer(c, h, rnd):
        same_twigs(pl, lambda: buds(pl, at, c, 4, h, rnd) if bare else
                   twig_leaves(pl, at, c, fam, (6.0, 7.2, 9.0)[k], (2.5, 2.5, 3.2)[k], h, .55, rnd, .10, layer=.8, cut=(20, 3, 0), curl=.3, angle=58))
    bush(pl, at, (5, 6, 5)[k], H, "bark_shrub", (.55, .85, 1.5)[k], 2, leafer, ((7, 5), (9, 6), (13, 7))[k], zig=.13, lean=(5, (30, 30, 36)[k]), basew=5, updir=.3, kid_len=.33, start=.28)
    return pl, dict(soft=.22, center=(0, 0, H * .35))


@plant("SM_VineMaple_A", "SM_VineMaple_B", "SM_VineMaple_C", "SM_VineMapleBare_A", "SM_VineMapleBare_B", "SM_VineMapleBare_C")
def vinemaple(name, at):
    """A: 2.1 m, dense. B: 3.8 m, open arching stems whose leaves lie in layers. C: 2.9 m, three leaning stems."""
    k = "ABC".index(name[-1])
    pl = Plant(name, 320 + k)
    bare = "Bare" in name
    fam = at.group("maple")

    def leafer(c, h, rnd):
        same_twigs(pl, lambda: buds(pl, at, c, 3, h, rnd) if bare else
                   twig_leaves(pl, at, c, fam, (14.5, 13.0, 13.5)[k], (8.0, 8.5, 8.0)[k], h, .6, rnd, .25, opposite=True, layer=1.0, cut=(18, 0, 120), curl=.45, angle=64, jit=.16, up=.1))
    if k == 0:
        bush(pl, at, 5, 205, "bark_shrub", 1.35, 2, leafer, (9, 4), zig=.14, lean=(6, 30), basew=8, updir=.10, kid_len=.36, start=.18, sides=7)
    else:
        bush(pl, at, (0, 5, 3)[k], (0, 370, 285)[k], "bark_shrub", (0, 2.5, 2.0)[k], 2, leafer, ((0, 0), (15, 6), (13, 5))[k], zig=.12, lean=((0, 0), (14, 46), (20, 44))[k], basew=(0, 16, 10)[k], updir=.02, kid_len=.30, start=.24, sides=8)
    return pl, dict(soft=.18, center=(0, 0, (90, 190, 140)[k]))


def ball(pl, piece, o, rad, h, rnd, piv, seg=6, rings=4, flat=1.0, season=0.0, flower=True):
    th = np.linspace(0, math.pi, rings + 1)
    ph = np.linspace(0, TAU, seg + 1)
    N = np.stack([np.sin(th)[:, None] * np.cos(ph), np.sin(th)[:, None] * np.sin(ph), np.cos(th)[:, None] * np.ones_like(ph)], -1).reshape(-1, 3)
    P = np.asarray(o) + N * rad * np.array([1, 1, flat])
    V = np.stack([(.1 + .8 * np.tile(ph / TAU, rings + 1)) * piece.w, (.1 + .8 * np.repeat(th / math.pi, seg + 1)) * piece.h], -1)
    T = []
    for i in range(rings):
        for j in range(seg):
            q = i * (seg + 1) + j
            if i:
                T.append([q, q + seg + 1, q + 1])
            if i < rings - 1:
                T.append([q + 1, q + seg + 1, q + seg + 2])
    T = np.array(T)
    f = np.cross(P[T[0, 1]] - P[T[0, 0]], P[T[0, 2]] - P[T[0, 0]])
    if np.dot(f, N[T[0, 0]] + N[T[0, 1]]) < 0:
        T = T[:, ::-1]
    pl.add(P, T, piece.uv(V), h, .5, rnd, season, pl.rng.random(), piv, flower, N=N)


@plant("SM_Blueberry_A", "SM_Blueberry_B", "SM_BlueberryBare_A")
def blueberry(name, at):
    k = "AB".index(name[-1])
    bare = "Bare" in name
    pl = Plant(name, 340 + k)
    fam = at.group("blue")
    H = (46, 30)[k]

    def dress(c, h, rnd):
        r = pl.rng
        twig_leaves(pl, at, c, fam, 4.6, 1.8, h, .5, rnd, .05, layer=.45, cut=(24, 3, 0), curl=.3, angle=50, jit=.35, up=.5)
        if r.random() < .15:
            p, t, n = (q[0] for q in c.at(np.array([r.uniform(.4, .9)])))
            for _ in range(int(r.integers(2, 5))):
                ball(pl, at.p["berry_red" if r.random() < .15 else "berry"], p + r.normal(0, .7, 3) - UP * .9, .46 * r.uniform(.75, 1.1), h, rnd, p)

    def leafer(c, h, rnd):
        if not bare:
            same_twigs(pl, lambda: dress(c, h, rnd))
        else:
            pl.rng.random(3)
    bush(pl, at, (9, 12)[k], H, "stem_green" if not bare else "stem_red", .30, 2, leafer, ((5, 4), (4, 4))[k], zig=.16, lean=(8, (42, 62)[k]), basew=(8, 14)[k], updir=.3, kid_len=.42, start=.28, sides=4)
    return pl, dict(soft=.25, center=(0, 0, H * .3))


@plant("SM_Willow_A", "SM_Willow_B", "SM_WillowBare_A", "SM_WillowBare_B")
def willow(name, at):
    k = "AB".index(name[-1])
    bare = "Bare" in name
    pl = Plant(name, 360 + k)
    W = at.group("willow")
    fam = W[:5] * 4 + W[5:]
    H = (185, 118)[k]

    def leafer(c, h, rnd):
        if not bare:
            same_twigs(pl, lambda: twig_leaves(pl, at, c, fam, (9.0, 7.8)[k], (3.4, 2.7)[k], h, .75, rnd, .06, layer=.25, cut=(40, 1, 0), curl=.5, wide=1.2, angle=38, jit=.45, up=.3))
        else:
            pl.rng.random(3)
    bush(pl, at, (13, 11)[k], H, "bark_willow", (1.0, .7)[k], 2, leafer, ((9, 5), (8, 5))[k], zig=.09, lean=(4, 40), basew=(22, 15)[k], updir=.45, kid_len=.42, start=.20, sides=5)
    return pl, dict(soft=.35, center=(0, 0, H * .35))
