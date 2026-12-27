"""Are the animals audible? Band levels (dBFS) of a probe clip in time with the events of the scene.   python Scripts/ai/sound_probe.py p2 triF16 [step s]"""
import subprocess, sys, numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import probe
from scipy.signal import butter, sosfiltfilt
o, sc = sys.argv[1:3]; st = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0; S = probe.scenes(o); k = list(S); t0 = S[sc][0]; i = k.index(sc); t1 = S[k[i + 1]][0] if i + 1 < len(k) else t0 + 60
x = np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(t0), "-t", str(t1 - t0), "-i", str(probe.F / o / "s.mp4"), "-f", "f32le", "-ac", "1", "-ar", "48000", "-"], capture_output=True).stdout, "<f4")
B = {"30-120": (30, 120), "120-600": (120, 600), "600-2k": (600, 2000), "2k-9k": (2000, 9000)}; n = int(48000 * st); L = {}
for b, (lo, hi) in B.items(): y = sosfiltfilt(butter(4, [lo, hi], "band", fs=48000, output="sos"), x); m = len(y) // n; L[b] = 10 * np.log10((y[:m * n].reshape(m, n) ** 2).mean(1) + 1e-12)
print("   t  " + "  ".join(f"{b:>7s}" for b in B), "events"); E = [e for e in S[sc][1] if e["type"] not in ("trail", "rifle", "alarm")]
for j in range(m):
    ev = "; ".join(f"{e['type']}:{str(e['data'].get('what') or e['data'].get('autopilot') or '')[:34]}" for e in E if j * st <= e["t"] - t0 < (j + 1) * st)
    print(f"{j*st:5.1f} " + "  ".join(f"{L[b][j]:7.1f}" for b in B), ev[:120])
