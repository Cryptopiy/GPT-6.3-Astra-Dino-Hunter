"""Collision test of the moving bolt group against the rest (signed distance to sampled surface points). Prints the deepest penetration per pose in mm."""
import sys, os, json, numpy as np
from scipy.spatial import cKDTree
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")); d = np.load(ROOT + "/Work/rifle/build.npz"); P = d["P"].astype(float) * 1000 + [-60, 0, -45]; T = d["T"]; B = d["BONE"][T[:, 0]]; parts = [str(p) for p in d["parts"]]; PT = d["PART"]
rng = np.random.default_rng(0)
def sample(sel, dens):
    t = T[sel]; a, b, c = P[t[:, 0]], P[t[:, 1]], P[t[:, 2]]; n = np.cross(b - a, c - a); A = np.linalg.norm(n, axis=1); k = rng.poisson(A / 2 * dens + .15); i = np.repeat(np.arange(len(t)), k); u, v = rng.random((2, len(i))); f = u + v > 1; u[f], v[f] = 1 - u[f], 1 - v[f]; return a[i] + (b - a)[i] * u[:, None] + (c - a)[i] * v[:, None], (n / np.maximum(A, 1e-9)[:, None])[i], PT[sel][i]
S, SN, SP = sample(~np.isin(B, [1, 2, 3]), 1.2); M, MN, MP = sample(np.isin(B, [1, 2, 3]), .6); mb = np.isin([parts[p] for p in MP], ["boltbody", "lug", "extractor", "ejector", "collar", "handle", "knob"]); tree = cKDTree(S)
for t in (0, .25, .5, .75, 1, 1.2, 1.4, 1.6, 1.8, 2):
    a = np.radians(-66 * min(t, 1)); Q = M.copy(); y, z = M[mb, 1], M[mb, 2]; Q[mb, 1] = y * np.cos(a) - z * np.sin(a); Q[mb, 2] = y * np.sin(a) + z * np.cos(a); Q[:, 0] -= 108 * max(0, t - 1)
    ds, i = tree.query(Q, k=6); s = ((Q[:, None] - S[i]) * SN[i]).sum(2); near = ds < 6; pen = np.where(near.all(1) & (s < 0).all(1), -s.max(1), 0); out = {}
    for m in np.unique(MP): q = pen * (MP == m); j = q.argmax(); 
    for m in np.unique(MP):
        q = pen * (MP == m); j = q.argmax()
        if q[j] > .25: out[parts[m]] = (round(float(q[j]), 2), parts[SP[i[j, 0]]], np.round(Q[j]).tolist())
    kn = (MP == parts.index("knob")) | (MP == parts.index("handle")); gap = {}
    for w in ("ocular", "stock", "ring0", "nut"):
        w_ = SP == parts.index(w); gap[w] = round(float(cKDTree(S[w_]).query(Q[kn])[0].min()), 1)
    print("t", t, "handle gaps", gap, "penetrations", out)
