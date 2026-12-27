"""Writes <name>.dmesh files and <name>.json (Docs/CREATURE_ASSETS.md describes both)."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
import dmesh  # noqa: E402

F = np.array([1, -1, 1.0])


def save_mesh(path, sk, v, n, uv, t, mat, slots, idx, w, extra=None, uvs=None):
    """v, n in the dinokit frame (m), uv with v up (Blender); triangle order stays (see Tools/dmesh.py)"""
    P, N, U = dmesh.to_unreal(v, n, uv)
    arr = dict(pos=P, nrm=N, uv0=U, tri=t, mat=mat, bone_idx=idx, bone_w=w)
    for k, a in (uvs or {}).items():
        arr[k] = a
    dmesh.save(path, slots=slots, header={"bones": [{k: b[k] for k in ("name", "parent", "pos", "quat", "length")} for b in sk.export()], **(extra or {})}, **arr)
    return path


def r(a, n=3):
    return [round(float(x), n) for x in np.asarray(a).ravel()]


def point(sk, bone, p):
    return {"bone": bone, "local": r(sk.local(bone, p)), "ref": r(np.asarray(p) * F * 100)}


def capsule(sk, name, bone, a, b, rad, **kw):
    return {"name": name, "bone": bone, "a": r(sk.local(bone, a)), "b": r(sk.local(bone, b)), "r": round(rad * 100, 2), "ref_a": r(np.asarray(a) * F * 100), "ref_b": r(np.asarray(b) * F * 100), **kw}


def masses(sk, inside, weights, lo, hi, total, step=0.06):
    """share of the body volume per bone, with centre of mass; helpers give their part to the parent"""
    g = np.stack(np.meshgrid(*[np.arange(a, b, step) for a, b in zip(lo, hi)], indexing="ij"), -1).reshape(-1, 3).astype(np.float32)
    g = np.concatenate([q[inside(q) < 0] for q in np.array_split(g, 1 + len(g) // 400_000)])
    W = weights(g)
    out = {}
    s = W.sum(0)
    for i, n in enumerate(sk.names):
        if s[i] > 0:
            out[n] = {"mass": round(float(s[i] / len(g) * total), 2), "com": r(sk.local(n, (g * W[:, i:i + 1]).sum(0) / s[i]))}
    return out, len(g) * step ** 3


def save_json(path, d):
    Path(path).write_text(json.dumps(d, indent=1), encoding="utf-8")
