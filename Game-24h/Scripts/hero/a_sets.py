"""Staged scenes after Style/01, 03, 04, 10: things, plants, animals, light. Things are placed by the pixel column of the Style picture (1672 wide) and the distance in metres.
    python Scripts/hero/a_sets.py merge            # writes the forest lists and the four sets into Content/Data/sets.json
    python Scripts/hero/a_sets.py tour <out>       # writes the trial variants of trial() for a queued run (Work/hero/a/job.py)"""
import sys, json, math
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from setkit import ROOT, h, depth, merge, forestio
RULES = json.loads((ROOT / "Work/planting/bindings.json").read_text())["variants"]
from setkit import TYPES, P
for _k, _v in TYPES.items(): RULES.setdefault(_k, dict(_v))   # the *_bare stones
for _k in ("Bracken_A", "Bracken_B", "Bracken_C", "Blueberry_A", "Blueberry_B", "MeadowPlume_A", "MeadowPlume_B", "MeadowPlume_C", "Sedge_A", "Sedge_B", "SwordFern_Large_A", "SwordFern_Large_B", "SwordFern_Large_C", "LadyFern_A", "LadyFern_B", "LadyFern_C"): RULES[_k] = {"meshes": {"leaf": P + _k}, "cell": 32, "wind": True, "wind_dist": 40}

MIRROR = "r.Lumen.Reflections.HierarchicalScreenTraces.RelativeDepthThickness 20"   # still water: what stands in front of the far shore does not tear white holes into the mirror
PLAIN = MIRROR[:-2] + "0.005"


class Eye:
    """the camera of a picture; fov = horizontal"""
    def __init__(s, x, y, yaw, fov, seed=3): s.x, s.y, s.yaw, s.fov, s.f, s.out, s.r = x, y, yaw, fov, 836 / math.tan(math.radians(fov / 2)), {}, np.random.default_rng(seed)
    def bearing(s, px): return s.yaw + math.degrees(math.atan((px - 836) / s.f))
    def at(s, px, d): a = math.radians(s.bearing(px)); return round(s.x + d * math.cos(a), 2), round(s.y + d * math.sin(a), 2)
    def spot(s, px, d, r, amount, kind=""): return [*s.at(px, d), r, amount] + ([kind] if kind else [])
    def put(s, t, px, d, k=1.0, yaw=None, sink=.08, tint=.5, lift=0., dry=True):
        """yaw relative to the camera (0 = the long axis points away from us, 90 = to the right), sink into the ground (m), lift: far end raised (degrees)"""
        x, y = s.at(px, d)
        if dry and depth(x, y) > .03: return False
        tree = t.startswith(("fir", "cedar", "aspen", "snag_a", "snag_b", "snag_c", "maple", "willow")); e = 1.0; Y = s.r.uniform(0, 360) if yaw is None else s.yaw + yaw
        up = np.array([0, 0, 1.]) if tree else np.array([-(h(x + e, y) - h(x - e, y)) / 2 * .75, -(h(x, y + e) - h(x, y - e)) / 2 * .75, 1.0])
        if lift: a = math.radians(Y); up = up - np.array([math.cos(a), math.sin(a), 0]) * math.tan(math.radians(lift))
        s.out.setdefault(t, []).append((x, y, h(x, y) - sink, Y, k * RULES[t].get("k", 1.0), tint, *up)); return True
    def log(s, t, px0, d0, px1, d1, length, **k):
        """root at (px0, d0), top at (px1, d1); length = length of the mesh at scale 1"""
        a, b = np.array(s.at(px0, d0)), np.array(s.at(px1, d1)); v = b - a; L = np.hypot(*v); lift = math.degrees(math.atan2(h(*b) - h(*a), L)) + k.pop("lift", 0.)
        return s.put(t, px0, d0, L / length, yaw=math.degrees(math.atan2(v[1], v[0])) - s.yaw, lift=lift, **k)
    def save(s, name):
        L = []
        for t, v in s.out.items():
            a = np.array(v, float); L.append(dict({k: w for k, w in RULES[t].items() if k not in ("keep", "k")}, name=t, P=a[:, :3], yaw=a[:, 3], scale=a[:, 4], tint=a[:, 5], up=a[:, 6:9]))
        forestio.save(str(ROOT / f"Content/Data/hero/{name}.dfor"), L); return f"Data/hero/{name}.dfor"


def animal(species, id, pos, yaw, do, **k): return dict(species=species, id=id, pos=list(pos), yaw=round(yaw % 360, 1), do=do, **k)


def lake_things(winter=False):
    e = Eye(-165, -260, 199, 62)
    # the pale forked branch in the shallows left of the scope, grey stones in the water, a fir crown behind the big trunk whose branches hang into the picture
    e.log("snag_forked", 1200, 26.5, 1010, 27.5, 6.44, sink=.0, lift=12, dry=False); e.log("driftwood_a", 1130, 24.5, 960, 26.0, 5.52, sink=.02, lift=3, dry=False)
    e.put("boulder_c_bare", 655, 18.6, 1.05, yaw=40, sink=.1, dry=False); e.put("boulder_e_bare", 757, 20.5, .62, sink=.1, dry=False); e.put("boulder_f_bare", 805, 20.0, .42, sink=.08, dry=False); e.put("boulder_d_bare", 500, 14.2, .6, sink=.1, dry=False)
    e.put("fir_edge_a", 45, 13.0, .72, yaw=40, sink=-3.9, dry=False); e.put("maple_b", 235, 9.4, .7)
    if winter:   # dead bracken and dry grass out of the snow
        for i in range(26): e.put("Bracken_" + "ABC"[i % 3], 20 + 460 * ((i * .618) % 1), 3.4 + 3.6 * ((i * .755) % 1), .55 + .25 * ((i * .37) % 1))
        for i in range(44): e.put("MeadowPlume_" + "ABC"[i % 3], 560 + 420 * ((i * .618) % 1), 6.5 + 7.5 * ((i * .755) % 1), .5 + .3 * ((i * .37) % 1))
        for i in range(16): e.put("MeadowPlume_" + "ABC"[i % 3], 1240 + 420 * ((i * .618) % 1), 4.5 + 5 * ((i * .755) % 1), .5 + .3 * ((i * .37) % 1))
    return e


def style01():
    e = lake_things(); f = e.save("style01")
    return dict(note="Style/01: dawn on the lake, a crested animal and its calf in the shallows, the rifle in the hands", season="Spring", hour=7.12, weather="Clear", cmd=["dino.Season 0.8", "dino.Stage SnowCover 0 IceCover 0 Frost 0 Mist 0.85 Fog 0.0008 Haze 0.00013 Aerosol 0.6 Cirrus 0.3 Alto 0.15 Wind 0.5 Gusts 0.1 SunTurn 1 Warm 250 ExposureBias -0.12 Contrast 1.06", PLAIN], forest=f,
                cover=[e.spot(650, 33, 3.2, 1.8, "sedge|reed"), e.spot(560, 36, 3, 1.7, "sedge|reed"), e.spot(955, 24, 1.3, 1.9, "sedge"), e.spot(790, 11.2, 1.8, 1.8, "sedge"), e.spot(130, 4.5, 2.2, 1.9, "fern_sword"), e.spot(1600, 4.5, 1.6, 1.8, "fern_sword"), e.spot(690, 5.2, 1.0, .15, "turf|grass|herbs")],
                hunter=dict(pos=[-165, -260], yaw=199, pitch=-3.0, fov=62),
                animals=[animal("Parasaurolophus", 3, e.at(470, 21.5), 286, [["idle", 5], ["listen", 5], ["idle", 4]]), animal("Parasaurolophus", 9, e.at(812, 27), 289, [["drink", 9], ["idle", 3]], age="calf")])


def style04():
    e = lake_things(True); f = e.save("style04")
    return dict(note="Style/04: winter dusk on the lake, the last light on the peaks, the rifle in the hands", season="Winter", hour=17.52, weather="Clear", cmd=["dino.Season 3.2", "dino.Stage Mist 1.4 Haze 0.0002 Cirrus 0.35 Alto 0.3 SunTurn 60 SnowCover 0.57 IceCover 0.65 Warm -2900 Tint 0.12 ExposureBias -0.3 Saturation 1.05 Wind 0.5 Gusts 0.1", PLAIN], forest=f,
                cover=[e.spot(650, 33, 3.4, 1.9, "sedge|reed"), e.spot(500, 36, 3.4, 1.9, "sedge|reed"), e.spot(955, 24, 1.4, 1.9, "sedge"), e.spot(790, 11.2, 1.8, 1.9, "sedge"), e.spot(130, 4.5, 2.2, 1.95, "bracken"), e.spot(900, 8, 2.4, 1.9, "grass_tall"), e.spot(500, 4, 3.6, 0, "fern_"), e.spot(1300, 4.5, 3.6, 0, "fern_"), e.spot(-100, 4.5, 3.0, 0, "fern_")],
                hunter=dict(pos=[-165, -260], yaw=199, pitch=-3.0, fov=62), animals=[])


def style10(yaw=206, name="style10", stance="crouch", rex=(30.5, -3.5), look="Warm 700 ExposureBias 0.1 LumenTrace 70000 LumenView 70000", hour=7.6, turn=-45, do="idle"):
    """from the terrace between the trees and the lake: trunks and ferns close by for the soft surroundings, the reeds, stones and the animal in the lens (5.1 degrees round the wires, eye 1.8 m above the water)"""
    X, Y = -170.67, -261.95; e = Eye(X, Y, yaw, 62, seed=10); a = math.radians(yaw); at = lambda f, r: (round(X + f * math.cos(a) - r * math.sin(a), 2), round(Y + f * math.sin(a) + r * math.cos(a), 2))
    def thing(t, f, r, k, sink, y=None): e.put(t, e.f * r / f + 836, math.hypot(f, r), k, yaw=y, sink=sink, dry=False)
    thing("boulder_c_bare", 23.4, -.5, .85, .06); thing("boulder_d_bare", 24.6, .35, .6, .04); thing("boulder_c_bare", 22.7, -1.3, .3, .02)
    for i in range(40): thing("Sedge_" + "AB"[i % 2], 21.6 + 5.0 * ((i * .618) % 1), .55 + 1.7 * ((i * .755) % 1) ** .7, .75 + .25 * (i % 3), .03)
    thing("fir_old_c", 5.2, -2.85, .22, .05, 40); thing("fir_old_c", 6.6, 3.45, .27, .05, 200); thing("fir_old_c", 8.5, 5.0, .3, .05, 90); thing("maple_b", 5.6, -2.7, .35, .05); thing("maple_b", 5.8, 3.0, .3, .05)
    for i in range(46):
        q = 1 if i % 2 else -1; f = 2.2 + 3.4 * ((i * .618) % 1); thing(("SwordFern_Large_" + "ABC"[i % 3]) if i % 3 else ("LadyFern_" + "ABC"[i % 3]), f, q * (.28 * f + .25 + 1.9 * ((i * .755) % 1)), .75 + .3 * ((i * .37) % 1), .03)
    thing("boulder_b", 2.9, -1.75, .7, .15); thing("boulder_a", 4.6, 2.2, .5, .1)
    return dict(note="Style/10: the crested animal through the scope", season="Spring", hour=hour, weather="Clear", cmd=["dino.Season 0.8", f"dino.Stage SnowCover 0 IceCover 0 Frost 0 Mist 0.5 Fog 0.0008 Haze 0.00005 Aerosol 0.5 Cirrus 0.25 SunTurn {turn} Wind 0.5 Gusts 0.1 " + look, MIRROR], forest=e.save(name),
                clear=[[*at(4, 0), 1.6, ""], [*at(9, 0), 1.6, ""], [*at(14, 0), 2.0, ""], [*at(20, 0), 2.6, ""], [*at(26, 0), 3.2, ""]],
                cover=[[*at(f, 0), .35 + .12 * f, .1, "fern|sedge|reed|grass_tall|bracken|blue|rose|umbel"] for f in (2, 4, 6, 8, 10, 12)],
                hunter=dict(pos=[X, Y], yaw=yaw, pitch=-.4, fov=62, stance=stance, aim=True),
                animals=[animal("Parasaurolophus", 3, at(*rex), yaw + 88, [["idle", 6], ["listen", 5], ["idle", 5]])])


def style03():
    e = Eye(787, 709, 222, 74); r = e.r
    # a belt of golden aspens on the far bank, broken by dark firs, higher and closer to the right
    for k in range(430):
        u = r.uniform(0, 1); px = 740 + 1300 * u + r.normal(0, 25); d = 122 - 44 * u + abs(r.normal(0, 13)) + r.uniform(0, 14); clump = math.sin(px * .021 + 1) + .7 * math.sin(px * .047) + r.normal(0, .5)
        if clump > -.35: e.put("aspen_" + "abcd"[r.integers(4)], px, d, r.uniform(.75, 1.2) * (.9 + .28 * u), tint=r.uniform(.2, .9))
    for px, d, k in ((742, 112, 1.5), (800, 105, 1.2), (878, 99, 1.75), (905, 104, 1.3), (1078, 88, 1.7), (1096, 95, 1.2), (1218, 78, 2.6), (1262, 84, 1.7), (1340, 80, 1.8), (1628, 64, 2.1), (1560, 86, 2.2), (985, 100, 1.1), (1430, 88, 1.5)): e.put("fir_young_" + "abcd"[int(px) % 4], px, d, k, tint=r.uniform(.3, .7))
    # left edge: a trunk with hanging branches, a bleached log, two boulders with moss
    e.put("fir_old_c", 38, 6.6, .24, sink=.05); e.put("fir_edge_b", -420, 13, .8); e.put("maple_b", 120, 7.4, .5)
    e.log("driftwood_a", -90, 5.6, 330, 4.3, 4.6, sink=-.1, lift=-1); e.put("boulder_c_bare", 60, 3.5, 1.3, yaw=150, sink=.16); e.put("boulder_b_bare", 300, 3.1, .82, yaw=30, sink=.24)
    e.put("boulder_e_bare", 1590, 11.5, .8, sink=.1, dry=False); e.put("boulder_d_bare", 495, 17, .7, sink=.15, dry=False)
    # the red ferns, a green-red bush at the log, plumes with seeds against the water
    for i, (px, d, k) in enumerate(((640, 3.35, .55), (560, 3.6, .62), (720, 3.6, .5), (490, 4.1, .6), (610, 4.2, .6), (430, 4.6, .66), (690, 4.3, .5), (820, 3.5, .42), (250, 5.3, .6), (300, 5.8, .6))): e.put("Bracken_" + "ABC"[i % 3], px, d, k * 1.5, tint=.5)
    for i, (px, d, k) in enumerate(((180, 6.0, 1.0), (270, 6.6, 1.1), (330, 6.2, .9), (100, 6.8, 1.2), (370, 7.2, 1.0))): e.put("Blueberry_" + "AB"[i % 2], px, d, k)
    for i in range(26): px = 850 + 900 * (i + r.uniform(0, 1)) / 26; e.put("MeadowPlume_" + "ABC"[i % 3], px, r.uniform(3.0, 5.2), r.uniform(.5, .8), tint=r.uniform(.3, .8))
    W = 222 + 92; back = lambda p, n: [round(p[0] - n * math.cos(math.radians(W)), 2), round(p[1] - n * math.sin(math.radians(W)), 2)]   # so far back that the walk crosses the frame in the 6 s after 3 s of warm-up
    big = back(e.at(850, 13.4), 3.6); mid = back(e.at(110, 32), -.5); kid = back(e.at(330, 22.5), .5)
    go = lambda p, w, n: [round(p[0] + n * math.cos(math.radians(w)), 1), round(p[1] + n * math.sin(math.radians(w)), 1)]
    return dict(note="Style/03: autumn sunset, a horned family fords the river", season="Autumn", hour=18.4, weather="Clear", cmd=["dino.Stage SnowCover 0 IceCover 0 Frost 0 SunTurn -21 Aerosol 1 Fog 0.0007 Haze 0.00004 Cover 0.57 CloudDensity 1 Wind 1.5 Warm -1400 Tint 0.05 ExposureBias -0.42 Contrast 1.04", PLAIN], forest=e.save("style03"),
                clear=[[*e.at(1760, 5), 5.5, "maple"], [*e.at(1650, 4), 3.5, "maple"]],
                cover=[e.spot(700, 5, 5.5, 0, "umbel|flower|rose|bracken"), e.spot(1400, 5, 5.5, 0, "umbel|flower|rose|bracken"), e.spot(120, 3.6, 1.1, .05), e.spot(380, 2.9, .75, .1), e.spot(170, 4.6, 1.1, .12, "turf|grass"), e.spot(590, 3.7, 1.1, .12, "turf|grass"), e.spot(1200, 4.5, 4, 1.95, "turf_meadow")],
                camera=dict(height="ground", handheld=.4, keys=[dict(t=0, pos=[78700, 70900, 178], rot=[-8.5, 222, 0], fov=74), dict(t=10, pos=[78660, 70915, 180], rot=[-8.5, 222.6, 0], fov=73)]),
                animals=[animal("Triceratops", 4, big, W, [["walk", 30, 1.2]], to=go(big, W, 30)), animal("Triceratops", 7, mid, W + 3, [["walk", 30, 1.1]], to=go(mid, W + 3, 18)), animal("Triceratops", 12, kid, W + 2, [["walk", 30, 1.1]], to=go(kid, W + 2, 18), age="subadult", size=.58)])


def var(s, **k): s = json.loads(json.dumps(s)); s.update(k); return s


def trial():
    """name, set, number of pictures; hunters before cameras, winter before the river (which wipes the snow)"""
    a, b, c, d = style01(), style04(), style10(), style03(); RL = "r.Lumen.Reflections."; clean = d["cmd"][0] + " SnowCover 0 IceCover 0 Frost 0"
    return [("style01", a, 2), ("x01b", var(a, hour=7.25, cmd=[a["cmd"][0], a["cmd"][1].replace("SunTurn 4", "SunTurn 0")]), 1), ("style10", c, 1), ("x10b", var(c, cmd=c["cmd"] + [RL + "ScreenTraces 0"]), 1), ("x10c", var(c, cmd=c["cmd"] + [RL + "ScreenTraces 1", RL + "DistantScreenTraces 0"]), 1),
            ("x10d", var(c, cmd=c["cmd"] + [RL + "DistantScreenTraces 1", RL + "DistantScreenTraces.DepthThreshold 200"]), 1), ("x10e", var(c, cmd=c["cmd"] + [RL + "DistantScreenTraces.DepthThreshold 2", "dino.Tune LumenTrace 60000", "dino.Tune LumenView 60000"]), 1),
            ("style04", var(b, cmd=["dino.Tune"] + b["cmd"]), 2), ("x04b", var(b, hour=17.45), 1), ("style03", var(d, cmd=[clean]), 3), ("x03b", var(d, hour=18.3, cmd=[clean]), 2)]


if __name__ == "__main__":
    if sys.argv[1] == "merge": merge(dict(style01=style01(), style03=style03(), style04=style04(), style10=style10()))
    else:   # tour <out>: _sets.json and _tour.json for Work/hero/a/job.py, prints the number of pictures
        T = trial(); out = Path(sys.argv[2]).resolve(); out.mkdir(parents=True, exist_ok=True); (out / "_sets.json").write_text(json.dumps({n: s for n, s, _ in T}), encoding="utf-8")
        S = [dict(name=n if k == 0 else f"{n}_t{k + 1}", cmd=["dino.Set " + n] if k == 0 else []) for n, _, c in T for k in range(c)]; (out / "_tour.json").write_text(json.dumps(dict(shots=S))); print(len(S), [x["name"] for x in S])
