"""python Scripts/nature/sheet.py out.jpg cols width a.png b.png ... : labelled contact sheet"""
import sys
from PIL import Image, ImageDraw
out, cols, w = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); F = sys.argv[4:]; h = w * 9 // 16
S = Image.new("RGB", (cols * w, -(-len(F) // cols) * h))
for i, f in enumerate(F):
    im = Image.open(f).convert("RGB").resize((w, h), Image.LANCZOS); d = ImageDraw.Draw(im); d.text((7, 5), f.replace("\\", "/").split("/")[-1][:-4], fill=(255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0)); S.paste(im, (i % cols * w, i // cols * h))
S.save(out, quality=90)
