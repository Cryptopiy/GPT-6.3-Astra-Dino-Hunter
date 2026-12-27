"""Content/Data/nature_map.bin for the reserve, from Source_Assets/world (height.npy, maps.npz). Run again when the terrain changes: python Scripts/nature/make_map.py
Format: int32 'NATM', int32 n, float half size (m), int32 0, then n*n BGRA8, row = y (east), column = x (north):
R mist floor height / 100 m, G how much low mist gathers here 0..1, B crown cover 0..1, A open water 0..1"""
import struct, numpy as np
from pathlib import Path
from scipy import ndimage
R = Path(__file__).resolve().parents[2]; W = R / "Source_Assets/world"
H = np.load(W / "height.npy")[::2, ::2].astype(np.float32); M = np.load(W / "maps.npz"); n = 512; half = 1512.
def small(a, order=1): return ndimage.zoom(np.nan_to_num(a.astype(np.float32)), n / a.shape[0], order=order, mode="nearest", grid_mode=True)
h, dep, can, moist = small(H), small(M["depth"]), small(M["canopy"]), small(M["moisture"])
wz = M["water_z"]; surf = np.where(np.isfinite(wz), wz, H); surf = small(surf)
low = ndimage.gaussian_filter(ndimage.minimum_filter(surf, 27), 10)      # ground of the valley around, ~160 m wide window
above = surf - low; water = np.clip(dep / .25, 0, 1)
near = np.exp(-ndimage.distance_transform_edt(water < .5) * (2 * half / n) / 90.)    # 90 m fall-off from lake and river
mist = np.clip(.25 * moist + near * 1.05, 0, 1) * np.clip(1.3 - above / 22., 0, 1); mist = ndimage.gaussian_filter(np.maximum(mist, .12 * np.clip(1.2 - above / 12., 0, 1)), 2)
b = lambda a: (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)
img = np.stack([b(ndimage.gaussian_filter(can, .7)), b(mist), b(low / 100), b(water)], -1).transpose(1, 0, 2)
(R / "Content/Data").mkdir(parents=True, exist_ok=True); (R / "Content/Data/nature_map.bin").write_bytes(struct.pack("<iifi", 0x4D54414E, n, half, 0) + img.tobytes())
print("mist floor", low.min(), low.max(), "canopy mean", can.mean())
