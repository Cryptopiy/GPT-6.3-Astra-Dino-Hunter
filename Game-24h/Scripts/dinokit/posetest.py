"""Test poses of a skinned mesh as a contact sheet.   python Scripts/dinokit/posetest.py triceratops --mesh rough.npz --out x.png [--poses step,graze]"""
import sys, os, json, argparse, importlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "species"), os.path.join(ROOT, "Tools")]
import skin, look, mesh as M
from PIL import Image, ImageDraw


def spread(names, axis, total): return {n: [(axis, total / len(names))] for n in names}


def merge(*ds):
    r = {}
    for d in ds:
        for k, v in d.items(): r.setdefault(k, []); r[k] = r[k] + list(v)
    return r


def poses(rig):
    n = [b["name"] for b in rig["bones"]]; neck = [x for x in n if x.startswith("neck")] + ["head"]; tail = [x for x in n if x.startswith("tail")]; sp = [x for x in n if x.startswith("spine")]
    return {
        "bind": {},
        "step": {"thigh_l": [("y", -26)], "shin_l": [("y", 30)], "foot_l": [("y", -12)], "thigh_r": [("y", 24)], "shin_r": [("y", 8)], "foot_r": [("y", 14)], "toes_r": [("y", -34)],
                 "shoulder_l": [("y", 8)], "upperarm_l": [("y", 24)], "lowerarm_l": [("y", 4)], "shoulder_r": [("y", -8)], "upperarm_r": [("y", -22)], "lowerarm_r": [("y", -22)], "hand_r": [("y", 40)], "finger_r": [("y", 12)]},
        "graze": merge(spread(neck, "y", 52), spread(sp, "y", 8), {"jaw": [("y", 14)]}),
        "neck_turn": merge(spread(neck, "z", 60), spread(sp, "z", 12)),
        "mouth": {"jaw": [("y", 24)]},
        "neck_up": spread(neck, "y", -26),
        "tail": merge(spread(tail, "z", 75), spread(tail, "y", 10)),
        "lie": {"hips": [("move", (0, 0, -1.25))], "thigh_l": [("y", -62), ("x", 14)], "shin_l": [("y", 118)], "foot_l": [("y", -50)], "thigh_r": [("y", -62), ("x", -14)], "shin_r": [("y", 118)], "foot_r": [("y", -50)],
                "upperarm_l": [("y", 40)], "lowerarm_l": [("y", -115)], "hand_l": [("y", 80)], "upperarm_r": [("y", 40)], "lowerarm_r": [("y", -115)], "hand_r": [("y", 80)]},
    }


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("species"); ap.add_argument("--mesh", default="rough.npz"); ap.add_argument("--out", required=True); ap.add_argument("--poses"); ap.add_argument("--views", default="side,45_12"); ap.add_argument("--size", type=int, default=800); a = ap.parse_args()
    sp = importlib.import_module(a.species); d = np.load(os.path.join(ROOT, "Work", "dinos", sp.FOLDER, a.mesh)); P, T, W = d["P"], d["T"], d["W"]
    rig = json.load(open(os.path.join(ROOT, "Source_Assets", "dinos", sp.FOLDER, "rig.json"))); al = poses(rig); al.update(getattr(sp, "POSES", {})); rows = []
    for k in (a.poses.split(",") if a.poses else al):
        Q, _, _ = skin.pose(P, W, rig, al[k]); im = [look.clay(Q, T, v, a.size, int(a.size * .6), centre=((-.9, 1.7) if v == "side" else (0, 1.6)), ppm=a.size / 9.6) for v in a.views.split(",")]
        r = Image.fromarray(np.concatenate(im, 1)); ImageDraw.Draw(r).text((8, 8), k, fill=(255, 255, 0)); rows.append(np.array(r))
    if len(rows) > 3 and len(rows) % 2: rows.append(np.zeros_like(rows[0]))
    S = np.concatenate([np.concatenate(rows[i:i + 2], 1) for i in range(0, len(rows), 2)]) if len(rows) > 3 else np.concatenate(rows)
    Image.fromarray(S).save(a.out)


if __name__ == "__main__": main()
