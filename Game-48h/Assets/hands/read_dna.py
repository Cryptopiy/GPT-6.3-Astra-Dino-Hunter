"""Reads the neutral body (mesh, joints, skin weights) from the MetaHuman template that is installed with the engine.
    python Assets/hands/read_dna.py  ->  Assets/build/hands/body.npz   (cm, Y up as in the file)"""
import struct
from pathlib import Path
import numpy as np
SRC = (Path(__import__('os').environ.get('UE_ROOT', 'C:/Program Files/Epic Games/UE_5.8')) / 'Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Body/IdentityTemplate/body_model.dna')
OUT = Path(__file__).resolve().parents[2] / "Assets/build/hands/body.npz"


class R:
    def __init__(s, b): s.b, s.o = b, 0
    def u32(s): v = struct.unpack_from(">I", s.b, s.o)[0]; s.o += 4; return v
    def u16(s): v = struct.unpack_from(">H", s.b, s.o)[0]; s.o += 2; return v
    def arr(s, t, n=None):
        n = s.u32() if n is None else n
        a = np.frombuffer(s.b, np.dtype(t).newbyteorder(">"), n, s.o); s.o += a.nbytes
        return a.astype(t)
    def strs(s):
        r = []
        for _ in range(s.u32()):
            n = s.u32(); r.append(s.b[s.o:s.o + n].decode()); s.o += n
        return r
    def v3(s): return np.stack([s.arr("f4") for _ in range(3)], 1)


def main():
    b = SRC.read_bytes()
    r = R(b); r.o = 7
    sec = {}
    r.o = 3 + 4
    n = r.u32()
    for _ in range(n):
        k = b[r.o:r.o + 4].decode(); r.o += 8
        o, s = r.u32(), r.u32(); sec[k] = (o, s)
    print(sec)
    r.o = sec["defn"][0]
    for _ in range(4):
        r.arr("u2")
        for _ in range(r.u32()): r.arr("u2")
    names = [r.strs() for _ in range(6)]
    r.arr("u2"); r.arr("u2")
    parent = r.arr("u2"); jt = r.v3(); jr = r.v3()
    joints = names[2]
    print("meshes", names[5], "joints", len(joints), len(parent), jt.shape, "end", r.o, sum(sec["defn"]))
    r.o = sec["geom"][0]
    nm = r.u32(); r.o_mesh = r.o
    end = r.u32()
    P = r.v3(); uv = np.stack([r.arr("f4"), r.arr("f4")], 1); N = r.v3()
    lp, lt, ln = r.arr("u4"), r.arr("u4"), r.arr("u4")
    faces = [r.arr("u4") for _ in range(r.u32())]
    mx = r.u16()
    W = []
    for _ in range(r.u32()): W.append((r.arr("f4"), r.arr("u2")))
    ls = np.cumsum([0] + [len(f) for f in faces])
    fl = np.concatenate(faces)
    J = max(len(w[0]) for w in W)
    wi = np.zeros((len(W), J), int); ww = np.zeros((len(W), J))
    for i, (w, j) in enumerate(W): wi[i, :len(w)] = j; ww[i, :len(w)] = w
    print("mesh0", P.shape, uv.shape, len(faces), np.bincount([len(f) for f in faces]), "infl", mx, P.min(0), P.max(0), "weights", ww.sum(1).min())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT, P=P, uv=uv, fp=lp[fl], ft=lt[fl], ls=ls, wi=wi, ww=ww, joints=np.array(joints), parent=parent, jt=jt, jr=jr)
    for i, j in enumerate(joints):
        if j.endswith("_r") and any(k in j for k in ("clav", "arm", "hand", "index", "thumb", "pinky", "wrist", "middle_m")):
            print(i, j, "<", joints[parent[i]], np.round(jt[i], 2), np.round(jr[i], 1))


main()
