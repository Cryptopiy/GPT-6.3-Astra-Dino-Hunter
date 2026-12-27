"""Stand-in land for /Game/Nature/L_NatureTest: same geography as Docs/WORLD.md, rough. -> Source_Assets/nature/test_*.dmesh, test_scatter.json, Content/Data/nature_test.bin"""
import sys, json, struct, numpy as np
from pathlib import Path
from scipy import ndimage
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "Tools")); import dmesh
O = R / "Source_Assets/nature"; rng = np.random.default_rng(5)
g = [rng.standard_normal((256, 256)) for _ in range(9)]


def noise(x, y, scale, k):
    u, v = x / scale + 40.3 * k, y / scale + 17.7 * k; return ndimage.map_coordinates(g[k % 9], [u % 256, v % 256], order=3, mode="grid-wrap")


def ridged(x, y, s, k): return 1 - np.abs(noise(x, y, s, k)) / 1.1


def height(x, y):
    h = 14 + 10 * noise(x, y, 420, 0) + 3 * noise(x, y, 120, 1) + .5 * noise(x, y, 25, 2) + .10 * noise(x, y, 5, 3)
    r = np.hypot(x, y); h += np.clip((r - 1100) / 900, 0, 1) ** 1.5 * (230 + 90 * noise(x, y, 900, 4) + 45 * noise(x, y, 260, 5))
    # lake basin
    wob = 1 + .16 * noise(x, y, 260, 6); d = np.hypot((x + 650) / 430, (y + 400) / 330) / wob
    k = np.clip((d - .98) / .55, 0, 1); h = h * k * k * (3 - 2 * k) + np.where(d < 1, -22 * np.clip(1 - d, 0, 1) ** .6 - .25, .9 * np.clip((d - .98) * 6, 0, 1)) * (1 - k * k * (3 - 2 * k))
    # gap in the rim towards the peaks
    a = np.arctan2(y, x); gap = np.exp(-(np.angle(np.exp(1j * (a - np.arctan2(-2300, -5800)))) / .40) ** 2) * np.clip((r - 900) / 500, 0, 1); h = h * (1 - .72 * gap)
    for px, py, ph, w in ((-5650, -1700, 1550, 1500), (-6050, -3000, 1380, 1450), (-5850, -2350, 1000, 1500), (-6900, 500, 800, 2100), (-6500, -5200, 780, 2100)):
        q = np.hypot(x - px, y - py) / w; c = np.clip(1 - q, 0, 1)
        m = ph * c ** 1.25 * (1 + .30 * (ridged(x, y, 420, 7) - .6) * (q + .25) + .14 * (ridged(x, y, 140, 8) - .6)); h = np.maximum(h, m + h * .15 * (c > 0))
    far = np.clip((r - 2200) / 2500, 0, 1); h += far * (150 + 130 * noise(x, y, 1500, 2) + 60 * noise(x, y, 520, 3)) * (np.hypot(x + 5850, y + 2350) > 900)
    return h


def H1(x, y): return float(height(np.array([float(x)]), np.array([float(y)]))[0])


def grid(x0, x1, y0, y1, n, hole=None):
    X, Y = np.meshgrid(np.linspace(x0, x1, n), np.linspace(y0, y1, n), indexing="ij"); Z = height(X, Y)
    I = np.arange(n * n).reshape(n, n); a, b, c, d = I[:-1, :-1].ravel(), I[1:, :-1].ravel(), I[1:, 1:].ravel(), I[:-1, 1:].ravel()
    if hole:
        cx = (X[:-1, :-1] + X[1:, 1:]).ravel() / 2; cy = (Y[:-1, :-1] + Y[1:, 1:]).ravel() / 2; k = ~((np.abs(cx) < hole) & (np.abs(cy) < hole)); a, b, c, d = a[k], b[k], c[k], d[k]
    return np.stack([X, Y, Z], -1).reshape(-1, 3), np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])


def save(name, P, T):  # world axes here: x north, y east (left handed) -> file: y left
    P = P.copy(); P[:, 1] *= -1; T = T[:, ::-1]; dmesh.save(O / name, P, T, UV0=P[:, :2] / 10, materials=["Ground"])


P, T = grid(-1600, 1600, -1600, 1600, 1201); save("test_near.dmesh", P, T)
P, T = grid(-12000, 12000, -12000, 12000, 1201, hole=1580); save("test_far.dmesh", P, T)
# a boulder
u, v = np.meshgrid(np.linspace(0, 2 * np.pi, 65), np.linspace(0, np.pi, 33), indexing="ij"); S = np.stack([np.cos(u) * np.sin(v), np.sin(u) * np.sin(v), np.cos(v)], -1)
r = 1 + .13 * np.sin(S[..., 0] * 3 + 1) + .1 * np.sin(S[..., 1] * 5) + .05 * np.sin(S[..., 2] * 9 + S[..., 0] * 7); B = (S * r[..., None] * [1.2, .9, .7]).reshape(-1, 3)
I = np.arange(65 * 33).reshape(65, 33); a, b, c, d = I[:-1, :-1].ravel(), I[1:, :-1].ravel(), I[1:, 1:].ravel(), I[:-1, 1:].ravel()
T = np.concatenate([np.stack([a, c, b], 1), np.stack([a, d, c], 1)]); dmesh.save(O / "test_rock.dmesh", B, T, UV0=np.stack([u, v], -1).reshape(-1, 2), materials=["Ground"])
# far tree: three crossed ragged cones of needles sheets, about 24 m, used in thousands
V, F = [], []
for k in range(26):
    z = 2.0 + k * .86; rad = 4.2 * (1 - k / 27) ** .85 + .12; n = 11
    for j in range(n):
        a = 2 * np.pi * (j + rng.random()) / n; L = rad * rng.uniform(.75, 1.15); w = .30 * L + .12; dx, dy = np.cos(a), np.sin(a); s = len(V)
        V += [[0, 0, z + .5], [dx * L * .55 - dy * w, dy * L * .55 + dx * w, z - .12 * L], [dx * L, dy * L, z - .42 * L], [dx * L * .55 + dy * w, dy * L * .55 - dx * w, z - .12 * L]]; F += [[s, s + 1, s + 2], [s, s + 2, s + 3]]
nl = len(F)
for j in range(7):
    a, b = 2 * np.pi * j / 7, 2 * np.pi * (j + 1) / 7; s = len(V); V += [[.3 * np.cos(a), .3 * np.sin(a), -.6], [.3 * np.cos(b), .3 * np.sin(b), -.6], [.02, 0, 23]]; F += [[s, s + 1, s + 2]]
V = np.array(V); F = np.array(F); N = V * [1, 1, 0] + [0, 0, 2.5]; N /= np.linalg.norm(N, axis=1, keepdims=True)
dmesh.save(O / "test_tree.dmesh", V, F, N=N, UV0=V[:, :2], MAT=np.r_[np.zeros(nl, int), np.ones(len(F) - nl, int)], materials=["Leaf", "Bark"])

# scatter
def field(x, y): return noise(x, y, 170, 5) + .4 * noise(x, y, 60, 1)
def pick(n, ext, minr=0):
    x, y = rng.uniform(-ext, ext, n), rng.uniform(-ext, ext, n); h = height(x, y); e = 4.
    s = np.hypot(height(x + e, y) - h, height(x, y + e) - h) / e
    k = (h > 1.0) & (s < 1.1) & (h < 620) & (np.hypot(x, y) > minr) & (field(x, y) > -.55); return np.stack([x, y, h], 1)[k]
CAM = np.array([-165., -260.]); LOOK = np.radians(197)
far = np.concatenate([pick(60000, 1600), pick(50000, 5200, 1700)])
def clear(p):  # keep the view from the lake camera open, thin forest near it
    d = p[:, :2] - CAM; r = np.hypot(*d.T); a = np.abs(np.angle(np.exp(1j * (np.arctan2(d[:, 1], d[:, 0]) - LOOK)))); return ~((r < 300) & (a < .55)) & (r > 7)
far = far[clear(far)]; near = pick(9000, 130 + 0) * 0
# hero trees (engine conifers) in a ring around the lake camera
x = CAM[0] + rng.uniform(-75, 75, 700); y = CAM[1] + rng.uniform(-75, 75, 700); near = np.stack([x, y, height(x, y)], 1); near = near[(near[:, 2] > .6)]; near = near[clear(near)]
keep = []
for p in near:
    if all(np.hypot(*(p - q)[:2]) > 6.0 for q in keep): keep.append(p)
near = np.array(keep)[:150]; far = far[np.hypot(far[:, 0] - CAM[0], far[:, 1] - CAM[1]) > 80]
x = CAM[0] + rng.normal(0, 18, 60); y = CAM[1] + rng.normal(0, 18, 60); rocks = np.stack([x, y, height(x, y)], 1)
cam = [*CAM, H1(*CAM)]
json.dump({"near": np.round(near, 2).tolist(), "far": np.round(far, 2).tolist(), "rocks": np.round(rocks, 2).tolist(), "cam": cam, "river": [640., 620., H1(640, 620)], "forest": [150., -950., H1(150, -950)]}, open(O / "test_scatter.json", "w"))
print("trees", len(near), len(far), "cam", cam)
# nature map: R mist floor /100 m, G mist weight, B crown cover
n = 512; ax = (np.arange(n) + .5) / n * 3024 - 1512; X, Y = np.meshgrid(ax, ax, indexing="ij"); H = height(X, Y)
fl = np.maximum(ndimage.gaussian_filter(ndimage.minimum_filter(np.maximum(H, 0), 25), 9), 0); wt = np.clip(1.25 - (H - 0) / 26, 0, 1); wt = ndimage.gaussian_filter(wt, 4)
cn = np.zeros((n, n)); f = np.concatenate([far[:, :2], near[:, :2]]); ii = ((f + 1512) / 3024 * n).astype(int); ok = ((ii >= 0) & (ii < n)).all(1); np.add.at(cn, (ii[ok, 0], ii[ok, 1]), 1); cn = np.clip(ndimage.gaussian_filter(cn, 2.2) * 5, 0, 1)
B8 = lambda a: (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)
img = np.stack([B8(cn), B8(wt), B8(fl / 100), np.zeros((n, n), np.uint8) + 255], -1).transpose(1, 0, 2)  # texture u = x (north), v = y (east), BGRA
(R / "Content/Data").mkdir(parents=True, exist_ok=True); (R / "Content/Data/nature_test.bin").write_bytes(struct.pack("<iifi", 0x4D54414E, n, 1512., 0) + img.tobytes()); print("map ok")
