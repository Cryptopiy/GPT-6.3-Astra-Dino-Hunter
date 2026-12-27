"""Style/02, 05, 06, 07 as staged scenes. python Scripts/hero/b_sets.py write        -> Content/Data/hero/*.dfor and my entries of sets.json
python Scripts/hero/b_sets.py tour <out> [02 05 06 07 ...] [--res 1600x900] [--shots n] [--step s]   -> pictures of the variants below in one start of the game (sandbox hrb)"""
import sys; from pathlib import Path; sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2] / "Tools")]
from setkit import *
R = np.random.default_rng(5)
FERN = [P + "SwordFern_Large_" + c for c in "ABC"]; FERNM = [P + "SwordFern_Med_" + c for c in "AB"]; LADY = [P + "LadyFern_" + c for c in "ABC"]; BRACK = [P + "Bracken_" + c for c in "ABC"]
SORREL = [P + "Sorrel_" + c for c in "ABC"]; CUSH = [P + "MossCushion_" + c for c in "ABC"]; CARP = [P + "MossCarpet_" + c for c in "ABC"]; DRAPE = [P + "MossDrape_" + c for c in "AB"]; BLUE = [P + "Blueberry_" + c for c in "ABC"]
FLOW = [P + "WhiteFlowers_" + c for c in "AB"]; GRASS = [P + "GrassForest_" + c for c in "ABC"]; UMB = [P + "Umbel_" + c for c in "ABC"]; TWIG = [P + "Litter_Twigs_A", P + "Litter_Conifer_A", P + "Litter_Conifer_B", P + "Litter_Leaves_A"]


def plants(o, v, kinds, L, slope=.35, z=-.01, jit=.12):
    """L = [(f, r, scale), ...]"""
    for f, r, s in L: x, y = v.at(f, r); o.add(kinds[int(R.integers(len(kinds)))], x, y, float(R.uniform(0, 360)), s * float(R.uniform(1 - jit, 1 + jit)), z, slope=slope, tint=float(R.uniform(.3, .7)))


def scatter(o, v, kinds, n, f0, f1, r0, r1, s0, s1, **k): plants(o, v, kinds, [(R.uniform(f0, f1), R.uniform(r0, r1), R.uniform(s0, s1)) for _ in range(n)], **k)


def moss_log(o, a, b, rad, z0, n, drape=.4, side=1, s=1., t0=0., t1=1.):
    """moss on the upper side of a log from a to b (world places), radius rad, axis z0 above the ground"""
    a, b = np.array(a), np.array(b); d = (b - a) / np.hypot(*(b - a)); yaw = np.degrees(np.arctan2(d[1], d[0])); p = np.array([-d[1], d[0]])
    for i in range(n):
        t = R.uniform(t0, t1); q = a + (b - a) * t; e = np.radians(np.clip(R.normal(8 * side, 22), -45, 45)); zz = h(*a) * (1 - t) + h(*b) * t + z0
        x, y = q + p * rad * np.sin(e) * .97; up = [*(p * np.sin(e)), np.cos(e)]; qq = forestio.quats([R.uniform(0, 360)], [up])[0]
        s0 = s * R.uniform(.45, .8); o.d.setdefault(CUSH[int(R.integers(3))], []).append((x, y, zz + rad * np.cos(e) * .97 - .03 * s0, qq[3], qq[0], qq[1], qq[2], s0, R.uniform(.3, .7)))
    for i in range(int(n * drape)):
        t = R.uniform(t0, t1); q = a + (b - a) * t; zz = h(*a) * (1 - t) + h(*b) * t + z0; e = np.radians(R.uniform(40, 62)) * side; x, y = q + p * (rad * abs(np.sin(e)) - .02) * side
        o.add(DRAPE[int(R.integers(2))], x, y, yaw + 90 * side, s * R.uniform(.6, 1.0), base=zz + rad * np.cos(e) - .02)


def stage(**k):
    """the air and the grade of the scene; the winter of another set must not stay"""
    return ["dino.Stage " + " ".join(f"{a} {b:g}" for a, b in {**dict(SnowCover=0, IceCover=0, Frost=0), **k}.items()), "r.Lumen.Reflections.HierarchicalScreenTraces.RelativeDepthThickness 0.005"]


_T = {}
def moss_trunk(o, v, mesh, x, y, yaw, scale, z, n, zmax=2.2, s=1., low=1.2, sector=80, drapes=False):
    """moss on the side of a trunk that looks at the camera, on the surface of its real mesh"""
    import dmesh
    if mesh not in _T: m = dmesh.load(str(ROOT / f"Source_Assets/trees/{mesh}/trunk.dmesh")); k = m["P"][:, 2] < 4; _T[mesh] = m["P"][k] * [1, -1, 1], m["N"][k] * [1, -1, 1]
    Pm, Nm = _T[mesh]; w = np.radians(yaw); M = np.array([[np.cos(w), -np.sin(w), 0], [np.sin(w), np.cos(w), 0], [0, 0, 1]]); q = Pm @ M.T * scale + [x, y, h(x, y) + z]; nn = Nm @ M.T; to = np.array([v.x - x, v.y - y]); to /= np.hypot(*to)
    hz = q[:, 2] - H(q[:, :2]); side = (q[:, 0] - x) * to[0] + (q[:, 1] - y) * to[1]; rr = np.hypot(q[:, 0] - x, q[:, 1] - y); ok = (hz > .02) & (hz < zmax) & (side > rr * np.cos(np.radians(sector))) & (nn[:, 2] > -.1); w_ = ok * (np.exp(-hz / low) * (.15 + np.clip(nn[:, 2], 0, 1) * 2.5)); c = R.choice(len(q), n * 6, p=w_ / w_.sum()); seeds = q[R.choice(c, 7)]
    dd = np.min(np.linalg.norm(q[c][:, None] - seeds[None], axis=2), 1); c = c[np.argsort(dd + R.random(len(c)) * .25)][:n]
    for k in c:
        N = nn[k]; s0 = s * R.uniform(.5, 1.0)
        if N[2] > .55: qq = forestio.quats([R.uniform(0, 360)], [N])[0]; o.d.setdefault(CUSH[int(R.integers(3))], []).append((*(q[k] - N * .012), qq[3], qq[0], qq[1], qq[2], s0, R.uniform(.3, .7)))
        elif drapes: o.add(DRAPE[int(R.integers(2))], q[k][0] - N[0] * .015, q[k][1] - N[1] * .015, float(np.degrees(np.arctan2(N[1], N[0]))), s0 * 1.1, base=q[k][2] + .1 * s0, pitch=float(-np.degrees(np.arcsin(np.clip(N[2], -.5, .7)))) * .6)


def trees_in(v, test, keep=()):
    """exact places of the standing trees for which test(f, r, name) is true, as entries for clear"""
    from preview import BASE
    out = []
    for t in BASE:
        if not t["name"].startswith(("fir_", "cedar", "snag_a", "snag_b", "snag_c", "maple", "stump", "aspen", "willow")): continue
        q = t["data"]["p"][:, :2] - [v.x, v.y]; f, r = q @ v.f, q @ v.r
        for i in np.flatnonzero((np.hypot(f, r) < 130) & (f > 0)):
            if test(f[i], r[i], t["name"]): out.append([round(float(t["data"]["p"][i, 0]), 2), round(float(t["data"]["p"][i, 1]), 2), .06, t["name"]])
    return out


def s02(hour=9.5, weather="Clear", eye=1.28, pitch=-18.5, fov=70, puddles=.75, name="style02", f=(.95, 2.1, .1), wet=.7, trunk=(60, .78), mudk=.68, deep=9, wear=.08, look={}):
    global R; R = np.random.default_rng(2)   # the same places every time
    v = View(142.5, -960, 241.43); o = Objects(name)
    plants(o, v, FERN, [(2.35, -1.45, 1.05), (1.75, -1.5, 1.0), (3.0, -1.15, .95), (2.7, -1.9, 1.15), (6.3, 3.6, 1.0), (6.9, 4.3, 1.1), (3.6, 2.5, .9)])
    plants(o, v, FERNM, [(2.5, -.95, .9), (3.4, -.55, .9), (4.4, -.5, 1.0), (5.0, 2.5, .9), (5.0, -.4, .9)])
    plants(o, v, [P + "Fiddleheads_A", P + "Fiddleheads_B"], [(1.62, -.92, 1.35), (1.72, -.83, 1.2), (1.55, -.82, .95), (1.8, -.95, 1.1)])
    plants(o, v, SORREL, [(1.55, -.6, .9), (1.8, -.62, .9), (2.05, -.6, .9), (1.25, -.72, .8), (1.15, -.9, .8), (1.45, -.78, .9), (2.6, -.38, .8), (3.0, -.2, .8), (2.3, -.75, 1), (2.3, 1.75, 1.0), (2.7, 1.65, 1.0), (3.2, 1.6, 1.0), (2.9, 2.1, 1.1)])
    plants(o, v, FLOW, [(2.0, -.72, 1.0), (1.9, -.55, .9), (2.95, -.28, 1.0), (2.5, -.5, .8)])
    scatter(o, v, CUSH + CARP, 30, 1.05, 1.9, -1.3, -.78, 1.0, 1.8); scatter(o, v, CUSH, 34, 2.9, 3.7, -1.5, -.35, .8, 1.5); scatter(o, v, CUSH, 10, 1.9, 2.9, .85, 1.1, .6, 1.0)
    x, y = v.at(4.35, -1.75); o.add("cedar_old_b", x, y, trunk[0], trunk[1], -.12); moss_trunk(o, v, "CedarA", x, y, trunk[0], trunk[1] * .9524, -.12, 120, 1.9, 1.3)
    scatter(o, v, GRASS, 26, 2.8, 5.5, -.55, .1, .6, 1.0); scatter(o, v, GRASS, 24, 2.9, 5.5, 1.3, 2.3, .6, 1.0); plants(o, v, GRASS, [(1.35, .62, .8), (1.3, .7, .7), (2.0, -.38, .5), (3.1, 1.05, .8)])
    scatter(o, v, TWIG, 60, .9, 5, -.8, 1.3, .5, .95, slope=1, z=.006); scatter(o, v, [P + "Litter_Leaves_A", P + "Litter_Leaves_B"], 9, 1.0, 2.4, -.9, .9, .5, .8, slope=1, z=.004)
    a, b = v.at(2.75, 1.3), v.at(.25, 1.6); o.log("log_rotten_a", a, b, -.13, -.13, scale=.72, length=3.2); moss_log(o, a, v.at(.6, 1.55), .24, .1, 26, 0, side=1, s=.8)
    x, y = v.at(5.4, 3.0); o.add("boulder_a", x, y, 70, 1.35, -.12); x, y = v.at(7.9, 3.1); o.add("boulder_c", x, y, 10, .8, -.12)
    for f_, r_, s_ in ((1.4, -.4, .085), (2.1, .82, .1), (1.45, .52, .085), (1.8, .75, .055), (2.0, -.42, .055), (1.8, -.55, .07), (3.7, .95, .12), (2.75, .42, .05), (1.55, .3, .035), (4.4, 1.3, .16), (1.25, .2, .03), (2.5, .75, .045)): x, y = v.at(f_, r_); o.add("boulder_b_bare", x, y, float(R.uniform(0, 360)), s_, -.02)
    for f_, r_, s_, yw in ((2.6, .85, .3, 80), (1.15, -.3, .3, 110)): x, y = v.at(f_, r_); o.add("branch_" + "abcdef"[int(f_ * 10) % 6], x, y, v.yaw + yw, s_, .0, slope=1)
    plants(o, v, ["maple_a", "maple_b"], [(8.2, -1.1, .75), (10.6, -.4, .8), (12.5, -1.9, .9), (7.4, 5.4, .7)], slope=0)
    t = [dict(species="TRex", pos=v.at(f[1], f[2]), yaw=v.yaw - 1, length=88, depth=deep, wear=wear, water=.6), dict(species="TRex", pos=v.at(5.0, .95), yaw=v.yaw + 14, length=62, depth=6, wear=wear, left=True, water=.6), dict(species="TRex", pos=v.at(8.2, 2.35), yaw=v.yaw + 22, length=62, depth=5, wear=wear, water=.5)]
    mud = [[*v.at(f_, r_), a_, s_] for f_, r_, a_, s_ in ((1.2, .15, mudk, 1.1), (2.0, .2, mudk, 1.2), (2.9, .3, mudk, 1.1), (3.9, .6, mudk, 1.1), (5.0, .95, mudk, 1.2), (6.2, 1.4, mudk, 1.2), (7.6, 2.05, mudk, 1.2))]
    cov = [v.spot(f_, r_, .75, 0) for f_, r_ in ((.6, .1), (1.4, .1), (2.1, .15), (2.9, .35), (3.7, .55), (4.5, .8), (5.4, 1.1), (6.4, 1.5), (7.4, 1.95), (8.4, 2.45), (9.4, 3.0), (10.4, 3.7))] + [v.spot(1.8, 1.2, .9, 0), v.spot(2.2, -1.1, .7, 1.7, "sorrel|moss"), v.spot(4.6, -.9, 1.3, 1.6, "fern_med|grass_forest|sorrel|moss"), v.spot(5.4, 2.9, 1.3, 1.6, "grass_forest|sorrel|moss|herbs")]
    return dict(note="Style/02: a three-toed print full of water on a muddy trail", season="Summer", hour=hour, weather=weather, cmd=stage(**{**dict(Warm=1700, Tint=.10, ExposureBias=-.12, Contrast=1.1, Wind=.6, Gusts=.1), **look}), surface=dict(wetness=wet, puddles=puddles), clear=[[*v.at(3.63, -1.44), .6, "fir_"], [*v.at(4.35, -1.75), 1.3, ""], [*v.at(1.6, .2), 2.0, "log_"], [*v.at(5.0, 1.0), 4.6, "log_"], [*v.at(5.0, 1.0), 4.6, "boulder"], [*v.at(6.5, 1.8), 2.4, ""], [*v.at(3, .3), 1.8, ""]], forest=o.save(), cover=cov, tracks=t, mud=mud,
                camera=dict(height="ground", handheld=.25, fstop=0, keys=[v.cam(eye, pitch, fov, t=0), v.cam(eye - .05, pitch - .5, fov - 1, f=.12, t=8)]), animals=[])


def s05(hour=2.0, season="Summer", eye=1.35, pitch=6.3, fov=62, name="style05", rex=(10.2, -1.75, 121), size=1., fire=(4.6, 3.1, 1.2, 46), weather="Clear", idv=3, gap=(4, 27, 125, .95), moon=(-28, 6, 95), mix=("Clear", "Fog", .1), trunk=295, turn=34, look={}):
    global R; R = np.random.default_rng(5)   # the same places every time
    v = View(-3.93, -934.07, 293.3); o = Objects(name)
    x, y = v.at(4.4, -2.95); o.add("cedar_old_a", x, y, 40, .72, -.1); x, y = v.at(6.0, 3.75); o.add("cedar_old_b", x, y, trunk, .85, -.1); scatter(o, v, CUSH + CARP, 36, 3.2, 4.4, -2.6, -1.3, 1.2, 2.2)
    plants(o, v, FERN, [(2.2, -1.7, 1.0), (1.7, -1.35, .9), (2.9, -1.35, 1.0), (3.6, -1.1, .8), (6.0, -4.3, 1.3), (7.5, -5.2, 1.4), (6.6, -3.0, .9)]); plants(o, v, LADY, [(2.2, 1.35, 1.15), (2.7, 1.75, 1.2)]); plants(o, v, LADY + FERNM, [(2.7, .62, 1.0), (3.0, 1.0, 1.1), (3.3, 1.45, 1.2), (3.7, 1.95, 1.3), (2.6, 1.15, 1.1), (3.5, .85, 1.0), (4.0, 1.5, 1.2), (4.3, 2.2, 1.35), (3.1, 1.65, 1.2)], z=.22)
    plants(o, v, SORREL, [(2.3, -.8, 1.1), (2.7, -.6, 1.1), (3.2, -.5, 1.1), (3.5, -.9, 1.1), (3.0, -.9, 1.2)]); plants(o, v, FLOW, [(2.9, -.75, 1.1), (3.4, -.6, 1.1), (3.9, -.4, 1.)])
    for f_, r_, s_ in ((11.5, 2.2, .8), (12.5, 3.2, 1.), (14, 3.4, .8), (10.8, 3.6, .7), (16, 3.9, .9), (13.2, 4.6, .7)): x, y = v.at(f_, r_); o.add("boulder_a" if s_ < .85 else "boulder_c", x, y, float(R.uniform(0, 360)), s_, -.12)
    scatter(o, v, TWIG, 24, 2.5, 9, -1.8, 2.0, .7, 1.1, slope=1, z=0)
    def open_(f_, r_, n):   # the moon shines in from the left behind the animal, on the right one sees the slope across the valley
        a = np.degrees(np.arctan2(r_, f_)); q = np.hypot(f_, r_); big = not n.startswith(("maple", "stump", "willow"))
        return (big and 12 < q and gap[0] < a < gap[1] and q < gap[2] and R.random() < gap[3]) or (big and 16 < q < moon[2] and moon[0] < a < moon[1])
    p = v.at(*rex[:2]); fx, fy = v.at(fire[0], fire[1])
    return dict(note="Style/05: a Tyrannosaurus between two old trunks at the stream, moonlight and the last glow of a camp fire", season=season, hour=hour, weather=weather, **({"weather_mix": mix} if mix else {}), cmd=stage(**{**dict(SunTurn=turn, Mist=1.2, Rain=0, ExposureBias=-.15, Contrast=1.08, Wind=.6, Gusts=.1), **look}), surface=dict(wetness=.9, puddles=.4), forest=o.save(),
                clear=[[*v.at(4.4, -2.95), 2.2, ""], [*v.at(6.0, 3.75), 2.6, ""], [*v.at(6.5, 2), 3.5, "log_"], [*v.at(6.2, 1.2), 2.2, "boulder"], [*v.at(9.5, -.5), 5.0, ""], [*v.at(4, 0), 2.2, ""], [*v.at(12, 3), 9, "log_"], *trees_in(v, open_)], cover=[v.spot(2.2, 0, 1.3, .2), v.spot(8.6, -.6, 3.4, 0, "fern|bracken|blue|salal|rose|sedge|grass|horse|herbs|fiddle|umbel|branch|roots"), v.spot(6.5, 1.2, 2.0, .1, "fern|bracken|blue|salal|rose|sedge|grass|herbs"), v.spot(11.5, 2.6, 2.6, .1, "fern|bracken|blue|salal|rose|sedge|grass|herbs")], fires=[dict(pos=[fx, fy], z=fire[2], strength=.6, radius=12, light=fire[3], smoke=False)],
                camera=dict(height="ground", handheld=.25, fstop=2.8, keys=[v.cam(eye, pitch, fov, t=0), v.cam(eye, pitch, fov - 2, f=.25, t=8)]), animals=[dict(species="TRex", id=idv, scars=0, pos=p, yaw=round(v.yaw + rex[2], 1), size=size, do=[["idle", 9], ["listen", 4], ["idle", 6]])])


def s06(hour=16.5, weather="Rain", season="Summer", eye=1.05, pitch=-2.6, fov=43, name="style06", at=.15, dist=5.2, mix=("Clear", "Rain", .33), back=1.9, wl=.0, coat=None, look={}):
    global R; R = np.random.default_rng(6)   # the same places every time
    a_ = np.radians(244.); b = np.array([272.3, -1052.9]) - back * np.array([np.cos(a_), np.sin(a_)]); v = View(*(b - dist * np.array([np.cos(a_), np.sin(a_)])), 244.); o = Objects(name); e = float(max(0, h(*b) - h(v.x, v.y)))
    A, B = v.at(dist - .2, -1.7), v.at(dist + .4, 1.75); o.own("log_perch", "log_rotten_a", capsules=[{"a": [0, 0, .33], "b": [3.7, 0, .27], "r": .43}]); o.log("log_perch", A, B, -.05, .02, scale=.8, length=3.5); moss_log(o, A, B, .33, .24, 34, 0, side=-1, s=1.15, t0=.25, t1=.55); moss_log(o, A, B, .33, .24, 16, 0, side=-1, s=1.1, t0=.72, t1=.9)
    plants(o, v, FERN, [(3.9, -1.75, 1.0), (4.3, -1.35, .95), (3.3, -1.5, .9), (4.9, -2.2, 1.2), (5.8, -1.9, 1.15), (6.4, -2.6, 1.3), (6.3, -1.2, .9), (3.6, -1.0, .7), (6.9, -1.9, 1.2), (7.4, -.9, 1.0), (7.9, -2.4, 1.3), (8.4, -3.6, 1.3), (6.9, -3.4, 1.25), (8.8, -1.5, 1.1)]); plants(o, v, BLUE, [(2.6, -.85, 1.0), (2.9, -.55, .95), (3.2, -.85, 1.1), (2.3, -1.0, 1.1), (3.6, -.45, .8), (2.7, -1.2, 1.2), (4.0, -.75, .9)])
    plants(o, v, LADY, [(5.4, -1.3, 1.0), (7.2, -3.2, 1.2), (4.6, -1.0, .7)])
    for f_, r_, s_ in ((3.9, 1.62, .42), (4.75, 1.0, .3), (4.35, .1, .22), (4.95, 1.55, .25), (3.2, .75, .25), (4.6, .55, .13), (4.9, -.35, .2)): x, y = v.at(f_, r_); o.add("boulder_a", x, y, float(R.uniform(0, 360)), s_ * .8, -.03)
    plants(o, v, UMB, [(8.6, 2.0, 1.0), (9.0, 2.6, 1.0), (9.4, 3.1, 1.1), (8.8, 3.3, 1.0), (10, 2.4, 1.0)], slope=0); plants(o, v, ["maple_b"], [(9.5, -3.6, .8), (15, -2.5, .9), (17, 5.5, 1.0)], slope=0)
    scatter(o, v, GRASS + [P + "TurfShort_A", P + "TurfShort_B"], 190, dist + 1.2, dist + 11, -4, 5.5, .8, 1.3, slope=1, z=0); scatter(o, v, [P + "Herbs_A", P + "Herbs_B", P + "MeadowFine_A"], 60, dist + 2.5, dist + 11, -4, 5.5, .7, 1.2, slope=1, z=0)
    def sun_(f_, r_, n): a = np.degrees(np.arctan2(r_, f_)); q = np.hypot(f_, r_); return (3 < a < 15 and 7 < q < 129) or (abs(r_) < 5 and 5 < f_ < dist + 7)
    p = tuple(round(float(c), 3) for c in (np.array(A) + (np.array(B) - A) * ((at + 1.75) / 3.6))); yw = np.degrees(np.arctan2(B[1] - A[1], B[0] - A[0]))
    return dict(note="Style/06: a feathered hunter on a mossy log by the creek in the rain", season=season, hour=hour, weather=weather, weather_mix=list(mix), cmd=stage(**{**dict(SunTurn=-1, Warm=750, Tint=.06, ExposureBias=-.45, Contrast=1.10, Saturation=1, Cover=.15, Rain=.30, Fog=.0038, Wind=.8, Gusts=.1), **look}), surface=dict(wetness=.95, puddles=.8), forest=o.save(), clear=[[*v.at(dist + 2, 0), 5.5, "log_"], [*v.at(dist + 1, 0), 3.0, ""], [*v.at(1.5, 0), 2.6, ""], [*v.at(dist + 5, .5), 9.0, "maple"], [*v.at(dist + 5, .5), 6.0, "sapling"], [*v.at(dist + 1, -3), 5.0, "maple"], [*v.at(dist + 5, 0), 6.5, "willow"], [*v.at(3, -1), 2.2, ""], [*v.at(4.3, -.6), 1.9, ""], [269.9, -1043.6, 1.2, "log_"], [*v.at(0, 0), 5.5, "log_"], [*v.at(0, 0), 1.8, ""], *trees_in(v, sun_)],
                cover=[v.spot(2.2, .6, 1.9, 0), v.spot(dist - .9, .9, 1.3, 0), v.spot(dist + 5, .8, 4.8, 1.55, "grass_forest|turf_short"), v.spot(dist + 4, .8, 4.2, .15, "fern|salal|blueberry|rose|bracken"), v.spot(4.6, -2.4, 1.6, 1.6, "fern_med|sorrel|herbs")],
                camera=dict(height="ground", handheld=.25, fstop=3.5, keys=[v.cam(eye + e, pitch, fov, t=0), v.cam(eye + e, pitch, fov - 1, r=.12, t=8)]), animals=[dict(species="Deinonychus", id=5, **({} if coat is None else dict(coat=coat)), pos=p, yaw=round(float(yw), 1), _z=.6, do=[["idle", 5], ["listen", 4], ["idle", 5]])])


def s07(x=530, y=591, yaw=320, hour=8.8, weather="Clear", season="Spring", eye=1.05, pitch=4.2, fov=45, name="style07", dist=14.6, r0=3.35, turn=12, speed=1.25, mix=("Clear", "Fog", .52), idv=3, size=1., asp=(38, 60), lead=2.6, look={}):
    global R; R = np.random.default_rng(7)   # the same places every time
    v = View(x, y, yaw); o = Objects(name)
    for (f0, r_0), (f1, r1), s in (((17, -9.0), (18.5, -4.0), .85), ((19.5, -5.2), (18.8, -1.8), .6), ((18.5, 4.6), (19.5, 9.5), .9), ((20.5, 8.0), (19.8, 4.2), .6), ((17.8, 8.4), (17.0, 5.6), .55), ((23, -8), (22.4, -4.5), .7)): o.log("driftwood_a", v.at(f0, r_0), v.at(f1, r1), 0, 0, scale=s, length=5.5)
    for f_, r_, s_ in ((6.8, -2.35, .5), (7.7, 0.0, .28), (7.2, .75, .2), (8.6, -.6, .25), (9.5, 2.9, .3), (11, -4.2, .3), (6.4, 1.2, .16), (6.2, -.4, .14), (9, .5, .22), (13, -5, .3), (10, 4.2, .25)): x_, y_ = v.at(f_, r_); o.add("boulder_" + "abc"[int(f_ * 10) % 3] + "_bare", x_, y_, float(R.uniform(0, 360)), s_, -.13 * s_)
    for i in range(26):   # aspens in front of the conifers on the far bank, left and one clump right
        L = i < 19; f_ = R.uniform(*asp); r_ = f_ * (R.uniform(-.44, -.21) if L else R.uniform(.24, .36)); q = v.at(f_, r_)
        if depth(*q) > .02: continue
        o.add("aspen_" + "abcd"[i % 4], *q, float(R.uniform(0, 360)), float(R.uniform(.75, 1.15)), -.1, tint=float(R.uniform(.3, .7)))
    PEB = [G + "Pebbles_" + c for c in "ABC"]; COB = [G + "Cobbles_" + c for c in "ABCD"]
    for i in range(2600):
        f_ = 2.2 + 21 * R.random() ** 1.5; r_ = f_ * R.uniform(-.62, .62) - (0 if i < 1500 else R.uniform(0, 8.5)); q = v.at(f_, r_)
        if depth(*q) < .05: K = PEB if R.random() < .72 else COB; o.add(K[int(R.integers(len(K)))], *q, float(R.uniform(0, 360)), float(R.uniform(.55, 1.15) * (.75 if K is COB else 1)), -.012, slope=1, tint=float(R.uniform(.2, .8)))
    w = np.radians(yaw - 90 - turn); p = v.at(dist, r0); p = (round(p[0] - lead * speed * float(np.cos(w)), 3), round(p[1] - lead * speed * float(np.sin(w)), 3)); q = (round(p[0] + 14 * float(np.cos(w)), 2), round(p[1] + 14 * float(np.sin(w)), 2))
    return dict(note="Style/07: a Tyrannosaurus walks along the gravel bar in the morning mist", season=season, hour=hour, weather=weather, weather_mix=list(mix), cmd=stage(**{**dict(Saturation=.84, Tint=.07, Mist=2.2, ExposureBias=-.05, Wind=.6), **look}), forest=o.save(), clear=[[*v.at(dist, 0), 7, ""], [*v.at(5, 0), 5.5, ""], [*v.at(4, -5), 5.5, ""], [*v.at(4, -9), 5.5, ""], [*v.at(dist - 1, -7), 5, ""], [*v.at(7, 0), 9, "willow"], [*v.at(20, 0), 9, "willow"]], cover=[v.spot(f_, r_, 8, .04, "sedge|grass|turf|umbel|reed|herbs|horse|rose|fern|blue|salal|bracken|flower|sorrel|moss") for f_, r_ in ((5, 1), (5, -8), (12, 3), (13, -6))],
                camera=dict(height="ground", handheld=.25, fstop=0, keys=[v.cam(eye, pitch, fov, t=0), v.cam(eye, pitch, fov, f=-1.0, r=-6.8, t=8)]), animals=[dict(species="TRex", id=idv, scars=0, pos=p, yaw=(yaw - 90 - turn) % 360, to=q, size=size, do=[["walk", 30, speed]])])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "write": merge({k: {n: x for n, x in s.items() if n != "_z"} for k, s in dict(style02=s02(), style05=s05(), style06=s06(), style07=s07()).items()})
