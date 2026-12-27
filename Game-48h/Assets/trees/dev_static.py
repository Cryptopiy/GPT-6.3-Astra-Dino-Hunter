"""Development helper: shows a tree without the tree importer, as separate static meshes placed by -Shots. Writes a small import manifest
(/Game/Dev/trees) and shot files into _scratch/trees.   python Assets/trees/dev_static.py fir_a"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
import dmesh  # noqa: E402

G, D = "/Game/Foliage/Trees", "/Game/Dev/trees"
MATS = {"bark": f"{G}/MI_Bark_Fir", "needles": f"{G}/MI_Needles_Fir", "snow": f"{G}/M_TreeSnow"}


def rotator(q):
    x, y, z, w = map(float, q)
    s = z * x - w * y
    yaw = math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))
    if s < -0.4999995:
        return [-90, yaw, math.degrees(-math.radians(yaw) - 2 * math.atan2(x, w))]
    if s > 0.4999995:
        return [90, yaw, math.degrees(math.radians(yaw) - 2 * math.atan2(x, w))]
    return [math.degrees(math.asin(2 * s)), yaw, math.degrees(math.atan2(-2 * (w * x + y * z), 1 - 2 * (x * x + y * y)))]


def spawns(tree, origin=(0, 0, 0)):
    head, a = dmesh.load(ROOT / f"Assets/build/trees/{tree}.dmesh")
    out = [{"mesh": f"{D}/SM_{tree}_base", "pos": list(origin)}]
    for p, xf in zip(a["node_part"], a["node_xf"]):
        out.append({"mesh": f"{D}/SM_{head['parts'][p]}", "pos": [round(float(v) + o, 2) for v, o in zip(xf[:3], origin)], "rot": [round(v, 3) for v in rotator(xf[3:7])], "scale": round(float(xf[7]), 3)})
    return out


if __name__ == "__main__":
    trees = sys.argv[1:] or ["fir_a"]
    sys.path.insert(0, str(Path(__file__).parent))
    import fir
    nan = {"ShapePreservation": "Voxelize"}
    a = [dict(type="mesh", src=f"Assets/build/trees/{n}.dmesh", path=f"{D}/SM_{n}", materials=MATS, nanite=nan) for n in fir.PARTS]
    a += [dict(type="mesh", src=f"Assets/build/trees/{n}_snow.dmesh", path=f"{D}/SM_{n}_snow", materials=MATS, nanite=nan) for n in fir.PARTS if n not in fir.BARE]
    a += [dict(type="mesh", src=f"Assets/build/trees/{n}.dmesh", path=f"{D}/SM_{n}_base", materials=MATS, nanite=nan) for n in trees]
    (ROOT / "_scratch/trees/dev_import.json").write_text(json.dumps({"assets": a}, indent=1))
