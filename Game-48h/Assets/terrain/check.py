"""Cheap checks of Content/WorldData (numpy only): sizes, water rules, walkable places, fords."""
import json
from pathlib import Path

import numpy as np

D = Path(__file__).resolve().parents[2] / "DinoHunter/Content/WorldData"
j = json.loads((D / "world.json").read_text())
n, m = j["height_res"], j["mask_res"]
z = lambda r: (r.astype(np.float32) * j["height_scale_cm"] + j["height_offset_cm"]) / 100
h = z(np.fromfile(D / "height.r16", np.uint16).reshape(n, n)); wr = np.fromfile(D / "water.r16", np.uint16).reshape(m, m)
H = h[::2, ::2]; w = np.where(wr > 0, z(wr), np.nan)
r8 = lambda f: np.fromfile(D / f, np.uint8).reshape(m, m)
sur, can, un, tr = (r8(f) for f in ("surface.r8", "canopy.r8", "under.r8", "trail.r8"))
fl = np.fromfile(D / "flow.rg8s", np.int8).reshape(m, m, 2)
wet = np.nan_to_num(w - H, nan=-1) > 0.04
print("heights", h.min(), h.max(), " water area ha", wet.sum() * 4 / 1e4, " with a level but dry (skirt) ha", ((wr > 0) & ~wet).sum() * 4 / 1e4)
# every wet cell must be surrounded by cells that carry a level, otherwise the shoreline breaks
p = np.pad(wr > 0, 1, constant_values=True)
hole = wet & ~(p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:])
print("wet cells next to cells without a level:", int(hole.sum()))
gx, gy = np.gradient(H, 2.0)[::-1]
sl = np.hypot(gx, gy)
print("surface shares", {k: round(float((sur == k).mean()) * 100, 1) for k in range(7)})
X = np.arange(m) * 2 - 2032
for k in ("Lake", "River", "OldForest", "AspenSlope", "Meadow", "Camp"):
    b = r8(f"habitat_{k}.r8") > 128
    print(f"{k:11s} area {b.sum() * 4 / 1e4:7.1f} ha, slope median {np.median(sl[b]):.2f} 95% {np.percentile(sl[b], 95):.2f}, canopy {can[b].mean() / 255:.2f}, place {j['places'][k]}")
print("slope over 1.0 (45 deg): %.2f %% of the land" % ((sl > 1)[~wet].mean() * 100), " max flow cm/s", np.abs(fl.astype(int)).max() * 300 / 127)
print("trail cells", int((tr > 128).sum()), " mean slope on trails %.2f" % sl[tr > 128].mean())
for v in j["views"]:
    x, y = v["pos"][0] / 100, v["pos"][1] / 100
    i, q = int(round(x + 2032)), int(round(y + 2032))
    print(f"{v['name']:11s} {x:8.1f} {y:8.1f} eye {v['pos'][2] / 100 - h[q, i]:.2f} above ground, wet {bool(wet[q // 2, i // 2])}, canopy {can[q // 2, i // 2] / 255:.2f}, yaw {v['rot'][1]:.0f} fov {v['fov']}")
