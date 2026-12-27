"""Rough CPU picture of the cloud functions of DinoSky.ush, to tune shapes without the engine.
python cloud_preview.py out.png regime[=heap|sheet|deck] [key=value ...]"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

B = Path(__file__).resolve().parents[2] / "build/sky"


def cut(f, n, cols):
    a = np.asarray(Image.open(B / f)).astype(np.float32) / 255
    return np.stack([a[(z // cols) * n:(z // cols + 1) * n, (z % cols) * n:(z % cols + 1) * n] for z in range(n)])  # z y x


SH, DE = cut("cloud_shape.png", 128, 16), cut("cloud_detail.png", 64, 8)
WE = np.moveaxis(np.asarray(Image.open(B / "cloud_weather.png")).astype(np.float32) / 255, -1, 0)


def t3(T, p):
    n = T.shape[0]
    return map_coordinates(T, [(p[..., k] * n - 0.5) % n for k in (2, 1, 0)], order=1, mode="grid-wrap")


def t2(c, q):
    n = 1024
    return map_coordinates(WE[c], [(q[..., 1] * n) % n, (q[..., 0] * n) % n], order=1, mode="grid-wrap")


lerp = lambda a, b, t: a + (b - a) * t
sat = lambda x: np.clip(x, 0, 1)


def ss(a, b, x):
    t = sat((x - a) / (b - a))
    return t * t * (3 - 2 * t)


P = dict(regime="heap", cover=0.45, soft=0.42, ero=0.60, det=0.34, scale=2.6, sdet=0.68, ext=0.06, base=1.75, thick=2.3, elev=45, az=140, pitch=14, fov=75, x=0, y=0, tile=27, amb=0.35, steps=110, w=560, hang=.5, thin=.2, aob=.55)
for a in sys.argv[2:]:
    k, v = a.split("=") if "=" in a else ("regime", a)
    P[k] = v if k == "regime" else float(v)
cum, dk = {"heap": (1, 0), "sheet": (0, 0), "deck": (0, 1)}[P["regime"]]


def form(p, H):
    q = p[..., :2] - np.array([.35, .2]) * H[..., None]
    q = q / P["tile"]
    r, g, b = t2(0, q), t2(1, q), t2(2, q)
    C = sat((lerp(g, r, cum) - (1 - P["cover"])) / P["soft"])
    if dk:
        q2 = q * 2.3 + .37
        roll = t2(1, q2)
        hang = P["hang"] * sat(g * .65 + roll * .35)
        return ss(0, 1, (H - hang) / .12) * (1 - ss(.75, 1, H)) * lerp(P["thin"], 1, ss(.15, .75, 1 - g * .6 - roll * .4 + .25 * C))
    if cum:
        return sat((C * lerp(.62, 1.12, b) - H * .95) * 2.6) * ss(0, .045, H)
    return C * ss(0, 1, H / (.16 + .22 * b)) * (1 - ss(0, 1, (H - (.40 + .25 * C)) / (.98 - .40 - .25 * C)))


def dens(p):
    H = (p[..., 2] - P["base"]) / P["thick"]
    D = form(p, H) * ((H > 0) & (H < 1))
    k = D > .001
    if not k.any():
        return D
    pp, Hk, d = p[k], H[k], D[k]
    E = (1 - t3(SH, pp / P["scale"])) * P["ero"]
    d = sat((d - E) / np.maximum(1 - E, .05))
    M = t3(DE, pp / P["sdet"])
    M = lerp(M, 1 - M, sat(Hk * 5))
    E = M * P["det"] * (1 - d * .7)
    D[k] = sat((d - E) / np.maximum(1 - E, .05))
    return D


W, HH = int(P["w"]), int(P["w"] * 9 / 16)
f = np.tan(np.radians(P["fov"] / 2))
u, v = np.meshgrid(np.linspace(-f, f, W), np.linspace(f * 9 / 16, -f * 9 / 16, HH))
a = np.radians(P["pitch"])
d = np.stack([np.cos(a) - v * np.sin(a), u, np.sin(a) + v * np.cos(a)], -1)
d /= np.linalg.norm(d, axis=-1, keepdims=True)
o = np.array([P["x"], P["y"], 0.0])
e, z = np.radians(P["elev"]), np.radians(P["az"])
sun = np.array([np.cos(e) * np.cos(z), np.cos(e) * np.sin(z), np.sin(e)])
dz = np.maximum(d[..., 2], 1e-3)
t0, t1 = P["base"] / dz, (P["base"] + P["thick"]) / dz
t1 = np.minimum(t1, t0 + 14)
ok = (d[..., 2] > .025)
n = int(P["steps"])
rng = np.random.default_rng(0)
st = (t1 - t0) / n
T, L = np.ones((HH, W)), np.zeros((HH, W, 3))
cs = d @ sun
hg = lambda g: (1 - g * g) / (4 * np.pi * (1 + g * g - 2 * g * cs) ** 1.5)
ph = lerp(hg(.62), hg(-.18), .42)
S, A = np.array([1.0, .97, .92]) * 3.2 * np.pi, np.array([.55, .72, 1.0]) * P["amb"]
j = rng.random((HH, W))
for i in range(n):
    p = o + d * (t0 + st * (i + j))[..., None]
    D = dens(p) * ok * P["ext"] * 1000
    k = (D > 0) & (T > .01)
    if not k.any():
        continue
    tau = np.zeros(k.sum())
    for sd, w in ((.03, .06), (.12, .12), (.3, .24), (.65, .5), (1.3, .8)):
        tau += dens(p[k] + sun * sd) * P["ext"] * 1000 * w
    H = (p[k][:, 2] - P["base"]) / P["thick"]
    lit = ph[k] * np.exp(-tau) + .62 * (.6 * ph[k] + .4 / 12.6) * np.exp(-tau * .28)
    c = S * lit[:, None] + A * (lerp(P['aob'], 1, sat(H / .6)) / 1.0)[:, None]
    q = np.exp(-D[k] * st[k])
    L[k] += c * (T[k] * (1 - q))[:, None]
    T[k] *= q
sky = lerp(np.array([.30, .42, .55]), np.array([.075, .18, .42]), sat(d[..., 2:] * 1.6) ** .6)
img = L + sky * T[..., None]
fade = ss(0.02, .16, d[..., 2])[..., None]
img = lerp(np.array([.38, .47, .57]), img, fade)
img = img * .8
img = img / (1 + img * .28)
Image.fromarray((sat(img) ** (1 / 2.2) * 255).astype(np.uint8)).save(sys.argv[1])
