"""Spectrogram sheets: python Scripts/audio/sheet.py out.png name-glob [name-glob ...] [--cols 4] [--fmax 20000] [--lin]
Every cell: waveform on top, spectrogram (log frequency 20 Hz - 20 kHz, 80 dB range) below."""
import sys, glob, argparse
import numpy as np, soundfile as sf, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from scipy import signal
from core import OUT
a = argparse.ArgumentParser(); a.add_argument("out"); a.add_argument("globs", nargs="+"); a.add_argument("--cols", type=int, default=4)
a.add_argument("--fmin", type=float, default=20); a.add_argument("--fmax", type=float, default=20000); a.add_argument("--lin", action="store_true")
a.add_argument("--t0", type=float, default=0); a.add_argument("--t1", type=float, default=1e9); a.add_argument("--win", type=int, default=0)
a = a.parse_args()
fs = [f for g in a.globs for f in sorted(glob.glob(str(OUT / "*" / (g + ".wav"))))]
R = -(-len(fs) // a.cols)
fig = plt.figure(figsize=(4.6 * a.cols, 3.3 * R), dpi=80)
gs = fig.add_gridspec(R * 2, a.cols, height_ratios=[1, 3.4] * R, hspace=.35, wspace=.13, left=.03, right=.99, top=.97, bottom=.04)
for i, f in enumerate(fs):
    x, sr = sf.read(f); s = x if x.ndim == 1 else x.mean(1)
    s = s[int(a.t0 * sr):int(min(a.t1 * sr, len(s)))]; r, c = divmod(i, a.cols)
    ax = fig.add_subplot(gs[r * 2, c]); d = max(len(s) // 1500, 1); m = len(s) // d * d; q = s[:m].reshape(-1, d)
    T = np.arange(len(q)) * d / sr; ax.fill_between(T, q.min(1), q.max(1), color="#246", lw=.3); ax.set_xlim(0, len(s) / sr); ax.set_xticks([]); ax.tick_params(labelsize=6)
    ax.set_title(f.replace("\\", "/").split("/")[-1][:-4], fontsize=8, pad=2)
    ax = fig.add_subplot(gs[r * 2 + 1, c]); win = a.win or (512 if len(s) < sr * .35 else 2048 if len(s) < 6 * sr else 4096)
    F, t, S = signal.spectrogram(np.pad(s, (0, max(0, win - len(s)))) + 1e-9, sr, "hann", win, max(win * 7 // 8, win - max(len(s) // 700, 1)) if len(s) < 20 * sr else 0, nfft=max(win, 4096) * 2)
    S = 10 * np.log10(S + 1e-14); v = S[(F > a.fmin)].max()
    if a.lin: ax.pcolormesh(t, F, S, vmin=v - 80, vmax=v, cmap="magma", rasterized=True)
    else:
        g = np.geomspace(a.fmin, a.fmax, 260); S = np.array([np.interp(g, F, S[:, j]) for j in range(S.shape[1])]).T
        ax.pcolormesh(t, g, S, vmin=v - 80, vmax=v, cmap="magma", rasterized=True); ax.set_yscale("log")
    ax.set_ylim(a.fmin, a.fmax); ax.tick_params(labelsize=6)
fig.savefig(a.out); print(a.out, len(fs))
