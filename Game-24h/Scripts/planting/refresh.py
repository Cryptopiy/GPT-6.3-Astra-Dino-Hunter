"""New meshes landed: writes forest.dfor / forest_far.dfor again from the stored scatter files with the present meshes (seconds, nothing is planted anew).
    python Scripts/planting/refresh.py [--scat DIR] [--data DIR]"""
import argparse, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent)); import output
from types_ import NAMES
R = Path(__file__).resolve().parents[2]; ap = argparse.ArgumentParser(); ap.add_argument("--scat", default=str(R / "Source_Assets/world/scatter")); ap.add_argument("--data", default=str(R / "Content/Data")); A = ap.parse_args()
DT = np.dtype([("t", "i2"), ("p", "f4", 3), ("q", "f4", 4), ("s", "f4"), ("tint", "f4")]); rows = []
for c in ("tree", "small", "shrub", "log", "rock"):
    z = np.load(Path(A.scat) / f"{c}.npz"); w = np.zeros(len(z["type"]), DT); w["t"] = z["type"]; w["p"] = z["pos"]; w["q"] = z["quat"]; w["s"] = z["scale"]; w["tint"] = z["tint"]; rows.append(w)
rules = output.rules(A); output.dfor(Path(A.data) / "forest.dfor", np.concatenate(rows), NAMES, rules, print)
f = Path(A.scat) / "far.npy"
if f.exists(): output.dfor(Path(A.data) / "forest_far.dfor", np.load(f), NAMES, rules, print)
