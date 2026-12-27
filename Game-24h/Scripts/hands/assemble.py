"""python assemble.py mesh     -> Work/hands/part_glove.npz, part_sleeve.npz (split at uv seams, smooth normals, weights), right arm, mm
   (then tangents.py in Blender)
   python assemble.py normals  -> T_Glove_N.png, T_Sleeve_N.png in MikkTSpace
   python assemble.py export   -> Source_Assets/hands/arms.dmesh (both arms, skeleton, morphs), poses.json"""
import sys, os, json, numpy as np
sys.path.insert(0, "Tools"); import dmesh
import rig
SA = "Source_Assets/hands/"; SHX, SHY = 268.0, 200.0            # the elbow is at x = 0, the arms at y = -/+ 200 mm


def mesh():
    import skin, sdf, seams, torch, rast
    d = np.load("Work/hands/glove_cut.npz"); uv = np.load("Work/hands/glove_uv.npz")["UV"]; W = np.load("Work/hands/glove_skin.npz")["W"]; P, T = d["P"], d["T"]
    with torch.no_grad(): N = sdf.grad(sdf.hand, seams.T(P), .3).cpu().numpy()
    if os.path.exists("Work/hands/glove_disp.npy"):
        h = np.load("Work/hands/glove_disp.npy"); P = P + N * h[:, None]; tt = torch.as_tensor(T.astype(np.int64), device=sdf.DEV); dn = (rast.vnormals(seams.T(P), tt) - rast.vnormals(seams.T(d["P"]), tt)).cpu().numpy(); N = N + dn; N /= np.linalg.norm(N, axis=1, keepdims=True)
    _, Ts, UV, _, src = dmesh.split_by_corner(P, T, corner_uv=uv); np.savez("Work/hands/part_glove.npz", P=P[src], T=Ts.astype(np.int64), UV=UV, N=N[src], W=W[src], src=src)
    m = np.load("Work/hands/sleeve_mesh.npz"); np.savez("Work/hands/part_sleeve.npz", P=m["P"], T=m["T"], UV=m["UV"], N=m["N"], W=skin.prune(skin.sleeve(m["P"])), src=np.arange(len(m["P"]))); print("glove", len(src), len(Ts), "sleeve", len(m["P"]), len(m["T"]))


def normals():
    import torch, rast, cv2, views2uv as vu; from PIL import Image
    for k, b in (("glove", "T_Glove"), ("sleeve", "T_Sleeve")):
        if not os.path.exists(f"Work/hands/{k}_bake.npz"): continue
        z = np.load(f"Work/hands/{k}_bake.npz"); size = int(z["size"]); d = np.load(f"Work/hands/part_{k}.npz"); t = np.load(f"Work/hands/part_{k}_tan.npz"); T = lambda x: torch.as_tensor(np.asarray(x), dtype=torch.float32, device=vu.DEV)
        uv = d["UV"][d["T"]].reshape(-1, 2); xy = T(uv) * size; xy[:, 1] = size - xy[:, 1]; tc = torch.arange(len(uv), device=vu.DEV).reshape(-1, 3); tid, bc = rast.raster(xy, torch.zeros(len(xy), device=vu.DEV), tc, size, size); m = tid >= 0; msk = np.unpackbits(z["mask"])[:size * size].reshape(size, size).astype(bool)
        full = np.zeros((size, size, 3), np.float16); full[msk] = z["n"]; full = full[m.cpu().numpy()]; tr, b3 = tid[m], bc[m]; del tid, bc; out = np.zeros((size, size, 3), np.uint8); out[..., 2] = 255; out[..., :2] = 128; res = []; tn, nn, sg = T(t["t"]), T(t["n"]), T(t["s"])
        for a in range(0, len(tr), 1000000):
            q, w = tr[a:a + 1000000], b3[a:a + 1000000, :, None]; tx = (tn[q] * w).sum(1); nz = (nn[q] * w).sum(1); by = torch.linalg.cross(nz, tx) * sg[q, 0:1]; h = T(full[a:a + 1000000].astype(np.float32)); M = torch.stack([tx, by, nz], 2); x = torch.linalg.solve(M + 1e-6 * torch.eye(3, device=vu.DEV), h[..., None])[..., 0]; x[:, 2] = x[:, 2].clamp(min=.08); x = x / x.norm(dim=1, keepdim=True); res.append((x * 127.5 + 128).clamp(0, 255).byte().cpu().numpy())
        mm = m.cpu().numpy(); out[mm] = np.concatenate(res); out = vu.dilate(out, mm); Image.fromarray(out).save(SA + b + "_N.png"); print(k, "normal map", size, "mean", out[mm].mean(0), flush=True)


def quat(R):
    from scipy.spatial.transform import Rotation
    q = Rotation.from_matrix(R).as_quat(); return [float(q[3]), float(q[0]), float(q[1]), float(q[2])]


S = np.diag([1., -1, 1])
def mirror(R): return S @ R @ S                                  # left bone frames keep +X to the tip, +Z out of the back


def export():
    parts = [np.load(f"Work/hands/part_{k}.npz") for k in ("glove", "sleeve")]; n0 = len(parts[0]["P"]); P = np.concatenate([p["P"] for p in parts]); N = np.concatenate([p["N"] for p in parts]); UV = np.concatenate([p["UV"] for p in parts]); W = np.concatenate([p["W"] for p in parts]); T = np.concatenate([parts[0]["T"], parts[1]["T"] + n0]); MAT = np.r_[np.zeros(len(parts[0]["T"]), int), np.ones(len(parts[1]["T"]), int)]
    bones = [dict(name="root", parent=-1, pos=[0., 0, 0], quat=[1., 0, 0, 0])]
    for side, sy in (("l", 1), ("r", -1)):
        base = len(bones)
        for i, n in enumerate(rig.NAMES):
            R, h = rig.R0[i], rig.H0[i]
            if side == "l": R, h = mirror(R), S @ h
            bones.append(dict(name=f"{n}_{side}", parent=0 if rig.PARENT[i] < 0 else base + rig.PARENT[i], pos=[float((h[0] + SHX) / 1000), float((h[1] + sy * SHY) / 1000), float(h[2] / 1000)], quat=quat(R)))
    k = 6; o = np.argsort(-W, 1)[:, :k]; BW = np.take_along_axis(W, o, 1); BW /= BW.sum(1, keepdims=True); nb = len(rig.NAMES); V = lambda s: np.stack([P[:, 0] + SHX, P[:, 1] * (-1 if s == "l" else 1) + (SHY if s == "l" else -SHY), P[:, 2]], 1) / 1000
    morphs = {}; f = "Work/hands/correctives.npz"
    if os.path.exists(f):
        c = np.load(f); src = parts[0]["src"]
        for name in c.files:
            d = np.zeros_like(P); d[:n0] = c[name][src]
            for s in "lr": z = np.zeros((2 * len(P), 3)); a = 0 if s == "l" else len(P); z[a:a + len(P)] = d * ([1, -1, 1] if s == "l" else 1) / 1000; morphs[f"{name}_{s}"] = z
    dmesh.save(SA + "arms.dmesh", np.concatenate([V("l"), V("r")]), np.concatenate([T[:, ::-1], T + len(P)]), N=np.concatenate([N * [1, -1, 1], N]), UV0=np.concatenate([UV, UV]), MAT=np.r_[MAT, MAT], materials=["M_Glove", "M_Sleeve"], bones=bones, BI=np.concatenate([o + 1, o + 1 + nb]), BW=np.concatenate([BW, BW]), morphs=morphs, meta=dict(units="m", note="Docs/HANDS.md"))
    print("arms.dmesh", 2 * len(P), "verts", 2 * len(T), "triangles", "morphs", list(morphs)); poses()


def poses():
    f = "Work/hands/poses_raw.json"
    if not os.path.exists(f): return
    import pose_out; pose_out.write()


if __name__ == "__main__": {"mesh": mesh, "normals": normals, "export": export, "poses": poses}[sys.argv[1]]()
