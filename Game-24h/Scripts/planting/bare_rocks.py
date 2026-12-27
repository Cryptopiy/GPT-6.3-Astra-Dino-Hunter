"""Stones and boulders on gravel bars and in the river carry no moss: moves them to types <name>_bare (forest.dfor, in place, may run again).  python Scripts/planting/bare_rocks.py
Runs after plant_world.py. Meshes: the moss-free Stone_A, Boulder_B, Boulder_C in turn, so that the bars do not show one stone 12 000 times."""
import sys, numpy as np
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path[:0] = [str(R / "Scripts/foliage"), str(R / "Scripts/planting")]
import forestio; from types_ import T as NOM
F = R / "Content/Data/forest.dfor"
def main():
    m = np.load(R / "Source_Assets/world/maps.npz"); g = m["z_gravel"].astype(np.float32); wet = (m["depth"] > .02) & (np.hypot(m["flow_x"], m["flow_y"]) > .08); near = __import__("scipy.ndimage").ndimage.binary_dilation(wet, iterations=3); T = forestio.load(F); by = {}; out = []; n = 0
    for t in T:
        d = {k: v for k, v in t.items() if k not in ("data", "count", "offset")}; a = t["data"].copy(); b = d["name"].removesuffix("_bare")
        if b.startswith(("stone_", "boulder_")): by.setdefault(b, [d if d["name"] == b else None, []]); by[b][0] = by[b][0] or (d if d["name"] == b else None); by[b][1].append((a, d["name"] != b))
        else: out.append((d, a))
    M = {"a": ("Stone_A", "stone_a"), "b": ("Boulder_B", "boulder_b"), "c": ("Boulder_C", "boulder_c")}
    for b, (d, parts) in by.items():
        k = "abc"[(ord(b[-1]) - 97) % 3]; mesh, own = ("Boulder_A", "boulder_a") if k == "a" and b.startswith("boulder") else M[k]; f = NOM[b]["h"] / NOM[own]["h"]
        A = []
        for a, bare in parts:
            a = a.copy()
            if bare: a["s"] /= f
            A.append(a)
        A = np.concatenate(A); i = ((A["p"][:, :2] + 1512) / 1.5).round().astype(int).clip(0, 2016); q = (g[i[:, 0], i[:, 1]] > .3) | near[i[:, 0], i[:, 1]]
        B = A[q].copy(); B["s"] *= f; n += len(B); out.append((d, A[~q])); e = dict(d, name=b + "_bare", meshes={"leaf": f"/Game/Ground/Meshes/SM_{mesh}", "snow": f"/Game/Ground/Meshes/SM_{mesh}_Snow"}); out.append((e, B))
    forestio.save(F, [dict(d, P=a["p"], quat=a["q"][:, [3, 0, 1, 2]] / 32767., scale=a["s"], tint=a["c"]) for d, a in out]); print("bare rocks", n, "types", len(out))
if __name__ == "__main__": main()
