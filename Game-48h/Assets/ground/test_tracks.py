"""Hand-made contents of RT_Tracks for testing prints: a walk of a T. rex, a deinonychus and boots along a line.
    python Assets/ground/test_tracks.py X Y YAW out.f16      (metres, degrees) -> window of 40.96 m centred there; prints the -TrackWin value
Channels as the water worker defines them: depth cm, rim cm, trample 0..1, blood 0..1.
"""
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
X, Y, YAW, OUT = float(sys.argv[1]), float(sys.argv[2]), np.radians(float(sys.argv[3])), sys.argv[4]
N, S = 2048, 40.96
T = np.zeros((N, N, 4), np.float32)
o = np.array([X, Y]) - S / 2


def stamp(kind, along, side, yaw, length, depth, mirror=False):
    im = cv2.imread(str(ROOT / f"References/textures/track_{kind}_h.png"), 0).astype(np.float32)
    im = cv2.GaussianBlur(im, (0, 0), 3)
    if mirror:
        im = im[:, ::-1]
    v = im / 255 - 0.5
    v -= np.median(v)
    d = np.clip(-v / max(-v.min(), 1e-3) * 1.25, 0, 1) * depth
    r = np.clip(v / max(v.max(), 1e-3), 0, 1) * depth * 0.38
    f = np.array([np.cos(YAW), np.sin(YAW)])
    c = np.array([X, Y]) + f * along + np.array([-f[1], f[0]]) * side
    a = YAW + np.radians(yaw)
    fx, fy = np.cos(a), np.sin(a)
    n = im.shape[0]
    k = length / (0.93 * n) / (S / N)            # picture pixel -> window pixel; the toe points up in the picture
    # picture (u right, v down): up = forward, right = right of the animal (+Y when it looks along +X)
    M = np.array([[-fy * k, -fx * k, 0], [fx * k, -fy * k, 0]], np.float32)
    M[:, 2] = (c - o) / (S / N) - M[:, :2] @ np.array([n / 2, n / 2])
    for ch, q in ((0, d), (1, r)):
        T[..., ch] = np.maximum(T[..., ch], cv2.warpAffine(q, M, (N, N), flags=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR))


for i in range(-6, 7):
    stamp("rex", i * 1.75 + 0.4, 0.24 if i % 2 else -0.24, 6 if i % 2 else -6, 0.66, 13, i % 2 == 0)
for i in range(-14, 15):
    stamp("boot", i * 0.72, 1.05 + (0.11 if i % 2 else -0.11), 5 if i % 2 else -5, 0.31, 3.2, i % 2 == 0)
for i in range(-12, 13):
    stamp("raptor", i * 0.8 + 0.3, -1.15 + (0.09 if i % 2 else -0.09), 0, 0.24, 4.5, i % 2 == 0)
yy, xx = np.mgrid[0:N, 0:N]
pt = (np.dstack([xx, yy]) + 0.5) * (S / N) + o
f = np.array([np.cos(YAW), np.sin(YAW)])
q = pt - np.array([X, Y])
al, sd = q @ f, q @ np.array([-f[1], f[0]])
T[..., 2] = np.clip(1.2 - np.hypot(al - 9, sd - 5) / 2.2, 0, 1)
rng = np.random.default_rng(3)
B = np.zeros((N, N), np.float32)
for _ in range(90):
    p = ((np.array([X, Y]) + f * rng.normal(2.6, 0.8) + np.array([-f[1], f[0]]) * rng.normal(-0.9, 0.3) - o) / (S / N)).astype(int)
    cv2.circle(B, tuple(map(int, p)), int(rng.choice([1, 1, 1, 2, 3])), 1.0, -1, cv2.LINE_AA)
T[..., 3] = cv2.GaussianBlur(B, (0, 0), 0.7)
T.astype(np.float16).tofile(OUT)
print(f"-TrackWin={o[0] * 100:.1f},{o[1] * 100:.1f},{S * 100:.0f}")
