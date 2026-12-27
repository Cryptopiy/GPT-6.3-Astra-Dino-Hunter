"""Writes the input of unreal.DinoFoliageLibrary.build_tree (Docs/FOLIAGE_TECH.md) from the generated trees:
    python Scripts/trees/tojson.py <names...|all>   -> Source_Assets/trees/<name>/tree.json"""
import json, os, sys; os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np
from scipy.spatial.transform import Rotation
sys.path.insert(0, os.path.dirname(__file__)); from grow import ROOT; import species, dmesh


def convert(name, variants=None, mats=None, part_opts=None):
    d = f"{ROOT}/Source_Assets/trees/{name}"; z = np.load(d + "/tree.npz"); files = [str(p) for p in z["parts"]]; X = z["xform"].astype(np.float64); pi = z["part"]; inst = []
    if len(pi):
        s = np.linalg.norm(X[:, :, 0], axis=1); q = Rotation.from_matrix(X[:, :, :3] / s[:, None, None]).as_quat()
        A = np.column_stack([pi, X[:, :, 3], q[:, 3], q[:, :3], s]); inst = [[int(a[0])] + [round(float(v), 5) for v in a[1:]] for a in A]
    nm = [os.path.splitext(os.path.basename(f))[0] for f in files]; extra = sorted({b for v in (variants or {}).values() for b in v.get("replace", {}).values()} - set(nm))
    pm = lambda n: (lambda m: list(m) if isinstance(m, tuple) else [m])(species.PARTS[n][1]); parts = [{"name": n, "slots": pm(n), "file": f"Source_Assets/trees/parts/{n}.dmesh", "options": (part_opts or {}).get(n, {})} for n in nm + extra]
    # only parts that this tree has may be dropped or replaced
    var = {k: {"drop": [p for p in v.get("drop", []) if p in nm], "replace": {a: b for a, b in v.get("replace", {}).items() if a in nm}, **({"trunk": v["trunk"]} if "trunk" in v else {})} for k, v in (variants or {}).items()}
    for v in var.values():
        for k in ("drop", "replace"):
            if not v[k]: v.pop(k)
    m = dmesh.load(d + "/trunk.dmesh"); H = float(m["P"][:, 2].max()); reach = float(np.percentile(np.hypot(*X[:, :2, 3].T), 97)) + .5 if len(pi) > 3 else 1.; slots = sorted(set(m["materials"]) | {s for n in nm + extra for s in pm(n)})
    if len(pi): H = max(H, float(X[:, 2, 3].max()) + .3)
    json.dump({"meta": {"height": round(H, 2), "reach": round(reach, 2), "slots": slots}, "name": name, "trunk": {"file": "trunk.dmesh"}, "parts": parts, "instances": inst, "part_folder": "/Game/Trees/Parts", "variants": var}, open(d + "/tree.json", "w"))
    return len(inst)


VAR = {"Snow": {"Snow": {"replace": {a: a + "_Snow" for a in species.SNOWY}}}, "Aspen": {"Thin": {"replace": {a: a + "_Thin" for a in species.ASP}}, "Bare": {"replace": {a: a + "_Bare" for a in species.ASP}}}}
if __name__ == "__main__":
    for n in (list(species.TREES) + list(species.ASPENS) + list(species.STUMPS) + list(species.FAR) if sys.argv[1:] == ["all"] else sys.argv[1:]):
        if os.path.exists(f"{ROOT}/Source_Assets/trees/{n}/tree.npz"): print(n, convert(n, VAR["Aspen"] if n.startswith("Aspen") else VAR["Snow"] if n.startswith(("Fir", "Cedar")) else None))
