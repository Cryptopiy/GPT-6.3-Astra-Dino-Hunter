"""Print atlas from the Astra height maps -> Source_Assets/fx/T_Prints_H.png (16 bit, 4096, 4 x 4 cells of 1024) and Source/DinoHunter/Fx/DinoPrintTable.inl
    python Scripts/fx/prints.py [--inl <path>]
Value 0.5 = ground, 0 = deepest (1 = DepthCm of the table), > 0.5 = rim in the same unit. Toes up, RIGHT foot (the game mirrors the left one).
Where a height map is missing a modelled stand-in is used (printed as MODEL).
"""
import numpy as np, cv2, sys
from pathlib import Path
from scipy.ndimage import gaussian_filter, label, binary_dilation, distance_transform_edt
ROOT = Path(__file__).resolve().parents[2]; TR, OWN = "References/tracks/", "References/fxteam/"; N = 1024
# name, folder, depth cm of the adult, foot length cm of the adult
PRINTS = [("triceratops_fore", TR, 5.5, 30), ("triceratops_hind", TR, 7.5, 50), ("parasaurolophus_fore", OWN, 3.0, 13), ("parasaurolophus_hind", TR, 6.5, 50), ("tyrannosaurus", TR, 9.0, 80), ("deinonychus", TR, 2.3, 17),
          ("pachycephalosaurus", TR, 3.2, 28), ("ankylosaurus_fore", OWN, 5.0, 28), ("ankylosaurus", TR, 6.5, 40), ("gallimimus", TR, 2.8, 30), ("boot", TR, 2.4, 30), ("crater", None, 3.6, 16)]
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / N
def noise(seed, s): R = np.random.default_rng(seed); g = gaussian_filter(R.normal(size=(N, N)).astype(np.float32), s, mode="wrap"); return g / g.std()

# ---- modelled stand-ins: toes as capsules (x0 y0 x1 y1 r0 r1 depth)
def toes(*a): return a
M = {"triceratops_fore": toes((.5, .56, .5, .56, .30, .30, .8), (.24, .42, .22, .38, .08, .07, 1), (.36, .32, .35, .28, .085, .07, 1), (.5, .28, .5, .24, .09, .07, 1), (.64, .32, .66, .29, .075, .06, .8), (.75, .43, .78, .41, .06, .05, .7)),
     "triceratops_hind": toes((.5, .60, .5, .58, .30, .30, .85), (.27, .38, .23, .30, .09, .07, 1), (.42, .32, .40, .19, .10, .08, 1), (.59, .32, .61, .19, .10, .08, 1), (.74, .39, .79, .31, .085, .065, 1)),
     "parasaurolophus_fore": toes((.5, .5, .5, .5, .27, .27, .9), (.33, .42, .31, .38, .11, .10, 1), (.5, .36, .5, .31, .12, .11, 1), (.67, .42, .69, .38, .11, .10, 1)),
     "parasaurolophus_hind": toes((.5, .68, .5, .66, .19, .19, .9), (.42, .58, .24, .36, .13, .11, 1), (.5, .55, .5, .22, .14, .12, 1), (.58, .58, .76, .36, .13, .11, 1)),
     "tyrannosaurus": toes((.5, .80, .5, .74, .11, .13, .9), (.5, .7, .5, .12, .10, .02, 1), (.45, .72, .14, .32, .10, .02, 1), (.55, .72, .87, .30, .10, .02, 1)),
     "deinonychus": toes((.5, .80, .5, .78, .09, .09, .8), (.49, .74, .44, .18, .075, .018, 1), (.54, .74, .68, .22, .07, .018, 1), (.42, .66, .36, .58, .05, .035, .6)),
     "pachycephalosaurus": toes((.5, .76, .5, .74, .13, .13, .85), (.5, .68, .5, .20, .10, .03, 1), (.44, .70, .23, .36, .09, .03, 1), (.56, .70, .77, .36, .09, .03, 1)),
     "ankylosaurus_fore": toes((.5, .56, .5, .56, .27, .27, .8), (.22, .5, .16, .45, .07, .06, 1), (.34, .37, .29, .30, .08, .065, 1), (.5, .32, .5, .24, .085, .07, 1), (.66, .37, .71, .30, .08, .065, 1), (.78, .5, .84, .45, .07, .06, 1)),
     "ankylosaurus": toes((.5, .64, .5, .62, .24, .24, .85), (.32, .46, .26, .32, .11, .09, 1), (.5, .42, .5, .23, .12, .10, 1), (.68, .46, .74, .32, .11, .09, 1)),
     "gallimimus": toes((.5, .82, .5, .80, .06, .06, .7), (.5, .78, .5, .10, .06, .012, 1), (.48, .78, .24, .30, .05, .012, 1), (.52, .78, .76, .30, .05, .012, 1)),
     "boot": toes((.52, .33, .51, .30, .145, .135, 1), (.52, .45, .51, .5, .13, .10, .85), (.50, .74, .50, .78, .105, .105, 1.1))}
def model(n, seed):
    x = xx + noise(seed, 26) * .008 + noise(seed + 1, 7) * .003; y = yy + noise(seed + 2, 26) * .008 + noise(seed + 3, 7) * .003
    if n == "crater":
        a = np.arctan2(y - .5, x - .5); r = np.hypot(x - .5, y - .5) * (1 + .05 * np.sin(a * 3 + 1) + .035 * np.sin(a * 7 + 2) + .025 * np.sin(a * 13)); h = -np.exp(-(r / .13) ** 2) * 1.0 + .42 * np.exp(-((r - .235) / .055) ** 2) * (1 + .5 * noise(5, 14))
        return h + .08 * noise(6, 5) * np.exp(-((r - .22) / .10) ** 2)
    sd = np.full((N, N), 9., np.float32); dep = np.zeros((N, N), np.float32)
    for x0, y0, x1, y1, r0, r1, d in M[n]:
        dx, dy = x1 - x0, y1 - y0; t = np.clip(((x - x0) * dx + (y - y0) * dy) / max(dx * dx + dy * dy, 1e-6), 0, 1); s = np.hypot(x - x0 - t * dx, y - y0 - t * dy) - (r0 + (r1 - r0) * t)
        dep = np.maximum(dep, d * (.82 + .18 * np.cos(t * 9)) * np.clip(-s / .03, 0, 1)); sd = np.minimum(sd, s)
    if n == "boot": dep *= 1 - .45 * (np.sin((y + np.abs(x - .51) * .6) * 95) > .2) * (sd < -.02)
    h = -gaussian_filter(dep, 5); rim = np.exp(-((sd - .022) / .020) ** 2) * (.32 + .13 * noise(seed + 5, 18)) + .05 * noise(seed + 6, 5) * np.exp(-((sd - .02) / .04) ** 2); return h + np.where(sd > -.01, rim, 0)

def from_astra(p, n):
    h = cv2.imread(str(ROOT / p), 0).astype(np.float32) / 255; k = h.shape[0]; h = cv2.resize(h, (N, N), interpolation=cv2.INTER_CUBIC)
    h = cv2.bilateralFilter(h, 7, .045, 2.2); h = gaussian_filter(h, .8)                                      # 8 bit steps away
    b = np.minimum(np.minimum(xx, 1 - xx), np.minimum(yy, 1 - yy)); m = b < .07                               # the ground: a tilted plane through the border
    q = h[m]; ok = np.abs(q - np.median(q)) < .06; A = np.stack([xx[m], yy[m], np.ones(m.sum())], 1)[ok]; c = np.linalg.lstsq(A, q[ok], rcond=None)[0]; h = h - (xx * c[0] + yy * c[1] + c[2])
    deep = gaussian_filter(h, 3) < -.12; lab, cnt = label(binary_dilation(deep, iterations=9)); size = np.bincount(lab.ravel()); size[0] = 0; keep = lab == size.argmax(); keep |= np.isin(lab, np.where(size > size.max() * .12)[0]); deep &= keep
    d = distance_transform_edt(~deep) / N; ref = -np.percentile(h[deep], 6); h = h / ref
    h = np.where(h > 0, np.minimum(h, .75), h); w = 1 - np.clip((d - .085) / .075, 0, 1); w = w * w * (3 - 2 * w); h = h * w      # needles and stones far from the foot belong to the picture, not to the foot
    ys = np.where(deep.any(1))[0]; xs = np.where(deep.any(0))[0]; return h, (ys[-1] - ys[0] + 1) / N, (xs[-1] - xs[0] + 1) / N

if __name__ == "__main__":
    A = np.full((4 * N, 4 * N), .5, np.float32); rows = []; prev = []
    for i, (n, d, cm, ln) in enumerate(PRINTS):
        p = f"{d}{n}_H.png" if d else ""
        if d and (ROOT / p).exists(): h, fl, fw = from_astra(p, n); src = "astra"
        else:
            h = model(n, 100 + i * 10); q = h < -.2; ys = np.where(q.any(1))[0]; xs = np.where(q.any(0))[0]; fl, fw = (ys[-1] - ys[0] + 1) / N, (xs[-1] - xs[0] + 1) / N; src = "MODEL"
        e = np.clip(np.minimum(np.minimum(xx, 1 - xx), np.minimum(yy, 1 - yy)) / .03, 0, 1); h = h * e
        A[(i // 4) * N:(i // 4 + 1) * N, (i % 4) * N:(i % 4 + 1) * N] = np.clip(h * .5 + .5, 0, 1); rows.append((fl, cm, ln)); print(f"{i:2d} {n:22s} {src} length {fl:.2f} width {fw:.2f} of the picture, rim {h.max():.2f}")
        gx, gy = np.gradient(gaussian_filter(h, 1)); s = np.clip(.5 + (gx + gy) * 9, 0, 1); prev.append(cv2.resize(np.hstack([h * .5 + .5, s]), (512, 256), interpolation=cv2.INTER_AREA))
    cv2.imwrite(str(ROOT / "Source_Assets/fx/T_Prints_H.png"), (A * 65535 + .5).astype(np.uint16))
    t = "\t// Scripts/fx/prints.py writes this: foot length / picture side, depth in cm, foot length of an adult in cm\n" + "".join(f"\t{{ {a:.3f}f, {b:.1f}f, {c:.0f}.f }},\t// {PRINTS[i][0]}\n" for i, (a, b, c) in enumerate(rows))
    inl = sys.argv[sys.argv.index("--inl") + 1] if "--inl" in sys.argv else "Work/sb/fx/Source/DinoHunter/Fx/DinoPrintTable.inl"; (ROOT / inl).write_text(t)
    while len(prev) % 3: prev.append(prev[0] * 0)
    cv2.imwrite(str(ROOT / "Work/fx/prints.png"), (np.clip(np.vstack([np.hstack(prev[k:k + 3]) for k in range(0, len(prev), 3)]), 0, 1) * 255).astype(np.uint8))
