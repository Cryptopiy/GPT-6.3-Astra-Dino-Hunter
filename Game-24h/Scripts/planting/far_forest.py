"""The forest on the far slopes: cheap conifers on the backdrop around the playable square, density by slope, altitude, distance and avalanche tracks."""
import numpy as np
from pathlib import Path
from scipy import ndimage as ndi
from kit import *


def field(A):
    """height function (points -> metres) of the backdrop, from backdrop.npz/backdrop_height.npy of the terrain team, or the preview grids; None if nothing exists"""
    S = Path(A.src)
    if (S / "backdrop_maps.npz").exists():
        from scipy.interpolate import RegularGridInterpolator as R
        z = np.load(S / "backdrop_maps.npz"); c = -12288 + 24.0 * np.arange(1025); f = R((c, c), z["height"], bounds_error=False, fill_value=-500); f.forest = R((c, c), z["forest"].astype(np.float32) / max(float(z["forest"].max()), 1e-6), bounds_error=False, fill_value=0); return f
    if (S / "far.npz").exists():
        z = np.load(S / "far.npz"); L = [(z[f"h{i}"], z[f"s{i}"]) for i in range(len(z.files) // 2)]; L.sort(key=lambda x: -x[1][2])
        from scipy.interpolate import RegularGridInterpolator as R
        F = [(R((s[0] + s[2] * np.arange(h.shape[0]), s[1] + s[2] * np.arange(h.shape[1])), h, bounds_error=False, fill_value=np.nan), s) for h, s in L]
        def f(p):
            v = F[0][0](p)
            for g, _ in F[1:]: w = g(p); v = np.where(np.isnan(w), v, w)
            return np.nan_to_num(v, nan=-500)
        return f
    if (S / "backdrop.dmesh").exists():
        import sys; sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Tools")); import dmesh
        from scipy.interpolate import LinearNDInterpolator
        m = dmesh.load(str(S / "backdrop.dmesh")); P = m["P"].astype(float); f0 = LinearNDInterpolator(np.stack([P[:, 0], -P[:, 1]], 1), P[:, 2], fill_value=-500); return lambda p: f0(p)
    return None


def build(A, H, NAMES, RULES, log, want=280000, reach=9000.0):
    f = field(A)
    if f is None: log("no backdrop yet: far forest skipped"); return
    rng = np.random.default_rng([A.seed, 77]); st = 24.0; n = int(2 * reach / st) + 1; c = np.linspace(-reach, reach, n); G = np.stack(np.meshgrid(c, c, indexing="ij"), -1); h = f(G.reshape(-1, 2)).reshape(n, n); gx, gy = np.gradient(ndi.gaussian_filter(h, .7), c[1] - c[0]); sl = np.degrees(np.arctan(np.hypot(gx, gy)))
    big = ndi.gaussian_filter(h, 6); hollow = h - big; q = G
    line = 900 + 90 * noise(q, 900, 1, 3) - 2.2 * np.clip(hollow, -40, 40) * -1                       # tree line climbs on ribs, sinks in gullies
    alt = 1 - step(-150, 60, h - line); steep = 1 - step(35, 47, sl)
    track = step(.0, 5, -hollow - 4) * step(20, 30, sl) * step(330, 620, h)                          # avalanche tracks: steep gullies stay free
    glade = 1 - .8 * step(.55, .85, noise(q, 260, 2, 3)); mix = .55 + .45 * step(-.5, .5, noise(q, 420, 3, 2)); d = np.maximum(np.abs(q[..., 0]), np.abs(q[..., 1])); r = np.hypot(q[..., 0], q[..., 1])
    w = alt * steep * (1 - .92 * track) * glade * mix * (d > 1512 - 1) * (h > -120); thin_far = np.clip(2600 / np.maximum(r, 1700), .16, 1.0) ** 1.25; w *= thin_far
    if hasattr(f, "forest"): w *= np.clip(f.forest(G.reshape(-1, 2)).reshape(n, n) * 1.25, 0, 1) ** .7                    # the terrain team's own cover: same places as the painted forest of the backdrop
    # only what can be seen from inside the square: rays from a few eye points
    eyes = [(-165, -260), (640, 620), (760, 750), (250, 900), (850, -50), (150, -950), (-650, 650), (-120, -470), (-700, -350), (1100, -300), (-900, 900), (400, -1300)]; vis = np.zeros_like(w, bool)
    for ex, ey in eyes:
        ez = max(float(H(np.array([[ex, ey]]))[0]), 0) + 26; dx, dy = G[..., 0] - ex, G[..., 1] - ey; D = np.hypot(dx, dy); az = ((np.arctan2(dy, dx) + np.pi) / (2 * np.pi) * 2880).astype(int) % 2880; t = (h + 34 - ez) / np.maximum(D, 1); o = np.argsort(D.ravel()); hor = np.full(2880, -9.0); T_, Az, V = t.ravel()[o], az.ravel()[o], np.zeros(D.size, bool)
        for s in range(0, len(o), 1500): e = min(s + 1500, len(o)); V[s:e] = T_[s:e] > hor[Az[s:e]] - .004; np.maximum.at(hor, Az[s:e], ((h.ravel()[o][s:e] - ez) / np.maximum(D.ravel()[o][s:e], 1)))
        v = np.zeros(D.size, bool); v[o] = V; vis |= v.reshape(D.shape)
    vis = ndi.binary_dilation(vis, iterations=2); w = w * vis; k = w.ravel() / w.sum(); m = rng.poisson(k * want); idx = np.repeat(np.arange(len(k)), m); p = G.reshape(-1, 2)[idx] + (rng.random((len(idx), 2)) - .5) * (c[1] - c[0]); p = p[np.abs(p).max(1) > 1512.5]
    z = f(p); near = np.abs(p).max(1) < 1536; tl = np.clip((900 - z) / 260, .28, 1); rr = np.hypot(*p.T); grow = np.clip((rr / 2600) ** .28, 1, 1.42)      # fewer but a little larger trees far away keep the cover closed
    s = np.clip(rng.normal(.92, .2, len(p)), .4, 1.5) * tl * grow; ix = [NAMES.index("fir_far_a"), NAMES.index("fir_far_b")]
    W = np.zeros(len(p), dtype=[("t", "i2"), ("p", "f4", 3), ("q", "f4", 4), ("s", "f4"), ("tint", "f4")]); W["t"] = np.array(ix)[rng.integers(0, 2, len(p))]; W["p"][:, :2] = p; W["p"][:, 2] = z - .8 * s; W["q"] = q_yaw(rng.random(len(p)) * 360); W["s"] = s; W["tint"] = np.clip(.5 + .35 * noise(p, 180, 5, 2) + rng.normal(0, .12, len(p)), 0, 1)
    import output; output.dfor(Path(A.data) / "forest_far.dfor", W, NAMES, RULES, log); np.save(Path(A.out) / "far.npy", W); np.save(Path(A.out) / "far_pos.npy", np.concatenate([W["p"], W["s"][:, None]], 1)); log(f"far trees {len(p)}, visible cells {vis.mean():.2f}")


if __name__ == "__main__":      # only the far trees again:  python Scripts/planting/far_forest.py
    import argparse, time, output; from types_ import NAMES
    R = Path(__file__).resolve().parents[2]; ap = argparse.ArgumentParser(); ap.add_argument("--src", default=str(R / "Source_Assets/world")); ap.add_argument("--out", default=str(R / "Source_Assets/world/scatter")); ap.add_argument("--data", default=str(R / "Content/Data")); ap.add_argument("--seed", type=int, default=7)
    A = ap.parse_args(); build(A, Map(np.load(Path(A.src) / "height.npy")), NAMES, output.rules(A), print)
