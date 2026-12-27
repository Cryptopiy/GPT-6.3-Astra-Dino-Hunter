"""Static tree silhouettes derived from the exact needles, leaf clusters and branches of the animated models.
    python Assets/trees/distant.py [--aspen]
No billboards. The silhouettes use Nanite beyond the wind simulation region. Units in dmesh are cm.
"""
import argparse
import json
import os
from pathlib import Path
import sys

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
from scipy.spatial import ConvexHull, cKDTree
from scipy.spatial.transform import Rotation
import fast_simplification as fs

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
import dmesh

OUT = ROOT / "Assets/build/trees"
G = "/Game/Foliage/Trees"


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-8)


def envelope(pos, n=14):
    # Supports in Fibonacci directions, preserve gaps between distinct sprays.
    k = np.arange(n)
    angle = k * 2.39996323
    z = 1 - (2*k+1) / n
    r = (1-z*z)**.5
    axes = np.stack((r*np.cos(angle), r*np.sin(angle), z))
    p = pos[np.unique(np.argmax(pos@axes, axis=0))]
    h = ConvexHull(p)
    tri = h.simplices.copy()
    a, b, c = np.transpose(p[tri], (1, 0, 2))
    bad = (np.cross(b-a, c-a)*h.equations[:, :3]).sum(1) > 0
    tri[bad] = tri[bad, ::-1]  # UE uses clockwise winding
    normal = np.zeros_like(p)
    np.add.at(normal, tri, h.equations[:, None, :3])
    return p, unit(normal), tri


def proxy(name):
    meta, t = dmesh.load(OUT / (name+".dmesh"))
    deciduous = name.startswith("aspen")
    target = min(3900, len(t["tri"])//6)
    wood, idx = fs.simplify(t["pos"].astype(np.float64), t["tri"].astype(np.int32), target_count=target, agg=6)
    nearest = cKDTree(t["pos"]).query(wood)[1]
    chunks = [dict(pos=wood, tri=idx, nrm=t["nrm"][nearest], uv0=t["uv0"][nearest],
                   uv1=t["uv1"][nearest], uv2=t["uv2"][nearest], mat=np.zeros(len(idx)))]
    offset = len(wood)
    rng = np.random.default_rng(1168)
    for i, part in enumerate(meta["parts"]):
        if part.startswith("moss_") or "dead" in part:
            continue
        _, data = dmesh.load(OUT / (part+".dmesh"))
        p, normal, tri = envelope(data["pos"], 20 if deciduous else 13)
        xf = t["node_xf"][t["node_part"] == i]
        if not len(xf):
            continue
        rot = Rotation.from_quat(xf[:, 3:7]).as_matrix().transpose(0, 2, 1)
        n = len(xf)
        # Keep the tip, thin the hull where the real spray becomes transparent.
        p = p.mean(0) + (p-p.mean(0))*(.92 if deciduous else .89)
        world = (p@rot) * xf[:, None, 7:8] + xf[:, None, :3]
        nrm = normal@rot
        s = np.repeat(rng.random((n, 1)), len(p), axis=0)
        uv0 = (p[:, [0,2]]-p[:, [0,2]].min(0)) / np.maximum(np.ptp(p[:, [0,2]], axis=0),.1)
        uv0 = np.tile(uv0, (n,1))
        uv1 = np.hstack((.07+.19*uv0[:, 0:1], s))
        uv2 = np.hstack((np.zeros_like(s),.4+.6*uv0[:, 0:1]))
        faces = (tri[None, :, :] + len(p)*np.arange(n)[:,None,None]).reshape(-1,3)
        chunks.append(dict(pos=world.reshape(-1,3), nrm=nrm.reshape(-1,3), tri=offset+faces,
                           uv0=uv0, uv1=uv1, uv2=uv2, mat=np.ones(len(faces))))
        offset += n*len(p)
    a = {key:np.concatenate([chunk[key] for chunk in chunks]) for key in chunks[0]}
    points = a["pos"][a["tri"]]
    valid = np.linalg.norm(np.cross(points[:,1]-points[:,0],points[:,2]-points[:,0]),axis=1)>.0005
    a["tri"], a["mat"] = a["tri"][valid],a["mat"][valid]
    if deciduous:
        # Distant clusters use the same material parameters as the leaves.
        a["uv1"][len(wood):] = .21+.75*a["uv1"][len(wood):,::-1]
    assert np.isfinite(a["pos"]).all() and len(a["pos"]) == offset and len(chunks) > 1
    p = OUT / (name+"_distant.dmesh")
    dmesh.save(p, slots=["wood", "crown"], **a)
    print(f"{name}: {len(a['pos']):,d} vertices, {len(a['tri']):,d} faces, {len(t['node_xf'])} source clusters")
    return dict(type="mesh", src=p.relative_to(ROOT).as_posix(), path=f"{G}/SM_{name}_distant",
                materials=dict(wood=G+("/MI_Bark_Aspen" if deciduous else "/MI_Bark_Cedar" if name.startswith("cedar") else "/MI_Bark_Fir"),
                               crown=G+("/M_AspenDistant" if deciduous else "/MI_Needles_Cedar" if name.startswith("cedar") else "/MI_Needles_Fir")),
                nanite={"ShapePreservation":"Voxelize"}, df=0.0)


def generate(aspen):
    trees = ["fir_" + suffix for suffix in ("a","b","c","m","y2","y1")]
    trees += ["cedar_" + suffix for suffix in ("a","b","c","m","y","s")]
    if aspen:
        trees += ["aspen_"+s for s in ("a","b","y")]
    assets = [proxy(t) for t in trees]
    if aspen:
        for t in [t for t in trees if t.startswith("aspen")]:
            # Same branch structure in winter. The Nanite voxel path cannot mask away a leaf.
            _, a = dmesh.load(OUT / (t+"_distant.dmesh"))
            idx = a["tri"][a["mat"]==0]
            count = int(idx.max())+1
            fn = OUT/(t+"_bare_distant.dmesh")
            dmesh.save(fn, slots=["wood"],tri=idx,mat=np.zeros(len(idx)),**{k:a[k][:count] for k in ("pos","nrm","uv0","uv1","uv2")})
            assets.append(dict(type="mesh",src=fn.relative_to(ROOT).as_posix(),path=f"{G}/SM_{t}_bare_distant",
                               materials={"wood":G+"/MI_Bark_Aspen"},nanite={"ShapePreservation":"Voxelize"},df=0.0))
    manifest = ROOT / "Assets/trees/import_distant.json"
    manifest.write_text(json.dumps(dict(assets=assets), indent=1)+"\n")
    raw = np.load(ROOT / "Assets/build/terrain/far_forest.npy")
    assert raw.ndim == 2 and raw.shape[1] == 4 and np.isfinite(raw).all()
    raw[:, :3] *= 100
    raw[:, 2] -= 40
    out = ROOT / "DinoHunter/Content/WorldData/far_forest.f32"
    raw.astype("<f4").tofile(out)
    print(len(raw), "far trees")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--aspen",action="store_true")
    generate(ap.parse_args().aspen)

