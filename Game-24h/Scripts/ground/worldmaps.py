"""Maps of the terrain team -> two textures for M_Reserve (u = X north, v = Y east, 0..1 over the 3024 m square).  python Scripts/ground/worldmaps.py
T_WorldA: R height above the water edge ((m + 1) / 4, from ground height minus the nearest water level; under water negative), G canopy, B moisture, A trail closeness.  T_WorldB: R aspen, G river bed (moving water) 0..1, B trail distance m / 4, A gravel zone"""
import os; os.environ.setdefault("OMP_NUM_THREADS", "4")
import numpy as np, cv2
from pathlib import Path
from scipy import ndimage as nd
R = Path(__file__).resolve().parents[2]; S = R / "Source_Assets/world"; O = R / "Source_Assets/ground/tex"
def main():
    m = np.load(S / "maps.npz"); h = np.load(S / "height.npy", mmap_mode="r")[::2, ::2].astype(np.float32); wz = m["water_z"].astype(np.float32); wet = np.isfinite(wz)
    d, (ix, iy) = nd.distance_transform_edt(~wet, return_indices=True); lvl = wz[ix, iy]; above = h - lvl; above = np.where(d * 1.5 > 14, 3., above); shore = np.where(wet, np.minimum(above, -.02), np.maximum(above, 0))
    sp = np.hypot(m["flow_x"], m["flow_y"]); sp = np.where(wet, sp, 0); sp = np.nan_to_num(sp)[ix, iy] * (d * 1.5 < 25); river = np.clip(sp / .15, 0, 1); river = cv2.GaussianBlur(river.astype(np.float32), (0, 0), 1.5)
    g = lambda k: np.nan_to_num(m[k]).astype(np.float32) if k in m else np.zeros_like(h)
    tr = g("trail") if "trail" in m else np.full_like(h, 99.); A = [np.clip((shore + 1) / 4, 0, 1), g("canopy"), g("moisture"), np.exp(-(tr / 1.2) ** 2)]; B = [g("z_aspen"), river, np.clip(tr / 4, 0, 1), g("z_gravel")]
    for n, L in (("A", A), ("B", B)):
        im = np.stack([np.clip(np.asarray(c, np.float32), 0, 1).T for c in L], -1); im = cv2.resize(im, (2048, 2048), interpolation=cv2.INTER_CUBIC).clip(0, 1); px = (im[..., [2, 1, 0, 3]] * 255 + .5).astype(np.uint8); px[..., 3] = np.maximum(px[..., 3], 1); cv2.imwrite(str(O / f"World{n}.png"), px)      # Unreal's PNG import repaints the colour of pixels with alpha 0; print(n, im.mean((0, 1)))
if __name__ == "__main__": main()
