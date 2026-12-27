"""Roots that cross the trails of the old forest: static Nanite meshes with the bark and moss of the cedar.

    python Assets/trees/roots.py     # Assets/build/trees/SM_Roots_01..04.dmesh and Assets/trees/import_roots.json
The strands run along X, 2.4 to 4 m long, rise 1 to 4 cm above Z = 0 and dive at both ends.
"""
import json

import numpy as np

import treelib as T
from treelib import ROOT

OUT = ROOT / "Assets/build/trees"
G = "/Game/Foliage/Trees"
SPEC = {"SM_Roots_01": (21, 2, 2.6, 0.024, 0.45), "SM_Roots_02": (22, 3, 3.2, 0.032, 0.95), "SM_Roots_03": (23, 2, 2.0, 0.019, 0.30), "SM_Roots_04": (24, 2, 2.8, 0.040, 0.6)}


def build(seed, strands, length, radius, spread, relief):
    rng = np.random.default_rng(seed)
    m = T.Mesh()

    def strand(o, az, L, r0, lift, both):
        n = max(14, int(L / 0.035))
        s = np.linspace(0, 1, n)
        A = az + T.wobble(rng, n, 0.30, 11)
        D = np.stack([np.cos(A), np.sin(A), 0 * A], -1)
        P = np.asarray(o, float) + np.r_[np.zeros((1, 3)), np.cumsum((D[1:] + D[:-1]) * 0.5 * L / (n - 1), 0)]
        hump = np.sin(np.pi * s) ** 0.6 if both else (1 - s) ** 0.8
        P[:, 2] = -0.17 + (0.155 + lift) * hump + T.wobble(rng, n, 0.012, 8) * hump
        r = r0 * (0.55 + 0.6 * (1 - s)) * (0.8 + 0.25 * hump) + T.wobble(rng, n, 0.0025, 5)
        r = np.maximum(r, 0.006)
        rel = lambda uv, X: (relief(uv) - 0.7) * 0.22 * r[:, None]
        T.tube(m, P, r, 30, np.stack([np.maximum(P[:, 2], 0), np.full(n, 2.0)], 1), reps=1, relief=rel)
        Q, N = m.d["pos"][-1].astype(float), m.d["nrm"][-1].astype(float)
        # feet keep the crown of a root bare: moss only on its flanks and near the ends
        ends = T.smooth(np.abs(np.repeat(s, 31) - 0.5), 0.12, 0.40)
        f = np.clip((T.soft_noise(Q, 0.28, seed) - 0.30) * 1.6 * ends + 0.25 * (1 - np.abs(N[:, 2])), 0, 1.3)
        m.d["pos"][-1] = (Q + N * (T.smooth(f, 0.6, 1.0) * 0.018 * (0.4 + 1.2 * T.soft_noise(Q, 0.05, 3)))[:, None]).astype(np.float32)
        u = np.array(m.d["uv2"][-1])
        u[:, 0] = f
        m.d["uv2"][-1] = u.astype(np.float32)
        return P, A, r

    for k in range(strands):
        y = (k - (strands - 1) / 2) * spread / max(1, strands - 1) * 2 + rng.normal(0, 0.10)
        L = length * rng.uniform(0.7, 1.1)
        P, A, r = strand([-L / 2 + rng.normal(0, 0.25), y, 0], rng.normal(0, 0.16), L, radius * rng.uniform(0.5, 1.1), radius * rng.uniform(0.25, 0.9), True)
        for _ in range(int(rng.integers(1, 4))):
            j = int(rng.uniform(0.2, 0.7) * len(P))
            strand([P[j, 0], P[j, 1], 0], A[j] + rng.choice([-1, 1]) * rng.uniform(0.35, 0.95), L * rng.uniform(0.25, 0.5), r[j] * 0.62, P[j, 2], False)
    return m


if __name__ == "__main__":
    rel = T.Relief(OUT / "T_bark_cedar_M.png")
    a = []
    for n, (seed, k, L, r, w) in SPEC.items():
        m = build(seed, k, L, r, w, rel)
        T.export_part(m, OUT / f"{n}.dmesh", "bark")
        a.append(dict(type="mesh", src=f"Assets/build/trees/{n}.dmesh", path=f"{G}/{n}", materials={"*": f"{G}/MI_Bark_Cedar"}, nanite={}, no_df=True))
        print(n, len(m.tri), "tris", m.get("pos").min(0).round(2), m.get("pos").max(0).round(2))
    (ROOT / "Assets/trees/import_roots.json").write_text(json.dumps({"assets": a}, indent=1))
