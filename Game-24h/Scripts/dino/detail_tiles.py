"""Seamless close-up relief of hide and horn and the iris:  python Scripts/dino/detail_tiles.py -> Source_Assets/dinos/_core/T_Det*_M.png (normal x, normal y, height), T_Iris_C.png
Normal convention of the files: x to the right, y DOWN the picture (what the triplanar code in Shaders/DinoSkin.ush expects), heights in the blue channel."""
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter, map_coordinates
from PIL import Image
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "Source_Assets/dinos/_core"; OUT.mkdir(parents=True, exist_ok=True)
N = 2048
G = lambda a, s: gaussian_filter(a, s, mode="wrap")


def noise(rng, s, n=N):
    a = G(rng.standard_normal((n, n)), s); return a / a.std()


def fbm(rng, s, o=5): return sum(noise(rng, s / 2 ** i) * .55 ** i for i in range(o) if s / 2 ** i > .4)


def cells(rng, count, relax=2, aspect=1.0, var=0.0):
    """periodic Voronoi: distance to the border (px), cell index, offset to the centre. aspect stretches the cells in x."""
    p = rng.random((count, 2)) * [N, N * aspect]; box = np.array([N, N * aspect])
    q = np.stack(np.meshgrid(np.arange(N), np.arange(N) * aspect), -1).reshape(-1, 2).astype(float)
    sub = q[rng.integers(0, len(q), 200000)]
    for _ in range(relax):
        _, i = cKDTree(p, boxsize=box).query(sub); c = p.copy()
        d = sub - p[i]; d -= np.round(d / box) * box
        for k in (0, 1): c[:, k] += np.bincount(i, d[:, k], len(p)) / np.maximum(np.bincount(i, minlength=len(p)), 1)
        p = c % box
    return p, box


def voronoi(p, box, warp, aspect, k=6):
    y, x = np.mgrid[0:N, 0:N].astype(float); q = np.stack([(x + warp[0]) % N, ((y + warp[1]) * aspect) % box[1]], -1).reshape(-1, 2)
    d, i = cKDTree(p, boxsize=box * 1.0000001).query(q, k=k); a = p[i[:, 0]]; border = np.full(len(q), 1e9)
    for j in range(1, k):
        b = p[i[:, j]]; ab = b - a; ab -= np.round(ab / box) * box; m = q - a; m -= np.round(m / box) * box
        border = np.minimum(border, np.linalg.norm(ab, axis=1) / 2 - (m * ab).sum(1) / np.maximum(np.linalg.norm(ab, axis=1), 1e-6))
    return border.reshape(N, N), i[:, 0].reshape(N, N), d[:, 0].reshape(N, N)


def save(name, h, strength):
    h = (h - np.percentile(h, .3)) / (np.percentile(h, 99.7) - np.percentile(h, .3)); h = np.clip(h, 0, 1)
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * .5 * strength; dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * .5 * strength
    l = np.sqrt(dx * dx + dy * dy + 1); im = np.stack([-dx / l * .5 + .5, -dy / l * .5 + .5, h], -1)
    Image.fromarray((np.clip(im, 0, 1) * 255 + .5).astype(np.uint8)).save(OUT / f"T_Det{name}_M.png"); print(name, "slope rms", float(np.sqrt((dx ** 2 + dy ** 2).mean())))


def pebble():
    rng = np.random.default_rng(3); w = [fbm(rng, 60) * 9, fbm(rng, 60) * 9]
    # mixed sizes: dense small scales, thinned out round some bigger ones
    p, box = cells(rng, 1150, 1); keep = np.ones(len(p), bool); big = rng.choice(len(p), 75, replace=False); d = cKDTree(p, boxsize=box)
    for b in big:
        for j in d.query_ball_point(p[b], N / 26 * rng.uniform(.8, 1.25)):
            if j != b and keep[b]: keep[j] = False
    p = p[keep]; b, i, r = voronoi(p, box, w, 1.0)
    hgt = rng.uniform(.75, 1.1, len(p))[i]; dome = 1 - np.exp(-np.maximum(b, 0) / 9.0); tilt = rng.normal(0, .0022, (2, len(p)))
    h = dome * hgt * .9 + .10 * np.clip(b / 34, 0, 1)
    # cracks and pores on the plates
    q, bx = cells(rng, 9000, 0); c, _, _ = voronoi(q, bx, [fbm(rng, 14) * 4, fbm(rng, 14) * 4], 1.0, 4); h -= .13 * np.exp(-np.maximum(c, 0) / 1.5) * np.clip(b / 10, 0, 1) * np.clip(noise(rng, 40) * .5 + .6, 0, 1)
    h += .035 * noise(rng, 1.2) * np.clip(b / 6, 0, 1) + .03 * noise(rng, 5)
    # a few shallow creases across
    cr = np.abs(fbm(rng, 120, 3)); h -= .32 * np.exp(-cr / .035) * np.clip(noise(rng, 90) * .8, 0, 1)
    save("Pebble", G(h, .7), 26)


def wrinkle():
    rng = np.random.default_rng(8); w = [fbm(rng, 90) * 26, fbm(rng, 70) * 16]
    h = np.zeros((N, N)); amp = [1.0, .55, .26]
    for lv, (n, asp) in enumerate(((330, 1.9), (1500, 1.6), (7000, 1.25))):
        asp = round(asp * 4) / 4; p, box = cells(rng, n, 1, asp); b, i, r = voronoi(p, box, [w[0] * (1 - .2 * lv), w[1] * (1 - .2 * lv)], asp, 5)
        depth = .55 + .45 * np.clip(noise(rng, 26 / (lv + 1)) * .6 + .6, 0, 1.4); h += amp[lv] * (1 - np.exp(-np.maximum(b, 0) / (13 / (1 + 1.1 * lv)))) * depth + amp[lv] * .12 * rng.random(len(p))[i] * np.clip(b / 8, 0, 1)
    h += .05 * noise(rng, 1.3) + .06 * noise(rng, 6); save("Wrinkle", G(h, .7), 24)


def horn():
    rng = np.random.default_rng(12); a = rng.standard_normal((N, N))
    fib = lambda sx, sy: (lambda t: t / t.std())(gaussian_filter(a[rng.permutation(N)], (sy, sx), mode="wrap"))
    warp = fbm(rng, 160, 3) * 10; y, x = np.mgrid[0:N, 0:N].astype(float); bend = lambda t: map_coordinates(t, [y, (x + warp) % N], order=1, mode="grid-wrap")
    h = .9 * bend(fib(9, 420)) + .7 * bend(fib(3.2, 220)) + .45 * bend(fib(1.3, 90)); sp = bend(fib(5, 300)); h -= 1.6 * np.exp(-np.abs(sp - 1.1) / .10) * np.clip(noise(rng, 70), 0, 1)
    fl = fbm(rng, 34, 4); h += .55 * np.tanh((fl - .5) * 6) + .20 * noise(rng, 2) - .5 * np.clip(noise(rng, 7) - 2.1, 0, 1)
    save("HornGrain", G(h, .7), 15)


def iris():  # stand-in; the game uses the Astra picture References/dino_body/iris_amber.png, resized
    n = 1024; rng = np.random.default_rng(5); y, x = (np.mgrid[0:n, 0:n] + .5) / n * 2 - 1; r = np.hypot(x, y) / .92; a = np.arctan2(y, x); m = 2048
    # noise in polar coordinates, periodic in the angle
    def pol(sa, sr): t = gaussian_filter(rng.standard_normal((512, m)), (sr, sa), mode=("reflect", "wrap")); t /= t.std(); return map_coordinates(t, [np.clip(r, 0, 1) * 511, (a / (2 * np.pi) % 1) * m], order=1, mode="grid-wrap")
    f = pol(2.2, 70) * .6 + pol(5, 45) * .5 + pol(1.1, 26) * .4; crypt = np.clip(pol(9, 14) - .7, 0, 2) * np.exp(-((r - .62) / .2) ** 2)
    t = np.clip((r - .34) / .66, 0, 1)[..., None]; c0, c1, c2 = np.array([.62, .36, .10]), np.array([.48, .19, .035]), np.array([.13, .045, .012])
    c = c0 * (1 - np.clip(t * 2.2, 0, 1)) + c1 * np.clip(t * 2.2, 0, 1); k = np.clip((t - .60) / .40, 0, 1); c = c * (1 - k) + c2 * k
    c = c * np.exp(f * .30 - crypt * .55)[..., None]; col = np.exp(-((r - .43 - .015 * pol(12, 60)) / .035) ** 2)[..., None]; c = c * (1 + .5 * col)
    fl = np.clip(noise(rng, 5, n) - 2.0, 0, 1)[..., None]; c = c * (1 - fl) + np.array([.10, .035, .01]) * fl
    p = 1 / (1 + np.exp((r - .345 - .004 * pol(18, 60)) / .006))[..., None]; c = c * (1 - p) + .0025 * p; lim = np.clip((r - .93) / .09, 0, 1)[..., None]; c = c * (1 - lim) + np.array([.022, .012, .008]) * lim
    s = np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - .055); Image.fromarray((np.clip(s, 0, 1) * 255 + .5).astype(np.uint8)).save(OUT / "T_Iris_C.png")


if __name__ == "__main__": pebble(); wrinkle(); horn()
