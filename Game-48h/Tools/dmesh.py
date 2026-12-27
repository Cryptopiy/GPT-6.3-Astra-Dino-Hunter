"""Raw mesh container read by -run=DinoImport. Unreal space: centimetres, X forward, Y right, Z up, clockwise front faces
(if your mesh is right-handed Z-up like Blender's, call to_unreal() and keep the triangle order).

    from dmesh import save, load, to_unreal
    save("Assets/build/x.dmesh", pos=P, nrm=N, uv0=UV, tri=T, mat=M, slots=["bark", "needles"], col=C, uv1=...)

pos (N,3) float32; nrm (N,3); tan (N,4) optional; uv0..uv7 (N,2); col (N,4) uint8, linear data (vertex colour is not available on
Nanite skinned meshes); tri (M,3) uint32; mat (M,) uint16 index into slots. Skeletal meshes add: bone_idx (N,4 or 8) uint16,
bone_w (N,4 or 8) float32 and header key "bones": [{"name", "parent", "pos":[x,y,z], "quat":[x,y,z,w]}] in component space.
Any extra header keys may be passed as header={...}.
"""
import json
import struct
from pathlib import Path

import numpy as np

TYPES = {"pos": np.float32, "nrm": np.float32, "tan": np.float32, "col": np.uint8, "tri": np.uint32, "mat": np.uint16,
         "bone_idx": np.uint16, "bone_w": np.float32}


def save(path, slots=("mat",), header=None, **arrays):
    head = dict(header or {})
    head["slots"] = list(slots)
    head["arrays"] = {}
    blobs = []
    for k, v in arrays.items():
        if v is None:
            continue
        a = np.ascontiguousarray(np.asarray(v), dtype=TYPES.get(k, np.float32 if np.asarray(v).dtype.kind == "f" else None))
        if a.dtype.kind == "f" and not np.isfinite(a).all():
            raise ValueError(f"{path}: {k} has NaN or infinity")
        blobs.append((k, a))
    n = len(dict(blobs)["pos"])
    t = dict(blobs)["tri"]
    if t.size and int(t.max()) >= n:
        raise ValueError(f"{path}: triangle index out of range")
    # The offsets depend on the header length: iterate until stable.
    size = 0
    while True:
        off = (8 + size + 15) // 16 * 16
        for k, a in blobs:
            head["arrays"][k] = {"offset": off, "bytes": a.nbytes, "shape": list(a.shape), "dtype": a.dtype.str}
            off = (off + a.nbytes + 15) // 16 * 16
        js = json.dumps(head).encode()
        if len(js) == size:
            break
        size = len(js)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "wb") as f:
        f.write(b"DMS1" + struct.pack("<I", size) + js)
        for k, a in blobs:
            f.write(b"\0" * (head["arrays"][k]["offset"] - f.tell()))
            f.write(a.tobytes())
    tmp.replace(path)
    return path


def load(path):
    raw = Path(path).read_bytes()
    assert raw[:4] == b"DMS1", path
    n = struct.unpack("<I", raw[4:8])[0]
    head = json.loads(raw[8:8 + n])
    out = {k: np.frombuffer(raw, dtype=np.dtype(a["dtype"]), count=a["bytes"] // np.dtype(a["dtype"]).itemsize, offset=a["offset"]).reshape(a["shape"]).copy()
           for k, a in head["arrays"].items()}
    return head, out


def to_unreal(pos_m, nrm=None, uv=None):
    """Blender/right-handed metres -> Unreal centimetres. Triangle order stays as it is; V is flipped."""
    p = np.asarray(pos_m, np.float32) * np.array([100, -100, 100], np.float32)
    r = [p]
    if nrm is not None:
        r.append(np.asarray(nrm, np.float32) * np.array([1, -1, 1], np.float32))
    if uv is not None:
        u = np.asarray(uv, np.float32).copy()
        u[:, 1] = 1 - u[:, 1]
        r.append(u)
    return r[0] if len(r) == 1 else tuple(r)
