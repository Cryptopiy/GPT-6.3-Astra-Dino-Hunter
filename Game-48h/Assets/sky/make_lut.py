"""The finish of the picture as a 16^3 lookup table (applied by the tone mapper on display colour).
The physical sky of the engine turns out teal and sunlit leaves neon lime; the references have a clean blue sky and olive to deep green leaves.
Run: python Assets/sky/make_lut.py            writes DinoHunter/Content/WorldData/look.lut (256 x 16 BGRA, read by ADinoSky at start)
     python Assets/sky/make_lut.py in.png out.png   applies the table to a picture for a preview
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parents[2] / "DinoHunter/Content/WorldData/look.lut"
M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]])
M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099], [0.0259040371, 0.7827717662, -0.8086757660]])


def lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4)


def enc(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def lab(c):
    return np.cbrt(lin(c) @ M1.T) @ M2.T


def rgb(o):
    return enc(((o @ np.linalg.inv(M2).T) ** 3) @ np.linalg.inv(M1).T)


def bump(h, a, b, soft):
    """1 between a and b degrees, soft edges outside."""
    return np.clip((h - a) / soft + 1, 0, 1) * np.clip((b - h) / soft + 1, 0, 1)


def grade(c):
    o = lab(c)
    L, C, H = o[..., 0], np.hypot(o[..., 1], o[..., 2]), np.degrees(np.arctan2(o[..., 2], o[..., 1])) % 360
    known = np.clip((C - 0.012) / 0.03, 0, 1)
    sky = bump(H, 205, 238, 18) * known * np.clip((L - 0.46) / 0.14, 0, 1)      # light tones only: deep water keeps its green
    H2 = H + 14 * sky
    C2 = C * (1 + 0.22 * sky)
    lime = bump(H, 116, 140, 10) * known * np.clip((L - 0.42) / 0.2, 0, 1) * np.clip((C - 0.09) / 0.06, 0, 1)
    C2 = C2 * (1 - 0.20 * lime)
    L2 = L - 0.030 * lime
    H2 = H2 - 5 * lime
    mint = bump(H, 146, 172, 12) * known          # bluish greens of shaded leaves
    H2 = H2 - 11 * mint
    C2 = C2 * (1 - 0.12 * mint)
    r = np.radians(H2)
    return rgb(np.stack([L2, C2 * np.cos(r), C2 * np.sin(r)], -1))


if __name__ == "__main__":
    if len(sys.argv) == 3:
        Image.fromarray((grade(np.asarray(Image.open(sys.argv[1]).convert("RGB")) / 255.0) * 255 + 0.5).astype(np.uint8)).save(sys.argv[2])
    else:
        a = np.linspace(0, 1, 16)
        t = np.zeros((16, 256, 3))
        for b in range(16):
            t[:, b * 16:b * 16 + 16, 0] = a[None, :]
            t[:, b * 16:b * 16 + 16, 1] = a[:, None]
            t[:, b * 16:b * 16 + 16, 2] = a[b]
        OUT.parent.mkdir(parents=True, exist_ok=True)
        q = (grade(t) * 255 + 0.5).astype(np.uint8)
        np.dstack([q[..., ::-1], np.full(q.shape[:2], 255, np.uint8)]).tofile(OUT)
        print(OUT)
