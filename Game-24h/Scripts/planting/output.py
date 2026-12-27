"""Writes the results of plant_world.py for the game: Content/Data/cover.bin (ground cover) and the ADinoForest lists."""
import json, struct, zlib
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
import views as V
HALF = 1512.0
PAINT = ["none", "fern", "grass", "grass_tall", "bare", "reeds", "bush", "sorrel", "bracken", "moss"]


def pack(path, magic, meta, arrays):
    """magic(8) + u32 json length + json + zlib blocks; every array: dtype, shape, offset, packed size, raw size"""
    head = dict(meta); head["arrays"] = {}; blobs = []; off = 0
    for k, a in arrays.items():
        a = np.ascontiguousarray(a); z = zlib.compress(a.tobytes(), 6); head["arrays"][k] = dict(dtype=str(a.dtype), shape=list(a.shape), offset=off, packed=len(z), raw=int(a.nbytes)); blobs.append(z); off += len(z)
    j = json.dumps(head).encode(); Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f: f.write(magic + struct.pack("<I", len(j)) + j); [f.write(b) for b in blobs]
    return off / 1e6


def cover_maps(A, W, H, M, S, logs, CAT, R_, C_, H_, NAMES, normal, Map, splat, log):
    n = 2017; c = np.linspace(-HALF, HALF, n); G = np.stack(np.meshgrid(c, c, indexing="ij"), -1); lo = G[::2, ::2]
    t = W["t"]; cat = CAT[t]; tall = (cat == "tree") | (cat == "shrub"); p = W["p"][:, :2].astype(float)
    dec = np.array([x.startswith(("aspen", "willow", "maple")) for x in NAMES])[t]
    dens = np.where(dec, .55, np.where(np.array([x.startswith("snag") for x in NAMES])[t], .1, .85))
    cr = np.maximum(C_[t] * W["s"] ** .8, .5)
    cov = np.clip(splat(p[tall], cr[tall], n, w=dens[tall]), 0, 1.5); decid = splat(p[tall & dec], cr[tall & dec] * 1.3, n)
    k = 1.5; sky = 1 - np.clip(ndi.gaussian_filter(cov, 4.5 / k), 0, 1); sun = 0      # sun from the south at 25..45 degrees: shade of crowns 8-25 m to the south
    for d in (7, 13, 20): sun = sun + ndi.shift(1 - np.clip(ndi.gaussian_filter(cov, 2.5 / k), 0, 1), (d / k, 0), order=1, mode="nearest") / 3
    light = np.clip(.62 * sky + .5 * sun - .06, 0, 1)
    u8 = lambda a, s=255: np.clip(np.rint(np.nan_to_num(a) * s), 0, 255).astype(np.uint8)
    h = H.a; h0 = float(h.min()) - .01; hs = (float(h.max()) + .01 - h0) / 65535
    paint = np.zeros((n, n), np.uint8); pv = np.zeros((n, n), np.float32)
    vs = {} if A.noviews else log_views(M, H, normal)
    for v in vs.values():
        i = np.abs(c - v.x) < 48; j = np.abs(c - v.y) < 48; q = G[np.ix_(i, j)]; px, d = v.polar(q)
        for kind, a, b, d0, d1, val in v.paint:
            soft = np.clip((px - a) / 60, 0, 1) * np.clip((b - px) / 60, 0, 1) * np.clip((d - d0 + 1) / 1.0, 0, 1) * np.clip((d1 - d) / (1 + .15 * d1), 0, 1) * val
            P = paint[np.ix_(i, j)]; Q = pv[np.ix_(i, j)]; m = soft > Q; P[m] = PAINT.index(kind); Q[m] = soft[m]; paint[np.ix_(i, j)] = P; pv[np.ix_(i, j)] = Q
    arr = dict(height=np.clip(np.rint((h - h0) / hs), 0, 65535).astype(np.uint16), light=u8(light), trail=u8(M["trail"](G), 10), shore=np.clip(np.rint(M["shore"](G) * 4) + 128, 0, 255).astype(np.uint8), depth=u8(M["depth"](G), 100),
               stream=u8(M["stream"](G)), decid=u8(ndi.gaussian_filter(decid, 1.5)), paint=paint, paint_v=u8(pv), moisture=u8(M["moisture"](lo)))
    for z in ("oldforest", "youngforest", "aspen", "willow", "meadow", "gravel", "rock", "marsh", "camp"): arr["z_" + z] = u8(M["z_" + z](lo))
    solid = np.isin(cat, ["tree", "rock", "small"]) & (R_[t] * W["s"] > .12); kind = np.where(cat[solid] == "rock", 1, 0)
    arr["discs"] = np.concatenate([p[solid], (R_[t] * W["s"])[solid][:, None], kind[:, None]], 1).astype(np.float32); arr["logs"] = np.asarray(logs, np.float32).reshape(-1, 5)
    mb = pack(Path(A.data) / "cover.bin", b"DCOVER1\0", dict(half=HALF, h0=h0, hs=hs, paint=PAINT, seed=A.seed), arr); np.save(Path(A.out) / "light.npy", light.astype(np.float32)); log(f"cover.bin {mb:.0f} MB")
    if vs: V.write_json(vs, H, Path(A.data) / "views.json")


_cache = {}
def log_views(M, H, normal):
    if "v" not in _cache: _cache["v"] = V.build(H, M, normal)
    return _cache["v"]


def dfor(path, W, NAMES, rules, log):
    """the list file of ADinoForest: "DFOR1", json header, then 28 bytes per instance (position m, quaternion int16, scale, tint)"""
    D = np.dtype([("p", "<f4", 3), ("q", "<i2", 4), ("s", "<f4"), ("c", "<f4")]); assert D.itemsize == 28; types, blobs, off = [], [], 0
    for i, n in enumerate(NAMES):
        w = W[W["t"] == i]
        if not len(w): continue
        w = w[np.lexsort((w["p"][:, 1] // 64, w["p"][:, 0] // 64))]; a = np.zeros(len(w), D); a["p"] = w["p"]; a["q"] = np.rint(np.clip(w["q"], -1, 1) * 32767); a["s"] = w["s"] * rules[n].get("k", 1.0); a["c"] = w["tint"]
        r = {k: v for k, v in rules[n].items() if k not in ("keep", "k")}; types.append(dict(name=n, count=len(w), offset=off, **r)); blobs.append(a.tobytes()); off += a.nbytes
    j = json.dumps(dict(types=types)).encode(); j += b" " * (-(len(j) + 12) % 16); Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f: f.write(b"DFOR1\0\0\0" + struct.pack("<I", len(j)) + j); [f.write(b) for b in blobs]
    log(f"{Path(path).name}: {len(W)} instances of {len(types)} types, {off / 1e6:.0f} MB")


def rules(A):
    import subprocess, sys
    subprocess.run([sys.executable, str(Path(__file__).parent / "make_types_json.py")], check=True); return json.loads((Path(__file__).resolve().parents[2] / "Content/Data/scatter_types.json").read_text())
