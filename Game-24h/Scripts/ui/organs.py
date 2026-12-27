"""Soft anatomy for the trophy view: Content/Data/dinos/<species>_organs.json -> Source_Assets/ui/organs/*.dmesh + Content/Data/organ_meshes.json
Each mesh keeps to one bone, its vertices are relative to that bone in the bind pose (bones have no rotation there).   python Scripts/ui/organs.py"""
import sys, json, math, numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path[:0] = [str(ROOT / "Scripts/camp"), str(ROOT / "Tools")]; sys.dont_write_bytecode = True
import kit, dmesh
from kit import M, ico, noise, tube, join, welded_normals
OUT = ROOT / "Source_Assets/ui/organs"; OUT.mkdir(parents=True, exist_ok=True)
SP = {"Triceratops": "triceratops", "Parasaurolophus": "parasaurolophus", "TRex": "trex", "Deinonychus": "deinonychus", "Pachycephalosaurus": "pachycephalosaurus", "Ankylosaurus": "ankylosaurus", "Gallimimus": "gallimimus"}
COL = {"Heart": ((.62, .060, .035), .97, 6), "Lung": ((.40, .52, .60), .50, 3), "Liver": ((.34, .10, .05), .72, 4), "Gut": ((.55, .36, .20), .30, 1), "Bone": ((.80, .70, .50), .95, 8), "Spine": ((.90, .78, .52), .95, 7), "Brain": ((.72, .42, .36), .95, 6), "Artery": ((.62, .050, .035), .85, 5), "Leg": ((.80, .70, .50), .95, 8)}

def blob(o, sub=4, rough=.05, seed=1):
    V, F = ico(sub); a = np.array(o["axes"]); c = np.array(o["center"]); d = 1 + rough * noise(V * 1.7 + seed, 1, seed, 2); return V, F, a, c, d
def heart(o):
    V, F, a, c, d = blob(o, 5, .05, 3); z = V[:, 2]; P = V * a * d[:, None]
    k = 1 - .30 * np.clip(-z, 0, 1) ** 1.5; P[:, 0] = P[:, 0] * k + a[0] * .22 * np.clip(-z, 0, 1) ** 2; P[:, 1] *= k                       # apex down and forward
    g = np.exp(-((V[:, 0] * .55 + V[:, 1] * .8) / .10) ** 2) * (z < .5); P *= (1 - .09 * g)[:, None]                                          # groove between the chambers
    ms = [M(P + c, F)]; r = a.mean()
    for dx, dy, h, w in ((-.10, .10, 1.55, .20), (.22, -.14, 1.35, .17), (-.36, -.10, 1.25, .13)): t = np.linspace(0, 1, 14)[:, None]; q = c + np.array([dx * r, dy * r, a[2] * .62]) * (1 - t) + (np.array([dx * r - .55 * r, dy * r * .4, a[2] * h])) * t; q[:, 0] -= (np.sin(t[:, 0] * math.pi / 2) * .25 * r); ms.append(tube(q, np.linspace(w, w * .8, 14) * r, 14))
    return ms
def lung(o):
    V, F, a, c, d = blob(o, 5, .05, 5); s = np.sign(c[1]) or 1; P = V * a * d[:, None]; P[:, 1] = np.where(P[:, 1] * s < 0, P[:, 1] * .55, P[:, 1]); P[:, 2] *= np.where(V[:, 2] < 0, .92 + .18 * V[:, 0], 1)
    for x0, sl in ((.12, .35), (-.42, .25)): g = np.exp(-((V[:, 0] - x0 - sl * V[:, 2]) / .035) ** 2); P *= (1 - .06 * g)[:, None]                 # lobes
    return [M(P + c, F)]
def plain(o, rough=.05, seed=2):
    V, F, a, c, d = blob(o, 4, rough, seed); return [M(V * a * d[:, None] + c, F)]
def gut(o):
    V, F, a, c, d = blob(o, 5, .02, 7); n = kit.worley(V * 1.0 + 3, 3.2, 2); return [M(V * a * (1 - .16 * np.clip(.5 - (n[1] - n[0]), 0, 1))[:, None] + c, F)]
def capsule(o, name):
    A, B, r = np.array(o["a"]), np.array(o["b"]), o["r"]; L = np.linalg.norm(B - A); u = (B - A) / max(L, 1e-6)
    if "vertebra" in name or name.startswith("tail_"):   # row of bodies with spines
        n = max(1, int(round(L / (r * 1.9)))); ms = []; up = np.array([0, 0, 1.]) - u * u[2]; up /= max(1e-6, np.linalg.norm(up)); side = np.cross(up, u); V, F = ico(2); Rm = np.stack([u, side, up], 1)
        for i in range(n):
            c = A + u * L * (i + .5) / n; h = L / n; body = V.copy(); body = np.sign(body) * np.abs(body) ** .75; ms.append(M((body * [h * .44, r * .78, r * .80]) @ Rm.T + c, F)); sp = V.copy(); ms.append(M((np.sign(sp) * np.abs(sp) ** .8 * [h * .26, r * .16, r * 1.15]) @ Rm.T + c + up * r * 1.55 - u * h * .12, F))
            for sg in (-1, 1): ms.append(M((V * [h * .16, r * .85, r * .15]) @ Rm.T + c + side * sg * r * 1.05 + up * r * .45, F))
        return ms
    t = np.linspace(0, 1, 26); lim = "cord" not in name and "artery" not in name and "aorta" not in name and not name.startswith("skull_crest"); rr = r * (1 + (.55 * (np.exp(-(t / .11) ** 2) + np.exp(-((1 - t) / .11) ** 2)) - .16 * np.sin(t * math.pi) if lim else 0 * t)); rr = rr * np.sqrt(np.clip(1 - np.clip(np.abs(2 * t - 1) * 1.0 - .93, 0, 1) ** 2 / .0052, .04, 1)); q = A + (B - A) * t[:, None]
    if lim: b = np.array([1, 0, 0]) - u * u[0]; q = q + b * (np.sin(t * math.pi) * L * .03)[:, None]
    return [tube(q, rr, 18)]
def ribs(o):
    """curved bows on the shell of the ellipsoid: thickness, pitch, width as in the hit model"""
    c, a = np.array(o["center"]), np.array(o["axes"]); pitch = o.get("pitch", .2); th = o.get("thickness", .03); wd = o.get("width", .5); sl = o.get("slant", 0.); ms = []; n = int(2 * a[0] * .92 / pitch); u0 = -(n - 1) / 2
    for i in range(n):
        x0 = (u0 + i) * pitch; k = 1 - (x0 / a[0]) ** 2
        if k <= .02: continue
        k = math.sqrt(k)
        for s in (-1, 1):
            f = np.linspace(.04, .80 - .12 * abs(x0 / a[0]), 34) * math.pi; y = s * np.sin(f) * a[1] * k; z = np.cos(f) * a[2] * k; x = x0 - (z / a[2] - 1) * -a[2] * sl - .10 * a[0] * (1 - np.cos(f)) * .5; q = np.stack([x, y, z], 1) + c; w = wd * .5; r = th * .5; t = np.gradient(q, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True); nrm = np.stack([0 * x, y / a[1] ** 2, z / a[2] ** 2], 1); nrm -= t * (nrm * t).sum(1, keepdims=True); nrm /= np.linalg.norm(nrm, axis=1, keepdims=True); b = np.cross(t, nrm); an = np.linspace(0, 2 * math.pi, 13); tp = (np.clip(np.linspace(0, 1, 34) / .05, .35, 1) * np.clip((1 - np.linspace(0, 1, 34)) / .12, .25, 1))[None, :, None]
            P = q[None] + (np.cos(an)[:, None, None] * b[None] * w + np.sin(an)[:, None, None] * nrm[None] * r) * tp; m = M(P.reshape(-1, 3), kit.grid(13, 34)); fc = m.P[m.T[60]]; nn = np.cross(fc[1] - fc[0], fc[2] - fc[0]); mid = q[m.T[60][0] % 34]
            if nn @ (fc.mean(0) - mid) < 0: m.flip()
            ms.append(m)
    return ms

# Regenerate only species whose authored rigs are ready. Earlier tables
# can still be used by the other species until their next import.
index_file = ROOT / "Content/Data/organ_meshes.json"
selected={n.lower() for n in sys.argv[1:]}
idx = json.loads(index_file.read_text(encoding="utf-8")) if selected and index_file.exists() else {}
export = [(k,n) for k,n in SP.items() if not selected or n in selected]
if selected: assert set(n for _,n in export)==selected,selected
for k,n in list(export):
    if (ROOT/"Source_Assets/dinos"/n/"calf/rig.json").exists() and (ROOT/"Content/Data/dinos"/(n+"_calf_organs.json")).exists():
        export.append((k+"_Calf",n+"_calf"))
for key, name in export:
    f = ROOT / "Content/Data/dinos" / f"{name}_organs.json"
    if not f.exists(): print("no", f); continue
    D = json.loads(f.read_text(encoding="utf-8")); rig = next((p for p in (ROOT / "Content/Data/dinos" / f"{name}_rig.json", ROOT / "Source_Assets/dinos" / name / "rig.json") if p.exists()), None); bind = {}
    src = json.loads(rig.read_text(encoding="utf-8")) if rig else D
    for b in src.get("bones", []): bind[b["name"]] = np.array(b.get("pos") or b.get("p") or [0, 0, 0], float)
    groups = {}
    for o in D["organs"]:
        k = o["organ"]
        if o["name"] in ("skull", "brainstem") or o["name"].startswith(("hand", "carotid_l_3", "carotid_r_3")): continue
        if k not in COL: k = "Bone" if o["shape"] in ("ribs", "capsule") else None
        if k is None: continue
        if o["shape"] == "ribs": ms = ribs(o)
        elif o["shape"] == "capsule": ms = capsule(o, o["name"].lower())
        else: ms = heart(o) if k == "Heart" else lung(o) if k == "Lung" else gut(o) if k == "Gut" else plain(o)
        part = k if k != "Bone" else ("Ribs" if o["shape"] == "ribs" else "Bone"); groups.setdefault((part, k, o["bone"]), []).extend(ms)
    L = []
    for (part, k, bone), ms in groups.items():
        if bone not in bind: print(key, "no bind of", bone); continue
        m = join(ms, "Organ"); nm = f"SM_{key}_{part}_{bone}"; P = m.P - bind[bone]; dmesh.save(str(OUT / f"{nm}.dmesh"), P, m.T, N=m.N, UV0=m.UV, COL=np.ones((len(P), 4)), MAT=None, materials=["Organ"]); c, op, so = COL[k]; L.append(dict(mesh=nm, bone=bone, organ=k, color=c, opacity=op, sort=so))
    if not L: raise RuntimeError(f"No anatomy for {key}")
    idx[key] = L; print(key, len(L), "meshes", sum((OUT / f"{x['mesh']}.dmesh").stat().st_size for x in L) // 1024, "KB")
(ROOT / "Content/Data/organ_meshes.json").write_text(json.dumps(idx, indent=1), encoding="utf-8")
