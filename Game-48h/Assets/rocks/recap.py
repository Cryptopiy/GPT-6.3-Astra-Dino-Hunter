"""Makes the snow caps again from the finished stones and logs, without building those.   python Tools/guard.py 1.5 -- python Assets/rocks/recap.py [name part ...]"""
import sys
import numpy as np
import torch
from lib import DEV, ROOT, snow_cap

sys.path.insert(0, str(ROOT / "Tools"))
import dmesh  # noqa: E402

M = ROOT / "Assets/build/rocks/mesh"
WOOD = ("Log", "Snag", "Drift", "Stump", "Branch", "RootPlate")
for f in sorted(M.glob("SM_*_Snow.dmesh")):
    n = f.stem[:-5]
    if len(sys.argv) > 1 and not any(w in n for w in sys.argv[1:]):
        continue
    head, a = dmesh.load(M / f"{n}.dmesh")
    slot = a["mat"] == 0 if "mat" in a else np.ones(len(a["tri"]), bool)
    tri = a["tri"][slot].astype(np.int64)
    P = torch.as_tensor(a["pos"] * np.array([.01, -.01, .01], np.float32), dtype=torch.float32, device=DEV)
    size = np.ptp(a["pos"][np.unique(tri)], axis=0) / 100
    T = torch.as_tensor(tri, device=DEV)
    if n.startswith(tuple("SM_" + w for w in WOOD)):
        r = snow_cap(f, P, T, thick=.05, cell=.016 if size[0] < 5 else .022, seed=7, min_up=.52)
    elif "Boulder" in n:
        k = float(max(size[:2])) / 2
        r = snow_cap(f, P, T, thick=min(.07, .035 + .03 * k), cell=.012 + .006 * k, seed=len(n) + int(n[-1]), min_up=.66)
    else:
        r = snow_cap(f, P, T, thick=.055 if "River" in n else .09, cell=.02 if "River" in n else .03 if size[1] < 5 else .045, seed=len(n) + int(n[-1]), min_up=.62)
    print(n, r, flush=True)
    torch.cuda.empty_cache()
