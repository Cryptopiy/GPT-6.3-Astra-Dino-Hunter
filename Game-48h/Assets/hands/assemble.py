"""Glove + sleeve + snap -> SKM_ArmR/ArmL.dmesh, contact proxies for the solver, preview meshes, import manifest.
    python Assets/hands/assemble.py"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "Tools")]
import dmesh  # noqa: E402
import rig as RG  # noqa: E402
from rig import BUILD, IDX  # noqa: E402

SLOTS = ["glove", "sleeve", "snap"]
G = "/Game/Rifle/Hands/"


TINT = dict(Glove=[0.86, 0.80, 0.80, 1], Sleeve=[0.98, 1.0, 0.94, 1])      # against Style/01 and 09 in daylight

def quat(R):
    from scipy.spatial.transform import Rotation
    q = Rotation.from_matrix(R).as_quat()
    return [round(float(v), 7) for v in (q if q[3] >= 0 else -q)]


def top(W, k=8):
    W = np.asarray(W, np.float32)
    i = np.argsort(-W, 1)[:, :k]
    w = np.take_along_axis(W, i, 1)
    w[w < 0.004] = 0
    w /= w.sum(1, keepdims=True)
    return i.astype(np.uint16), w


def arm():
    g, s, z = np.load(BUILD / "glove_game.npz"), np.load(BUILD / "sleeve_game.npz"), np.load(BUILD / "sleeve.npz")
    sys.path.insert(0, str(HERE))
    from meshing import vnormals
    sv = z["snap_v"].astype(float)
    parts = [(g["P"], g["N"], g["uv"], g["t"], g["W"]), (s["P"], s["N"], s["uv"], s["t"], s["W"]), (sv, vnormals(sv, z["snap_t"]), z["snap_uv"], z["snap_t"], z["snap_W"])]
    P, N, uv, W = (np.concatenate([p[k] for p in parts]).astype(np.float32) for k in (0, 1, 2, 4))
    off = np.cumsum([0] + [len(p[0]) for p in parts])
    t = np.concatenate([p[3] + o for p, o in zip(parts, off)]).astype(np.uint32)
    m = np.concatenate([np.full(len(p[3]), i) for i, p in enumerate(parts)]).astype(np.uint16)
    return P, N, uv, t, m, W


def main():
    P, N, uv, t, m, W = arm()
    a = np.linalg.norm(np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]]), axis=1)
    t, m = t[a > 1e-7], m[a > 1e-7]
    for side in "rl":
        rig = RG.Rig(side)
        k = np.array([1, 1 if side == "r" else -1, 1], np.float32)
        Ps, Ns = P * k, N * k
        out_ = t if side == "r" else t[:, ::-1]                # numeric normal points outward
        bones = [{"name": n if n == "root" else f"{n}_{side}", "parent": int(p), "pos": [round(float(v), 5) for v in rig.G0[i][:3, 3]], "quat": quat(rig.G0[i][:3, :3])} for i, (n, p) in enumerate(zip(RG.NAME, RG.PARENT))]
        bi, bw = top(W)
        S = side.upper()
        dmesh.save(BUILD / f"SKM_Arm{S}.dmesh", slots=SLOTS, header={"bones": bones}, pos=Ps, nrm=Ns, uv0=uv, tri=out_[:, ::-1], mat=m, bone_idx=bi, bone_w=bw)
        W8 = np.zeros_like(W)
        np.put_along_axis(W8, bi.astype(int), bw, 1)
        np.savez(BUILD / f"arm_{side}_preview.npz", P=Ps, N=Ns, t=out_, m=m, W=W8, uv=uv)
        # contact proxy: every second point of the glove in front of the wrist; the stitches do not count
        q = np.unique(out_[m == 0])
        q = q[Ps[q, 0] > -1.5]
        _, first = np.unique(np.round(Ps[q], 4), axis=0, return_index=True)
        q = np.sort(q[first])
        q = q[::6]
        np.savez(BUILD / f"proxy_{side}.npz", P=Ps[q], N=Ns[q], W=W8[q])
        print(side, "verts", len(Ps), "tris", len(t), [int((m == i).sum()) for i in range(3)], "proxy", len(q), Ps.min(0).round(1), Ps.max(0).round(1))
    manifest()


def material(name, fn, tex, model="MSM_DefaultLit"):
    nodes = {"uv0": {"class": "TextureCoordinate", "props": {"CoordinateIndex": 0}}, "seed": {"scalar": "Seed", "default": 0}, "tint": {"vector": "Tint", "default": [1, 1, 1, 1]}, "ground": {"mpc": "EnvGround"}, "misc": {"mpc": "EnvMisc"},
             "c": {"texture": "ColorMap", "default": f"{G}T_{tex}_C"}, "n": {"texture": "NormalMap", "default": f"{G}T_{tex}_N"}, "m": {"texture": "MaskMap", "default": f"{G}T_{tex}_M"},
             "s": {"custom": f"return {fn}(Parameters, UV, Seed, Tint, Ground, Misc, ColT, NrmT, MskT, OutNormal, OutRough, OutAO, OutSpec);", "include": ["/DinoHunter/DinoHands.ush"], "out": "float3",
                   "in": {"UV": "uv0", "Seed": "seed", "Tint": "tint", "Ground": "ground", "Misc": "misc", "ColT": "c", "NrmT": "n", "MskT": "m"}, "outs": {"OutNormal": "float3", "OutRough": "float1", "OutAO": "float1", "OutSpec": "float1"}}}
    return {"type": "material", "path": G + name, "model": model, "usage": ["SkeletalMesh"], "nodes": nodes, "pins": {"BaseColor": "s", "Normal": "s.OutNormal", "Roughness": "s.OutRough", "AmbientOcclusion": "s.OutAO", "Specular": "s.OutSpec"}}


def manifest():
    A = []
    for n in ("Glove", "Sleeve"):
        for k, kind in (("C", "hero"), ("N", "normal"), ("M", "masksbc7")):
            A.append({"type": "texture", "src": f"Assets/build/hands/T_{n}_{k}.png", "path": f"{G}T_{n}_{k}", "kind": kind})
    A += [{"type": "texture", "src": "Assets/build/hands/T_Snap_C.png", "path": G + "T_Snap_C", "kind": "color"}, {"type": "texture", "src": "Assets/build/hands/T_Snap_M.png", "path": G + "T_Snap_M", "kind": "masks"}]
    A += [material("M_Glove", "DHH_Glove", "Glove"), material("M_Sleeve", "DHH_Sleeve", "Sleeve")]
    A.append({"type": "material", "path": G + "M_Snap", "model": "MSM_DefaultLit", "usage": ["SkeletalMesh"],
              "nodes": {"uv0": {"class": "TextureCoordinate", "props": {"CoordinateIndex": 0}}, "ground": {"mpc": "EnvGround"}, "c": {"texture": "ColorMap", "default": G + "T_Snap_C"}, "m": {"texture": "MaskMap", "default": G + "T_Snap_M"},
                        "s": {"custom": "FDHGrad G = DH_UVGrad(Parameters, UV, 1); float4 M = DH_Tex(MskT, UV, G); OutMetal = M.b; OutRough = lerp(M.g, 0.12, saturate(Ground.x) * 0.7); OutAO = M.r; return DH_Tex(ColT, UV, G).rgb * lerp(1, 0.7, saturate(Ground.x) * (1 - M.b));",
                              "include": ["/DinoHunter/DinoCommon.ush"], "out": "float3", "in": {"UV": "uv0", "Ground": "ground", "ColT": "c", "MskT": "m"}, "outs": {"OutMetal": "float1", "OutRough": "float1", "OutAO": "float1"}}},
              "pins": {"BaseColor": "s", "Metallic": "s.OutMetal", "Roughness": "s.OutRough", "AmbientOcclusion": "s.OutAO"}})
    for S, seed in (("R", 0.0), ("L", 0.37)):
        for n in ("Glove", "Sleeve"):
            A.append({"type": "instance", "path": f"{G}MI_{n}{S}", "parent": f"{G}M_{n}", "scalars": {"Seed": seed}, "vectors": {"Tint": TINT[n]}})
        A.append({"type": "skeletal", "src": f"Assets/build/hands/SKM_Arm{S}.dmesh", "path": f"{G}SKM_Arm{S}", "nanite": {"bEnabled": False}, "materials": {"glove": f"{G}MI_Glove{S}", "sleeve": f"{G}MI_Sleeve{S}", "snap": G + "M_Snap"}})
    (HERE / "import.json").write_text(json.dumps({"assets": A}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
