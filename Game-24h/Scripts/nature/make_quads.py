"""Particle meshes: N separate 1 cm quads. uv0 corner 0..1, uv1 (random x, y), uv2 (random z, random). -> Source_Assets/nature/SM_FxQuads*.dmesh"""
import sys, numpy as np
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "Tools")); import dmesh


def make(name, n, seed):
    r = np.random.default_rng(seed); c = r.uniform(-20, 20, (n, 3)); q = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32)
    P = (c[:, None] + np.concatenate([(q - .5) * .01, np.zeros((4, 1))], 1)[None]).reshape(-1, 3)
    T = (np.arange(n)[:, None, None] * 4 + np.array([[0, 1, 2], [0, 2, 3]])[None]).reshape(-1, 3)
    a = np.repeat(r.random((n, 4)).astype(np.float32), 4, 0)
    dmesh.save(R / f"Source_Assets/nature/{name}.dmesh", P, T, N=np.tile([0, 0, 1.], (n * 4, 1)), UV0=np.tile(q, (n, 1)), UV1=a[:, :2], UV2=a[:, 2:], materials=["Fx"])


make("SM_FxQuads", 9000, 1); make("SM_FxQuadsSmall", 1400, 2); print("ok")
