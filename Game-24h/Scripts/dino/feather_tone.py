"""Side view of the painted skin under the plumage -> T_<Species>_Tone_C.png. The feather material takes the large pattern (crown, brow, cream throat, bars) from it
and only the vanes from the atlas.  python Scripts/dino/feather_tone.py deinonychus      -> also Source_Assets/dinos/<sp>/tone.json (rectangle in bind cm)"""
import sys, json, numpy as np, cv2
from pathlib import Path
from scipy import ndimage as nd
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "Tools")); import dmesh
sp = sys.argv[1]; d = R / "Source_Assets/dinos" / sp; m = dmesh.load(str(d / "body.dmesh")); N = next(d.glob("T_*_Head_C.png")).name.split("_")[1]
P, T, UV, MAT = m["P"] * 100, m["T"], m["UV0"], m["MAT"]; STEP = .4; lin = lambda a: np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
x0, x1, z0, z1 = P[:, 0].min() - 12, P[:, 0].max() + 6, -2, P[:, 2].max() + 8; W, H = int((x1 - x0) / STEP), int((z1 - z0) / STEP); acc = []
rng = np.random.default_rng(1)
for i, s in enumerate(m["materials"]):
    if s not in ("Body", "Rear", "Head"): continue
    t = T[MAT == i]; im = lin(cv2.resize(cv2.imread(str(d / f"T_{N}_{s}_C.png")), (1024, 1024), interpolation=cv2.INTER_AREA)[..., ::-1].astype(np.float32) / 255); h, w = im.shape[:2]
    a = np.linalg.norm(np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]]), axis=1) / 2; k = np.repeat(np.arange(len(t)), np.maximum(1, np.ceil(a / .05)).astype(int)); b = rng.dirichlet((1, 1, 1), len(k))
    p = np.einsum("ij,ijk->ik", b, P[t[k]]); u = np.einsum("ij,ijk->ik", b, UV[t[k]]); acc.append((p, im[np.clip(((1 - u[:, 1]) * h).astype(int), 0, h - 1), np.clip((u[:, 0] * w).astype(int), 0, w - 1)]))
p = np.concatenate([a[0] for a in acc]); c = np.concatenate([a[1] for a in acc]); ix = np.clip(((p[:, 0] - x0) / STEP).astype(int), 0, W - 1); iz = np.clip(((z1 - p[:, 2]) / STEP).astype(int), 0, H - 1); q = iz * W + ix; y = np.abs(p[:, 1])
far = np.full(W * H, -1.); np.maximum.at(far, q, y); far = nd.maximum_filter(far.reshape(H, W), 3).ravel(); ok = y > far[q] - 1.5
n = np.bincount(q[ok], minlength=W * H).astype(float); S = np.stack([np.bincount(q[ok], weights=c[ok, j], minlength=W * H) for j in range(3)], 1).reshape(H, W, 3); n = n.reshape(H, W)
g = lambda a, s: nd.gaussian_filter(a, s); sig = 1.3 / STEP; A = np.stack([g(S[..., j] / np.maximum(n, 1), sig * 0 + .01) * (n > 0) for j in range(3)], -1); M = (n > 0).astype(float)
idx = nd.distance_transform_edt(n == 0, return_distances=False, return_indices=True); far = nd.distance_transform_edt(n == 0) * STEP; soft = np.stack([g(A[..., j], 4 / STEP) for j in range(3)], -1) / np.maximum(g(M, 4 / STEP), 1e-6)[..., None]   # mean colour of the neighbourhood: no streaks outside the outline
A = A[idx[0], idx[1]]; soft = soft[idx[0], idx[1]]; k = np.clip(far / 2.5, 0, 1)[..., None]; A = A * (1 - k) + soft * k; A = np.minimum(A, .30); A = np.stack([g(A[..., j], sig) for j in range(3)], -1)
out = cv2.resize(A, (1024, 512), interpolation=cv2.INTER_AREA); o = np.where(out <= .0031308, out * 12.92, 1.055 * np.maximum(out, 0) ** (1 / 2.4) - .055)
cv2.imwrite(str(d / f"T_{N}_Tone_C.png"), (np.clip(o, 0, 1) * 255 + .5).astype("uint8")[..., ::-1]); json.dump(dict(rect=[round(float(v), 3) for v in (x0, z1, 1 / (x1 - x0), 1 / (z1 - z0))]), open(d / "tone.json", "w")); print(d / f"T_{N}_Tone_C.png", x0, x1, z0, z1, "mean", out.mean((0, 1)))
