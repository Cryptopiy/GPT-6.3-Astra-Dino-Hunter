import json
from functools import lru_cache
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
ZONES = ["Water", "OldForest", "YoungForest", "Aspen", "Willow", "Meadow", "Gravel", "Rock", "Marsh", "Camp"]
ZCOL = np.array([[74, 110, 138], [58, 82, 58], [82, 108, 74], [140, 146, 82], [116, 134, 84], [160, 162, 112], [172, 168, 158], [128, 124, 120], [96, 110, 92], [190, 150, 110]], float)
ALARM = ["calm", "attentive", "alarmed", "flight", "attack"]
ACOL = ["#4f9d55", "#e2c22f", "#f08a24", "#2f7fe0", "#d8322a"]
TCOL = {"idle": "#cfd6cf", "feed": "#8fc37e", "drink": "#5fb1d8", "rest": "#b9a7d6", "sleep": "#7f6bb0", "bathe": "#a47a50", "scratch": "#c9a06a", "play": "#f3b6d0", "spar": "#d977a8", "lead": "#2f9c95", "follow": "#7ccfc6",
        "explore": "#a9d36c", "watch": "#dfe08a", "regroup": "#5c9c6a", "assess": "#e2c22f", "move off": "#f0b060", "flee": "#2f7fe0", "look back": "#9cc3f2", "warn": "#f08a24", "charge": "#d8322a", "recover": "#e79a90", "guard": "#c45a1c",
        "freeze": "#f1e08a", "slip away": "#4a86c8", "shadow": "#8a3fa0", "track": "#b06fc0", "stalk": "#7a1f5a", "rush": "#d8322a", "eat carcass": "#7d2b20", "patrol": "#9bb4a4", "leave": "#8fb0d8", "down": "#555", "dead": "#111"}

@lru_cache(None)
def load_map(folder):
    b = (Path(folder) / "map.bin").read_bytes(); n = int(np.frombuffer(b, np.int32, 1)[0]); m = n * n; o = 4; r = {"n": n}
    for k in ("z", "depth"): r[k] = np.frombuffer(b, np.float32, m, o).reshape(n, n); o += 4 * m
    for k in ("slope", "trees", "under", "zone", "trail", "solid"): r[k] = np.frombuffer(b, np.uint8, m, o).reshape(n, n); o += m
    return r

def map_image(m):
    """RGB, row 0 = north (+X up, +Y right). Small arrays: this PC is short of memory."""
    z = (m["z"] * 0.01).astype(np.float32); sh = 0.78 + 0.55 * (np.gradient(z, 3.0, axis=1) * 0.5 - np.gradient(z, 3.0, axis=0) * 0.6); np.clip(sh, 0.45, 1.25, out=sh); wet = m["zone"] == 0
    sh[wet] = 1 - np.clip(m["depth"][wet] / 1500, 0, 0.45); t = (m["trail"] < 12) & ~wet; out = np.empty(z.shape + (3,), np.uint8)
    for k in range(3):
        c = ZCOL[:, k].astype(np.float32)[m["zone"]] * sh; c[t] = c[t] * 0.6 + (120, 96, 70)[k] * 0.4; out[..., k] = np.clip(c, 0, 255)
    return out[::-1]

EXT = (-1512, 1512, -1512, 1512)   # y0 y1 x0 x1 for imshow of map_image (horizontal = +Y east, vertical = +X north)

def load(f): return json.loads(Path(f).read_text(encoding="utf-8"))
