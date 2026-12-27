"""Instance list of the forest (.dfor) for ADinoForest. numpy only.

    import forestio
    forestio.save("Content/Data/forest.dfor", [ {type description..., "P": (n,3) metres Unreal axes (x north, y EAST, z up), "yaw": (n,) degrees, "scale": (n,), "tint": (n,) 0..1, "up": (n,3) optional ground normal to stand on, "quat": (n,4) wxyz optional, instead of yaw/up}, ... ])
Type description (all optional but name and meshes), lengths in metres:
    name      "fir_old_a"
    meshes    {"leaf": "/Game/Trees/SM_FirOldA", "bare": "...", "snow": "..."}   the state that is missing falls back to "leaf"; "" = nothing in that state (e.g. herbs in winter)
    capsules  [{"a":[0,0,0], "b":[0,0,30], "r":0.6}]     solid parts at scale 1, mesh space with y to the right (Unreal); logs: a capsule along the log
    mesh_collision true                                    boulders: the collision of the mesh itself (near movers only)
    cover     {"radius":2.5, "z0":0, "z1":3, "density":0.5, "bare":0.3}   cylinder that hides animals: optical depth per metre of view line, factor without leaves
    cell 128  cull 0 (= never)  shadow true  df true (occludes the sky for Lumen)  gi true  wind true  wind_dist 60  detail false (true: thinned out and culled earlier on the cheap preset)
"""
import json, os, struct
import numpy as np
DT = np.dtype([("p", "<f4", 3), ("q", "<i2", 4), ("s", "<f4"), ("c", "<f4")])


def quats(yaw, up=None):
    """Unreal rotation (x,y,z,w): yaw about z (degrees, clockwise from north seen from above), then tilt z onto up."""
    y = np.radians(np.asarray(yaw, float)) / 2; n = len(y); q = np.zeros((n, 4)); q[:, 2] = np.sin(y); q[:, 3] = np.cos(y)
    if up is None: return q
    u = np.asarray(up, float); u = u / np.linalg.norm(u, axis=1, keepdims=True)
    t = np.stack([-u[:, 1], u[:, 0], np.zeros(n), 1 + u[:, 2]], 1); t /= np.linalg.norm(t, axis=1, keepdims=True)  # shortest arc z -> up
    ax, ay, az, aw = t.T; bx, by, bz, bw = q.T
    return np.stack([aw*bx + ax*bw + ay*bz - az*by, aw*by - ax*bz + ay*bw + az*bx, aw*bz + ax*by - ay*bx + az*bw, aw*bw - ax*bx - ay*by - az*bz], 1)


def save(path, types):
    head, blobs, off = [], [], 0
    for t in types:
        P = np.asarray(t["P"], np.float32).reshape(-1, 3); n = len(P)
        a = np.zeros(n, DT); a["p"] = P
        q = np.asarray(t["quat"], float)[:, [1, 2, 3, 0]] if t.get("quat") is not None else quats(t.get("yaw", np.zeros(n)), t.get("up"))
        a["q"] = np.round(np.clip(q, -1, 1) * 32767); a["s"] = t.get("scale", 1.0); a["c"] = t.get("tint", 0.5)
        d = {k: v for k, v in t.items() if k not in ("P", "yaw", "scale", "tint", "up", "quat")}; d["count"] = n; d["offset"] = off
        assert "name" in d and "meshes" in d; head.append(d); blobs.append(a.tobytes()); off += a.nbytes
    j = json.dumps({"types": head}).encode()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f: f.write(b"DFOR1\0\0\0" + struct.pack("<I", len(j)) + j); [f.write(b) for b in blobs]
    return path


def load(path):
    d = open(path, "rb").read(); assert d[:8] == b"DFOR1\0\0\0"; n = struct.unpack("<I", d[8:12])[0]; h = json.loads(d[12:12 + n])
    for t in h["types"]: t["data"] = np.frombuffer(d, DT, t["count"], 12 + n + t["offset"])
    return h["types"]
