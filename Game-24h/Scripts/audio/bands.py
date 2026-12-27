"""octave band energies relative to the loudest band, centroid, crest: python bands.py glob ..."""
import sys, glob, numpy as np, soundfile as sf
from core import OUT
C = [31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
print(" " * 34 + "".join(f"{c:6d}" for c in C) + "   cent  crest")
for g in sys.argv[1:]:
    for f in sorted(glob.glob(str(OUT / "*" / (g + ".wav")))):
        x, sr = sf.read(f); m = x if x.ndim == 1 else x.mean(1); P = np.abs(np.fft.rfft(m)) ** 2; F = np.fft.rfftfreq(len(m), 1 / sr)
        b = np.array([P[(F >= c / 1.414) & (F < c * 1.414)].sum() for c in C]) + 1e-20; b = 10 * np.log10(b / b.max())
        print(f"{f.replace(chr(92), '/').split('/')[-1][:-4]:34s}" + "".join(f"{v:6.0f}" for v in b) + f"{(F * P).sum() / P.sum():7.0f}{20 * np.log10(np.abs(x).max() / np.sqrt((x ** 2).mean())):6.1f}")
