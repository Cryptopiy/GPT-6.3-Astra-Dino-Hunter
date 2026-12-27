"""Reapply the camp position and edited viewpoints without resculpting the reserve."""
import json
from pathlib import Path
import numpy as np
from layout import PLACES, VIEWS

data = Path(__file__).resolve().parents[2] / "DinoHunter/Content/WorldData"


def height(meta, heights, x, y):
    step = meta["height_step_cm"]
    i = (meta["height_res"] - 1) / 2 + x * 100 / step
    j = (meta["height_res"] - 1) / 2 + y * 100 / step
    u, v = i - int(i), j - int(j)
    a, b, c, d = heights[int(j):int(j)+2, int(i):int(i)+2].astype(float).flatten()
    h = a + (b-a)*u + (d-b)*v if u > v else a + (d-c)*u + (c-a)*v
    return h * meta["height_scale_cm"] + meta["height_offset_cm"]


def apply():
    path = data / "world.json"
    meta = json.loads(path.read_text())
    n, m = meta["height_res"], meta["mask_res"]
    heights = np.memmap(data / "height.r16", dtype="<u2", mode="r", shape=(n, n))
    for name in ("Camp", "AspenSlope", "River"):
        x, y, e, pitch, yaw, fov = VIEWS[name]
        z = height(meta, heights, x, y) + 100 * e
        view = next(v for v in meta["views"] if v["name"] == name)
        view.update(pos=[x*100, y*100, round(z, 1)], rot=[pitch, yaw, 0], fov=fov)
        print(view)
    fx, fy = PLACES["Camp"]
    meta["places"]["Camp"] = [round(100*fx, 1), round(100*fy, 1)]
    grid = (np.arange(m, dtype="f4") - m//2) * (meta["mask_step_cm"] / 100)
    t = np.clip((40 - np.hypot(grid[None, :] - fx, grid[:, None] - fy)) / 28, 0, 1)
    np.rint(t*t*(3 - 2*t)*255).astype("u1").tofile(data / "habitat_Camp.r8")
    path.write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    apply()
