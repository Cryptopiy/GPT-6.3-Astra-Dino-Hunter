"""Loose quads for rain, snow, leaves and splashes, and the sky dome. Output: Assets/build/sky/*.dmesh"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
from dmesh import save  # noqa: E402

OUT = ROOT / "Assets/build/sky"
rng = np.random.default_rng(7)


def quads(name, n):
    r = rng.random((n, 4)).astype(np.float32)
    c = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32)
    uv0 = np.tile(c, (n, 1))
    pos = np.repeat((r[:, :3] - 0.5) * 100, 4, 0)
    pos[:, 0] += uv0[:, 0]
    pos[:, 2] += uv0[:, 1]
    tri = (np.array([[0, 1, 2], [0, 2, 3]], np.uint32)[None] + (np.arange(n, dtype=np.uint32) * 4)[:, None, None]).reshape(-1, 3)
    nrm = np.tile(np.array([[0, -1, 0]], np.float32), (n * 4, 1))
    save(OUT / name, pos=pos, nrm=nrm, uv0=uv0, uv1=np.repeat(r[:, :2], 4, 0), uv2=np.repeat(r[:, 2:], 4, 0), tri=tri)


def dome():
    nu, nv, rad = 64, 40, 5000.0
    v = np.linspace(-0.35, np.pi / 2, nv)
    u = np.linspace(0, 2 * np.pi, nu + 1)
    U, V = np.meshgrid(u, v)
    p = np.stack([np.cos(U) * np.cos(V), np.sin(U) * np.cos(V), np.sin(V)], -1).reshape(-1, 3) * rad
    i = np.arange((nv - 1) * (nu + 1)).reshape(nv - 1, nu + 1)[:, :-1].reshape(-1)
    a, b, c, d = i, i + 1, i + nu + 2, i + nu + 1
    tri = np.concatenate([np.stack([a, b, c], -1), np.stack([a, c, d], -1)])
    save(OUT / "dome.dmesh", pos=p, nrm=-p / rad, uv0=np.stack([U, V], -1).reshape(-1, 2), tri=tri)


OUT.mkdir(parents=True, exist_ok=True)
quads("air_quads.dmesh", 9000)
quads("air_few.dmesh", 1800)
dome()
