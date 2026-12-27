"""Small test reserve for the water: lake with a shallow north shore, river bend with a gravel bar and riffle, a stream with boulders.
Same file formats as Source_Assets/world (Docs/WORLD.md), own origin and step. Output: Work/water/world/  and Source_Assets/water/test_*.dmesh"""
import sys, json, os
import numpy as np
from scipy import ndimage as nd
from scipy.interpolate import CubicSpline
sys.path.insert(0, "Tools"); import dmesh
OUT = "Work/water/world"; os.makedirs(OUT, exist_ok=True); os.makedirs("Source_Assets/water", exist_ok=True)
N, C = 1441, 0.5; X0 = -420.0; Y0 = -420.0
x = X0 + C * np.arange(N); y = Y0 + C * np.arange(N)
X, Y = np.meshgrid(x, y, indexing="ij")
rng = np.random.default_rng(5)

def noise(scale, seed, octaves=4, gain=0.5):
    r = np.random.default_rng(seed); out = np.zeros((N, N)); a = 1
    for o in range(octaves):
        s = scale / 2 ** o / C
        g = r.standard_normal((int(N / s) + 4, int(N / s) + 4))
        out += a * nd.map_coordinates(g, np.meshgrid(np.arange(N) / s + 1, np.arange(N) / s + 1, indexing="ij"), order=3, mode="reflect"); a *= gain
    return out

def path(P, Z, step=0.5):
    P = np.array(P, float); t = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    s = np.arange(0, t[-1], step); q = CubicSpline(t, P)(s); z = np.interp(s, np.linspace(0, t[-1], len(Z)), Z)
    d = np.gradient(q, axis=0); d /= np.linalg.norm(d, axis=1, keepdims=True); return q, z, d, s

def dist(q):
    from scipy.spatial import cKDTree
    d, i = cKDTree(q).query(np.c_[X.ravel(), Y.ravel()], workers=8); return d.reshape(N, N), i.reshape(N, N)

# lake: x < shoreline(y); far shore around x = -330
shore = 6 * np.sin(Y / 37.) + 9 * np.sin(Y / 71. + 1) + noise(26, 1, 4) * 2.2
far = -330 + 25 * np.sin(Y / 60.) + noise(60, 2, 4) * 8
dn = X - shore; df = far - X
sh = np.maximum(dn, df)                                              # signed, negative in the lake (roughly metres)
dep = lambda s: np.where(s > -22, 0.045 * -s + 0.0006 * s * s, 1.28 + ( -s - 22) * 0.12)
lake = np.where(sh < 0, -np.minimum(dep(sh), 14), 0)
hill = np.where(sh > 0, 0.05 * sh + 0.4 * (1 - np.exp(-sh / 3.)) + 0.0009 * sh ** 2, 0)
H = lake + hill + noise(9, 3, 5, 0.55) * 0.07 * np.clip(1 + sh / 20, 0.25, 1) + noise(45, 4, 3) * np.clip(sh / 40, 0, 1) * 1.2
H = np.where(df > 0, H + df * 0.35, H)
wz = np.full((N, N), np.nan); fx = np.zeros((N, N)); fy = np.zeros((N, N)); lakemask = H < 0
wz[lakemask] = 0
strm = np.zeros((N, N))

# river
Rq, Rz, Rd, Rs = path([(230, 290), (190, 220), (150, 175), (120, 120), (75, 95), (30, 100), (-15, 92), (-60, 85)], [6.5, 4.9, 3.6, 2.3, 1.1, 0.25, 0, 0])
d, i = dist(Rq)
side = np.sign((X - Rq[i, 0]) * -Rd[i, 1] + (Y - Rq[i, 1]) * Rd[i, 0]) * d
half = 13 + 3 * np.sin(Rs[i] / 31.) + noise(15, 7, 3) * 0.9
u = side / half
prof = 0.62 + 0.28 * np.sin(Rs[i] / 23.) + 0.35 * u * np.sin(Rs[i] / 48. + .5)     # pools and riffles, deeper outer bank
bed = Rz[i] - np.clip(prof, 0.12, 1.2) * np.clip(1 - np.abs(u) ** 3.5, -2.5, 1)
bar = np.exp(-(((Rs[i] - 185) / 13) ** 2 + ((side - 3) / 3.6) ** 2)); bed += bar * 0.95       # gravel bar
bed += noise(3.0, 8, 4, 0.6) * 0.035
bank = Rz[i] + 0.5 + (np.abs(side) - half) * 0.10
w = np.clip((np.abs(side) - half * 1.02) / 14, 0, 1); w = w * w * (3 - 2 * w)
inl = (X > shore - 6)
Hr = np.where(np.abs(u) < 1.04, bed, np.minimum(bank, np.maximum(bed, bank)))
H = np.where(inl & (w < 1), Hr * (1 - w) + H * w, H)
rm = inl & (np.abs(u) < 1.25) & (H < Rz[i]) & (Rz[i] > 0.0)
wz[rm] = Rz[i][rm]
q = np.clip(1 - np.abs(u) ** 2.2, 0, 1)
slope = np.gradient(Rz, Rs)
dd = np.clip(Rz[i] - H, 0.05, None)
v = np.clip(2.6 * dd ** 0.6 * np.sqrt(np.clip(-slope[i], 0.0008, None) / 0.02) * (0.35 + 0.65 * q), 0, 2.4)
fx[rm] = (Rd[i, 0] * v)[rm]; fy[rm] = (Rd[i, 1] * v)[rm]
fade = np.clip((X - shore + 45) / 45, 0, 1) * np.exp(-(side / 18) ** 2)                    # the current dies out in the lake
lk = lakemask & (X < shore + 2); fx[lk] = (Rd[i, 0] * 0.55 * fade)[lk]; fy[lk] = (Rd[i, 1] * 0.55 * fade)[lk]

# stream
Sq, Sz, Sd, Ss = path([(180, -230), (140, -195), (118, -160), (85, -150), (60, -120), (28, -118), (-12, -105)], [11, 8.3, 6.5, 4.2, 2.4, .7, 0], 0.4)
Sz = np.minimum.accumulate(Sz + 0.12 * np.sin(Ss / 2.1)) ; Sz = nd.gaussian_filter1d(Sz, 2)
d, i = dist(Sq); hw = 1.7 + 0.5 * np.sin(Ss[i] / 5.) + noise(4, 9, 3) * 0.25
u = d / hw
bed = Sz[i] - 0.28 * np.clip(1 - u ** 3, -3, 1) + noise(1.5, 10, 3, .6) * 0.05
w = np.clip((d - hw * 1.1) / 6, 0, 1); w = w * w * (3 - 2 * w)
Hs = np.where(u < 1.1, bed, Sz[i] + 0.35 + (d - hw) * 0.06)
H = np.where((X > shore - 1) & (w < 1), Hs * (1 - w) + H * w, H)
sm = (X > shore - 1) & (u < 1.4) & (H < Sz[i]) & (Sz[i] > 0.01)
wz[sm] = Sz[i][sm]; strm[sm] = 1
sl = np.clip(-np.gradient(Sz, Ss)[i], 0.002, None)
v = np.clip(4.0 * np.clip(Sz[i] - H, .03, None) ** 0.6 * np.sqrt(sl / 0.05), 0, 2.2) * np.clip(1 - u ** 2, 0.1, 1)
fx[sm] = (Sd[i, 0] * v)[sm]; fy[sm] = (Sd[i, 1] * v)[sm]
wet = np.isfinite(wz) & (wz > H); wz[~wet] = np.nan
depth = np.where(wet, wz - H, 0)
sd = np.where(wet, -nd.distance_transform_edt(wet), nd.distance_transform_edt(~wet)) * C
np.save(f"{OUT}/height.npy", H.astype(np.float32))
np.savez(f"{OUT}/maps.npz", water_z=wz.astype(np.float32), depth=depth.astype(np.float32), flow_x=fx.astype(np.float32), flow_y=fy.astype(np.float32), shore=sd.astype(np.float32), stream=strm.astype(np.float32), origin=np.array([X0, Y0]), cell=C)

# boulders: list x y z radius
R = []
for (cx, cy, n, sp, a, b) in [(4, 0, 14, 11, .15, .75), (Rq[260, 0], Rq[260, 1], 14, 14, .2, .8), (Rq[420, 0], Rq[420, 1], 16, 14, .15, .6)]:
    for _ in range(n): R.append((cx + rng.normal() * sp, cy + rng.normal() * sp, rng.uniform(a, b) ** 1.0))
for k in range(30, len(Sq) - 30, 6): R.append((Sq[k, 0] + rng.normal() * 1.1, Sq[k, 1] + rng.normal() * 1.1, rng.uniform(.12, .5)))
rocks = []
for (a, b, r) in R:
    ix, iy = int((a - X0) / C), int((b - Y0) / C); h = float(H[ix, iy]); rocks.append([float(a), float(b), h + r * 0.05, float(r), float(rng.uniform(0, 360)), int(rng.integers(0, 4))])
json.dump(rocks, open(f"{OUT}/rocks.json", "w"))
# conifer stand-ins on the shores for the reflections
T = []
while len(T) < 1500:
    a, b = rng.uniform(X0 + 5, X0 + (N - 6) * C), rng.uniform(Y0 + 5, Y0 + (N - 6) * C); ix, iy = int((a - X0) / C), int((b - Y0) / C)
    if sd[ix, iy] < (9 if X[ix, iy] < -200 else 16) or (a > -40 and abs(b) < 45 and a < 60): continue
    T.append([float(a), float(b), float(H[ix, iy]) - 0.15, float(rng.uniform(0.6, 1.35)), float(rng.uniform(0, 360))])
json.dump(T, open(f"{OUT}/trees.json", "w"))

# terrain mesh with uvs in metres, colour = r wet/bed gravel, g grass
def grid_mesh(name, H, s, mat, col=None):
    h = H[::s, ::s]; n, m = h.shape; xx, yy = X[::s, ::s], Y[::s, ::s]
    P = np.c_[xx.ravel(), -yy.ravel(), h.ravel()]                                        # files are Y left
    a = np.arange(n * m).reshape(n, m); q = [a[:-1, :-1].ravel(), a[1:, :-1].ravel(), a[1:, 1:].ravel(), a[:-1, 1:].ravel()]
    T = np.r_[np.c_[q[0], q[2], q[1]], np.c_[q[0], q[3], q[2]]]
    uv = np.c_[xx.ravel(), yy.ravel()] / 4.0; uv[:, 1] = 1 - uv[:, 1]
    dmesh.save(f"Source_Assets/water/{name}.dmesh", P, T, UV0=uv, COL=None if col is None else col[::s, ::s].reshape(-1, 4), materials=[mat])
near = np.clip(1 - np.maximum(sd, 0) / 5 + noise(5, 20, 3) * .25, 0, 1)
hz = np.where(np.isfinite(wz), wz, 0)
grid_mesh("test_terrain", H, 1, "Ground", np.stack([near, np.clip(H / 60, 0, 1), np.clip(sd / 10, -1, 1) * .5 + .5, np.ones_like(H)], -1))
print("terrain", H.min(), H.max(), "wet", wet.mean(), "river v", np.hypot(fx, fy).max(), "rocks", len(rocks), "trees", len(T))

# the land around the test square (stand-in of the nature team without its lake), forest on it
m = dmesh.load("Source_Assets/nature/test_near.dmesh"); k = int(round(len(m["P"]) ** 0.5)); Q = m["P"].reshape(k, k, 3)[::3, ::3]; rx, ry, rz = Q[..., 0], -Q[..., 1], np.maximum(Q[..., 2], 9)
i, j = np.clip(((rx - X0) / C).round().astype(int), 0, N - 1), np.clip(((ry - Y0) / C).round().astype(int), 0, N - 1)
d = np.hypot(rx - (X0 + i * C), ry - (Y0 + j * C)); t = np.clip(d / 220, 0, 1); t = t * t * (3 - 2 * t)
rz = np.where(d < 1, H[i, j] - 3, H[i, j] * (1 - t) + (rz + 12) * t)
P = np.stack([rx, -ry, rz], -1).reshape(-1, 3); q = np.arange(rx.size).reshape(rx.shape); a_, b_, c_, d_ = q[:-1, :-1].ravel(), q[1:, :-1].ravel(), q[1:, 1:].ravel(), q[:-1, 1:].ravel()
cx, cy = (rx[:-1, :-1] + rx[1:, 1:]).ravel() / 2, (ry[:-1, :-1] + ry[1:, 1:]).ravel() / 2; hw = (N - 1) * C
o = ~((cx > X0 + 10) & (cx < X0 + hw - 10) & (cy > Y0 + 10) & (cy < Y0 + hw - 10))
T2 = np.r_[np.c_[a_, c_, b_][o], np.c_[a_, d_, c_][o]]
dmesh.save("Source_Assets/water/test_ring.dmesh", P, T2, UV0=np.c_[P[:, 0], P[:, 1]] / 4, materials=["Ground"])
for _ in range(9000):
    u, v = int(rng.integers(1, rx.shape[0] - 1)), int(rng.integers(1, rx.shape[1] - 1)); 
    if d[u, v] < 12: continue
    T.append([float(rx[u, v] + rng.uniform(-3, 3)), float(ry[u, v] + rng.uniform(-3, 3)), float(rz[u, v]) - 1.0, float(rng.uniform(.6, 1.35)), float(rng.uniform(0, 360))])
json.dump(T, open(f"{OUT}/trees.json", "w")); print("with ring trees", len(T))
# cameras: eye above ground (or above water when wading), yaw 0 = north, 90 = east
def cam(name, x, y, eye, yaw, pitch, fov):
    ix, iy = int((x - X0) / C), int((y - Y0) / C); g = max(float(H[ix, iy]), float(wz[ix, iy]) - 0.5 if np.isfinite(wz[ix, iy]) else -99); V[name] = dict(loc=[x * 100, y * 100, (g + eye) * 100], yaw=yaw, pitch=pitch, fov=fov)
V = {}
sx = lambda y: float(X[np.argmax(~(lakemask[:, int((y - Y0) / C)] | (X[:, 0] < -150))), 0])     # x of the north shore
cam("lake", sx(-14) + 5, -14, 1.6, 199, -3, 60); cam("shallows", sx(-14) + 1.5, -14, 1.6, 200, -24, 65); cam("lake_low", sx(-10) - 3, -10, 0.75, 205, -4, 60); cam("lake_far", sx(-14) + 5, -14, 1.6, 199, 1, 25)
f = lambda s: int(np.argmin(np.abs(Rs - s)))
def riv(name, s, off, yawoff, pitch, eye=1.6, fov=65):
    k = f(s); n = (-Rd[k, 1], Rd[k, 0]); cam(name, float(Rq[k, 0] + n[0] * off), float(Rq[k, 1] + n[1] * off), eye, float(np.degrees(np.arctan2(Rd[k, 1], Rd[k, 0]))) + yawoff, pitch, fov)
riv("river_down", 150, 6, -8, -7); riv("river_up", 250, -5, 176, -7); riv("river_bank", 215, 19, -60, -9); riv("riffle", 176, -6, 20, -22, fov=60); riv("river_low", 215, 8, -25, -5, eye=0.8)
k = 120; cam("stream", float(Sq[k, 0] + 2.6), float(Sq[k, 1] + 1.8), 1.5, float(np.degrees(np.arctan2(Sd[k, 1], Sd[k, 0]))) + 12, -22, 65)
cam("stream_up", float(Sq[k + 40, 0] + .6), float(Sq[k + 40, 1] - 1.6), 1.3, float(np.degrees(np.arctan2(-Sd[k, 1], -Sd[k, 0]))), -14, 65)
json.dump(V, open(f"{OUT}/views.json", "w"), indent=1); print({k: [round(q) for q in v["loc"]] for k, v in V.items()})
