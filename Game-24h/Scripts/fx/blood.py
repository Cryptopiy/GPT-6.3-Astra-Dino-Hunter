"""Blood atlas 4 x 4 (2048): row 1 round drops, row 2 drops with a tail to the top, row 3 spatter, cluster, drip line, brushed smear, row 4 pools.
    python Scripts/fx/blood.py       uses References/fxteam/blood_sheet.png when it is there, else modelled shapes
-> Source_Assets/fx/T_Blood_M.png  R thickness, G order of filling (1 first), B structure
"""
import numpy as np, cv2, sys
from pathlib import Path
from scipy.ndimage import gaussian_filter, label, distance_transform_edt
ROOT = Path(__file__).resolve().parents[2]; N = 512; yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / N
def nz(R, s): g = gaussian_filter(R.normal(size=(N, N)).astype(np.float32), s); return g / g.std()
def blob(R, cx, cy, r, spikes=0, amp=.0, ex=1.0):
    a = np.arctan2(yy - cy, xx - cx); d = np.hypot(xx - cx, (yy - cy) / ex); k = 1 + amp * sum(np.sin(a * f + R.uniform(0, 6.3)) * w for f, w in ((spikes, .6), (spikes * 2 + 1, .4), (3, .5))) if spikes else 1
    return np.clip((r * k - d) / r, -1, 1)
def model(i):
    R = np.random.default_rng(50 + i); m = np.full((N, N), -1., np.float32); row, col = divmod(i, 4)
    if row == 0:
        m = blob(R, .5, .5, (.20, .24, .17, .22)[col], (13, 17, 11, 19)[col], .10 + .03 * col)
        for _ in range(9 + 3 * col): a = R.uniform(0, 6.3); d = R.uniform(.27, .42); m = np.maximum(m, blob(R, .5 + np.cos(a) * d, .5 + np.sin(a) * d, R.uniform(.007, .022)))
    elif row == 1:
        r = (.13, .15, .11, .14)[col]; m = blob(R, .5, .62, r, 9, .07, 1.25)
        for t in np.linspace(0, 1, 26): m = np.maximum(m, blob(R, .5 + .02 * np.sin(t * 5 + col), .60 - t * .32, r * (1 - t) ** 1.4 * .85 + .006))
        for _ in range(8): m = np.maximum(m, blob(R, .5 + R.normal() * .06, R.uniform(.08, .32), R.uniform(.006, .017), ex=1.8))
    elif i == 8:
        for _ in range(46): a = R.uniform(0, 6.3); d = R.random() ** .7 * .42; m = np.maximum(m, blob(R, .5 + np.cos(a) * d, .5 + np.sin(a) * d, R.uniform(.007, .034) * (1.2 - d)))
    elif i == 9:
        for _ in range(7): m = np.maximum(m, blob(R, .5 + R.normal() * .10, .5 + R.normal() * .10, R.uniform(.06, .12), 9, .1))
    elif i == 10:
        for t in np.linspace(.06, .94, 15): m = np.maximum(m, blob(R, .5 + R.normal() * .02, t, R.uniform(.012, .042), 7, .1, 1.2))
    elif i == 11:
        s = nz(R, (60, 2.0)); s = gaussian_filter(R.normal(size=(1, N)).repeat(N, 0) + .25 * R.normal(size=(N, N)), (14, 2.2)); s /= s.std(); w = .17 + .03 * np.sin(yy * 7); m = (1 - np.abs(xx - .5 - .03 * np.sin(yy * 4)) / w) * .8 - np.clip(.55 - yy, 0, 1) * 1.7 * (1 + s * .5) - np.clip(yy - .88, 0, 1) * 9 + s * .13
    else:
        g = nz(R, 46); m = .33 - np.hypot(xx - .5, (yy - .5) * (1.05 + .1 * col)) + g * .045; m = m / .33
        for _ in range(7): a = R.uniform(0, 6.3); m = np.maximum(m, blob(R, .5 + np.cos(a) * .41, .5 + np.sin(a) * .41, R.uniform(.008, .025)))
    m = m + nz(R, 3) * .02; t = np.clip(m, 0, 1); th = 1 - (1 - np.clip(t * (2.2 if row == 3 else 1.7), 0, 1)) ** 2; return th * np.clip(m / .04, 0, 1), t
def from_sheet(i, S):
    k = S.shape[0]; r, c = divmod(i, 4); a = S[r * k // 4:(r + 1) * k // 4, c * k // 4:(c + 1) * k // 4]; a = cv2.resize(a, (N, N), interpolation=cv2.INTER_CUBIC).astype(np.float32) / 255
    white = np.percentile(a, 98); cov = np.clip((white - a[..., 1]) / (white * .93) - .06, 0, 1) / .94; cov[:6] = cov[-6:] = 0; cov[:, :6] = cov[:, -6:] = 0          # green light is what blood takes away first
    red = a[..., 2] / np.maximum(white, .1); th = np.clip(cov * (1.18 - red * .62), 0, 1) * (cov > .12); d = distance_transform_edt(cov > .3); return th, np.clip(d / max(8, d.max()), 0, 1)
S = cv2.imread(str(ROOT / "References/fxteam/blood_sheet.png")); A = np.zeros((4 * N, 4 * N, 3), np.float32)
for i in range(16):
    th, o = model(i) if S is None else from_sheet(i, S); o = gaussian_filter(o, 2); o = o / max(o.max(), 1e-3); R = np.random.default_rng(i); b = np.clip(.5 + nz(R, 4) * .16, 0, 1); r, c = divmod(i, 4); A[r * N:(r + 1) * N, c * N:(c + 1) * N] = np.stack([th, np.clip(.12 + .88 * o ** .6, 0, 1), b], -1)
cv2.imwrite(str(ROOT / "Source_Assets/fx/T_Blood_M.png"), (A[..., ::-1] * 255 + .5).astype(np.uint8)); cv2.imwrite(str(ROOT / "Work/fx/blood.png"), cv2.resize(255 - (A[..., 0] * 255).astype(np.uint8), (900, 900), interpolation=cv2.INTER_AREA)); print("blood atlas", "MODEL" if S is None else "from the Astra sheet")
