"""Contact sheet and side-by-side pictures for quick review.

    python Tools/sheet.py out.jpg a.png b.png c.png [--cols 3] [--w 640]
    python Tools/sheet.py --pair ref.png game.png out.jpg       # reference left, game right, same height
"""
import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument("files", nargs="+")
ap.add_argument("--pair", action="store_true")
ap.add_argument("--cols", type=int, default=3)
ap.add_argument("--w", type=int, default=640)
a = ap.parse_args()
if a.pair:
    ref, game, out = a.files
    A, B = Image.open(ref).convert("RGB"), Image.open(game).convert("RGB")
    h = 720
    A = A.resize((A.width * h // A.height, h), Image.LANCZOS)
    B = B.resize((B.width * h // B.height, h), Image.LANCZOS)
    s = Image.new("RGB", (A.width + B.width + 8, h), "white")
    s.paste(A, (0, 0))
    s.paste(B, (A.width + 8, 0))
else:
    out, *fs = a.files
    ims = [(Path(f).stem, Image.open(f).convert("RGB")) for f in fs]
    ims = [(n, i.resize((a.w, i.height * a.w // i.width), Image.LANCZOS)) for n, i in ims]
    rows = [ims[i:i + a.cols] for i in range(0, len(ims), a.cols)]
    hs = [max(i.height for _, i in r) + 18 for r in rows]
    s = Image.new("RGB", (a.cols * (a.w + 6), sum(hs)), (30, 30, 30))
    d = ImageDraw.Draw(s)
    y = 0
    for r, h in zip(rows, hs):
        for k, (n, i) in enumerate(r):
            s.paste(i, (k * (a.w + 6), y + 16))
            d.text((k * (a.w + 6) + 4, y + 2), n, fill=(255, 255, 255))
        y += h
Path(out).parent.mkdir(parents=True, exist_ok=True)
s.save(out, quality=90)
print(out, s.size)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from guard import notice  # noqa: E402

notice()
