"""Real terrain and trunks for the fast simulation: Content/Data/world.bin, forest.dfor -> Work/ai/ground.bin (3 m grid), Work/ai/trunks.bin (x, y, r cm).

    python Scripts/ai/ground.py          run again after the terrain or the planting changed; delete ground.bin to get the synthetic stand-in back
"""
import json, struct, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; W = ROOT / "Work/ai"; N = 1008; Z = ["oldforest", "youngforest", "aspen", "willow", "meadow", "gravel", "rock", "marsh", "camp"]
f = open(ROOT / "Content/Data/world.bin", "rb"); magic, ver, ng, nl, pl = struct.unpack("<IIiiq", f.read(24)); G = {}
for _ in range(ng): h = struct.unpack("<16siffiffq", f.read(48)); G[h[0].split(b"\0")[0].decode()] = h[1:]
print({k: v[:2] for k, v in G.items()})
T = [np.uint8, np.int8, np.uint16, np.int16, np.float32]; c = (np.arange(N) + 0.5) * 300.0 - 151200.0

def grid(name, near=False):
    n, step, org, ty, sc, of, pos = G[name]; f.seek(pos); a = np.fromfile(f, T[ty], n * n).reshape(n, n); x = (c - org) / step
    if near: i = np.clip(np.round(x).astype(int), 0, n - 1); return a[np.ix_(i, i)].astype(np.float32) * sc + of, a[np.ix_(i, i)]
    i = np.clip(np.floor(x).astype(int), 0, n - 2); u = np.clip(x - i, 0, 1).astype(np.float32); b = lambda p, q: a[np.ix_(p, q)].astype(np.float32)
    r = b(i, i) * (1 - u)[:, None] * (1 - u)[None] + b(i + 1, i) * u[:, None] * (1 - u)[None] + b(i, i + 1) * (1 - u)[:, None] * u[None] + b(i + 1, i + 1) * u[:, None] * u[None]; return r * sc + of

z = grid("height"); wz, raw = grid("water_z", True); dep = np.where(raw == 65535, 0, np.maximum(0, wz - z)); gx, gy = np.gradient(z, 300.0); slope = np.degrees(np.arctan(np.hypot(gx, gy))); flow = np.hypot(grid("flow_x"), grid("flow_y")) * 0.01
names = {k.lower().replace("z_", ""): k for k in G if k.startswith("z_")}; print("zones", names); best = np.zeros((N, N), np.float32) + 0.05; zone = np.full((N, N), 5, np.uint8)
for i, n in enumerate(Z):
    if n in names: w = grid(names[n]); m = w > best; best[m] = w[m]; zone[m] = i + 1
with open(W / "ground.bin", "wb") as o:
    for a in (z, dep, np.where(dep > 5, 0, slope), grid("canopy"), grid("trail") * 0.01, flow): np.clip(a, -1e9, 1e9).astype("<f4").tofile(o)
    zone.tofile(o)
print("height", z.min() / 100, z.max() / 100, "wet", (dep > 12).mean().round(3), "deepest", dep.max() / 100, "zones", np.bincount(zone.ravel(), minlength=10) / N / N)
sys.path.insert(0, str(ROOT / "Scripts/foliage")); import forestio
P = []
for t in forestio.load(ROOT / "Content/Data/forest.dfor"):
    for k in t.get("capsules", []):
        d = t["data"]; q = d["q"] / 32767.0; a, b = np.array(k["a"], float), np.array(k["b"], float); L = np.hypot(*(b - a)[:2])
        for s in np.linspace(0, 1, max(1, int(L / 0.8) + 1)):  # logs as rows of circles
            v = (a + (b - a) * s)[None] * d["s"][:, None]; u, w = q[:, :3], q[:, 3:4]; tt = 2 * np.cross(u, v); r = d["p"] + v + w * tt + np.cross(u, tt); P.append(np.stack([r[:, 0] * 100, r[:, 1] * 100, k["r"] * d["s"] * 100 * (-1 if L > 2 and abs(b[2] - a[2]) < 0.6 * L else 1)], 1))   # logs: negative radius
P = np.concatenate(P).astype("<f4") if P else np.zeros((0, 3), "<f4"); P = P[np.abs(P[:, 2]) >= 5]; P.tofile(W / "trunks.bin"); print(len(P), "trunks,", (P[:, 2] < 0).sum(), "of them pieces of logs, radius cm", np.percentile(np.abs(P[:, 2]), [5, 50, 95]).round(1))
