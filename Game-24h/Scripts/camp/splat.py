"""Quick look at camp meshes without Blender or Unreal (numpy, seconds): python Scripts/camp/splat.py out.png '{"items":[{"m":"bench","loc":[0,0,0],"rz":0}],"cam":[..],"at":[..],"fov":45,"size":[1400,800]}'"""
import sys, os, json, math, numpy as np
from pathlib import Path
from PIL import Image
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "Tools")); import dmesh
FILE = {"Boards": "boards", "Wood": "wood", "Bark": "bark", "SplitWood": "split", "LogEnd": "logends", "Char": "char", "Ash": "ash", "Stone": "stone", "Steel": "steel", "Brass": "brass", "Canvas": "canvas", "Wool": "wool", "Waxed": "waxed", "Card": "card", "Leather": "leather", "Strap": "leather"}
FLAT = {"Rope": (.34, .26, .15), "Copper": (.6, .3, .15), "PageEdge": (.5, .4, .25), "Coffee": (.02, .01, .005), "Page": (.7, .6, .4)}
def tex(n): return (np.asarray(Image.open(ROOT / f"Source_Assets/camp/tex/{n}_C.png").convert("RGB").resize((512, 512), Image.BOX), np.float32) / 255) ** 2.2
def main(out, A):
    W, H = A.get("size", (1400, 800)); S = 2; W *= S; H *= S; cam = np.array(A["cam"], float); f = np.array(A["at"], float) - cam; f /= np.linalg.norm(f); r = np.cross(f, (0, 0, 1)); r /= np.linalg.norm(r); u = np.cross(r, f); k = W / 2 / math.tan(math.radians(A.get("fov", 50)) / 2)
    Z = np.full((H, W), 1e9, np.float32); C = np.zeros((H, W, 3), np.float32) + (.20, .19, .16); sun = np.array(A.get("sun", (-.3, -.6, .75))); sun /= np.linalg.norm(sun); rng = np.random.default_rng(1)
    for it in A["items"]:
        d = dmesh.load(str(ROOT / "Source_Assets/camp" / (it["m"] + ".dmesh"))); a = math.radians(it.get("rz", 0)); R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]]); P = d["P"] @ R.T + it.get("loc", (0, 0, 0)); N = d["N"] @ R.T; T = d["T"].astype(int); uv = d["UV0"]; col = d["COL"]
        mi = np.asarray(d["MAT"]).astype(int)
        for s, name in enumerate(d["materials"]):
            t = T[mi == s] if len(mi) == len(T) else T
            if not len(t): continue
            p = P[t]; ar = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2; dist = np.linalg.norm(p.mean(1) - cam, axis=1); n = np.ceil(ar * (k / dist) ** 2 * 1.6).astype(int).clip(1, 400); idx = np.repeat(np.arange(len(t)), n); b = rng.random((len(idx), 2)); fl = b.sum(1) > 1; b[fl] = 1 - b[fl]; w = np.stack([1 - b.sum(1), b[:, 0], b[:, 1]], 1)
            q = (P[t[idx]] * w[..., None]).sum(1); nn = (N[t[idx]] * w[..., None]).sum(1); tuv = (uv[t[idx]] * w[..., None]).sum(1); c4 = (col[t[idx]] * w[..., None]).sum(1); v = q - cam; z = v @ f; x = (v @ r / z * k + W / 2).astype(int); y = (H / 2 - v @ u / z * k).astype(int); ok = (z > .05) & (x >= 0) & (x < W) & (y >= 0) & (y < H) & ((nn * v).sum(1) < 0)
            if name in FILE: tx = tex(FILE[name]); c = tx[((1 - tuv[:, 1]) % 1 * 511).astype(int), (tuv[:, 0] % 1 * 511).astype(int)]
            else: c = np.tile(np.array(FLAT.get(name, (.3, .3, .3)), np.float32), (len(q), 1))
            c = c * (1 - .85 * c4[:, :1]) * (.3 + .25 * nn[:, 2:3] + .9 * np.clip(nn @ sun, 0, 1)[:, None]); x, y, z, c = x[ok], y[ok], z[ok], c[ok]; o = np.argsort(-z); x, y, z, c = x[o], y[o], z[o], c[o]; keep = z < Z[y, x] ; x, y, z, c = x[keep], y[keep], z[keep], c[keep]; Z[y, x] = z; C[y, x] = c
    im = np.clip(C, 0, 1) ** (1 / 2.2); Image.fromarray((im * 255).astype(np.uint8)).resize((W // S, H // S), Image.BOX).save(ROOT / out)
if __name__ == "__main__": main(sys.argv[1], json.loads(sys.argv[2]))
