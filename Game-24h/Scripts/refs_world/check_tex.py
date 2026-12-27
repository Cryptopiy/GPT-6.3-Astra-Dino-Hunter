"""Seam and alignment numbers for References/textures. seam = step across the border / mean step of inner rows (1 = invisible, >1.6 look at it).
align = best shift (px) of the height map against the texture by phase correlation of edges, with response.  python Scripts/refs_world/check_tex.py"""
import glob, os, numpy as np, cv2
def load(f): return cv2.imread(f).astype(np.float32)
for f in sorted(glob.glob("References/textures/*.png")):
    n = os.path.basename(f)
    if "_v" in n: continue
    a = load(f); g = cv2.GaussianBlur(cv2.copyMakeBorder(a, 8, 8, 8, 8, cv2.BORDER_WRAP), (0, 0), 1.0)[8:-8, 8:-8] if 0 else a
    v = np.abs(a[0]-a[-1]).mean()/np.abs(np.diff(a, axis=0)).mean(); h = np.abs(a[:, 0]-a[:, -1]).mean()/np.abs(np.diff(a, axis=1)).mean()
    L = cv2.blur(a.mean(2), (201, 201)); s = f"{n:28s} {a.shape[1]}x{a.shape[0]} seam v{v:.2f} h{h:.2f} mean {a.mean((0,1))[::-1].round()} lowfreq {L[100:-100,100:-100].std():.1f}"
    if n.endswith("_H.png") and os.path.exists(f.replace("_H", "")):
        b = load(f.replace("_H", ""))
        if b.shape == a.shape:
            e = lambda x: cv2.GaussianBlur(cv2.magnitude(cv2.Sobel(x.mean(2), cv2.CV_32F, 1, 0), cv2.Sobel(x.mean(2), cv2.CV_32F, 0, 1)), (0, 0), 2)
            A, B = e(a), e(b); (dx, dy), r = cv2.phaseCorrelate(A-A.mean(), B-B.mean()); s += f" align dx{dx:.1f} dy{dy:.1f} r{r:.2f} edgecorr {np.corrcoef(A.ravel(),B.ravel())[0,1]:.2f}"
    print(s)
