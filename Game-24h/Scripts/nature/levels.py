"""python Scripts/nature/levels.py a.png b.png ... : tone and colour numbers of pictures (sRGB 0..255): percentiles of luma, mean RGB, saturation"""
import sys, numpy as np
from PIL import Image
for f in sys.argv[1:]:
    a = np.asarray(Image.open(f).convert("RGB").resize((480, 270), Image.BOX), np.float32); y = a @ [.2126, .7152, .0722]
    p = np.percentile(y, [1, 10, 50, 90, 99]); s = (a.max(-1) - a.min(-1)) / np.maximum(a.max(-1), 1); m = a.reshape(-1, 3).mean(0); t = a[:60].reshape(-1, 3).mean(0)
    print(f"{f.split('/')[-1]:34s} p1 {p[0]:4.0f} p10 {p[1]:4.0f} p50 {p[2]:4.0f} p90 {p[3]:4.0f} p99 {p[4]:4.0f} | mean {m[0]:4.0f} {m[1]:4.0f} {m[2]:4.0f} | top {t[0]:4.0f} {t[1]:4.0f} {t[2]:4.0f} | sat {s.mean():.2f}")
