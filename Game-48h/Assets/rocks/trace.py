"""Bake exact surfaces for line of sight and bullet traces. Run after reserve.py.
Extract the solid stone triangles in Unreal centimetres. The tiny moss sprigs and
loose snow do not stop a bullet. The per-mesh BVH is shared by all instances.
"""
from pathlib import Path
import struct
import json
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
WORLD = ROOT/"DinoHunter/Content/WorldData"
SOURCE = ROOT/"Assets/build/rocks/mesh"
CACHE = WORLD/"rock_surfaces.drb"


def rock(path):
    with path.open("rb") as f:
        assert f.read(4) == b"DMS1"
        meta = json.loads(f.read(int.from_bytes(f.read(4),"little")))
    def read(key):
        a = meta["arrays"][key]
        return np.memmap(path,mode="r",offset=a["offset"],dtype=a["dtype"],shape=tuple(a["shape"]))
    ids = read("mat").reshape(-1) == meta["slots"].index("rock")
    return read("pos")[read("tri").reshape(-1,3)[ids]].copy()


def build(tris):
    # Preorder nodes with explicit escape links. Layout is six floats,
    # first triangle, leaf size and first node past the complete subtree.
    assert np.isfinite(tris).all()
    lo = tris.min(1)
    hi = tris.max(1)
    mid = (lo + hi) / 2
    order = np.arange(len(tris),dtype=np.int32)
    raw = bytearray()
    def descend(a,b):
        off = len(raw)
        raw.extend(bytes(36))
        ids = order[a:b]
        p,q = lo[ids].min(0),hi[ids].max(0)
        n = b-a
        if n>12:
            c = n//2
            order[a:b] = ids[np.argpartition(mid[ids,int(np.argmax(q-p))],c)]
            descend(a,a+c)
            descend(a+c,b)
            n = 0
        struct.pack_into("<6f3i",raw,off,*p,*q,a,n,len(raw)//36)
    descend(0,len(order))
    assert np.array_equal(np.sort(order),np.arange(len(tris)))
    return raw, tris[order].astype("<f4")


def main():
    types = json.loads((WORLD/"grove.json").read_text(encoding="utf-8"))["grove"]
    kinds = [(i,Path(t["name"]).name) for i,t in enumerate(types) if "/Rocks/" in t["name"]]
    grove = np.fromfile(WORLD/"grove.f32","<f4").reshape(-1,7)
    trunks = np.fromfile(WORLD/"trunks.f32","<f4").reshape(-1,7)
    placed = grove[np.isin(grove[:,5],[i for i,_ in kinds])]
    assert np.array_equal(placed[:,:2],trunks[trunks[:,6]==3,:2])
    temp = CACHE.with_suffix(".building")
    with temp.open("wb") as stream:
        stream.write(struct.pack("<4sii", b"DRK1",len(kinds),len(placed)))
        for i,name in kinds:
            solid = rock(SOURCE/(name+".dmesh"))
            radius = np.linalg.norm(solid,axis=2).max()+.02
            nodes,verts = build(solid)
            print(name,len(verts),"faces",len(nodes)//36,"nodes")
            stream.write(struct.pack("<3if",i,len(nodes)//36,len(verts),radius))
            stream.write(nodes)
            stream.write(verts.tobytes())
    temp.replace(CACHE)
    print(CACHE.name, CACHE.stat().st_size,"bytes for",len(placed),"instances")


if __name__=="__main__":
    main()
