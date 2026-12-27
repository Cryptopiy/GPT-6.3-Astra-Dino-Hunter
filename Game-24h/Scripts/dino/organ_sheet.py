"""Pictures of the organs inside the skin, side / top / front:  python Scripts/dino/organ_sheet.py [species ...] -> Work/body/organs_<sp>.png"""
import json, sys, struct
from pathlib import Path
import numpy as np, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
ROOT = Path(__file__).resolve().parents[2]
COL = dict(Heart="red", Lung="deepskyblue", Liver="brown", Gut="olive", Bone="0.55", Leg="0.35", Spine="magenta", Brain="purple", Artery="orangered")
def load(sp):
    f = open(ROOT / f"Content/Data/dinos/{sp}_hit.bin", "rb"); assert f.read(8) == b"DHIT0001"; nb, nv, nt, _ = struct.unpack("<iiii", f.read(16))
    for _ in range(nb): p, n = struct.unpack("<ii", f.read(8)); f.read(n + 12)
    P = np.frombuffer(f.read(nv * 12), "<f4").reshape(-1, 3) / 100; T = np.frombuffer(f.read(nt * 12), "<u4").reshape(-1, 3); return P * [1, -1, 1], T
def outline(o):
    t = np.linspace(0, 2 * np.pi, 40); u = np.linspace(0, np.pi, 14); S = np.stack([np.outer(np.sin(u), np.cos(t)), np.outer(np.sin(u), np.sin(t)), np.outer(np.cos(u), np.ones(40))], -1).reshape(-1, 3)
    if o["shape"] == "capsule": a, b = np.array(o["a"]), np.array(o["b"]); return np.concatenate([a + S * o["r"], b + S * o["r"]])
    X = S * o["axes"]
    if "rot" in o:
        w, x, y, z = o["rot"]; R = np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]]); X = X @ R.T
    return X + o["center"]
def sheet(sp):
    from scipy.spatial import ConvexHull
    P, T = load(sp); O = json.load(open(ROOT / f"Content/Data/dinos/{sp}_organs.json"))["organs"]
    fig, ax = plt.subplots(1, 3, figsize=(24, 9), gridspec_kw=dict(width_ratios=[2.2, 2.2, 1]))
    for a, (i, j), t in zip(ax, ((0, 2), (0, 1), (1, 2)), ("side", "top", "front")):
        a.triplot(P[:, i], P[:, j], T, lw=.15, color="0.75")
        for o in sorted(O, key=lambda o: o["organ"] in ("Heart", "Brain", "Spine", "Artery")):
            X = outline(o)[:, (i, j)]; h = ConvexHull(X); X = X[h.vertices]
            a.fill(X[:, 0], X[:, 1], color=COL.get(o["organ"], "k"), alpha=.12 if o["shape"] == "ribs" else .45, lw=.5)
        a.set_aspect("equal"); a.set_title(f"{sp} {t}")
    plt.tight_layout(); (ROOT / "Work/body").mkdir(exist_ok=True); plt.savefig(ROOT / f"Work/body/organs_{sp}.png", dpi=60); plt.close()
for s in sys.argv[1:] or ["triceratops", "trex", "gallimimus", "deinonychus", "ankylosaurus", "parasaurolophus", "pachycephalosaurus"]: sheet(s)
