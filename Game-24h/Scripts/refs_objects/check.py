"""Numbers for the document: python Scripts/refs_objects/check.py [files]
tile = step across the wrap edge / mean step inside (1 = seamless, >1.6 visible seam), x and y; ramp = brightness difference left-right / top-bottom.
For x_H.png next to x.png: aln = displacement in pixels (phase correlation of edge maps) and its peak response; flat = grey of the outer border (tracks: should be ~128)."""
import sys, glob, os, numpy as np, cv2
def rd(f, g=True): return cv2.imread(f, 0 if g else 1).astype(np.float32)
fs = sys.argv[1:] or sorted(glob.glob("References/*/*_C.png") + [f for d in ("rifle", "hands", "tracks", "journal") for f in glob.glob(f"References/{d}/*_H.png")])
for f in fs:
    a = rd(f); h, w = a.shape; s = f"{f[11:]:38s} {w}x{h}"
    if "_C" in f:
        r = []
        for b in (a, a.T):
            e = np.abs(b[:, 0] - b[:, -1]).mean(); i = np.abs(np.diff(b, axis=1)).mean(); r.append(e / i)
        s += f" tile {r[0]:.2f} {r[1]:.2f} ramp {a[:, :w//4].mean()-a[:, -w//4:].mean():+.0f} {a[:h//4].mean()-a[-h//4:].mean():+.0f}"
    if f.endswith("_H.png") and os.path.exists(f[:-6] + ".png"):
        b = rd(f[:-6] + ".png"); b = cv2.resize(b, (w, h))
        E = lambda x: cv2.GaussianBlur(np.hypot(cv2.Sobel(x, 5, 1, 0), cv2.Sobel(x, 5, 0, 1)), (0, 0), 2)
        (dx, dy), p = cv2.phaseCorrelate(E(a), E(b), cv2.createHanningWindow((w, h), cv2.CV_32F))
        m = max(8, w // 25); brd = np.concatenate([a[:m].ravel(), a[-m:].ravel(), a[:, :m].ravel(), a[:, -m:].ravel()])
        c = rd(f, False); s += f" aln {dx:+.1f} {dy:+.1f} ({p:.2f}) flat {np.median(brd):.0f} min {np.percentile(a,1):.0f} max {np.percentile(a,99):.0f} colour {np.ptp(c,axis=2).mean():.1f}"
    print(s)
