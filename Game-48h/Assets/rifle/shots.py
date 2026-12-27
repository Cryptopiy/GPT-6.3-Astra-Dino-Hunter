"""Places the parts of the rifle for Tools/ue.py game -Shots: python Assets/rifle/shots.py <set> [out.json]
import: spawn_rifle(pos, (pitch, yaw, roll), lift=0..60, slide=0..10, trigger=0, safety=0, rounds=4) -> list for "spawn"
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "Tools")]
from camfit import rot, rotator

DOC = json.loads((HERE / "rifle_parts.json").read_text())


def axis_rot(ax, deg):
    """Row-vector matrix of FQuat(ax, deg) in Unreal axes."""
    a = np.radians(deg)
    x, y, z = np.array(ax, float) / np.linalg.norm(ax)
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return (np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K).T


def spawn_rifle(pos=(0, 0, 0), r=(0, 0, 0), lift=0.0, slide=0.0, trigger=0.0, safety=0.0, rounds=0, floor=0.0, skip=(), extra=()):
    M0, pos = rot(*r), np.array(pos, float)
    P = DOC["parts"]
    out = []

    def put(mesh, piv, M=np.eye(3), scale=None):
        W = M @ M0
        p = np.array(piv, float) @ M0 + pos
        out.append(dict(mesh=mesh, pos=[round(float(v), 4) for v in p], rot=[round(float(v), 4) for v in rotator(W)]))
    for n, d in P.items():
        if n in ("cartridge", "case_fired", "bullet") or n in skip:
            continue
        piv, M = np.array(d["pivot"], float), np.eye(3)
        if n == "bolt":
            M = axis_rot((1, 0, 0), lift)
        if n in ("bolt", "shroud", "cocking_piece", "safety"):
            piv = piv - [slide, 0, 0]
        if n == "trigger":
            M = axis_rot((0, 1, 0), trigger)
        if n == "safety":
            M = axis_rot((0, 1, 0), safety)
        if n == "floorplate":
            M = axis_rot(d["motion"]["axis"], floor)
        if n == "follower":
            piv = piv - [0, 0, d["motion"]["by_rounds"][rounds]]
        put(d["mesh"], piv, M)
    for q in DOC["magazine_rounds"][:rounds]:
        put(P["cartridge"]["mesh"], q)
    for n, piv, e in extra:
        put(P[n]["mesh"], piv, rot(*e))
    return out


def cam(c, pos=(0, 0, 0), r=(0, 0, 0)):
    """Camera given in rifle space (camfit) -> world."""
    M0 = rot(*r)
    p = np.array(c[:3]) @ M0 + np.array(pos)
    return dict(pos=[float(v) for v in p.round(3)], rot=[float(v) for v in rotator(rot(*c[3:6]) @ M0)], fov=float(c[6]))


C08 = [-39.19, 78.59, 29.5, -17.09, -56.05, 6.3, 50.42]
C09 = [-34.64, 59.52, 27.71, -18.16, -53.4, 3.56, 37.61]
C01 = [-30.17, -27.44, 17.41, -0.95, 10.99, 4.69, 68.72]


def look(name, at, d, dist, fov, pos, **kw):
    d = np.array(d, float) / np.linalg.norm(d)
    a = np.array(at, float) + pos
    return dict(name=name, pos=[float(v) for v in a - d * dist], look=[float(v) for v in a], fov=fov, **kw)


def studio():
    O = np.array([0, 0, 120.0])
    s = [look("right", (29, 0, 1), (0, -1, 0.0), 900, 7.4, O), look("left", (29, 0, 1), (0, 1, 0), 900, 7.4, O), look("top", (29, 0, 1), (0.0, -0.02, -1), 900, 7.4, O),
         look("action", (11, 0, 5), (0.28, -0.85, -0.45), 45, 42, O), look("receiver", (10, 0, 5), (0.2, -0.95, -0.25), 32, 40, O), look("scope", (17, 0, 10), (0.62, -0.7, -0.33), 42, 45, O),
         look("grip", (-1, 0, 0), (0.25, -0.95, -0.15), 34, 40, O), look("fore", (40, 0, 3), (-0.3, -0.9, -0.3), 34, 45, O), look("below", (13, 0, 0), (0.1, -0.6, 0.8), 40, 45, O),
         look("butt", (-17, 0, -2), (0.5, -0.85, -0.25), 45, 45, O), look("muzzle", (79, 0, 6), (-0.55, -0.8, -0.25), 22, 40, O),
         dict(name="s08", **cam(C08, O)), dict(name="s09", **cam(C09, O)), dict(name="s01", **cam(C01, O))]
    return dict(out="_scratch/rifle_model/studio", studio=True, sky=1.0, key=2.2, defaults=dict(warm=50), spawn=spawn_rifle(O), shots=s)


def opened():
    O = np.array([0, 0, 120.0])
    a = spawn_rifle(O, lift=60, slide=10, rounds=4)
    b = spawn_rifle(O, lift=60, slide=10, rounds=0, floor=60)
    ammo = [dict(mesh=DOC["parts"][n]["mesh"], pos=[x, y, 200.68], rot=[0, 0, 0]) for n, x, y in (("cartridge", 0, 0), ("cartridge", 0, 1.8), ("case_fired", 0, 3.7), ("bullet", 0, 5.4))]
    ammo += [dict(mesh=DOC["parts"][n]["mesh"], pos=[11, y, 200.0], rot=[90, 0, 0]) for n, y in (("cartridge", 0.4), ("case_fired", 3.2))]
    A = np.array([4, 2.5, 201.0])
    s = [look("open", (12, 0, 5), (0.35, -0.75, -0.62), 42, 45, O, spawn=a), look("open_top", (16, 0, 5), (0.12, -0.5, -0.9), 26, 45, O, spawn=a), look("open_rear", (8, 0, 6), (0.9, -0.42, -0.35), 36, 45, O, spawn=a),
         look("empty", (12, 0, 3), (0.1, -0.72, 0.65), 48, 45, O, spawn=b), look("ammo", (0, 0, 0), (0.35, -0.6, -0.55), 20, 45, A, spawn=ammo),
         look("lens_front", (30, 0, 10), (-0.9, -0.42, -0.15), 24, 40, O, spawn=a)]
    return dict(out="_scratch/rifle_model/studio", studio=True, sky=1.0, key=2.2, defaults=dict(warm=50), shots=s)


CAMP = "/Game/Camp/SM_"


def lying(C, pitch, yaw=0.0, top=76.3, at=(0.0, 0.0), sink=0.0):
    """Orientation and place of the rifle so that camera C (rifle space) stands level in the world with the given pitch. Returns pos, rot."""
    import dmesh
    M0 = rot(*C[3:6]).T @ rot(pitch, yaw, 0)
    P = np.concatenate([dmesh.load(HERE.parents[1] / f"Assets/build/rifle/SM_{n}.dmesh")[1]["pos"][::7] for n in ("Stock", "BottomMetal")])
    z = (P @ M0)[:, 2].min()
    c = np.array([10.0, 0, 2]) @ M0
    return np.array([at[0] - c[0], at[1] - c[1], top - z - sink]), rotator(M0)


def table08(base=(0, 0, 0), pitch08=-23.0, pitch09=-22.0, studio=True, **env):
    b = np.array(base, float)
    out = []
    for name, C, p in (("t08", C08, pitch08), ("t09", C09, pitch09)):
        pos, r = lying(C, p)
        pos = pos + b
        X = rot(*r)[0]
        yaw = float(np.degrees(np.arctan2(X[1], X[0])))
        d, n = np.array([X[0], X[1], 0]), np.array([-X[1], X[0], 0])
        d, n = d / np.linalg.norm(d[:2]), n / np.linalg.norm(n[:2])
        at = lambda u, v, z: [float(q) for q in pos + d * u + n * v + [0, 0, 0]][:2] + [float(b[2] + z)]
        sp = spawn_rifle(pos, r) + [dict(mesh=CAMP + "Table", pos=at(18, -2, 0), rot=[0, yaw - 8, 0]), dict(mesh=CAMP + "Jacket", pos=at(16, 2, 75.9), rot=[0, yaw + 60, 0]),
                                    dict(mesh=CAMP + "Mug", pos=at(-2, -30, 76.2), rot=[0, yaw + 200, 0])]
        out.append(dict(name=name, spawn=sp, **cam(C, pos, r), **env))
    return dict(out="_scratch/rifle_model/studio", studio=studio, sky=0.6, key=6.0, defaults=dict(warm=60), shots=out)


def outdoor():
    """Morning sun, blue sky, rain, snow without the world of the game: engine atmosphere on an empty map."""
    sun = lambda p, y: [dict(**{"class": "/Script/Engine.SkyAtmosphere"}, pos=[0, 0, 0]), dict(**{"class": "/Script/Engine.DirectionalLight"}, pos=[0, 0, 500], rot=[p, y, 0]),
                        dict(**{"class": "/Script/Engine.SkyLight"}, pos=[0, 0, 300])]
    t = table08()["shots"]
    out = []
    for q, name, w, se in ((t[0], "sun08", "Clear", "Summer"), (t[1], "sun09", "Clear", "Summer"), (t[1], "rain09", "Rain", "Summer"), (t[1], "snow09", "Snow", "Winter")):
        out.append(dict(q, name=name, weather=w, season=se, spawn=q["spawn"] + sun(-24, 115)))
    O = np.array([0, 0, 160.0])
    a = spawn_rifle(O)
    out += [look("sun_receiver", (10, 0, 5), (0.2, -0.95, -0.25), 32, 40, O, spawn=a + sun(-24, 60)), look("rain_receiver", (10, 0, 6), (0.3, -0.85, -0.5), 26, 40, O, weather="Rain", spawn=a + sun(-35, 60)),
            look("snow_receiver", (10, 0, 6), (0.3, -0.85, -0.5), 30, 40, O, weather="Snow", season="Winter", spawn=a + sun(-35, 60)),
            dict(name="sun01", spawn=a + sun(-14, 150), **cam(C01, O)), dict(name="snow01", weather="Snow", season="Winter", spawn=a + sun(-30, 150), **cam(C01, O))]
    return dict(out="_scratch/rifle_model/out", defaults=dict(warm=70, hour=8, weather="Clear", season="Summer"), shots=out)


def everything():
    a, b, c = studio(), opened(), table08()
    for s in a["shots"]:
        s["spawn"] = a["spawn"]
    a.pop("spawn")
    a["shots"] += b["shots"] + c["shots"]
    return a


if __name__ == "__main__":
    d = globals()[sys.argv[1]]()
    f = sys.argv[2] if len(sys.argv) > 2 else f"_scratch/rifle_model/{sys.argv[1]}.json"
    Path(f).write_text(json.dumps(d))
    print(f, len(d["shots"]))
