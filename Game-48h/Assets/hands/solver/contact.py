"""Finger contact solver: closes a hand on the rifle until the leather touches, without going in.

All frames of a clip are solved together on the GPU (Adam): the unknowns are the hand transform and the joint angles of every frame.
Hand transforms are in RIFLE space, so the path of the rifle through the picture never changes a grip.
"""
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import fields as FL  # noqa: E402
import rig as RG  # noqa: E402
from rig import BUILD, DEV, FINGERS, IDX, PI  # noqa: E402

LEATHER = 0.14          # cm of leather and air over the skin, used until the real glove exists


def ten(x):
    return torch.as_tensor(np.asarray(x), dtype=torch.float32, device=DEV)


class Hand:
    """Touching surface of one glove: points, weights, pads. Uses the real glove mesh when it has been built."""

    def __init__(self, side, glove=True):
        self.side = side
        self.rig = RG.Rig(side)
        f = BUILD / f"proxy_{side}.npz"
        if glove and f.exists():
            z = np.load(f)
            P, N, W = z["P"].astype(float), z["N"].astype(float), z["W"].astype(float)
        else:
            sys.path.insert(0, str(HERE.parent))
            from view import vnormals
            P, q, uv, W = self.rig.skin()
            t = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
            N = vnormals(P, t)
            P = P + N * LEATHER
            k = P[:, 0] > -2.5
            P, N, W = P[k], N[k], W[k]
        self.P, self.N, self.W = P, N, W
        used = np.nonzero(W.sum(0) > 1e-6)[0]
        self.tP, self.tW = ten(P), ten(W)
        self.pads = self.make_pads()
        self.caps = self.capsules()

    def local(self, bone):
        G = self.rig.G0[IDX[bone]]
        return (self.P - G[:3, 3]) @ G[:3, :3], self.N @ G[:3, :3]

    def part(self, *bones):
        """Weight of the bones together with their helpers."""
        w = np.zeros(len(self.P))
        for n, i in IDX.items():
            if any(n == b or n.startswith(b + "_") for b in bones):
                w += self.W[:, i]
        return w

    def make_pads(self):
        rad = -self.rig.sgn                                       # direction of the thumb side along the local Y axis
        r = {}
        for f in (*FINGERS, "thumb"):
            for k in (1, 2, 3):
                b = f"{f}_0{k}"
                if f == "thumb" and k == 1:
                    continue
                p, n = self.local(b)
                w = self.part(b)
                L = p[w > 0.6, 0].max() if k == 3 else np.linalg.norm(self.rig.L0[IDX[f"{f}_0{k + 1}"]][:3, 3])
                a = p[:, 0] / L
                inner = (w > 0.5) & (n[:, 2] < -0.72) & (a > (0.30 if k == 3 else 0.25)) & (a < (0.86 if k == 3 else 0.8))
                r[f"{f}{k}"] = np.nonzero(inner)[0]
                r[f"{f}{k}_rad"] = np.nonzero((w > 0.5) & (n[:, 1] * rad > 0.72) & (a > 0.25) & (a < 0.85))[0]
                r[f"{f}{k}_uln"] = np.nonzero((w > 0.5) & (n[:, 1] * rad < -0.72) & (a > 0.25) & (a < 0.85))[0]
                if k == 3:
                    r[f"{f}_tip"] = np.nonzero((w > 0.6) & (a > 0.68) & (n[:, 2] < 0.15))[0]
        p, n = self.local("hand")
        x, y = p[:, 0], p[:, 1] * -rad                            # y > 0 toward the little finger
        inner = n[:, 2] < -0.6
        r["palm_top"] = np.nonzero(inner & (x > 6.2) & (x < 9.4) & (np.abs(y) < 3.6))[0]
        r["palm_mid"] = np.nonzero(inner & (x > 3.0) & (x < 6.5) & (y > -1.2) & (y < 2.2))[0]
        r["heel_ulnar"] = np.nonzero(inner & (x > 0.8) & (x < 5.0) & (y > 0.8))[0]
        r["thenar"] = np.nonzero((n[:, 2] < -0.5) & (self.part("thumb_01") > 0.6))[0]
        w = (self.part("thumb_01") + self.part("index_metacarpal", "index_01"))
        r["web"] = np.nonzero((w > 0.7) & (self.part("thumb_01") > 0.12) & (self.part("index_metacarpal", "index_01") > 0.12) & (n[:, 0] > 0.35))[0]
        return {k: v for k, v in r.items() if len(v)}

    def capsules(self):
        """Phalanges as capsules in bone space: (bone, x0, x1, radius)."""
        c = []
        for f in (*FINGERS, "thumb"):
            for k in (1, 2, 3):
                b = f"{f}_0{k}"
                p, _ = self.local(b)
                w = self.part(b)
                if k == 3:
                    L = p[w > 0.6, 0].max()
                else:
                    L = np.linalg.norm(self.rig.L0[IDX[f"{f}_0{k + 1}"]][:3, 3])
                if f == "thumb":
                    rr = (1.7, 1.18, 1.08)[k - 1]
                else:
                    rr = (1.02, 0.95, 0.88)[k - 1] * {"index": 1.0, "middle": 1.02, "ring": 0.97, "pinky": 0.87}[f]
                zc = {1: -0.15, 2: -0.05, 3: -0.05}[k]
                c.append((f, k, IDX[b], (0.0, 0, zc), (L - (rr if k == 3 else 0), 0, zc), float(rr)))
        pr = []
        for a in range(len(c)):
            for b in range(a + 1, len(c)):
                fa, fb = c[a][0], c[b][0]
                if fa == fb or (fb == "thumb" and c[b][1] == 1):
                    continue
                if fb == "thumb" or abs(FINGERS.index(fa) - FINGERS.index(fb)) == 1:
                    pr.append((a, b))
        self.cb = torch.tensor([x[2] for x in c], device=DEV)
        self.c0, self.c1, self.cr = ten([x[3] for x in c]), ten([x[4] for x in c]), ten([x[5] for x in c])
        self.pa, self.pb = torch.tensor([x[0] for x in pr], device=DEV), torch.tensor([x[1] for x in pr], device=DEV)
        return c


def seg_seg(p1, q1, p2, q2):
    """Smallest distance of segments, all (...,3)."""
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = (d1 * d1).sum(-1), (d2 * d2).sum(-1), (d2 * r).sum(-1)
    c, b = (d1 * r).sum(-1), (d1 * d2).sum(-1)
    den = a * e - b * b
    s = torch.clamp((b * f - c * e) / (den + 1e-6), 0, 1)
    t = torch.clamp((b * s + f) / (e + 1e-6), 0, 1)
    s = torch.clamp((b * t - c) / (a + 1e-6), 0, 1)
    v = (p1 + d1 * s[..., None]) - (p2 + d2 * t[..., None])
    return torch.sqrt((v * v).sum(-1) + 1e-8)


def frame(x, z, pos):
    """Hand matrix from the direction of the fingers and of the back of the hand."""
    x, z = np.array(x, float), np.array(z, float)
    x /= np.linalg.norm(x)
    z = z - x * (x @ z)
    z /= np.linalg.norm(z)
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = np.stack([x, np.cross(z, x), z], 1), pos
    return M


def state(B=1, **kw):
    s = {k: torch.zeros(B, device=DEV) for k in ("lift", "slide", "trig")}
    for k, v in kw.items():
        s[k] = ten(v).expand(B, *ten(v).shape[1:]).clone() if k == "cart" else ten(np.broadcast_to(np.asarray(v, float), (B,)).copy())
    return s


def solve(hand, F, H0, q0, st, pads, it=350, sig_q=14.0, sig_t=1.2, sig_r=12.0, smooth=0.0, free_q=None, lr=1.0, verbose=False, pen_ok=0.03, squeeze=0.02, self_w=1.0, warm=None, pen_w=1.0):
    """pads: {pad name: dict(w=weight or (B,), part='static|bolt|..' or None = anything, at=(3,) or (B,3) point for the pad, wat=weight, space)}.
    sig_*: how far the result may leave the start pose cheaply (degrees, cm, degrees); arrays (B,) or (params,) are allowed.
    Returns H (B,4,4), q (B,params), report."""
    B = len(H0)
    H0, q0 = ten(H0), ten(q0)
    prev = torch.is_grad_enabled()
    torch.set_grad_enabled(True)
    dt = torch.zeros(B, 3, device=DEV, requires_grad=True)
    dr = torch.zeros(B, 3, device=DEV, requires_grad=True)
    dq = torch.zeros_like(q0, requires_grad=True)
    if warm is not None:
        with torch.no_grad():
            dq += ten(warm) - q0
    lo, hi = ten(RG.LO), ten(RG.HI)
    fq = torch.ones(q0.shape[1], device=DEV) if free_q is None else ten(free_q)
    s_t, s_r, s_q = [ten(s) for s in (sig_t, sig_r, sig_q)]
    s_t = s_t.reshape(-1, 1) if s_t.ndim == 1 else s_t
    s_r = s_r.reshape(-1, 1) if s_r.ndim == 1 else s_r
    opt = torch.optim.Adam([{"params": [dt], "lr": 0.03 * lr}, {"params": [dr], "lr": 0.008 * lr}, {"params": [dq], "lr": 0.7 * lr}])
    sch = torch.optim.lr_scheduler.LambdaLR(opt, lambda i: min(1, i / 10 + 0.1) * (0.5 + 0.5 * np.cos(np.pi * min(i / it, 1))) + 0.03)
    names = list(pads)
    pid = {n: torch.as_tensor(hand.pads[n.split("@")[0]], device=DEV) for n in names}
    pw = {n: ten(np.broadcast_to(np.asarray(pads[n].get("w", 1.0), float), (B,)).copy()) for n in names}
    rig = hand.rig

    def evaluate():
        q = q0 + dq * fq
        H = RG.rigid(RG.rotvec(dr), torch.zeros(B, 3, device=DEV))
        R = H[:, :3, :3] @ H0[:, :3, :3]
        Hn = RG.rigid(R, H0[:, :3, 3] + dt)
        G = RG.fk_hand(rig, q, Hn)
        X = RG.lbs(rig, G, hand.tP, hand.tW)
        d = F.rifle(X, st)
        return q, Hn, G, X, d

    for i in range(it):
        opt.zero_grad()
        q, Hn, G, X, d = evaluate()
        D = torch.stack(list(d.values()), 0).amin(0)
        k = i / it
        pen = torch.relu(-(D + pen_ok)).square()
        loss = pen_w * (6 + 994 * min(1.0, k * 1.35) ** 2) * pen.sum(1).sum() * 0.25
        for n in names:
            P = pads[n]
            dd = d[P["part"]] if P.get("part") else D
            dd = dd[:, pid[n]]
            a = torch.softmax(-dd / 0.06, 1)
            m = (a * dd).sum(1) + squeeze
            loss = loss + (pw[n] * (30 * m.square() / (1 + 0.5 * m.square()) + 5 * m.abs())).sum()
            if P.get("at") is not None:
                c = X[:, pid[n]].mean(1)
                at = ten(P["at"])
                loss = loss + (pw[n] * ten(P.get("wat", 1.0)) * (c - at).square().sum(1)).sum()
        loss = loss + 0.5 * ((q - q0) / s_q).square().sum() + 0.5 * (dt / s_t).square().sum() + 0.5 * (torch.rad2deg(dr) / s_r).square().sum()
        loss = loss + 1.0 * (torch.relu(lo - q).square() + torch.relu(q - hi).square()).sum()
        # the end joint follows the middle one, neighbours stay similar
        for f in FINGERS:
            loss = loss + 0.0008 * (q[:, PI[f + "_f3"]] - 0.55 * q[:, PI[f + "_f2"]]).square().sum()
        if self_w:
            Gc = G[:, hand.cb]
            e0 = (Gc[:, :, :3, :3] @ hand.c0[None, :, :, None])[..., 0] + Gc[:, :, :3, 3]
            e1 = (Gc[:, :, :3, :3] @ hand.c1[None, :, :, None])[..., 0] + Gc[:, :, :3, 3]
            ds = seg_seg(e0[:, hand.pa], e1[:, hand.pa], e0[:, hand.pb], e1[:, hand.pb])
            loss = loss + self_w * 30 * torch.relu(hand.cr[hand.pa] + hand.cr[hand.pb] - 0.12 - ds).square().sum()
        if smooth and B > 2:
            w = smooth
            loss = loss + w * ((dq[2:] - 2 * dq[1:-1] + dq[:-2]).square().sum() * 0.02 + (dt[2:] - 2 * dt[1:-1] + dt[:-2]).square().sum() * 60 + (torch.rad2deg(dr[2:] - 2 * dr[1:-1] + dr[:-2])).square().sum() * 0.05)
        loss.backward()
        opt.step()
        sch.step()
        if verbose and i % 50 == 0:
            print(i, round(loss.item(), 3), "pen mm", round((-D).max().item() * 10, 2), flush=True)
    with torch.no_grad():
        q, Hn, G, X, d = evaluate()
        D = torch.stack(list(d.values()), 0).amin(0)
        rep = {"pen_mm": (torch.relu(-D).amax(1) * 10).cpu().numpy()}
        for n in names:
            dd = d[pads[n]["part"]] if pads[n].get("part") else D
            rep[n] = (dd[:, pid[n]].amin(1) * 10).cpu().numpy()
    torch.set_grad_enabled(prev)
    return Hn.detach().cpu().numpy().astype(float), q.detach().cpu().numpy().astype(float), rep


def measure(hand, F, H, q, st):
    """Distances of every surface point (B,N) in cm, and the positions, for checks."""
    with torch.no_grad():
        G = RG.fk_hand(hand.rig, ten(q), ten(H))
        X = RG.lbs(hand.rig, G, hand.tP, hand.tW)
        d = F.rifle(X, st)
        return torch.stack(list(d.values()), 0).amin(0).cpu().numpy(), {k: v.cpu().numpy() for k, v in d.items()}, X.cpu().numpy()


def show(rep):
    return "  ".join(f"{k} {np.max(v):.2f}" for k, v in rep.items())
