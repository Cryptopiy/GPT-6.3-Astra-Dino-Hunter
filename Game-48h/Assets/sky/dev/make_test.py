"""Stand-in valley for light tests until the real map exists: hills, twin peaks, lake, simple firs. /Game/Dev/sky only.
Same frame as the game: metres, +X to the peaks, lake level 0."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import map_coordinates

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Tools"))
from dmesh import save  # noqa: E402

OUT = ROOT / "Assets/build/sky/dev"
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(1)
N = 512
tab = rng.random((N, N)).astype(np.float32)


def vn(x, y):
    return map_coordinates(tab, [np.mod(y, N), np.mod(x, N)], order=1, mode="grid-wrap")


def fbm(x, y, o, ridged=False):
    s, a, n = 0, 0.5, 0
    for i in range(o):
        v = vn(x * 2 ** i + 13.7 * i, y * 2 ** i + 7.1 * i)
        v = 1 - np.abs(v * 2 - 1) if ridged else v
        s, n, a = s + a * v, n + a, a * 0.5
    return s / n


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def height(x, y):
    d = np.hypot((x - 1000) / 520, (y - 0) / 700)
    shore = 520 + 40 * np.sin(y / 70) + 25 * np.sin(y / 31 + 1)
    lake = np.where(x < 1000, (x - shore) / 60, np.minimum((1.12 - d) * 8, 40))
    lake = np.where(np.abs(y) > 640, np.minimum(lake, (760 - np.abs(y)) / 20), lake)
    h = np.where(lake > 0, -np.clip(lake, 0, 10), np.clip(-lake * 1.2, 0, 2.0))
    far = np.clip(-(lake + 1) / 8, 0, 1)
    hills = fbm(x / 420, y / 420, 5)
    side = ss(250, 1600, np.abs(y + 0)) * 170 + ss(1500, 3400, x) * 230
    h = h + far * (hills * 60 + side * (0.45 + 0.9 * fbm(x / 800, y / 800, 4)))
    # a wooded spit on the left, as in Style 01
    h = np.maximum(h, 9 * (1 - ((x - 820) / 90) ** 2) * ss(-40, -160, y) * ss(-900, -700, y) - 1)
    m = 0
    for px, py, pz, r in ((4450, -420, 1010, 1150), (4600, 470, 830, 900), (5600, -1900, 620, 1500), (5900, 2100, 560, 1500)):
        q = np.hypot((x - px) / 1.0, (y - py) / 1.15)
        rid = fbm(x / 330 + px, y / 330, 6, True)
        m = np.maximum(m, pz * np.clip(1 - q / r, 0, 1) ** 1.12 * (0.62 + 0.55 * rid))
    return np.maximum(h, m + np.minimum(h, 60) * (m > 0))


W = ROOT / "DinoHunter/Content/WorldData"
J = json.loads((W / "world.json").read_text())
HM = np.fromfile(W / "height.r16", np.uint16).reshape(J["height_res"], -1).astype(np.float32) * (J["height_scale_cm"] / 100) + J["height_offset_cm"] / 100
CAN = np.fromfile(W / "canopy.r8", np.uint8).reshape(J["mask_res"], -1).astype(np.float32) / 255
WAT = np.fromfile(W / "water.r16", np.uint16).reshape(J["mask_res"], -1) > 0
fake = height


def smp(a, x, y, st):
    return map_coordinates(a, [(np.asarray(y) + 2032) / st, (np.asarray(x) + 2032) / st], order=1, mode="nearest")


def height(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    out = np.maximum(np.abs(x), np.abs(y)) - 2032
    t = ss(0, 500, out)
    return smp(HM, x, y, 1.0) * (1 - t) + fake(x, y) * t


def grid(name, x0, x1, y0, y1, st, zoff=0.0):
    xs, ys = np.arange(x0, x1 + st, st), np.arange(y0, y1 + st, st)
    X, Y = np.meshgrid(xs, ys)
    Z = height(X, Y) + zoff
    gx = (height(X + st, Y) - height(X - st, Y)) / (2 * st)
    gy = (height(X, Y + st) - height(X, Y - st)) / (2 * st)
    nr = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    nr /= np.linalg.norm(nr, axis=-1, keepdims=True)
    sl = 1 - nr[..., 2]
    n1 = fbm(X / 14, Y / 14, 5)
    forest = np.array([0.030, 0.045, 0.018])
    grass = np.array([0.075, 0.095, 0.028])
    rock = np.array([0.20, 0.195, 0.19])
    snow = np.array([0.80, 0.82, 0.85])
    soil = np.array([0.085, 0.065, 0.045])
    c = np.where((n1 > 0.55)[..., None], grass, forest) * (0.6 + 0.8 * n1[..., None])
    c = np.where(((Z < 1.0) & (Z > -30))[..., None], soil * (0.6 + 0.8 * n1[..., None]), c)
    rk = ss(330, 460, Z + 160 * (fbm(X / 90, Y / 90, 4) - 0.5))[..., None]
    c = c * (1 - rk) + rock * (0.6 + 0.8 * n1[..., None]) * rk
    sn = (ss(420, 640, Z + 260 * (fbm(X / 60, Y / 160, 5) - 0.5)) * ss(0.42, 0.24, sl))[..., None]
    c = c * (1 - sn) + snow * sn
    ny, nx = X.shape
    i = (np.arange((ny - 1) * nx).reshape(ny - 1, nx)[:, :-1]).reshape(-1)
    tri = np.concatenate([np.stack([i, i + nx, i + nx + 1], -1), np.stack([i, i + nx + 1, i + 1], -1)])
    P = np.stack([X, Y, Z], -1).reshape(-1, 3) * 100
    col = np.concatenate([(np.clip(c, 0, 1) ** (1 / 2.2) * 255), np.full(c.shape[:2] + (1,), 255.0)], -1).reshape(-1, 4).astype(np.uint8)
    save(OUT / name, pos=P, nrm=nr.reshape(-1, 3), uv0=np.stack([X, Y], -1).reshape(-1, 2) / 10, tri=tri, col=col)
    print(name, len(P))


def fir(h, r, layers, per, rnd):
    """trunk and drooping boughs made of narrow triangles: light passes between them"""
    v, t, c = [], [], []
    a = np.linspace(0, 2 * np.pi, 8)[:-1]
    b = np.stack([np.cos(a), np.sin(a)], -1)
    R = h * 0.014
    ring = [np.c_[b * R * (1.25 if z == 0 else 1 - 0.9 * z / h), np.full(7, z)] for z in (0, h * 0.5, h)]
    v += ring
    for k in range(2):
        for i in range(7):
            j = (i + 1) % 7
            t += [[k * 7 + i, k * 7 + j, (k + 1) * 7 + j], [k * 7 + i, (k + 1) * 7 + j, (k + 1) * 7 + i]]
    c += [np.tile([0.055, 0.042, 0.032], (21, 1))]
    n = 21
    for l in range(layers):
        z = h * (0.16 + 0.82 * (l + rnd.random() * 0.6) / layers)
        rr = r * (1 - (z / h) ** 1.25) * (0.75 + 0.5 * rnd.random()) + 0.25
        for k in range(per):
            an = rnd.random() * 6.283
            d = np.array([np.cos(an), np.sin(an), 0])
            s = np.array([-d[1], d[0], 0])
            w = rr * 0.16
            dr = rr * (0.25 + 0.25 * rnd.random())
            p0, p1 = np.array([0, 0, z]), d * rr + [0, 0, z - dr]
            m = d * rr * 0.6 + [0, 0, z - dr * 0.45]
            v.append(np.array([p0, m + s * w, p1, m - s * w, m + [0, 0, -w * 1.1]]))
            t += [[n, n + 1, n + 2], [n, n + 2, n + 3], [n, n + 4, n + 2]]
            c.append(np.tile(np.array([0.022, 0.040, 0.016]) * (0.7 + 0.7 * rnd.random()), (5, 1)))
            n += 5
    return np.concatenate(v), np.array(t), np.concatenate(c)


def forest(name, pts, layers, per, hs):
    kinds = [fir(1.0 * 26, 4.2, layers, per, np.random.default_rng(k)) for k in range(6)]
    V, T, C, n = [], [], [], 0
    for i, (x, y) in enumerate(pts):
        v, t, c = kinds[i % 6]
        a = rng.random() * 6.283
        s = hs * (0.55 + 0.6 * rng.random())
        ca, sa = np.cos(a) * s, np.sin(a) * s
        w = np.stack([v[:, 0] * ca - v[:, 1] * sa + x, v[:, 0] * sa + v[:, 1] * ca + y, v[:, 2] * s + float(height(np.array([x]), np.array([y]))[0]) - 0.3], -1)
        V.append(w), T.append(t + n), C.append(c)
        n += len(v)
    V, T, C = np.concatenate(V), np.concatenate(T), np.concatenate(C)
    f = V[T]
    fn = np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0])
    # needles are lit softly: normals point outward and up
    nr = np.zeros_like(V)
    np.add.at(nr, T.reshape(-1), np.repeat(fn, 3, 0))
    nr = nr / (np.linalg.norm(nr, axis=-1, keepdims=True) + 1e-6)
    nr[nr[:, 2] < 0] *= -1
    col = np.c_[np.clip(C, 0, 1) ** (1 / 2.2) * 255, np.full(len(C), 255)].astype(np.uint8)
    save(OUT / name, pos=V * 100, nrm=nr, uv0=V[:, :2], tri=T, col=col)
    print(name, len(V), len(T))


def scatter(n, x0, x1, y0, y1, dmin, cond):
    x, y = rng.uniform(x0, x1, n), rng.uniform(y0, y1, n)
    h = height(x, y)
    k = cond(x, y, h)
    return np.stack([x, y], -1)[k]


grid("near.dmesh", 380, 900, -320, 320, 1.6, 0.04)
grid("mid.dmesh", -2032, 2032, -2032, 2032, 6.4)
grid("far.dmesh", -6000, 9000, -8000, 8000, 26, -12)
x, y = rng.uniform(-1500, 2000, 90000), rng.uniform(-1300, 1300, 90000)
c = smp(CAN, x, y, 2.0)
d = np.minimum(np.hypot(x - 470, y + 14), np.hypot(x + 1350, y + 58))
k = (c > 0.3) & (rng.random(len(x)) < c * np.clip(1.25 - d / 2600, 0.12, 1)) & (smp(WAT.astype(np.float32), x, y, 2.0) < 0.01) & (d > 9)
P = np.stack([x, y], -1)[k]
dd = d[k]
near = P[dd < 130]
forest("firs_far.dmesh", P[dd >= 130][:14000], 9, 5, 1.0)
near = np.concatenate([near[:420], [[476, -17.5], [478.5, -9.6], [481, -21], [486, -25], [479, -4.0], [484, -1.5], [490, 2.5]]])
forest("firs_near.dmesh", near, 26, 11, 1.1)
D = "/Game/Dev/sky/"
A = [{"type": "material", "path": D + "M_Test", "model": "MSM_DefaultLit", "props": {"TwoSided": True}, "usage": ["Nanite"], "nodes": {
    "vc": {"class": "VertexColor"}, "g": {"mpc": "EnvGround"}, "n": {"class": "VertexNormalWS"}, "wp": {"class": "WorldPosition"},
    "c": {"custom": "float3 A = pow(max(C, 0), 2.2); float S = DH_SnowMask(N, P.xy, G.z, 0.5); DH_Wet(A, R, G.x, 0.7); R = lerp(R, 0.7, S); return lerp(A, float3(0.80,0.82,0.85), S);",
          "include": ["/DinoHunter/DinoCommon.ush"], "out": "float3", "in": {"C": "vc", "N": "n", "P": "wp", "G": "g"}, "outs": {"R": "float"}}},
      "pins": {"BaseColor": "c", "Roughness": "c.R"}},
     {"type": "material", "path": D + "M_TestLeaf", "model": "MSM_TwoSidedFoliage", "props": {"TwoSided": True}, "usage": ["Nanite"], "nodes": {
    "vc": {"class": "VertexColor"}, "g": {"mpc": "EnvGround"}, "n": {"class": "VertexNormalWS"}, "wp": {"class": "WorldPosition"},
    "c": {"custom": "float3 A = pow(max(C, 0), 2.2); Sub = A * 0.8; float S = DH_SnowMask(N, P.xy, G.z, 0.5); Ro = 0.6; return lerp(A, float3(0.80,0.82,0.85), S);",
          "include": ["/DinoHunter/DinoCommon.ush"], "out": "float3", "in": {"C": "vc", "N": "n", "P": "wp", "G": "g"}, "outs": {"Ro": "float", "Sub": "float3"}}},
      "pins": {"BaseColor": "c", "Roughness": "c.Ro", "SubsurfaceColor": "c.Sub"}},
     {"type": "material", "path": D + "M_TestWater", "model": "MSM_DefaultLit", "nodes": {
    "wp": {"class": "WorldPosition"}, "w": {"mpc": "EnvWind"},
    "n": {"custom": "float2 Q = P.xy * 0.004; float E = 0.02 * saturate(W.z / 6); float2 D = float2(DH_Fbm2(Q + float2(0.1, 0), 5) - DH_Fbm2(Q, 5), DH_Fbm2(Q + float2(0, 0.1), 5) - DH_Fbm2(Q, 5)); return normalize(float3(D * (0.15 + E * 25), 1));",
          "include": ["/DinoHunter/DinoCommon.ush"], "out": "float3", "in": {"P": "wp", "W": "w"}},
    "b": {"class": "Constant3Vector", "props": {"Constant": "(R=0.012,G=0.018,B=0.017,A=1)"}}, "r": {"class": "Constant", "props": {"R": 0.06}}},
      "pins": {"BaseColor": "b", "Roughness": "r", "Normal": "n"}}]
for m, mat in (("near", "M_Test"), ("mid", "M_Test"), ("far", "M_Test"), ("firs_far", "M_TestLeaf"), ("firs_near", "M_TestLeaf")):
    A.append({"type": "mesh", "src": f"Assets/build/sky/dev/{m}.dmesh", "path": D + "SM_" + m, "materials": {"*": D + mat}, "nanite": {}, "collision": "none", "df_two_sided": "firs" in m, "df": 1.0})
(ROOT / "Assets/sky/dev/import.json").write_text(json.dumps({"assets": A}, indent=1))
