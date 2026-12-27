"""Water surfaces and the water data file from the terrain maps.

    python Scripts/water/build_water.py                      Source_Assets/world -> Source_Assets/water/water_*.dmesh, Content/Data/water.bin
    python Scripts/water/build_water.py --test               Work/water/world    -> Source_Assets/water/test_water_*.dmesh, Content/Data/water_test.bin

Reads maps.npz (water_z, depth, flow_x, flow_y, shore, stream) and height.npy (any finer multiple of the map step). About 20 s.
water.bin: 64 byte head (DWAT, version, N, origin m, step m, packed sizes) + zlib blocks: surface z float32, RGBA16F (flow x, flow y, signed depth, signed shore distance), RGBA8 (riffle, river, silt, bed roughness), then boulders in the current (x, y, radius float32).
Sample [iy * N + ix] sits at x = origin + ix * step, y = origin_y + iy * step; both origins are equal, the map is square.
"""
import argparse, struct, sys, zlib, os, json
import numpy as np
from scipy import ndimage as nd
sys.path.insert(0, "Tools"); import dmesh
ap = argparse.ArgumentParser(); ap.add_argument("--test", action="store_true"); ap.add_argument("--world"); a = ap.parse_args()
W = a.world or ("Work/water/world" if a.test else "Source_Assets/world")
pre, binf = ("test_water", "Content/Data/water_test.bin") if a.test else ("water", "Content/Data/water.bin")
m = np.load(f"{W}/maps.npz"); H = np.load(f"{W}/height.npy")
wz, flx, fly, stream = (m[k].astype(np.float32) for k in ("water_z", "flow_x", "flow_y", "stream"))
C = float(m["cell"]) if "cell" in m else 1.5
x0, y0 = (map(float, m["origin"]) if "origin" in m else (-1512.0, -1512.0))
n = wz.shape[0]; s = (H.shape[0] - 1) // (n - 1); h = H[::s, ::s].astype(np.float32)
wet = np.isfinite(wz) & (wz > h - 0.01) & (m["depth"] > 0)
# surface height carried over the banks, smoothed only outside the water
dist, (ii, jj) = nd.distance_transform_edt(~wet, return_indices=True)
ext = wz[ii, jj]
w = (dist < 12 / C).astype(np.float32); sm = nd.gaussian_filter(ext * w, 1.5) / np.maximum(nd.gaussian_filter(w, 1.5), 1e-3)
ext = np.where(wet, wz, sm)
dep = ext - h                                                                             # signed depth
dry_low = (~wet) & (dep > 0); dep[dry_low] = -0.02                                         # hollows behind a bank are not water
shore = np.where(wet, -nd.distance_transform_edt(wet), dist) * C
fx, fy = np.nan_to_num(flx), np.nan_to_num(fly); fx = np.where(wet, fx, 0); fy = np.where(wet, fy, 0)
wf = wet.astype(np.float32); k = nd.gaussian_filter(wf, 1.0); g = lambda q: nd.gaussian_filter(q, 1.0) / np.maximum(k, 1e-3)
fxs, fys = (np.where(wet, 0.5 * q + 0.5 * g(q), np.where(dist < 5, q[ii, jj], 0)) for q in (fx, fy))      # current goes on under the bank: no stripes at the edge
sp = np.hypot(fxs, fys)
gx, gy = np.gradient(ext, C); drop = np.clip(-(gx * fxs + gy * fys) / np.maximum(sp, 0.05), 0, 0.5)    # fall per metre along the current
fr = sp / np.sqrt(9.81 * np.maximum(dep, 0.06))
S = lambda e0, e1, q: (lambda t: t * t * (3 - 2 * t))(np.clip((q - e0) / (e1 - e0), 0, 1))
riffle = np.clip(S(0.45, 1.15, fr) * S(0.15, 0.6, sp) * 0.75 + S(0.018, 0.08, drop) * S(0.15, 0.5, sp) * 0.8, 0, 1)
# boulders standing in the current: a torn wake behind each
rk = f"{W}/rocks.json"
rocks = np.array([r[:4] for r in json.load(open(rk))]) if os.path.exists(rk) else np.zeros((0, 4))
sc = f"{W}/scatter/rock.npz"
if not os.path.exists(sc): sc = f"{W}/scatter/rocks.npz"
if os.path.exists(sc):
    try:
        z = np.load(sc); P = z["pos"] if "pos" in z else z["position"]; q = z["scale"].reshape(len(P), -1)[:, 0]
        if "type_names" in z and "type" in z:
            sys.path.insert(0, "Scripts/planting")
            from types_ import T as scatter
            radii = [scatter[k]["h"] * 0.46 for k in z["type_names"]]
            q = q * np.array(radii)[z["type"]]
        elif "radius" in z: q = q * float(z["radius"])
        rocks = np.c_[P[:, :3], q]
    except Exception as e: print("rocks.npz not understood:", e)
XX = x0 + C * np.arange(n); YY = y0 + C * np.arange(n); cnt = 0; inflow = []
for rx, ry, rz, rr in rocks:
    i, j = int(round((rx - x0) / C)), int(round((ry - y0) / C))
    if not (2 < i < n - 3 and 2 < j < n - 3) or not wet[i, j] or sp[i, j] < 0.25 or rr < 0.15: continue
    L = min(rr * 6 * sp[i, j], 9); e = int(L / C) + 3
    I, J = slice(max(i - e, 0), i + e + 1), slice(max(j - e, 0), j + e + 1)
    dx, dy = np.meshgrid(XX[I] - rx, YY[J] - ry, indexing="ij"); ux, uy = fxs[i, j] / sp[i, j], fys[i, j] / sp[i, j]
    al, ac = dx * ux + dy * uy, -dx * uy + dy * ux
    wk = np.exp(-(ac / (rr * 0.8 + C * 0.5 + np.clip(al, 0, None) * 0.12)) ** 2) * np.where(al > -rr, np.exp(-np.clip(al, 0, None) / L * 1.6), np.exp(-((al + rr) / (0.4 + C * .4)) ** 2))
    riffle[I, J] = np.maximum(riffle[I, J], wk * S(0.25, 1.1, sp[i, j]) * 0.8); cnt += 1; inflow.append((rx, ry, rr * 0.8))
river = np.clip(S(0.05, 0.3, nd.gaussian_filter(np.where(wet, sp, 0), 3) / np.maximum(nd.gaussian_filter(wf, 3), 1e-2)), 0, 1)
# Reserve maps store metres to a stream. The synthetic water test stores a 0..1 mask.
stream_weight = (1 - S(.9, 3.5, np.nan_to_num(stream, nan=60.))) if np.nanmax(stream) > 1.5 else np.nan_to_num(stream)
river = np.clip(np.maximum(river, np.where(dist < 4, nd.maximum_filter(stream_weight, 3), 0)), 0, 1)
print("lake sample", river[int(round((-650-x0)/C)),int(round((-400-y0)/C))] if not a.test else "test")
silt = np.clip(S(0.4, 0.05, sp) * river, 0, 1)
rough = np.clip(np.abs(h - nd.gaussian_filter(h, 2)) * 8, 0, 1)
near = dist < 6 / C
low = (~wet) & (h < ext + 0.03); ext = np.where(low, h - 0.25, ext)                       # the sheet dives where dry ground is lower than the water
Z = np.where(near | wet, ext, -1e6).astype(np.float32)
A = np.stack([fxs, fys, np.clip(np.where(near | wet, dep, -9), -9, 60), np.clip(shore, -200, 200)], -1).astype(np.float16)
B = (np.stack([riffle, river, silt, rough], -1) * 255 + 0.5).astype(np.uint8)
B = B[..., [2, 1, 0, 3]]                                                                   # FColor is BGRA in memory
T = lambda q: np.ascontiguousarray(np.swapaxes(q, 0, 1)).tobytes()
pk = [zlib.compress(T(q), 6) for q in (Z, A, B)]
os.makedirs("Content/Data", exist_ok=True)
assert abs(x0 - y0) < 1e-6 or a.test, "square map with equal origins expected"
if abs(x0 - y0) > 1e-6: raise SystemExit("origins differ")
with open(binf, "wb") as f:
    hd = b"DWAT" + struct.pack("<iiffiiii", 1, n, x0, C, *map(len, pk), len(inflow)); f.write(hd + b"\0" * (64 - len(hd)) + b"".join(pk) + np.array(inflow, np.float32).reshape(-1, 3).tobytes())

# surfaces: river and stream on the map grid (1.5 m), the flat lake on a double grid; tiles of 256 m for culling
flat = (np.abs(ext) < 0.02) & (river < 0.02)
def surface(step, sel, name, lift_edge=True):
    cells = nd.binary_dilation(sel, iterations=int(np.ceil(2.5 / C)))
    q = cells[: (n - 1) // step * step, : (n - 1) // step * step].reshape((n - 1) // step, step, (n - 1) // step, step).any((1, 3))
    I, J = np.nonzero(q); out = []
    ti = ((I * step * C) // 256).astype(int) * 1000 + ((J * step * C) // 256).astype(int)
    for t in np.unique(ti):
        i, j = I[ti == t] * step, J[ti == t] * step
        idx = np.stack([i * n + j, (i + step) * n + j, (i + step) * n + j + step, i * n + j + step], 1)
        u, inv = np.unique(idx, return_inverse=True); inv = inv.reshape(-1, 4)
        ui, uj = u // n, u % n; z = ext[ui, uj]
        P = np.c_[x0 + ui * C, -(y0 + uj * C), z]
        F = np.r_[inv[:, [0, 2, 1]], inv[:, [0, 3, 2]]]
        dmesh.save(f"Source_Assets/water/{pre}_{name}_{len(out):02d}.dmesh", P, F, UV0=np.c_[x0 + ui * C, 1 - (y0 + uj * C)], materials=["Water"]); out.append((len(P), len(F)))
    print(name, len(out), "tiles", sum(o[1] for o in out), "triangles")
for f in os.listdir("Source_Assets/water"):
    if f.startswith(pre + "_") and f.endswith(".dmesh"): os.remove("Source_Assets/water/" + f)
surface(1, wet & ~flat, "river")
lk = max(1, int(round(3 / C)))
surface(lk, wet & flat & ~nd.binary_dilation(wet & ~flat, iterations=int(np.ceil(2.5 / C))), "lake")
print("map", n, "step", C, "wet %.3f" % wet.mean(), "boulder wakes", cnt, "riffle>0.5 share of river %.2f" % ((riffle > .5) & wet & (river > .5)).sum().__truediv__(max((wet & (river > .5)).sum(), 1)), "file %.1f MB" % (os.path.getsize(binf) / 1e6))
np.savez(f"Work/water/{pre}_debug.npz", riffle=riffle, river=river, dep=dep)
