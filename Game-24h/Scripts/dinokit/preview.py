"""Fast colour check without baking: pictures projected onto the vertices of a mesh (vertex colours), rendered with our rasteriser.
    python Scripts/dinokit/preview.py triceratops --mesh fit.npz --out x.png"""
import sys, os, argparse, importlib
import numpy as np, torch
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "species"), os.path.join(ROOT, "Tools")]
import mesh as M, raster as R, cams as C, project as PJ, look
from PIL import Image
ap = argparse.ArgumentParser(); ap.add_argument("species"); ap.add_argument("--mesh", default="fit.npz"); ap.add_argument("--out", required=True); ap.add_argument("--views", default="side,45_8,front,140_15"); ap.add_argument("--size", type=int, default=1100); a = ap.parse_args()
sp = importlib.import_module(a.species); d = np.load(os.path.join(ROOT, "Work", "dinos", sp.FOLDER, a.mesh)); P, T = d["P"].astype(float), d["T"].astype(np.int64)
X, TT = C.t(P), torch.as_tensor(T, device=R.DEV); N = C.t(M.smooth(M.normals(P, T), T, 6)); cs = C.load_cams(ROOT, sp.FOLDER, sp.CAMS)
PJ.prepare(cs, X, TT, normals=False); g = PJ.colour_gains(cs, X[::7], N[::7], sp.MAIN) if False else None
for c in cs: PJ.to_gpu(c, "lo")
g = PJ.colour_gains(cs, X[::5], N[::5], sp.MAIN); al, cf, _ = PJ.project(cs, X.cpu(), N.cpu(), g, normals=False); al = al.numpy(); al[cf.numpy() < .01] = (.4, 0, .4); np.savez(os.path.join(ROOT, "Work", "dinos", sp.FOLDER, "preview.npz"), P=P, T=T, col=al)
im = []
for v in a.views.split(","): im.append(look.clay(P, T, v, a.size, int(a.size * .62), col=al * 1.25, light=(-.2, .5, .85)))
Image.fromarray(np.concatenate([np.concatenate(im[i:i + 2], 1) for i in range(0, len(im), 2)])).save(a.out)
