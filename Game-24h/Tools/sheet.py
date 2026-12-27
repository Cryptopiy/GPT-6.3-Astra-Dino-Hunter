"""Contact sheet: python Tools/sheet.py out.png [--w 480] [--cols 4] files or globs..."""
import sys, glob, argparse
from pathlib import Path
from PIL import Image, ImageDraw
ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("files", nargs="+"); ap.add_argument("--w", type=int, default=480); ap.add_argument("--cols", type=int, default=4)
a = ap.parse_args()
fs = [f for p in a.files for f in (sorted(glob.glob(p)) if any(c in p for c in "*?") else [p])]
ims = []
for f in fs:
    im = Image.open(f)
    if im.mode in ("RGBA", "LA"):
        bg = Image.new("RGB", im.size, (120, 120, 120)); bg.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[3]); im = bg
    if im.mode.startswith("I") or im.mode == "F":
        import numpy as np; x = np.asarray(im, float); im = Image.fromarray(((x - x.min()) / max(1e-9, x.max() - x.min()) * 255).astype("uint8"))
    im = im.convert("RGB"); im.thumbnail((a.w, a.w)); ims.append((f, im))
rows = [ims[i:i + a.cols] for i in range(0, len(ims), a.cols)]
H = [max(i.height for _, i in r) + 16 for r in rows]
S = Image.new("RGB", (a.w * min(a.cols, len(ims)), sum(H)), (30, 30, 30)); d = ImageDraw.Draw(S); y = 0
for r, h in zip(rows, H):
    for k, (f, i) in enumerate(r):
        S.paste(i, (k * a.w, y)); d.text((k * a.w + 4, y + i.height + 2), Path(f).parent.name + "/" + Path(f).name, fill=(230, 230, 230))
    y += h
Path(a.out).parent.mkdir(parents=True, exist_ok=True); S.save(a.out); print(a.out, S.size, len(ims))
