"""python Scripts/plants/sheet.py out.jpg W pic pic ...   contact sheet"""
import sys
from PIL import Image
o, W = sys.argv[1], int(sys.argv[2]); I = [Image.open(f).convert("RGB") for f in sys.argv[3:]]
c = 1 if len(I) == 1 else 2 if len(I) < 5 else 3; I = [i.resize((W, int(i.height * W / i.width)), Image.LANCZOS) for i in I]; h = max(i.height for i in I); s = Image.new("RGB", (c * W, h * ((len(I) + c - 1) // c)))
for k, i in enumerate(I): s.paste(i, (k % c * W, k // c * h))
s.save(o, quality=90)
