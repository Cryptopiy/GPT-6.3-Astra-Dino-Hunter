"""Pictures of the finished animal beside the reference sheets: python Assets/dinokit/compare.py triceratops <out folder> [--tag _Juvenile] [--what sheets,close,pose]"""
import argparse
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Assets"))
import cv2
import numpy as np

from dinokit import species_name, look, rig, sheet_mask

ap = argparse.ArgumentParser()
ap.add_argument("species")
ap.add_argument("out")
ap.add_argument("--tag", default="")
ap.add_argument("--tex", default=None)
ap.add_argument("--lod", type=int, default=0)
ap.add_argument("--what", default="sheets,close")
a = ap.parse_args()
R = importlib.import_module(f"dinos.{a.species}.refs")
A = look.Animal(ROOT / "Assets/build/dinos" / a.species, species_name(a.species), a.tag, a.lod, a.tex)
out = ROOT / a.out
out.mkdir(parents=True, exist_ok=True)
newest = max(p.stat().st_mtime for p in (ROOT / "Assets/build/dinos" / a.species).glob("*.*"))
done = lambda p: p.exists() and p.stat().st_mtime > newest          # goes on after an interruption
ref = lambda n: sheet_mask.load(ROOT / "References/dinos" / a.species / f"{n}.png")
if "sheets" in a.what:
    for n, (c, s, o) in R.VIEWS.items():
        if done(out / f"{n}{a.tag}.jpg"):
            continue
        im = ref(n)
        h, w = im.shape[:2]
        x, m = A.shot(c, w, h, s, o)
        rm = sheet_mask.mask(im)
        look.save(out / f"{n}{a.tag}.jpg", np.vstack([im, x]) if w > h * 1.5 and n in ("side", "top") else np.hstack([im, x]))
        print(n, "overlap", round(float((m & rm).sum() / (m | rm).sum()), 4))
if "close" in a.what:
    for n, (c, p, w) in R.CLOSE.items():
        if done(out / f"c_{n}{a.tag}.jpg"):
            continue
        look.save(out / f"c_{n}{a.tag}.jpg", A.shot(c, 1600, 900, center=p, width=w)[0])
if "sun" in a.what:
    look.save(out / f"sun{a.tag}.jpg", A.shot((50, 6), 1900, 1069, light=(-0.6, 0.6, 0.55))[0])
if "pose" in a.what:
    P = importlib.import_module(f"dinos.{a.species}.poses").POSES
    B = importlib.import_module(f"dinos.{a.species}.rig").BONES
    sk = rig.Skeleton(B)
    for n, (tu, mv) in P.items():
        if done(out / f"p_{n}{a.tag}.jpg"):
            continue
        A.pose(sk.pose(tu, mv))
        look.save(out / f"p_{n}{a.tag}.jpg", np.hstack([A.shot(c, 1000, 640)[0] for c in ((62, 8), (140, 15) if n != "graze" else (20, 12))]))
