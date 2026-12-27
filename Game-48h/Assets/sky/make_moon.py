"""Cuts the disc out of References/sky/moon.png: a square that the disc fills to 95.6 percent, as DS_Dome expects."""
from pathlib import Path
import numpy as np
from PIL import Image
R = Path(__file__).resolve().parents[2]
im = Image.open(R / "References/sky/moon.png").convert("L")
a = np.asarray(im).astype(float)
m = a > 26
ys, xs = np.where(m)
x0, x1, y0, y1 = np.percentile(xs, .05), np.percentile(xs, 99.95), np.percentile(ys, .05), np.percentile(ys, 99.95)
c, r = ((x0 + x1) / 2, (y0 + y1) / 2), max(x1 - x0, y1 - y0) / 2
h = r / .956
out = im.crop([int(c[0] - h), int(c[1] - h), int(c[0] + h), int(c[1] + h)]).resize((512, 512), Image.LANCZOS)
out.save(R / "Assets/build/sky/moon.png")
print(im.size, c, r)
