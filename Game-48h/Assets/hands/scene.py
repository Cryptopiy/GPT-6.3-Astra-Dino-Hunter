"""Puts rifle and arms together for quick pictures (view.py)."""
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "solver")]
import rig as RG  # noqa: E402
import view as VW  # noqa: E402
import fields as FL  # noqa: E402
from rig import BUILD, IDX  # noqa: E402

COL = dict(wood=((0.20, 0.075, 0.028), 0.42), metal=((0.035, 0.037, 0.042), 0.42), barrel=((0.03, 0.032, 0.037), 0.38), bolt=((0.045, 0.047, 0.052), 0.33), shroud=((0.035, 0.037, 0.042), 0.4), trigger=((0.05, 0.05, 0.055), 0.35))
BRASS = (0.55, 0.36, 0.13)
_mesh = None


def xf(M, v):
    return v @ M[:3, :3].T + M[:3, 3]


def rifle(R=np.eye(4), lift=0.0, slide=0.0, trig=0.0, cart=None):
    """Meshes in the space of R (rifle -> picture space)."""
    global _mesh
    if _mesh is None:
        _mesh = dict(np.load(BUILD / "rifle_mesh.npz"))
    Mb = FL.bolt_tf([lift], [slide], "cpu")[0].numpy()
    Mt = FL.trig_tf(torch.tensor([float(trig)], device=RG.DEV))[0].cpu().numpy()
    Ms = np.eye(4)
    Ms[0, 3] = -slide * FL.TRAVEL
    out = []
    for n, (c, r) in COL.items():
        M = {"bolt": Mb, "shroud": Ms, "trigger": Mt}.get(n, np.eye(4))
        out.append(dict(v=xf(R @ M, _mesh[n + "_v"].astype(float)), t=_mesh[n + "_t"], color=c, rough=r))
    if cart is not None:
        out.append(cartridge(R @ cart))
    return out


def cartridge(M):
    prof = np.array([(0, 0), (0, .62), (.05, .676), (.13, .676), (.17, .60), (.28, .60), (.34, .67), (5.0, .638), (5.6, .486), (6.55, .486), (6.56, .47), (7.2, .44), (7.8, .33), (8.2, .18), (8.4, .02)])
    a = np.linspace(0, 2 * np.pi, 33)[:-1]
    v = np.stack([np.repeat(prof[:, 0], 32), np.outer(prof[:, 1], np.cos(a)).ravel(), np.outer(prof[:, 1], np.sin(a)).ravel()], 1)
    t = []
    for i in range(len(prof) - 1):
        for j in range(32):
            p, q = i * 32 + j, i * 32 + (j + 1) % 32
            t += [(p, q, p + 32), (q, q + 32, p + 32)]
    vc = np.where(v[:, :1] < 6.55, np.array([BRASS]), np.array([[0.5, 0.2, 0.09]]))
    return dict(v=xf(M, v), t=np.array(t), color=BRASS, vcol=vc, rough=0.3, metal=0.9)


class Arm:
    """Bare arm of the template (glove brown, sleeve green) or the finished mesh when it exists."""

    def __init__(self, side, final=True):
        self.rig = RG.Rig(side)
        self.final = None
        f = BUILD / f"arm_{side}_preview.npz"
        if final and f.exists():
            z = dict(np.load(f, allow_pickle=True))
            self.P, self.t, self.W, self.uv, self.m = z["P"].astype(float), z["t"], z["W"].astype(np.float32), z.get("uv"), z["m"]
            self.final = z
        else:
            P, q, uv, W = self.rig.skin()
            self.t = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
            N = VW.vnormals(P, self.t)
            sl = np.clip((-P[:, 0] - 2.5) / 1.0, 0, 1)
            self.P, self.W = P + N * (0.14 + 1.1 * sl[:, None]), W.astype(np.float32)
            self.m = (P[self.t].mean(1)[:, 0] < -3.0).astype(int)
        self.tP, self.tW = torch.tensor(self.P, dtype=torch.float32), torch.tensor(self.W)

    def meshes(self, G, M=np.eye(4), tex=None):
        """G (bones,4,4) in some space, M that space -> picture space."""
        inv = torch.tensor(np.linalg.inv(self.rig.G0), dtype=torch.float32)
        X = (torch.tensor(np.asarray(G), dtype=torch.float32) @ inv)[:, :3, :]
        ph = torch.cat([self.tP, torch.ones(len(self.tP), 1)], 1)
        v = torch.einsum("kij,nk,nj->ni", X, self.tW, ph).numpy().astype(float) if len(self.P) < 20000 else self._big(X, ph)
        v = xf(M, v)
        out = []
        for i, (c, r) in enumerate((((0.105, 0.046, 0.022), 0.55), ((0.052, 0.056, 0.026), 0.8))):
            t = self.t[self.m == i]
            if len(t):
                u, inv_ = np.unique(t, return_inverse=True)
                d = dict(v=v[u], t=inv_.reshape(-1, 3), color=c, rough=r)
                if tex and tex.get(i):
                    d.update(uv=self.uv[u], **tex[i])
                out.append(d)
        return out

    def _big(self, X, ph):
        r = np.empty((len(ph), 3))
        for a in range(0, len(ph), 20000):
            T = torch.einsum("kij,nk->nij", X, self.tW[a:a + 20000])
            r[a:a + 20000] = torch.einsum("nij,nj->ni", T, ph[a:a + 20000]).numpy()
        return r


def pose_matrix(pos, rot):
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = VW.euler(*rot), pos
    return M


CARRY = pose_matrix((29.0, 20.3, -15.3), (-0.3, -8.9, 0.5))
SHOULDER = dict(r=(-6.0, 19.0, -24.0), l=(4.0, -15.0, -26.0))
POLE = dict(r=(-0.15, 0.55, -1.0), l=(-0.1, -0.6, -1.0))
