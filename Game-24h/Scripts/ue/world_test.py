"""Landscape and C++ world map against the numpy files, then pictures of the named views. Work/world/ue_test.json, Work/world/ue/<view>.png
args: {"views": ["Lake", ...] or [] for none, "size": [1600, 900]}"""
import unreal, json, sys, os, importlib
import numpy as np
sys.path.insert(0, ROOT + "/Scripts/world")
W = ROOT + "/Source_Assets/world/"


def main():
    import geo, shot
    importlib.reload(geo)
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    les.load_level("/Game/World/L_Reserve"); yield 1.0
    L = [a for a in eas.get_all_level_actors() if isinstance(a, unreal.Landscape)][0]
    h = np.load(W + "height.npy", mmap_mode="r"); m = np.load(W + "maps.npz"); wz = m["water_z"]; dep = m["depth"]
    rng = np.random.default_rng(3); I = rng.integers(5, 4028, (400, 2)); P = [unreal.Vector2D(float(i) * 75 - 151200, float(j) * 75 - 151200) for i, j in I]
    r = unreal.DinoWorldLibrary.trace_ground(L, P); d = np.array([v.x for v in r]) - np.array([h[i, j] * 100 for i, j in I])
    print("landscape - height.npy at 400 samples, cm: max |d| %.2f, mean %.3f, missed %d" % (np.abs(d[d > -1e6]).max(), d[d > -1e6].mean(), (d < -1e6).sum())); st = [int(v.y) for v in r]; print("surface types hit", sorted(set(st)))
    J = rng.integers(2, 2014, (400, 2)); q = unreal.DinoWorldLibrary.query_world_map([unreal.Vector2D(float(i) * 150 - 151200, float(j) * 150 - 151200) for i, j in J], True)
    a = np.array([[float(x) for x in s.split()] for s in q[:400]]); i, j = J.T
    print("C++ height max |d| cm %.2f" % np.abs(a[:, 2] - h[::2, ::2][i, j] * 100).max()); w = ~np.isnan(wz[i, j]) & (dep[i, j] > 0.02); dry = np.isnan(wz[i, j])
    print("C++ water: wet %d/%d agree, dry %d/%d agree, z max |d| %.2f, depth max |d| %.2f" % ((a[w, 3] > -1e5).sum(), w.sum(), (a[dry, 3] < -1e5).sum(), dry.sum(), np.abs(a[w, 3] - wz[i, j][w] * 100).max(), np.abs(a[w, 4] - dep[i, j][w] * 100).max()))
    print("trail max |d| %.1f, shore max |d| %.1f, canopy %.4f" % (np.abs(a[:, 7] - m["trail"][i, j] * 100).max(), np.abs(a[:, 8] - m["shore"][i, j] * 100).max(), np.abs(a[:, 9] - m["canopy"][i, j]).max()))
    for s in q[400:]: print(s)
    vs = ARGS.get("views", list(geo.VIEWS)); size = tuple(ARGS.get("size", (1600, 900)))
    for n in vs:
        x, y, e, yaw, pit, fov = geo.VIEWS[n]; z = float(h[int(round((x + 1512) / .75)), int(round((y + 1512) / .75))])
        yield from shot.take(ROOT + "/Work/world/ue/%s.png" % n, (x * 100, y * 100, (z + e) * 100), rot=(pit, yaw), fov=fov, size=size)
    for n, (p, yaw, pit, fov) in dict(air=((1700, 1500, 900), 222, -17, 70), seam=((1300, -900, 520), 330, -20, 80), peaks=((-1300, -600, 260), 200, 6, 45)).items():
        if ARGS.get("air", True): yield from shot.take(ROOT + "/Work/world/ue/%s.png" % n, tuple(c * 100 for c in p), rot=(pit, yaw), fov=fov, size=size)
