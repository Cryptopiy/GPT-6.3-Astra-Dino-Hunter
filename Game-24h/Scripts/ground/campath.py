"""Many still views in one game run: a -Camera=Free path that rests at every view; use with -ShotEvery=<hold> -Seconds=<n * hold> (Scripts/ground/look.sh).
views: [x m, y m, eye height cm above ground, pitch, yaw, fov]"""
import json, numpy as np
from pathlib import Path
R = Path(__file__).resolve().parents[2]
_h = np.load(R / "Source_Assets/world/height.npy", mmap_mode="r")
def ground(x, y): return float(_h[int(round((x + 1512) / .75)), int(round((y + 1512) / .75))])
PLACES = {k: v for k, v in json.load(open(R / "Content/Data/places.json"))["spots"].items()}
def place(n, eye=165): x, y, w, p, f = PLACES[n]; return [x, y, eye, p, w, f]
def write(path, views, hold=2.5):
    """the picture of view i is taken at i * hold, after resting there almost the whole time (Nanite needs 1-2 s after a jump, or plants are coarse blocks)"""
    K = []
    for i, (x, y, z, p, w, f) in enumerate(views):
        for t in ((0,) if i == 0 else ((i - 1) * hold + .2, (i - 1) * hold + .3)) + (i * hold + .05, i * hold + .1): K.append({"t": round(t, 3), "pos": [x * 100, y * 100, ground(x, y) * 100 + z], "rot": [p, w, 0], "fov": f})
    json.dump({"handheld": 0, "fstop": 0, "keys": K}, open(path, "w"), indent=0)
