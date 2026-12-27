"""python check.py half|full   numbers: can the player leave, are trails walkable, does water run downhill, are beds under the surface"""
import sys, os, numpy as np, torch, cv2
HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.abspath(HERE + "/../../Work/world") + "/" + sys.argv[1]
w = torch.load(D + "/world.pt"); MP = {k: v.numpy() for k, v in w["MP"].items()}; k = int(round(1.5 / w["SF"][2])); h = w["h"][::k, ::k].numpy()
gx, gy = np.gradient(h, 1.5); sl = np.degrees(np.arctan(np.hypot(gx, gy))); dep = MP["depth"]; wet = ~np.isnan(MP["water_z"])
print("height", h.min(), h.max(), "water %", wet.mean() * 100, "nan", np.isnan(h).sum())
print("wet cells whose bed is above the surface:", int((wet & (dep <= 0)).sum()))
ij = lambda x, y: (int(round((x + 1512) / 1.5)), int(round((y + 1512) / 1.5)))
b = np.minimum(np.minimum(*np.indices(h.shape)), np.minimum(*(2016 - np.indices(h.shape)))) * 1.5
for lim in (38, 44, 48):
    m = ((sl < lim) & (dep < 1.4)).astype(np.uint8); n, lab = cv2.connectedComponents(m, connectivity=4); c = lab == lab[ij(-120, -470)]
    e = c & (b < 6); q = np.argwhere(e)
    n2, l2, st, cen = cv2.connectedComponentsWithStats(cv2.dilate(e.astype(np.uint8), np.ones((25, 25))))
    print(f"slope limit {lim}: reachable {c.mean()*100:.0f} % of the square, border cells reached {len(q)}, leaks at", [(int(a[1] * 1.5 - 1512), int(a[0] * 1.5 - 1512)) for a in cen[1:12]])
    if lim == 44: cv2.imwrite(D + "/qa_reach.png", (c[::-1] * 255).astype(np.uint8))
t = (MP["trail"] < 1) & ~wet; print("trail slope: median %.1f, 95%% %.1f, 99%% %.1f deg; trail cells in water deeper than 0.6 m: %d" % (np.median(sl[t]), *np.percentile(sl[t], (95, 99)), int(((MP["trail"] < 1) & (dep > 0.6)).sum())))
for n in ("oldforest", "youngforest", "aspen", "willow", "meadow", "gravel", "rock", "marsh", "camp"): z = MP["z_" + n]; print(f"  {n}: {(z>0.5).mean()*907:.0f} ha-ish, slope median {np.median(sl[z>0.5]) if (z>0.5).any() else 0:.1f}")
