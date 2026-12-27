"""Leaf sheets for flying leaves: 4 x 3 cells, 1024 x 768 -> Source_Assets/fx/T_LeafG_C.png (green), T_LeafY_C.png (autumn).
Source: Astra scan sheets on white (References/foliage_sheets/aspen_leaves_*).   python Scripts/fx/leaves.py"""
import numpy as np, cv2
from pathlib import Path
from scipy.ndimage import label, distance_transform_edt
ROOT = Path(__file__).resolve().parents[2]


def sheet(src, dst):
    im = cv2.imread(str(ROOT / src)).astype(np.float32) / 255
    bg = np.median(np.concatenate([im[:12].reshape(-1, 3), im[-12:].reshape(-1, 3)]), 0)
    a = np.clip((np.abs(im - bg).max(-1) - .06) / .10, 0, 1)
    lab, n = label(a > .5); size = np.bincount(lab.ravel()); size[0] = 0
    ids = [i for i in np.argsort(size)[::-1][:12] if size[i] > 2000]
    k = distance_transform_edt(a < .95, return_distances=False, return_indices=True); solid = im[k[0], k[1]]  # colour runs over the edge
    box = []
    for i in ids:
        y, x = np.where(lab == i); box.append((y.min(), y.max(), x.min(), x.max(), i))
    C = np.zeros((768, 1024, 4), np.float32)
    for j in range(12):
        y0, y1, x0, x1, i = box[j % len(box)]; s = max(y1 - y0, x1 - x0) * 1.08; cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
        m = cv2.dilate((lab == i).astype(np.uint8), np.ones((5, 5), np.uint8))
        M = np.array([[256 / s, 0, 128 - cx * 256 / s], [0, 256 / s, 128 - cy * 256 / s]], np.float32)
        c = cv2.warpAffine(np.dstack([solid, a * m]), M, (256, 256), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        c[:2, :, 3] = c[-2:, :, 3] = 0; c[:, :2, 3] = c[:, -2:, 3] = 0
        r, q = divmod(j, 4); C[r * 256:(r + 1) * 256, q * 256:(q + 1) * 256] = c
    cv2.imwrite(str(ROOT / "Source_Assets/fx" / dst), (np.clip(C, 0, 1) * 255 + .5).astype(np.uint8)); print(dst, len(ids), "leaves")


sheet("References/foliage_sheets/aspen_leaves_green.png", "T_LeafG_C.png")
for y in ("aspen_leaves_yellow", "aspen_leaves_brown"):
    p = f"References/foliage_sheets/{y}.png"
    if (ROOT / p).exists():
        sheet(p, "T_LeafY_C.png"); break
else:  # until the autumn sheet arrives: the green one, turned yellow
    im = cv2.imread(str(ROOT / "Source_Assets/fx/T_LeafG_C.png"), -1).astype(np.float32); l = im[..., :3].mean(-1)
    im[..., 0] = l * .25; im[..., 1] = l * 1.15; im[..., 2] = l * 1.7
    cv2.imwrite(str(ROOT / "Source_Assets/fx/T_LeafY_C.png"), np.clip(im, 0, 255).astype(np.uint8)); print("autumn sheet: stand-in")
