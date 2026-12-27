"""Looks at a recording of -TestAudioOut (or any float/PCM wav with a json of labels):
    python Assets/audio/report.py _scratch/audio/test.wav out.png [--from 0 --to 60 --row 30]
Prints peak, clipping, loudness per labelled part, clicks, and draws spectrogram rows with the labels."""
import argparse
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.io import wavfile

sys.path.insert(0, str(Path(__file__).parent))
from dsp import kweight, loud

ap = argparse.ArgumentParser()
ap.add_argument("wav")
ap.add_argument("out", nargs="?")
ap.add_argument("--from", dest="a", type=float, default=0)
ap.add_argument("--to", dest="b", type=float, default=1e9)
ap.add_argument("--row", type=float, default=30)
ap.add_argument("--quiet", action="store_true")
a = ap.parse_args()
fs, x = wavfile.read(a.wav, mmap=True)
lab = json.loads(Path(a.wav).with_suffix(".json").read_text(encoding="utf-8-sig")) if Path(a.wav).with_suffix(".json").exists() else []
end = min(a.b, len(x) / fs)
i0, i1 = int(a.a * fs), int(end * fs)
x = np.asarray(x[i0:i1])
x = x.astype(np.float32) / (1 if x.dtype.kind == "f" else 32768)
if x.ndim == 1:
    x = x[:, None]
print(f"{a.a:.1f}-{end:.1f} s, {x.shape[1]} channels, peak {20 * np.log10(np.abs(x).max() + 1e-9):.1f} dBFS, over full scale {(np.abs(x) > 1).sum()}, integrated {loud(x)[1]:.1f} LUFS, silent {np.mean(np.abs(x).max(1) < 1e-6) * 100:.1f} %")
L = [(t, n) for t, n in lab if a.a <= t < end] + [(end, "")]
if not a.quiet:
    for (t, n), (t1, _) in zip(L[:-1], L[1:]):
        s = x[int((t - a.a) * fs):int((t1 - a.a) * fs)]
        if len(s) < fs // 10:
            continue
        mx, mean = loud(s)
        P = np.abs(np.fft.rfft(s.mean(1) * np.hanning(len(s)))) ** 2
        c = np.cumsum(P) / P.sum()
        f = np.fft.rfftfreq(len(s), 1 / fs)
        lr = 10 * np.log10((s[:, 0] ** 2).mean() / ((s[:, 1 % s.shape[1]] ** 2).mean() + 1e-15) + 1e-15)
        print(f"{t:7.2f}  max {mx:6.1f}  mean {mean:6.1f} LUFS  peak {20 * np.log10(np.abs(s).max() + 1e-9):6.1f}  {f[np.searchsorted(c, .1)]:5.0f}/{f[np.searchsorted(c, .5)]:5.0f}/{f[np.searchsorted(c, .9)]:5.0f} Hz  L-R {lr:5.1f}  {n}")
if a.out:
    rows = max(1, int(np.ceil((end - a.a) / a.row)))
    fig, ax = plt.subplots(rows, 1, figsize=(20, 2.7 * rows), squeeze=False, layout="constrained")
    ed = np.geomspace(30, 18000, 201)
    nw = 4096
    F = np.fft.rfftfreq(nw, 1 / fs)
    ix = np.searchsorted(F, ed)
    m = x.mean(1)
    for r in range(rows):
        s = m[int(r * a.row * fs):int((r + 1) * a.row * fs)]
        hop = max(256, int(a.row * fs / 1500))
        st = np.arange(0, max(1, len(s) - nw), hop)
        img = np.zeros((200, len(st)), np.float32)
        for j, q in enumerate(st):
            w = s[q:q + nw]
            P = np.abs(np.fft.rfft(w * np.hanning(len(w)), nw)) ** 2
            c = np.concatenate([[0], np.cumsum(P)])
            img[:, j] = (c[np.maximum(ix[1:], ix[:-1] + 1)] - c[ix[:-1]]) / np.maximum(1, ix[1:] - ix[:-1])
        t0 = a.a + r * a.row
        q = ax[r][0]
        q.imshow(10 * np.log10(img + 1e-12), origin="lower", aspect="auto", vmin=-55, vmax=35, cmap="magma", extent=(t0, t0 + len(st) * hop / fs, 0, 200))
        tk = (50, 100, 200, 500, 1000, 2000, 5000, 10000)
        q.set_yticks(np.interp(tk, ed, np.arange(201)), [f"{f // 1000}k" if f >= 1000 else str(f) for f in tk])
        q.set_xlim(t0, t0 + a.row)
        k = 0
        for t, n in lab:
            if t0 <= t < t0 + a.row and a.a <= t < end:
                q.axvline(t, color="w", lw=0.4)
                q.text(t + 0.03, 190 - 16 * (k % 3), n[:34], color="w", fontsize=7, va="top")
                k += 1
        q.tick_params(labelsize=7)
    fig.savefig(a.out, dpi=75)
