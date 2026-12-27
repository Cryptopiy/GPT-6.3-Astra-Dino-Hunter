"""Spectrogram sheet: python Assets/audio/look.py out.png name [name_02 ...] [--fmax 8000] [--log] [--cols 4]. Patterns allowed."""
import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

sys.path.insert(0, str(Path(__file__).parent))
from build import OUT, read24

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("names", nargs="+")
ap.add_argument("--fmax", type=float, default=16000)
ap.add_argument("--fmin", type=float, default=30)
ap.add_argument("--lin", action="store_true")
ap.add_argument("--cols", type=int, default=4)
ap.add_argument("--win", type=int, default=0)
ap.add_argument("--sec", type=float, default=0)
a = ap.parse_args()
files = []
for n in a.names:
    if n.endswith(".wav"):
        files.append(Path(n))
    else:
        g = sorted(OUT.glob(n + ".wav")) or sorted(OUT.glob(n + "_01.wav"))
        files += g
rows = (len(files) + a.cols - 1) // a.cols
fig, ax = plt.subplots(rows * 2, a.cols, figsize=(4.6 * a.cols, 3.1 * rows), squeeze=False, gridspec_kw={"height_ratios": [1, 3.2] * rows}, layout="constrained")
for q in ax.flat:
    q.axis("off")
for k, f in enumerate(files):
    x = read24(f).astype(np.float32)
    x = x[:int(a.sec * 48000)] if a.sec else x
    fs = 48000
    m = x if x.ndim == 1 else x.mean(1)
    r, c = k // a.cols, k % a.cols
    w = ax[r * 2][c]
    s = ax[r * 2 + 1][c]
    w.axis("on"), s.axis("on")
    st = max(1, len(m) // 4000)
    w.plot(np.arange(0, len(m), st) / fs, m[::st], lw=0.4, color="k")
    w.set_xlim(0, len(m) / fs), w.set_ylim(-1, 1), w.set_xticks([]), w.set_yticks([])
    w.set_title(f"{f.stem}  {len(m) / fs:.2f} s", fontsize=8, pad=2)
    nw = a.win or (2048 if len(m) > 0.6 * fs else 512)
    nw = min(nw, len(m))
    # Own small picture (260 log rows, about 420 columns): needs little memory on the shared machine.
    hop = max(nw // 8, (len(m) - nw) // 420 + 1)
    st0 = np.arange(0, max(1, len(m) - nw + 1), hop)
    win = np.hanning(nw).astype(np.float32)
    F = np.fft.rfftfreq(max(nw, 4096), 1 / fs)
    ed = np.linspace(0, a.fmax, 261) if a.lin else np.geomspace(a.fmin, a.fmax, 261)
    ix = np.clip(np.searchsorted(F, ed), 0, len(F) - 1)
    img = np.zeros((260, len(st0)), np.float32)
    for j, q in enumerate(st0):
        P = np.abs(np.fft.rfft(m[q:q + nw] * win[:len(m[q:q + nw])], max(nw, 4096))) ** 2
        c = np.concatenate([[0], np.cumsum(P)])
        lo, hi = ix[:-1], np.maximum(ix[1:], ix[:-1] + 1)
        img[:, j] = (c[hi] - c[lo]) / (hi - lo)
    D = 10 * np.log10(img + 1e-14)
    s.imshow(D, origin="lower", aspect="auto", vmin=D.max() - 75, vmax=D.max(), cmap="magma", extent=(0, len(m) / fs, 0, 260), interpolation="nearest")
    tk = [f for f in (50, 100, 200, 500, 1000, 2000, 5000, 10000) if a.fmin <= f <= a.fmax]
    s.set_yticks(np.interp(tk, ed, np.arange(261)), [f"{f // 1000}k" if f >= 1000 else str(f) for f in tk])
    s.tick_params(labelsize=6)
fig.savefig(a.out, dpi=80)
