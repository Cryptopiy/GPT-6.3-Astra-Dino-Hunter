"""Composition of the named views (Docs/WORLD.md): what stands by hand near the camera, what stays open. Positions come from pixels of the Style pictures (1672 x 941):
column px and distance in metres -> world. The cameras are written to Content/Data/views.json for everybody who takes pictures."""
import json, math, sys
from pathlib import Path
import numpy as np
from kit import noise
ROOT = Path(__file__).resolve().parents[2]
PW, PH = 1672, 941


class View:
    def __init__(s, x, y, eye, yaw, pitch, hfov, style=None): s.x, s.y, s.eye, s.yaw, s.pitch, s.hfov, s.style = x, y, eye, yaw, pitch, hfov, style; s.f = PW / 2 / math.tan(math.radians(hfov / 2)); s.x0, s.y0 = x, y; s.items = []; s.closed = []; s.paint = []
    def at(s, px, d): a = math.radians(s.yaw + math.degrees(math.atan((px - PW / 2) / s.f))); return (s.x + d * math.cos(a), s.y + d * math.sin(a))
    def put(s, t, px, d, sc=1.0, yaw=None, room=1.5, **k): s.items.append(dict(t=t, p=s.at(px, d), s=sc, yaw=yaw if yaw is None else s.yaw + yaw, room=room, **k))
    def back_off(s, M, px, want, most=18):
        """step back from the water until it begins `want` metres in front of the camera (the bank of the picture)"""
        for b in np.arange(0, most, .5):
            a = math.radians(s.yaw); s.x, s.y = s.x0 - b * math.cos(a), s.y0 - b * math.sin(a); d = np.arange(1, want, .5); p = np.array([s.at(px, k) for k in d])
            if (M["depth"](p) < .02).all(): return
    def slide_to_land(s, M):
        """a tree that would stand in the water comes closer along its line of sight and gets smaller, so that it looks the same"""
        for i in s.items:
            if not i["t"].startswith(("fir", "cedar", "aspen", "maple", "willow", "snag_", "log", "drift")): continue
            q = np.array(i["p"]); c = np.array([s.x, s.y]); d = np.hypot(*(q - c)); u = (q - c) / d; k = d
            while k > .45 * d and M["shore"]((c + u * k)[None])[0] < .7: k -= .4
            if k < d: i["p"] = tuple(c + u * k); i["s"] = i["s"] * max(k / d, .6)
    def keep_open(s, px0, px1, d0, d1, trees=True, small=True): s.closed.append((px0, px1, d0, d1, trees, small))
    def cover(s, kind, px0, px1, d0, d1, v=1.0): s.paint.append((kind, px0, px1, d0, d1, v))
    def polar(s, p): dx, dy = p[..., 0] - s.x, p[..., 1] - s.y; a = np.degrees(np.arctan2(dy, dx)) - s.yaw; a = (a + 180) % 360 - 180; return np.where(np.abs(a) < 85, PW / 2 + s.f * np.tan(np.radians(np.clip(a, -85, 85))), 1e6), np.hypot(dx, dy)


class Mask:
    def __init__(s, V): s.V = V
    def _in(s, p, r, which):
        bad = np.zeros(len(p), bool)
        for v in s.V.values():
            near = np.hypot(p[:, 0] - v.x, p[:, 1] - v.y); bad |= near < 1.3 + (r if which == 3 else .5 * r)
            px, d = v.polar(p); m = v.f * r / np.maximum(d, 1)
            for c in v.closed:
                if c[4 if which == 3 else 5]: bad |= (px > c[0] - m) & (px < c[1] + m) & (d > c[2]) & (d < c[3])
        return bad
    def trees(s, p, r): return ~s._in(p, r, 3)
    def small(s, p, r): return ~s._in(p, r, 4)


def items(V): return [i for v in V.values() for i in v.items]


def put(B, S, i, H, normal, IDX, R_, M=None):
    from kit import q_up
    p = np.array([i["p"]], float)
    if M is not None and i["t"].startswith(("fir", "cedar", "aspen", "maple", "willow", "snag_a")) and M["depth"](p)[0] > .03: print("view item in the water, left out:", i["t"], np.round(p[0], 1)); return
    up = np.array([[0, 0, 1.0]]) if i["t"].startswith(("fir", "cedar", "aspen", "snag", "maple", "willow")) else normal(p) * .7 + np.array([[0, 0, .3]])
    y = i["yaw"] if i["yaw"] is not None else (hash((round(i["p"][0], 1), round(i["p"][1], 1))) % 360); up = up / np.linalg.norm(up)
    B.add([i["t"]], p, q_up(up, np.array([float(y)])), i["s"], i.get("tint", .5), i.get("z", -.08), tag=1); S.add(p, R_[IDX[i["t"]]] * i["s"] * (1.0 if i["t"].startswith(("boulder", "giant", "stone", "ledge")) else 1.25))


def trail_spot(M, centre, rad, rng_seed=5):
    """a place on a trail inside the old forest where the trail runs on for 20 m and bends gently: camera point and direction"""
    n = M["trail"].n; st = M["trail"].step; c = np.linspace(-1512, 1512, n); i = np.where(np.abs(c - centre[0]) < rad)[0]; j = np.where(np.abs(c - centre[1]) < rad)[0]
    t = M["trail"].a[np.ix_(i, j)]; a, b = np.nonzero(t < 1.0); P = np.stack([c[i[a]], c[j[b]]], 1); best = None
    old = M["z_oldforest"](P) > .7; dry = M["depth"](P) < .01; P = P[old & dry & (M["stream"](P) < .1)]
    from scipy.spatial import cKDTree
    T = cKDTree(P); R = np.random.default_rng(rng_seed)
    for k in R.permutation(len(P))[:500]:
        o = P[k]; ring = P[[q for q in T.query_ball_point(o, 7) if np.hypot(*(P[q] - o)) > 5]]
        if len(ring) == 0: continue
        for q in ring[R.permutation(len(ring))[:3]]:
            d1 = (q - o) / np.linalg.norm(q - o); r2 = P[[w for w in T.query_ball_point(q, 9) if np.hypot(*(P[w] - q)) > 7]]; r2 = r2[((r2 - q) @ d1) > 0] if len(r2) else r2
            if len(r2) == 0: continue
            d2 = r2.mean(0) - q; d2 /= np.linalg.norm(d2); turn = math.degrees(math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1 @ d2)); side = len([1 for w in T.query_ball_point(o + d1 * 3, 7) if abs((P[w] - o) @ np.array([-d1[1], d1[0]])) > 3.5])
            sc = -abs(turn - 24) - 3 * side - .02 * np.hypot(*(o - centre)); 
            if best is None or sc > best[0]: best = (sc, o, math.degrees(math.atan2(d1[1], d1[0])))
    return best[1], best[2]


def stream_spot(M, H, centre, rad):
    n = M["stream"].n; c = np.linspace(-1512, 1512, n); i = np.where(np.abs(c - centre[0]) < rad)[0]; j = np.where(np.abs(c - centre[1]) < rad)[0]
    s = M["stream"].a[np.ix_(i, j)]; a, b = np.nonzero(s > .55); P = np.stack([c[i[a]], c[j[b]]], 1); P = P[(M["z_oldforest"](P) > .6) & (M["shore"](P) > -1.5)]
    if len(P) == 0: return None
    R = np.random.default_rng(4); best = None
    for k in R.permutation(len(P))[:400]:
        o = P[k]; near = P[np.hypot(*(P - o).T) < 9]; 
        if len(near) < 6: continue
        u, sv, vt = np.linalg.svd(near - near.mean(0)); d = vt[0]
        for sg in (1, -1):
            dd = d * sg; side = np.array([-dd[1], dd[0]])
            for ss in (1, -1):
                cam = o - dd * 9 - side * ss * 2.9; up = H(o[None])[0] - H(cam[None])[0]      # stream runs from the right middle distance away from us
                tr = M["trail"](cam[None])[0]; sc = sv[0] / max(sv[1], .3) - 2 * abs(up + .6) - (M["shore"](cam[None])[0] < 2) * 9 - .004 * np.hypot(*(o - centre)) + (ss > 0) * 1.5 - (tr < 6) * 2
                if best is None or sc > best[0]: best = (sc, cam, math.degrees(math.atan2(dd[1], dd[0])) - ss * 6)
    return best[1], best[2]


def build(H, M, normal):
    V = {}
    # ---- Lake: Style/01, 04
    v = V["Lake"] = View(-165, -260, 1.65, 199, 2, 60, "01"); v.back_off(M, 655, 11.5)
    v.put("fir_old_a", 85, 10.5, .84, yaw=200, room=3.5); v.put("fir_old_b", 1372, 16.5, .66, yaw=80, room=2.5); v.put("fir_old_c", 1462, 25, .60, yaw=10, room=2.5); v.put("fir_edge_a", 1530, 38, .9); v.put("fir_edge_b", -140, 24, 1.0)
    v.put("aspen_a", 1547, 11.8, .80, yaw=20, room=1.2, tint=.4); v.put("aspen_b", 1606, 10.6, .95, yaw=140, room=1.2, tint=.4); v.put("aspen_c", 1690, 13, .9, tint=.4); v.put("aspen_sapling_a", 1640, 8.0, .9, tint=.4)
    v.put("fir_young_a", 1262, 21, .55); v.put("fir_young_b", 1220, 27, .38); v.put("snag_a", 1187, 21, .20, room=.8); v.put("maple_b", 262, 9.2, .72, room=.8); v.put("maple_b", 1490, 9.5, .62, room=.8); v.put("maple_c", 200, 13, .8, room=.8)
    v.put("boulder_a", 495, 4.5, .95, yaw=20, room=1.0); v.put("boulder_b", 625, 7.2, 1.15, yaw=100, room=1.0); v.put("boulder_c", 655, 14.6, 1.0, yaw=50, z=-.12); v.put("boulder_d", 752, 17, .62, z=-.12); v.put("boulder_e", 805, 18.5, .5, z=-.1); v.put("boulder_f", 505, 12.8, .62, z=-.1); v.put("boulder_a", 985, 26, .7, z=-.12)
    v.put("snag_forked", 1225, 12.6, .62, yaw=-108, room=2.0, sink=.05); v.put("driftwood_b", 1150, 12.0, .55, yaw=-120, room=1.0); v.put("branch_a", 660, 6.0, 1.1, yaw=70, room=.3); v.put("branch_d", 770, 5.4, .9, yaw=110, room=.3); v.put("branch_c", 560, 3.2, .7, yaw=95, room=.3)
    v.keep_open(200, 1330, 0, 75, True, False); v.keep_open(330, 1180, 0, 60, False, True); v.keep_open(-400, 2100, 0, 6, True, True)
    v.cover("fern", -300, 440, 1.5, 9); v.cover("grass", 620, 1010, 6, 14); v.cover("bare", 520, 900, 2.5, 6.5, .7); v.cover("reeds", 560, 760, 30, 42); v.cover("reeds", 905, 1000, 20, 26); v.cover("reeds", 420, 560, 14, 18, .5); v.cover("bush", 1010, 1700, 8, 20); v.cover("fern", 1540, 2000, 3, 8)
    # ---- River: Style/03
    v = V["River"] = View(748, 742, 1.7, 230, 0, 89, "03")
    v.put("fir_old_c", 28, 7.0, .36, yaw=0, room=3); v.put("fir_edge_a", -260, 12, .8); v.put("fir_young_a", 100, 11, .7); v.put("maple_b", 330, 7.5, .5); v.put("maple_a", 90, 6.8, .6)
    v.put("boulder_b", 330, 4.0, 1.55, yaw=30, room=1); v.put("boulder_c", 95, 4.8, 1.35, yaw=150, room=1); v.put("driftwood_a", 315, 5.9, .95, yaw=-84, room=1.4, sink=.05)
    v.keep_open(140, 1900, 0, 130, True, False); v.keep_open(430, 1900, 0, 22, False, True); v.keep_open(-200, 1900, 0, 2.4, True, True)
    v.cover("grass_tall", 330, 1900, 2, 26); v.cover("bracken", 180, 860, 3.0, 8.5, .8); v.cover("bush", 100, 460, 6, 16, .8)
    # ---- a trail in the old forest: Style/02 (camera 85 cm above the ground)
    try:
        c, yaw = trail_spot(M, np.array([150., -950.]), 330); v = V["OldForest"] = View(c[0], c[1], .85, yaw - 2, -10, 75, "02")
        v.put("fir_old_b", 395, 3.9, 1.18, yaw=40, room=4); v.put("cedar_old_a", 1150, 13.5, .95, yaw=0, room=3); v.put("cedar_old_b", 1545, 13.0, 1.0, yaw=70, room=3); v.put("fir_old_a", 900, 26, .9); v.put("fir_old_c", 780, 21, .8); v.put("cedar_old_a", 1290, 30, .9)
        v.put("boulder_e", 1530, 5.6, 1.35, yaw=70, room=1.2); v.put("boulder_f", 1100, 10.5, .8); v.put("log_rotten_a", 1290, 2.75, .85, yaw=62, room=1.6, sink=.2); v.put("maple_a", 700, 8.0, .9, room=.8); v.put("maple_c", 1010, 10.5, .7); v.put("maple_b", 1660, 9, .8)
        v.keep_open(620, 1420, 0, 16, True, False); v.keep_open(560, 1380, 0, 6, False, True)
        v.cover("fern", -500, 640, 1.0, 5.5); v.cover("sorrel", 180, 760, 1.2, 3.6); v.cover("grass", 780, 1300, 5, 14, .8); v.cover("fern", 1330, 2000, 5, 12, .8); v.cover("moss", -300, 760, 1.0, 6); v.cover("sorrel", 1430, 1700, 2, 5)
    except Exception as e: print("trail spot failed:", repr(e))
    # ---- a stream in the old forest: Style/05
    r = stream_spot(M, H, np.array([100., -900.]), 560)
    if r:
        c, yaw = r; v = V["Stream"] = View(c[0], c[1], 1.35, yaw, -3, 75, "05")
        v.put("cedar_old_a", 90, 4.6, .92, yaw=30, room=3.2); v.put("fir_old_a", 545, 14.5, .95, room=3); v.put("cedar_old_b", 1545, 6.4, 1.0, yaw=200, room=3); v.put("cedar_old_a", 235, 17, .8); v.put("fir_old_b", 720, 24, .85)
        for px, d, s in ((1000, 11.5, .7), (1090, 13, .95), (1180, 15, .6), (950, 15, .8), (1260, 12.2, .55)): v.put("boulder_" + "abcdef"[int(px) % 6], px, d, s, room=.8, z=-.12)
        v.keep_open(330, 1480, 0, 30, True, False); v.keep_open(330, 1380, 0, 20, False, True)
        v.cover("fern", -400, 420, 1.2, 9); v.cover("fern", 900, 2000, 1.2, 8); v.cover("bare", 430, 900, 2.0, 9, .8); v.cover("sorrel", 100, 620, 2, 7)
    # ---- plain views
    V["AspenSlope"] = View(850, -50, 1.65, 120, -4, 80); V["Meadow"] = View(250, 900, 1.65, 235, 0, 80); V["Camp"] = View(-116, -466, 1.65, 200, 2, 75); V["Ledges"] = View(-650, 650, 1.65, 300, -3, 80)
    for v in V.values(): v.slide_to_land(M)
    V["Meadow"].keep_open(-200, 1900, 0, 16, True, True); v = V["Ledges"]; v.keep_open(420, 1400, 0, 14, True, True)
    v.put("ledge_b", 1180, 17, 1.1, yaw=195, room=4, z=-.9); v.put("ledge_d", 980, 23, 1.2, yaw=170, room=4, z=-1.0); v.put("giant_a", 430, 18, .8, yaw=40, room=3.5, z=-.7); v.put("boulder_d", 720, 10.5, 1.5, room=1.3, z=-.3); v.put("boulder_b", 860, 12.5, .9, room=1, z=-.2); v.put("boulder_e", 1330, 12, 1.2, room=1, z=-.2)
    V["Camp"].keep_open(120, 1480, 0, 55, True, False); V["Camp"].keep_open(120, 1560, 0, 26, False, True)
    V["Meadow"].cover("grass_tall", -900, 2600, 1, 30)
    return V


def write_json(V, H, path):
    d = {k: dict(x=round(float(v.x), 2), y=round(float(v.y), 2), z=round(float(H(np.array([[v.x, v.y]]))[0] + v.eye), 2), eye=v.eye, yaw=round(float(v.yaw) % 360, 2), pitch=v.pitch, hfov=v.hfov, style=v.style) for k, v in V.items()}
    Path(path).write_text(json.dumps(d, indent=1))
