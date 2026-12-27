"""Distance fields and display meshes of the rifle for the hands, sampled from the shapes of the rifle worker (Assets/rifle/parts.py).

    python Assets/hands/solver/fields.py       # rebuilds Assets/build/hands/rifle_field.npz and rifle_mesh.npz

Rifle space: X muzzle, Y right, Z up, cm. Moving state: lift 0..1 (60 degrees), slide 0..1 (10 cm), trig 0..1 (7 degrees).
"""
import math
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILD = ROOT / "Assets/build/hands"
DEV = "cpu"
BORE, LIFT, TRAVEL = 5.6, math.radians(60.0), 10.0
TRIG_PIVOT, TRIG_ANG = (9.75, 0.0, 1.75), math.radians(7.0)
BOXES = dict(static=((-15, -5, -12), (52, 5, 15), 0.1), bolt=((5, -3, -1.2), (25.5, 7, 8.6), 0.08), shroud=((0, -3, 3), (9, 3, 9), 0.1), trigger=((7, -2, -4), (12, 2, 3), 0.08))


def build(what="fm"):
    sys.path.insert(0, str(ROOT / "Assets/rifle"))
    import parts as R
    import sdf as S
    torch.set_grad_enabled(False)
    solids = dict(static=lambda p: S.union(*[f(p) for f in (R.stock_closed, R.butt_pad, R.grip_cap, R.bottom_metal, R.receiver, R.scope_base, R.scope_rings, R.scope_saddle, R.scope_solid, R.barrel_solid, R.sling_studs)]),
                  bolt=R.bolt, shroud=lambda p: S.union(R.shroud(p), R.safety(p)), trigger=R.trigger)
    out = {}
    for n, f in (solids.items() if "f" in what else ()):
        lo, hi, h = BOXES[n]
        k = [int(round((hi[i] - lo[i]) / h)) + 1 for i in range(3)]
        ax = [torch.arange(k[i], device=DEV, dtype=torch.float32) * h + lo[i] for i in range(3)]
        G = torch.zeros(k, dtype=torch.float32)
        for i in range(k[0]):
            y, z = torch.meshgrid(ax[1], ax[2], indexing="ij")
            p = torch.stack([torch.full_like(y, ax[0][i].item()), y, z], -1).reshape(-1, 3)
            G[i] = f(p).reshape(k[1], k[2]).cpu()
        out[n] = G.numpy().clip(-3, 6).astype(np.float16)
        print(n, k, float(G.min()), flush=True)
    if out:
        np.savez(BUILD / "rifle_field.npz", **out)
    if "m" not in what:
        return
    del out
    torch.cuda.empty_cache()
    m = {}
    show = dict(wood=(lambda p: S.union(R.stock_closed(p)), (-27, -4, -12), (52, 4, 8), 0.12), metal=(lambda p: S.union(*[f(p) for f in (R.bottom_metal, R.receiver, R.scope_base, R.scope_rings, R.scope_saddle, R.scope_solid, R.butt_pad, R.grip_cap)]), (-27, -4, -12), (36, 4, 15), 0.09),
                barrel=(lambda p: S.union(R.barrel_solid(p), R.front_sight(p)), (20, -3, 3), (86, 3, 9), 0.12), bolt=(R.bolt, (5, -3, -1.2), (25.5, 7, 8.6), 0.07),
                shroud=(lambda p: S.union(R.shroud(p), R.safety(p)), (0, -3, 3), (9, 3, 9), 0.07), trigger=(R.trigger, (7, -2, -4), (12, 2, 3), 0.05))
    for n, (f, lo, hi, h) in show.items():
        V, F = S.mesh(f, np.array(lo, float), np.array(hi, float), h, block=12)
        m[n + "_v"], m[n + "_t"] = V.astype(np.float32), F.astype(np.int32)
        print("mesh", n, len(V), flush=True)
    np.savez(BUILD / "rifle_mesh.npz", **m)


def bolt_tf(lift, slide, dev=None):
    """(B,4,4) of the bolt group in rifle space for lift and slide 0..1."""
    lift, slide = torch.as_tensor(lift, dtype=torch.float32, device=dev or DEV), torch.as_tensor(slide, dtype=torch.float32, device=dev or DEV)
    a = -lift * LIFT                       # the knob is at +Y and goes up: y -> z in left-handed axes with rotation matrix [[c,-s],[s,c]] on (y,z)
    a = lift * LIFT
    M = torch.zeros(*a.shape, 4, 4, device=a.device)
    c, s = torch.cos(a), torch.sin(a)
    M[..., 0, 0], M[..., 3, 3] = 1, 1
    M[..., 1, 1], M[..., 1, 2], M[..., 2, 1], M[..., 2, 2] = c, -s, s, c
    M[..., 0, 3] = -slide * TRAVEL
    M[..., 1, 3], M[..., 2, 3] = s * BORE, BORE - c * BORE
    return M


def rigid_inv(M):
    R = M[:, :3, :3].transpose(1, 2)
    N = torch.zeros_like(M)
    N[:, :3, :3], N[:, :3, 3], N[:, 3, 3] = R, -(R @ M[:, :3, 3:])[..., 0], 1
    return N


def trig_tf(t):
    t = torch.as_tensor(t, dtype=torch.float32, device=DEV)
    a = t * TRIG_ANG                       # blade below the pivot goes back (-X)
    M = torch.zeros(*a.shape, 4, 4, device=a.device)
    c, s = torch.cos(a), torch.sin(a)
    px, pz = TRIG_PIVOT[0], TRIG_PIVOT[2]
    M[..., 0, 0], M[..., 0, 2], M[..., 2, 0], M[..., 2, 2], M[..., 1, 1], M[..., 3, 3] = c, s, -s, c, 1, 1
    M[..., 0, 3], M[..., 2, 3] = px - c * px - s * pz, pz + s * px - c * pz
    return M


def cartridge_sd(p):
    """Local space of the cartridge: origin at the base centre, +X to the bullet."""
    x, r = p[..., 0], torch.sqrt(p[..., 1] ** 2 + p[..., 2] ** 2 + 1e-9)
    R = torch.where(x < 5.0, 0.676 - 0.008 * x, torch.where(x < 5.6, 0.636 - 0.25 * (x - 5.0), torch.where(x < 6.55, torch.full_like(x, 0.486), 0.476 * torch.sqrt(torch.clamp(1 - ((x - 6.3) / 2.15).clamp(min=0) ** 2, min=1e-4)))))
    a, b = r - R, torch.maximum(-x, x - 8.4)
    return torch.minimum(torch.maximum(a, b), torch.zeros_like(a)) + torch.sqrt(a.clamp(min=0) ** 2 + b.clamp(min=0) ** 2 + 1e-12)


class Fields:
    def __init__(self):
        z = np.load(BUILD / "rifle_field.npz")
        self.g = {}
        for n in BOXES:
            lo, hi, h = BOXES[n]
            G = torch.tensor(z[n].astype(np.float32), device=DEV)
            self.g[n] = (G.permute(2, 1, 0)[None, None], torch.tensor(lo, device=DEV, dtype=torch.float32), torch.tensor([lo[i] + (G.shape[i] - 1) * h for i in range(3)], device=DEV, dtype=torch.float32))

    def grid(self, n, p):
        """p (...,3) -> distance; outside of the box the distance to the box is added."""
        G, lo, hi = self.g[n]
        q = torch.minimum(torch.maximum(p, lo), hi)
        u = (q - lo) / (hi - lo) * 2 - 1
        d = torch.nn.functional.grid_sample(G, u.reshape(1, 1, 1, -1, 3), mode="bilinear", padding_mode="border", align_corners=True).reshape(p.shape[:-1])
        o = p - q
        return d + torch.sqrt((o * o).sum(-1) + 1e-12)

    def rifle(self, p, st, only=None):
        """p (B,N,3) rifle space; st: dict of (B,) tensors lift, slide, trig and optional cart (B,4,4). Returns (B,N) distance."""
        if "_inv" not in st:                                   # the state does not change while the solver runs
            with torch.no_grad():
                st["_inv"] = {"bolt": rigid_inv(bolt_tf(st["lift"], st["slide"])), "trigger": rigid_inv(trig_tf(st["trig"])), "cart": None if st.get("cart") is None else rigid_inv(st["cart"])}
        I = st["_inv"]
        tr = lambda M, x: x @ M[:, :3, :3].transpose(1, 2) + M[:, None, :3, 3]
        r = {}
        if only is None or "static" in only: r["static"] = self.grid("static", p)
        if only is None or "bolt" in only: r["bolt"] = self.grid("bolt", tr(I["bolt"], p))
        if only is None or "shroud" in only: r["shroud"] = self.grid("shroud", torch.stack([p[..., 0] + st["slide"][:, None] * TRAVEL, p[..., 1], p[..., 2]], -1))
        if only is None or "trigger" in only: r["trigger"] = self.grid("trigger", tr(I["trigger"], p))
        if I["cart"] is not None and (only is None or "cart" in only): r["cart"] = cartridge_sd(tr(I["cart"], p))
        return r


if __name__ == "__main__":
    build(*sys.argv[1:2])
