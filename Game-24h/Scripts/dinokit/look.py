"""Quick pictures of a mesh with our own rasteriser (no Blender): clay or colour, several views on one sheet.
    python Scripts/dinokit/look.py Work/dinos/triceratops/base.npz --out x.png --views side,front,top,back,q1,q2 [--size 900]"""
import sys, os, argparse
import numpy as np, torch
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(ROOT, "Tools")]
import raster as R, mesh as MM
from PIL import Image

# view: right, up, toward viewer (body axes: +X forward, +Y left, +Z up)
VIEWS = {"side": ((-1, 0, 0), (0, 0, 1)), "right": ((1, 0, 0), (0, 0, 1)), "front": ((0, 1, 0), (0, 0, 1)), "back": ((0, -1, 0), (0, 0, 1)), "top": ((-1, 0, 0), (0, -1, 0)), "bottom": ((-1, 0, 0), (0, 1, 0))}


def axes(v):
    """name or (yaw, pitch) in degrees: yaw 0 = camera in front of the animal, 90 = at its left side, pitch > 0 from above"""
    if isinstance(v, str) and v in VIEWS:
        r, u = map(np.array, VIEWS[v])
        r = r.astype(float); u = u.astype(float)
    else:
        if isinstance(v, str): v = tuple(float(q) for q in v.split("_"))
        y, p = np.radians(v[0]), np.radians(v[1])
        d = np.array([np.cos(p) * np.cos(y), np.cos(p) * np.sin(y), np.sin(p)])       # toward the viewer
        r = np.array([-np.sin(y), np.cos(y), 0]); u = np.cross(d, r)
    return r, u, np.cross(r, u)


def project(P, v, W, H, box=None, ppm=None, centre=None, margin=.03):
    r, u, d = axes(v)
    a, b = P @ r, P @ u
    if centre is None:
        ref = P if box is None else P[box]
        a0, a1, b0, b1 = (ref @ r).min(), (ref @ r).max(), (ref @ u).min(), (ref @ u).max()
        ppm = min(W / (a1 - a0), H / (b1 - b0)) * (1 - 2 * margin); centre = ((a0 + a1) / 2, (b0 + b1) / 2)
    return np.stack([(a - centre[0]) * ppm + W / 2, H / 2 - (b - centre[1]) * ppm, -(P @ d)], 1), (r, u, d), ppm


def clay(P, T, v, W=900, H=600, N=None, col=None, light=(-.35, .55, .75), **k):
    N = MM.normals(P, T) if N is None else N
    q, (r, u, d), ppm = project(P, v, W, H, **k)
    tid, ba, z = R.raster(q, T, W, H)
    n = R.interp(np.stack([N @ r, N @ u, N @ d], 1), T, tid, ba); n = n / n.norm(dim=2, keepdim=True).clamp(min=1e-6)
    L = torch.tensor(light, device=R.DEV); L = L / L.norm()
    dif = (n @ L).clamp(min=0); amb = .28 + .14 * n[..., 1]
    c = torch.full((H, W, 3), .55, device=R.DEV) if col is None else R.interp(col, T, tid, ba)
    s = (c * (amb + .85 * dif)[..., None]).clamp(0, 1) ** (1 / 2.2)
    s[tid < 0] = .45
    return (s.cpu().numpy() * 255).astype(np.uint8)


def sheet(P, T, views, size=900, out=None, cols=2, **k):
    N = MM.normals(P, T); im = [clay(P, T, v, size, int(size * .66), N=N, **k) for v in views]
    while len(im) % cols: im.append(np.zeros_like(im[0]))
    S = np.concatenate([np.concatenate(im[i:i + cols], 1) for i in range(0, len(im), cols)])
    if out: os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True); Image.fromarray(S).save(out)
    return S


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("mesh"); ap.add_argument("--out", required=True); ap.add_argument("--views", default="side,front,top,back,45_10,135_15"); ap.add_argument("--size", type=int, default=900)
    ap.add_argument("--box", help="x0,y0,z0,x1,y1,z1 frame only this part"); a = ap.parse_args()
    if a.mesh.endswith(".npz"): d = np.load(a.mesh); P, T = d["P"], d["T"]
    else:
        import dmesh; d = dmesh.load(a.mesh); P, T = d["P"].astype(float), d["T"].astype(np.int64)
    k = {}
    if a.box:
        b = np.array([float(q) for q in a.box.split(",")]); k["box"] = ((P >= b[:3]) & (P <= b[3:])).all(1)
    sheet(P, T, a.views.split(","), a.size, a.out, **k)
