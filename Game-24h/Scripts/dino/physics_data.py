"""Ragdoll bodies from the skeleton and the skin, used when the sculptor gave no physics.json:  python Scripts/dino/physics_data.py <folder with rig.json, body.dmesh> -> <folder>/physics_auto.json
Format of DinoEditorLibrary.CreatePhysicsAsset (Docs/IMPORT.md), metres, model space."""
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "Tools")); import dmesh
LIMIT = {"spine": (14, 12, 8), "neck": (28, 28, 18), "head": (35, 40, 25), "jaw": (2, 24, 2), "tail": (24, 20, 10), "thigh": (28, 55, 18), "shin": (6, 62, 6), "foot": (8, 55, 8), "toes": (8, 45, 8), "upperarm": (35, 55, 25), "lowerarm": (6, 60, 10), "hand": (12, 50, 10)}


def make(folder):
    f = Path(folder); rig = json.load(open(f / "rig.json")); m = dmesh.load(str(f / "body.dmesh")); B = {b["name"]: np.array(b["pos"], float) for b in rig["bones"]}; par = {b["name"]: (rig["bones"][b["parent"]]["name"] if b["parent"] >= 0 else None) for b in rig["bones"]}
    names = [b["name"] for b in m["bones"]]; dom = m["BI"][np.arange(len(m["P"])), m["BW"].argmax(1)]; P = m["P"]
    segs = [("hips", "tail_01", "spine_01"), ("spine_02", "spine_01", "spine_03"), ("spine_04", "spine_03", "neck_01")]; necks = sorted(n for n in B if n.startswith("neck_")); tails = sorted(n for n in B if n.startswith("tail_"))
    segs += [(a, a, b) for a, b in zip(necks, necks[1:] + ["head"])][::1 if len(necks) < 5 else 2] + [("head", "head", "@snout"), ("jaw", "jaw", "@mouth")] + [(a, a, b) for a, b in zip(tails[::2], tails[2::2] + ["@tail_tip"])]
    for s in "lr":
        segs += [(f"thigh_{s}", f"thigh_{s}", f"shin_{s}"), (f"shin_{s}", f"shin_{s}", f"foot_{s}"), (f"foot_{s}", f"foot_{s}", f"toes_{s}"), (f"toes_{s}", f"toes_{s}", f"@toetip_{s}"), (f"upperarm_{s}", f"upperarm_{s}", f"lowerarm_{s}"), (f"lowerarm_{s}", f"lowerarm_{s}", f"hand_{s}"), (f"hand_{s}", f"hand_{s}", f"@fingertip_{s}")]
    pt = lambda n: np.array(rig["markers"][n[1:]], float) if n[0] == "@" else B[n]
    used = {s[0] for s in segs}; owner = {}
    for n in names:
        q = n
        while q and q not in used: q = par[q]
        owner[n] = q or "hips"
    own = np.array([owner[n] for n in names])[dom]; bodies, vol = [], []
    for n, a, b in segs:
        a, b = pt(a), pt(b); q = P[own == n]; d = b - a; L = np.linalg.norm(d); d = d / max(L, 1e-6)
        if len(q) > 20: c = q - a; t = c @ d; r = np.linalg.norm(c - t[:, None] * d, axis=1); k = (t > .1 * L) & (t < .9 * L); r = float(np.percentile(r[k] if k.sum() > 10 else r, 55))
        else: r = .2 * L
        r = max(.02 * B["hips"][2], min(r, 1.0 * L + .05)); r = min(r, .34 * B["hips"][2]); 
        e0, e1 = (a + d * min(r, L * .45), b - d * min(r, L * .45)) if n not in ("spine_02", "spine_04", "hips") else (a, b)
        if n[:4] in ("spin", "hips") and len(q) > 20: off = np.array([0, 0, np.median(q[:, 2]) - (a[2] + b[2]) / 2]); e0 = e0 + off; e1 = e1 + off
        bodies.append(dict(bone=n, type="capsule", space="model", **{"from": [round(float(x), 4) for x in e0], "to": [round(float(x), 4) for x in e1]}, radius=round(r, 4), linear_damping=.15, angular_damping=1.2)); vol.append(np.pi * r * r * (L + r))
    M = float(rig["mass_kg"]); vol = np.array(vol) / np.sum(vol)
    for b, v in zip(bodies, vol): b["mass"] = round(float(v * M), 3)
    cons = []
    for n, _, _ in segs:
        p = par[n]
        while p and p not in used: p = par[p]
        if not p: continue
        l = next((v for k, v in LIMIT.items() if n.startswith(k)), (15, 15, 10)); cons.append(dict(child=n, parent=p, swing1=l[0], swing2=l[1], twist=l[2], soft=True, stiffness=60, damping=12))
    json.dump(dict(units="m", bodies=bodies, constraints=cons, self_collision=True, no_collision=[["thigh_l", "spine_02"], ["thigh_r", "spine_02"], ["upperarm_l", "spine_02"], ["upperarm_r", "spine_02"], ["thigh_l", "thigh_r"], ["upperarm_l", "upperarm_r"], ["thigh_l", tails[0]], ["thigh_r", tails[0]], ["head", necks[0]], ["jaw", necks[-1]]]), open(f / "physics_auto.json", "w"), indent=1)
    print(f.name, len(bodies), "bodies")
    return f / "physics_auto.json"


if __name__ == "__main__":
    for a in sys.argv[1:]: make(a)
