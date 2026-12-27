"""Contact sheet of a body test without rendering: stick figures from -run=DinoBodyTest.

    python Assets/dinos/common/stick.py <dir> <test> <out.png> [t0 t1] [--n 16] [--top]
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("dir"); ap.add_argument("test"); ap.add_argument("out"); ap.add_argument("t", nargs="*", type=float)
ap.add_argument("--n", type=int, default=16); ap.add_argument("--top", action="store_true"); ap.add_argument("--front", action="store_true")
a = ap.parse_args()
rig = json.loads((Path(a.dir) / "rig.json").read_text())
names, par, hip = rig["names"], rig["parent"], rig["hip"] * rig["scale"]
raw = np.fromfile(Path(a.dir) / f"{a.test}.f32", np.float32)
w = 15 + 3 * len(names) + 3
raw = raw.reshape(-1, w)
t0, t1 = (a.t + [0, 1e9])[:2] if len(a.t) == 2 else (raw[0, 0], raw[-1, 0])
m = raw[(raw[:, 0] >= t0) & (raw[:, 0] <= t1)]
idx = np.linspace(0, len(m) - 1, a.n).astype(int)
cols = 4
fig, ax = plt.subplots((a.n + cols - 1) // cols, cols, figsize=(cols * 5, (a.n + cols - 1) // cols * 2.9))
skip = ("claw", "digit", "bulge", "lid", "eye", "tongue")
for q, i in zip(ax.flat, idx):
    r = m[i]
    P = r[15:15 + 3 * len(names)].reshape(-1, 3)
    yaw = np.radians(r[4])
    c, s = np.cos(yaw), np.sin(yaw)
    L = (P - r[1:4]) @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    u, v = (0, 1) if a.top else (1, 2) if a.front else (0, 2)
    for b, p in enumerate(par):
        if p < 0 or names[b].startswith(skip) or names[p] == "root":
            continue
        n = names[b]
        col = "k"
        if n.endswith("_l"): col = "tab:blue"
        if n.endswith("_r"): col = "tab:red"
        q.plot(L[[p, b], u], L[[p, b], v], color=col, lw=2.2 if col == "k" else 3, zorder=1 if n.endswith("_l") else 2, solid_capstyle="round")
    mz = (r[-3:] - r[1:4]) @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    hd = L[names.index("head")]
    q.plot([hd[u], mz[u]], [hd[v], mz[v]], color="tab:green", lw=5)
    for k, (lo, on) in enumerate(((8, 7), (10, 9), (12, 11), (14, 13))):
        n = ("foot_l", "foot_r", "finger_l", "finger_r")[k]
        if n in names and r[on] > 0.5:
            f = L[names.index(n)]
            q.plot([f[u]], [f[v] - (8 if v == 2 else 0)], "^", color="tab:orange", ms=4 + 7 * r[lo])
    q.set_xlim(-2.6 * hip, 3.0 * hip); q.set_aspect("equal")
    q.set_ylim((-1.4 * hip, 1.4 * hip) if a.top else (-0.45 * hip, 2.1 * hip))
    if a.front: q.set_xlim(-1.6 * hip, 1.6 * hip)
    if v == 2: q.axhline(0, color="0.7", lw=0.8)
    q.set_title(f"t {r[0]:.2f}  v {r[5]:.2f}  x {r[1] / 100:.2f}  yaw {r[4]:.0f}", fontsize=9)
    q.tick_params(labelsize=6)
fig.tight_layout()
fig.savefig(a.out, dpi=62)
