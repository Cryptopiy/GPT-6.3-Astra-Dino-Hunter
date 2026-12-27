"""Reference above, game below, for a list of pairs.   python Tools/compare.py out.jpg [--cols 3] [--w 700] ref1 game1 ref2 game2 ..."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("files", nargs="+")
ap.add_argument("--cols", type=int, default=3)
ap.add_argument("--w", type=int, default=700)
a = ap.parse_args()
P = list(zip(a.files[::2], a.files[1::2]))
W, H = a.w, a.w * 9 // 16
s = Image.new("RGB", (a.cols * (W + 6), ((len(P) + a.cols - 1) // a.cols) * (2 * H + 22)), (20, 20, 20))
d = ImageDraw.Draw(s)
for i, (r, g) in enumerate(P):
    x, y = (i % a.cols) * (W + 6), (i // a.cols) * (2 * H + 22)
    d.text((x + 4, y + 3), f"{Path(g).stem}   ref: {r}", fill=(255, 255, 255))
    for k, f in enumerate((r, g)):
        if Path(f).exists():
            im = Image.open(f).convert("RGB")
            im.thumbnail((W, H), Image.LANCZOS)
            s.paste(im, (x + (W - im.width) // 2, y + 18 + k * H + (H - im.height) // 2))
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
s.save(a.out, quality=88)
print(a.out, s.size)
