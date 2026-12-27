"""Pictures and numbers of recorded sound scenes:  python Scripts/audio_rt/analyse.py Work/snd/out forest_day storm ...  -> <name>.png and a table"""
import sys, re
from pathlib import Path
import numpy as np, soundfile as sf
from scipy import signal
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
def kw(x, sr): return signal.sosfilt([[1.53512485958697, -2.69169618940638, 1.19839281085285, 1, -1.69065929318241, .73248077421585], [1, -2, 1, 1, -1.99004745483398, .99007225036621]], x, axis=0)
def loud(x, sr, w=.4, h=.05):
    c = np.concatenate([[0], np.cumsum((kw(x, sr) ** 2).sum(1))]); b, s = int(w * sr), int(h * sr); i = np.arange(0, len(x) - b, s); return (i + b / 2) / sr, -.691 + 10 * np.log10((c[i + b] - c[i]) / b + 1e-12)
def marks(p): return [(float(l.split(" ", 1)[0]), l.split(" ", 1)[1]) for l in p.read_text(encoding="utf-8-sig").splitlines() if " " in l] if p.exists() else []
if __name__ == "__main__":
    D = Path(sys.argv[1])
    for n in sys.argv[2:] or [p.stem for p in sorted(D.glob("*.wav"))]:
        x, sr = sf.read(D / f"{n}.wav", always_2d=True); t, l = loud(x, sr); M = marks(D / f"{n}.txt")
        hop = int(.01 * sr); r = np.sqrt(np.add.reduceat((x ** 2).sum(1), np.arange(0, len(x), hop)) / hop); z = r < 1e-6; runs = np.diff(np.flatnonzero(np.diff(np.r_[0, z, 0]))) [::2] if z.any() else np.array([0])
        jump = np.abs(np.diff(x, axis=0)).max(); c = np.corrcoef(x[:, 0], x[:, 1])[0, 1]
        print(f"{n:14s} {len(x)/sr:6.1f}s  LUFS median {np.median(l):6.1f} min {l.min():6.1f} max {l.max():6.1f}  peak {20*np.log10(np.abs(x).max()+1e-9):6.1f} dBFS  clipped {(np.abs(x)>.999).sum()}  gaps>10ms {(runs>1).sum()} longest {runs.max()*10} ms  step {jump:.3f}  L/R corr {c:.2f}  L-R {10*np.log10((x[:,0]**2).mean()/((x[:,1]**2).mean()+1e-20)+1e-20):.1f} dB")
        f, tt, S = signal.spectrogram(x.sum(1), sr, "hann", 4096, 3072 if len(x) / sr < 70 else 0); fig, ax = plt.subplots(3, 1, figsize=(16, 9), sharex=True, gridspec_kw=dict(height_ratios=[4, 1.5, 1]))
        ax[0].pcolormesh(tt, f[1:], 10 * np.log10(S[1:] + 1e-14), vmin=-125, vmax=-45, cmap="magma", shading="auto", rasterized=True); ax[0].set_yscale("log"); ax[0].set_ylim(25, 20000); ax[0].set_title(n)
        ax[1].plot(t, l); ax[1].set_ylabel("LUFS 0.4 s"); ax[1].grid(); ax[2].plot(np.arange(0, len(x), 48) / sr, x[::48], lw=.4); ax[2].set_ylim(-1, 1)
        for a, m in M[:60]: ax[1].axvline(a, c="r", lw=.5); ax[1].text(a, l.min(), m, rotation=90, fontsize=7)
        fig.tight_layout(); fig.savefig(D / f"{n}.png", dpi=62); plt.close(fig)
