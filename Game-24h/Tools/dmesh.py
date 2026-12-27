"""Our mesh exchange file (.dmesh). numpy only, works in Python 3.12 and in Blender's Python.

    import dmesh
    dmesh.save("Source_Assets/x/rock.dmesh", P, T, N=None, UV0=uv, COL=rgba, MAT=slot_per_triangle, materials=["M_Rock"])
    m = dmesh.load(path)      # dict with the arrays + m["materials"], m["bones"], m["meta"]

Space: metres, right handed, X forward, Y left, Z up. Triangles counter-clockwise seen from outside.
Everything is per vertex: split vertices along uv seams and hard edges yourself (see split_by_corner).
Arrays
    P    (n,3) float32 positions          T (m,3) uint32 triangles
    N    (n,3) float32 normals (smooth ones are computed if missing)
    UV0..UV3 (n,2) float32, v up (OpenGL); the importer turns it for Unreal
    COL  (n,4) float32 0..1 linear vertex colour (use it for wind weight, masks, variation)
    MAT  (m,) uint16 material slot        materials: list of slot names
Skeleton (optional)
    bones: list of {"name","parent" (index or -1),"pos":[x,y,z] world metres,"quat":[w,x,y,z] world rotation}  parents before children
    BI   (n,k) uint16 bone indices        BW (n,k) float32 weights (sum 1), k up to 12
    morphs: {"name": (n,3) float32 deltas}
Animation (optional, for skeletal files)
    anims: {"name": {"fps":30, "loc": (frames,bones,3) local metres, "quat": (frames,bones,4) local wxyz, "scale": optional (frames,bones,3)}}
"""
import json, struct
import numpy as np

MAGIC = b"DMESH1\0\0"


def smooth_normals(P, T):
    P = np.asarray(P, np.float64); T = np.asarray(T)
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    N = np.zeros_like(P)
    for i in range(3):
        for a in range(3):
            N[:, a] += np.bincount(T[:, i], weights=fn[:, a], minlength=len(P))
    l = np.linalg.norm(N, axis=1, keepdims=True)
    return (N / np.maximum(l, 1e-20)).astype(np.float32)


def split_by_corner(P, T, corner_uv=None, corner_n=None, decimals=6):
    """Per corner uv (m,3,2) / normals (m,3,3) -> per vertex arrays. Returns P, T, UV, N, source_vertex_index."""
    P = np.asarray(P, np.float32); T = np.asarray(T)
    key = [T.reshape(-1, 1).astype(np.float64)]
    if corner_uv is not None: key.append(np.round(np.asarray(corner_uv, np.float64).reshape(-1, 2), decimals))
    if corner_n is not None: key.append(np.round(np.asarray(corner_n, np.float64).reshape(-1, 3), 3))
    _, idx, inv = np.unique(np.concatenate(key, 1), axis=0, return_index=True, return_inverse=True)
    src = T.reshape(-1)[idx]
    uv = None if corner_uv is None else np.asarray(corner_uv, np.float32).reshape(-1, 2)[idx]
    n = None if corner_n is None else np.asarray(corner_n, np.float32).reshape(-1, 3)[idx]
    return P[src], inv.reshape(-1, 3).astype(np.uint32), uv, n, src


def save(path, P, T, N=None, UV0=None, UV1=None, UV2=None, UV3=None, COL=None, MAT=None, materials=None,
         bones=None, BI=None, BW=None, morphs=None, anims=None, meta=None, name=None):
    import os
    P = np.asarray(P, np.float32); T = np.asarray(T, np.uint32).reshape(-1, 3)
    n, m = len(P), len(T)
    assert m and T.max() < n, "triangle index out of range"
    assert np.isfinite(P).all(), "positions contain nan"
    A = {"P": P, "T": T, "N": np.asarray(N if N is not None else smooth_normals(P, T), np.float32)}
    for k, v in (("UV0", UV0), ("UV1", UV1), ("UV2", UV2), ("UV3", UV3)):
        if v is not None: A[k] = np.asarray(v, np.float32).reshape(n, 2)
    if COL is not None:
        c = np.asarray(COL, np.float32); A["COL"] = c if c.shape[1] == 4 else np.concatenate([c, np.ones((n, 1), np.float32)], 1)
    A["MAT"] = np.zeros(m, np.uint16) if MAT is None else np.asarray(MAT, np.uint16).reshape(m)
    if bones:
        A["BI"] = np.asarray(BI, np.uint16); A["BW"] = np.asarray(BW, np.float32)
        assert A["BI"].shape == A["BW"].shape and len(A["BI"]) == n and A["BI"].max() < len(bones)
    head = {"name": name or os.path.splitext(os.path.basename(path))[0], "materials": list(materials or ["Default"]), "bones": bones or [], "meta": meta or {}, "morphs": [], "anims": {}, "arrays": {}}
    for k, v in (morphs or {}).items():
        A["MORPH_" + k] = np.asarray(v, np.float32).reshape(n, 3); head["morphs"].append(k)
    for k, a in (anims or {}).items():
        A[f"ANIM_{k}_loc"] = np.asarray(a["loc"], np.float32); A[f"ANIM_{k}_quat"] = np.asarray(a["quat"], np.float32)
        if a.get("scale") is not None: A[f"ANIM_{k}_scale"] = np.asarray(a["scale"], np.float32)
        head["anims"][k] = {"fps": a.get("fps", 30), "frames": int(len(a["loc"]))}
    off = 0
    for k, v in A.items():
        head["arrays"][k] = {"dtype": str(v.dtype), "shape": list(v.shape), "offset": off, "bytes": int(v.nbytes)}
        off += (v.nbytes + 15) // 16 * 16
    j = json.dumps(head).encode()
    j += b" " * (-(len(j) + 12) % 16)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(MAGIC + struct.pack("<I", len(j)) + j)
        for v in A.values():
            b = np.ascontiguousarray(v).tobytes(); f.write(b + b"\0" * (-len(b) % 16))
    return path


def load(path):
    with open(path, "rb") as f: d = f.read()
    assert d[:8] == MAGIC, "not a dmesh file"
    n = struct.unpack("<I", d[8:12])[0]; h = json.loads(d[12:12 + n]); base = 12 + n
    r = {k: np.frombuffer(d, a["dtype"], int(np.prod(a["shape"])), base + a["offset"]).reshape(a["shape"]).copy() for k, a in h["arrays"].items()}
    r.update({k: h[k] for k in ("name", "materials", "bones", "meta", "morphs", "anims")})
    return r


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        m = load(p)
        print(p, f"{len(m['P'])} verts {len(m['T'])} tris", "size", np.round(m["P"].max(0) - m["P"].min(0), 3), "min", np.round(m["P"].min(0), 3), "materials", m["materials"], f"bones {len(m['bones'])}", "arrays", [k for k in m if k.isupper() or k.startswith(("UV", "MORPH", "ANIM"))])
