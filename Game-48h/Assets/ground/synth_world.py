"""A small synthetic world in the format of Content/WorldData, for testing the ground without the real terrain.

    python Assets/ground/synth_world.py            # 1017 x 1017 m -> _scratch/ground/world
    python Assets/ground/synth_world.py --full     # 4065
West (Y < 0): forest with a trail; middle: river with gravel bars and sand; east: meadow, then an aspen slope; north-east corner: steep rock.
"""
import json
import sys
from pathlib import Path

import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from splat import noise_fbm, SURF
import cv2

ROOT = Path(__file__).resolve().parents[2]
full = "--full" in sys.argv
n = 4065 if full else 1017
O = ROOT / ("_scratch/ground/world_full" if full else "_scratch/ground/world")
O.mkdir(parents=True, exist_ok=True)
half = (n - 1) / 2
c = np.arange(n) - half
X, Y = np.meshgrid(c, c)          # X = column, Y = row
f = lambda s, first, o=6: cv2.resize(noise_fbm(1024, o, first, s).astype(np.float32), (n, n), interpolation=cv2.INTER_CUBIC)
ss = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
h = 1.6 * f(21, 3, 4) + 0.35 * f(22, 24, 4) + 0.05 * f(23, 90, 3)
ry = 40 * np.sin(X / 130) + 14 * np.sin(X / 47)               # river line
d = np.abs(Y - ry - 60)
h = h * (0.3 + 0.7 * ss(20, 80, d)) + 2.2 * ss(14, 60, d) - 1.6 * (1 - ss(5, 24, d))
h += 55 * ss(180, 480, Y) + 60 * ss(260, 330, Y) * ss(180, 260, X) + 4 * f(25, 12, 6) * ss(200, 300, Y) * ss(160, 240, X)
ty = -90 + 26 * np.sin(X / 60) + 9 * np.sin(X / 23)
td = np.abs(Y - ty)
trail = 1 - ss(0.7, 2.2, td + 0.35 * f(26, 60, 3))
h = h - 0.22 * trail
wl = 0.35 - 1.6 + 0 * h
water = np.where((h < wl) & (d < 40), wl, -1e9)
S = np.full(h.shape, SURF["Grass"], np.uint8)
S[(Y < 5 + 12 * f(27, 6)) & (d > 45)] = SURF["ForestFloor"]
S[(d < 42 + 7 * f(28, 10))] = SURF["Gravel"]
S[(d < 26) & (f(29, 14) > 1.0)] = SURF["Sand"]
S[(S == 0) & (f(30, 16) > 1.2)] = SURF["Moss"]
gy, gx = np.gradient(h)
S[np.hypot(gx, gy) > 0.8] = SURF["Rock"]
S[trail > 0.45] = SURF["Mud"]
off, sc = -10600.0, 0.78125
raw = np.clip(np.round((h * 100 - off) / sc), 1, 65535).astype(np.uint16)
m = (n - 1) // 2 + 1
half2 = lambda a: a[::2, ::2]
raw.tofile(O / "height.r16")
np.where(water > -1e8, np.round((water * 100 - off) / sc), 0).astype(np.uint16)[::2, ::2].tofile(O / "water.r16")
u8 = lambda a: (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
half2(S).tofile(O / "surface.r8")
forest = (S == 0) | (S == 5) | ((S == 1) & (Y < 0))
half2(u8(0.8 * cv2.GaussianBlur(forest.astype(np.float32), (0, 0), 4))).tofile(O / "canopy.r8")
half2(u8(forest * 0.5)).tofile(O / "under.r8")
half2(u8(trail)).tofile(O / "trail.r8")
np.zeros((m, m, 2), np.int8).tofile(O / "flow.rg8s")
for p in ("Lake", "River", "OldForest", "AspenSlope", "Meadow", "Camp"):
    half2(u8(ss(170, 230, Y) * (X < 150)) if p == "AspenSlope" else np.zeros_like(S)).tofile(O / f"habitat_{p}.r8")
(O / "world.json").write_text(json.dumps(dict(height_res=n, height_step_cm=100.0, height_scale_cm=sc, height_offset_cm=off, mask_res=m, mask_step_cm=200.0,
                                             views=[], places=dict(Camp=[0, 0]))))
cv2.imwrite(str(O / "map.png"), (np.dstack([S * 36, u8(trail), u8((h - h.min()) / (h.max() - h.min()))])))
# spots for the test pictures
def z(x, y): return float(h[int(y + half), int(x + half)])
k = int(half)
print("trail at x=0:", ty[k, k], "river centre at x=0:", ry[k, k] + 60, "heights", z(0, ty[k, k]), z(0, 60), h.min(), h.max())
