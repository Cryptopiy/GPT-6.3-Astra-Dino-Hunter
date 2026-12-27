"""Stage 2: rig.json from the species table (Docs/DINO_RIG.md).   python Scripts/dinokit/rig.py triceratops"""
import sys, os, json, importlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "species"), os.path.join(ROOT, "Tools")]


def make(sp):
    r = sp.RIG; P = sp.P3; B = []
    def add(n, par, p): B.append({"name": n, "parent": -1 if par is None else next(i for i, b in enumerate(B) if b["name"] == par), "pos": [round(float(v), 5) for v in p], "quat": [1, 0, 0, 0]})
    add("root", None, (0, 0, 0)); prev = "root"
    for n, a, b in r["spine"]: add(n, prev, P(a, b, 0)); prev = n
    add("jaw", "head", P(*r["jaw"]))
    for s, q in (("_l", 1), ("_r", -1)):
        e = np.array(sp.EYE) * [1, q, 1]; add("eye" + s, "head", e)
    for s, q in (("_l", 1), ("_r", -1)):
        e = np.array(sp.EYE) * [1, q, 1]; add("lid" + s, "head", e)
    nk = [n for n, *_ in r["spine"] if n.startswith("neck")]; sn = [n for n, *_ in r["spine"] if n.startswith("spine")]
    add("throat", nk[len(nk) // 2], P(*r["throat"]))
    for s, q in (("_l", 1), ("_r", -1)):
        prev = sn[-1]
        for n, a, b, y in r["fore"]: add(n + s, prev, P(a, b, y * q)); prev = n + s
        for n, par, a, b, y in r.get("fingers", []): add(n + s, par + s, P(a, b, y * q))
    add("belly", sn[1], P(*r["belly"]))
    prev = "hips"
    for i, (a, b) in enumerate(r["tail"]): add(f"tail_{i+1:02d}", prev, P(a, b, 0)); prev = f"tail_{i+1:02d}"
    for s, q in (("_l", 1), ("_r", -1)):
        prev = "hips"
        for n, a, b, y in r["hind"]: add(n + s, prev, P(a, b, y * q)); prev = n + s
        for n, par, a, b, y in r.get("hind_extra", []): add(n + s, par + s, P(a, b, y * q))
    m = {k: [round(float(v), 4) for v in P(*c)] for k, (_, *c) in r["markers"].items()}
    ax = np.array(getattr(sp, "EYE_AXIS", [0, 1, 0]), float); lids = {}
    for sd, q in (("_l", 1), ("_r", -1)):                            # closing turns the lid about the horizontal axis across the line of sight
        a = ax * [1, q, 1]; k = np.cross([0, 0, 1.0], a); k /= np.linalg.norm(k); lids["lid" + sd] = {"axis": [round(float(v), 4) for v in k], "close_deg": getattr(sp, "LID_CLOSE", 50), "eye_axis": [round(float(v), 4) for v in a]}
    return {"lids": lids, "species": sp.NAME, "mass_kg": r["mass_kg"], "bones": B, "markers": m, "marker_bones": {k: v[0] for k, v in r["markers"].items()}}


if __name__ == "__main__":
    sp = importlib.import_module(sys.argv[1]); R = make(sp)
    out = os.path.join(ROOT, "Source_Assets", "dinos", sp.FOLDER, "rig.json"); os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(R, open(out, "w"), indent=1); print(len(R["bones"]), "bones ->", out)
