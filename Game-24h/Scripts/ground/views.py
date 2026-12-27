"""python Scripts/ground/views.py  -> Work/ground/lk/std.json: the six cameras of the game at full view, then trails, crouched, gravel bar (order = NAMES)"""
import campath as c, numpy as np
NAMES = ["OldForest", "AspenSlope", "Meadow", "River", "Camp", "Lake"]
V = [c.place(n) for n in NAMES] + [[-123.0, -442.5, 85, -13, 300, 65], [-12, -720, 85, -12, 250, 65], [186, -930, 85, -14, 30, 65], [760, 700, 150, -20, 20, 70], [752, 748, 165, -35, 60, 65], [-60, -480, 165, -14, 160, 75]]
if __name__ == "__main__":
    m = np.load(c.R / "Source_Assets/world/maps.npz"); g = m["z_gravel"].astype(np.float32) * (m["depth"] <= 0); i = np.argwhere(g > .9); P = i * 1.5 - 1512; d = np.hypot(P[:, 0] - 748, P[:, 1] - 742); e = __import__("scipy.ndimage").ndimage.distance_transform_edt(g > .8)[i[:, 0], i[:, 1]]; k = P[np.argmax(np.where((d > 40) & (d < 400), e, -1))]; print("gravel", k, len(i))
    V[9] = [float(k[0]), float(k[1]), 150, -20, float(np.degrees(np.arctan2(742 - k[1], 748 - k[0]))) + 20, 70]; c.write(c.R / "Work/ground/lk/std.json", V)
