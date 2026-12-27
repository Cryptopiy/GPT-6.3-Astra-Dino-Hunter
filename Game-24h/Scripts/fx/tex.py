"""Small helper textures: tile noise. python Scripts/fx/tex.py"""
import numpy as np, cv2
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
def fbm(n, base, octs, seed):
    f = np.fft.fftfreq(n) * n; k = np.hypot(*np.meshgrid(f, f)); R = np.random.default_rng(seed)
    amp = np.where((k >= base) & (k < base * 2 ** octs), 1 / np.maximum(k, 1) ** 1.6, 0); s = np.fft.ifft2(np.fft.fft2(R.normal(size=(n, n))) * amp).real
    r = np.argsort(np.argsort(s.ravel())).reshape(n, n) / (n * n - 1); return .5 + (r - .5) * .98
im = np.stack([fbm(256, 2, 5, 1), fbm(256, 4, 5, 2), fbm(256, 12, 4, 3)], -1)
cv2.imwrite(str(ROOT / "Source_Assets/fx/T_FxNoise_M.png"), (im[..., ::-1] * 255 + .5).astype(np.uint8)); print("noise ok")
