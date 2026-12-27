"""Contact sheet for review: python Scripts/refs_objects/sheet.py out.png cols width a.png b.png ..."""
import sys
from PIL import Image, ImageDraw
out, cols, w, fs = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:]
ims = [Image.open(f).convert("RGB") for f in fs]
ims = [i.resize((w, round(i.height * w / i.width)), Image.LANCZOS) for i in ims]
rows = [ims[i:i + cols] for i in range(0, len(ims), cols)]
H = [max(i.height for i in r) for r in rows]
s = Image.new("RGB", (w * cols, sum(H)), (20, 20, 20)); y = k = 0
for r, h in zip(rows, H):
    for c, i in enumerate(r):
        s.paste(i, (c * w, y)); ImageDraw.Draw(s).text((c * w + 6, y + 4), fs[k], fill=(255, 0, 255)); k += 1
    y += h
s.save(out)
