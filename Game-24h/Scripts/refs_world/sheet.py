"""contact sheet: python sheet.py out.png cols cellw [--offset] files...   (--offset rolls by half to show seams)"""
import sys, numpy as np
from PIL import Image, ImageDraw
a = sys.argv[1:]; off = "--offset" in a; a = [x for x in a if x != "--offset"]
out, cols, cw, fs = a[0], int(a[1]), int(a[2]), a[3:]
ims = []
for f in fs:
    im = Image.open(f).convert("RGB")
    if off:
        n = np.asarray(im); im = Image.fromarray(np.roll(n, (n.shape[0]//2, n.shape[1]//2), (0, 1)))
    im = im.resize((cw, round(im.height*cw/im.width)), Image.LANCZOS)
    ImageDraw.Draw(im).text((5, 5), f.replace("\\", "/").split("/")[-1], fill=(255, 0, 0)); ims.append(im)
rows = [ims[i:i+cols] for i in range(0, len(ims), cols)]
H = sum(max(i.height for i in r) for r in rows); S = Image.new("RGB", (cols*cw, H)); y = 0
for r in rows:
    for k, i in enumerate(r): S.paste(i, (k*cw, y))
    y += max(i.height for i in r)
S.save(out)
