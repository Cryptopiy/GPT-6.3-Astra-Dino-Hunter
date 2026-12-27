"""Stage 7: organs.json (what a bullet can hit) and physics.json (ragdoll), measured on the finished mesh.
    python Scripts/dinokit/anatomy.py triceratops [--mesh game.npz]
All coordinates: metres, bind pose, component space (X forward, Y left, Z up); every shape names the bone it moves with.
organs: {"name","kind": vital|artery|nerve|bone|soft,"bone","shape":"ellipsoid","centre","axes"(half axes xyz)} or {"shape":"capsule","a","b","r"}
physics: bodies {"bone","a","b","r","mass"} capsules, joints {"bone","parent","twist","swing_y","swing_z"} half limits in degrees."""
import sys, os, json, argparse, importlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "species"), os.path.join(ROOT, "Tools")]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("species"); ap.add_argument("--mesh", default="game.npz"); a = ap.parse_args(); sp = importlib.import_module(a.species); w = os.path.join(ROOT, "Work", "dinos", sp.FOLDER); out = os.path.join(ROOT, "Source_Assets", "dinos", sp.FOLDER)
    d = np.load(os.path.join(w, a.mesh)); P, W = d["P"].astype(float), d["W"]; rig = json.load(open(os.path.join(out, "rig.json"))); J = {b["name"]: np.array(b["pos"], float) for b in rig["bones"]}; names = [b["name"] for b in rig["bones"]]; par = {b["name"]: (names[b["parent"]] if b["parent"] >= 0 else None) for b in rig["bones"]}
    trunk = W[:, [i for i, n in enumerate(names) if n.startswith(("spine", "hips", "belly", "neck", "tail", "throat"))]].sum(1) > .6
    def sec(x, h=.10):
        q = P[trunk & (np.abs(P[:, 0] - x) < h)]; return q[:, 2].min(), q[:, 2].max(), np.abs(q[:, 1]).max()
    sx = J["spine_04"][0]                                     # shoulder
    spine = [n for n in names if n.startswith(("spine", "neck"))]
    def bone_at(x): c = ["hips"] + spine; return min(c, key=lambda n: abs(J[n][0] + (.12 if n != "hips" else 0) - x))
    O = []
    def ell(name, kind, u, v, y, ax, bone=None):               # u: 0 hips .. 1 shoulder, v: 0 belly .. 1 back, y: fraction of the half width
        x = u * sx; lo, hi, hw = sec(x); O.append(dict(name=name, kind=kind, shape="ellipsoid", bone=bone or bone_at(x), centre=[round(float(q), 3) for q in (x, y * hw, lo + v * (hi - lo))], axes=[round(float(q), 3) for q in (ax[0] * sx, ax[1] * hw, ax[2] * (hi - lo))]))
    def cap(name, kind, bone, p, q, r): O.append(dict(name=name, kind=kind, shape="capsule", bone=bone, a=[round(float(x), 3) for x in p], b=[round(float(x), 3) for x in q], r=round(float(r), 3)))
    A = getattr(sp, "ANATOMY", {}); sc = (sec(sx * .5)[1] - sec(sx * .5)[0])
    ell("heart", "vital", *A.get("heart", (.86, .33, 0.0)), (.085, .20, .13))
    for s, q in (("_l", 1), ("_r", -1)): ell("lung" + s, "vital", *A.get("lung", (.72, .60))[:2], .40 * q, (.24, .27, .20))
    ell("liver", "vital", .56, .36, 0, (.10, .55, .16)); ell("stomach", "soft", .40, .34, .25, (.13, .40, .20)); ell("gut", "soft", .24, .36, 0, (.24, .66, .24))
    for s, q in (("_l", 1), ("_r", -1)): ell("kidney" + s, "vital", .12, .72, .22 * q, (.09, .10, .06), "hips")
    # vertebral column with the cord: a line under the back
    ln = [n for n in ["head"] + spine[::-1] + ["hips"] if n in J]; tl = [n for n in names if n.startswith("tail")]
    def col(x, f=A.get("spine_depth", .16)): lo, hi, _ = sec(x); return np.array([x, 0, hi - f * (hi - lo)])
    head = np.array(J["head"]); pts = [head] + [np.array(J[n]) if n.startswith("neck") else col(J[n][0]) for n in ln[1:]]
    for i in range(len(pts) - 1): b = ln[i + 1]; cap("spine_" + b, "nerve", b, pts[i], pts[i + 1], .045 * sc)
    prev = pts[-1]
    for n in tl[:6]: q = J[n]; cap("tailbone_" + n, "bone", n, q, J[tl[tl.index(n) + 1]], .03 * sc * (1 - tl.index(n) * .1))
    if "brain" in A: c, ax = A["brain"]; O.append(dict(name="brain", kind="vital", shape="ellipsoid", bone="head", centre=list(map(float, np.round(c, 3))), axes=ax))
    for nme, bone, c, ax in A.get("skull", []): O.append(dict(name=nme, kind="bone", shape="ellipsoid", bone=bone, centre=list(map(float, np.round(c, 3))), axes=ax))
    for nme, bone, p, q, r in A.get("shell", []): cap(nme, "bone", bone, p, q, r)
    # arteries
    hx = np.array([A.get("heart", (.86, .33))[0] * sx, 0, 0]); hx[2] = sec(hx[0])[0] + .40 * sc; nk = [n for n in spine if n.startswith("neck")]
    chain = [hx] + [np.array(J[n]) - [0, 0, .11 * sc] for n in nk] + [head - [.05, 0, .08 * sc]]
    for s, q in (("_l", 1), ("_r", -1)):
        for i in range(len(chain) - 1): off = np.array([0, .05 * sc * q, 0]); cap(f"carotid{i}{s}", "artery", (["spine_04"] + nk)[min(i, len(nk))], chain[i] + off * (i > 0), chain[i + 1] + off, .016 * sc)
        cap("femoral" + s, "artery", "thigh" + s, J["thigh" + s] + [.03, -.12 * q * sc, -.05], (J["thigh" + s] * .25 + J["shin" + s] * .75) + [.0, -.06 * q * sc, 0], .015 * sc); cap("brachial" + s, "artery", "upperarm" + s, J["upperarm" + s] + [0, -.08 * q * sc, -.05], J["lowerarm" + s] + [.05, -.05 * q * sc, 0], .012 * sc)
        for bn, nx, r in (("upperarm", "lowerarm", .050), ("lowerarm", "hand", .038), ("thigh", "shin", .060), ("shin", "foot", .046), ("foot", "toes", .035)): cap({"upperarm": "humerus", "lowerarm": "radius", "thigh": "femur", "shin": "tibia", "foot": "metatarsus"}[bn] + s, "bone", bn + s, J[bn + s], J[nx + s], r * sc)
        cap("scapula" + s, "bone", "shoulder" + s, J["shoulder" + s], J["upperarm" + s], .075 * sc)
    ao = [np.array([x, 0, col(x)[2] - .13 * sc]) for x in (hx[0], sx * .5, 0.0)]; cap("aorta_front", "artery", "spine_03", ao[0], ao[1], .022 * sc); cap("aorta_rear", "artery", "spine_01", ao[1], ao[2], .020 * sc)
    O.append(dict(name="pelvis", kind="bone", shape="ellipsoid", bone="hips", centre=[-.02, 0, round(float(J["hips"][2] + .08 * sc), 3)], axes=[round(.24 * sc, 3), round(.24 * sc, 3), round(.11 * sc, 3)]))
    json.dump({"species": sp.NAME, "space": "metres, bind pose, X forward Y left Z up", "organs": O}, open(os.path.join(out, "organs.json"), "w"), indent=1)
    # ---- ragdoll: one capsule per important bone, fitted to the skin it moves
    import mesh as M; VA = M.vertex_areas(P, d["T"].astype(np.int64)); B = []; dom = W.argmax(1); keep = [n for n in names if n in sp.RAGDOLL] if hasattr(sp, "RAGDOLL") else [n for n in names if n.startswith(("hips", "spine", "neck", "head", "upperarm", "lowerarm", "hand", "thigh", "shin", "foot")) or (n.startswith("tail") and int(n[-2:]) % 2 == 1)]
    def owner(n):
        while n not in keep: n = par[n]; 
        return n
    own = np.array([keep.index(owner(n)) if any(k == n or k in anc(n, par) for k in keep) else 0 for n in names]); g = own[dom]
    for i, n in enumerate(keep):
        q = P[g == i]
        if len(q) < 30: continue
        kids = [m for m in keep if owner_parent(m, par, keep) == n]; c = q.mean(0) * [1, 0 if not n.endswith(("_l", "_r")) else 1, 1]
        if n.endswith(("_l", "_r")): nx = [m for m in names if par[m] == n]; e = J[nx[0]] if nx else c * 2 - J[n]; ax = e - J[n]
        elif n == "head": ax = np.array([1.0, 0, -.25])
        elif n.startswith(("spine", "hips")): ax = np.array([0, 1.0, 0])                           # wide barrel: capsules lie across
        else: ax = np.array([1.0, 0, 0]) if not kids else (J[n] - J[kids[0]] if n.startswith("tail") else J[kids[0]] - J[n])
        ax = ax / np.linalg.norm(ax); t = (q - c) @ ax; r = np.linalg.norm(q - c - t[:, None] * ax, axis=1); r = np.percentile(r, 45 if n != "head" else 40); l0, l1 = np.percentile(t, [3, 97]); l0, l1 = min(l0 + r, -1e-3), max(l1 - r, 1e-3); B.append(dict(bone=n, a=np.round(c + ax * l0, 3).tolist(), b=np.round(c + ax * l1, 3).tolist(), r=round(float(r), 3), vol=float((VA[g == i] * np.linalg.norm(q - c - ((q - c) @ ax)[:, None] * ax, axis=1)).sum() / 2)))
    tot = sum(b["vol"] for b in B)
    for b in B: b["mass"] = round(rig["mass_kg"] * b.pop("vol") / tot, 1)
    lim = {"spine": (6, 8, 8), "neck": (14, 18, 22), "head": (15, 25, 25), "tail": (10, 22, 26), "upperarm": (18, 40, 22), "lowerarm": (8, 48, 6), "hand": (8, 40, 10), "thigh": (15, 40, 20), "shin": (8, 48, 6), "foot": (8, 38, 8)}
    jt = [dict(bone=b["bone"], parent=owner_parent(b["bone"], par, [x["bone"] for x in B]), **dict(zip(("twist", "swing_y", "swing_z"), next((v for k, v in lim.items() if b["bone"].startswith(k)), (10, 20, 20))))) for b in B if owner_parent(b["bone"], par, [x["bone"] for x in B])]
    json.dump({"species": sp.NAME, "bodies": B, "joints": jt, "note": "swing_y = bending up/down (rotation about Y), swing_z = sideways, twist = about the bone; half angles in degrees"}, open(os.path.join(out, "physics.json"), "w"), indent=1); print(len(O), "organs", len(B), "bodies", len(jt), "joints, masses", {b["bone"]: b["mass"] for b in B})


def anc(n, par):
    r = []
    while par[n]: n = par[n]; r.append(n)
    return r


def owner_parent(n, par, keep):
    n = par[n]
    while n and n not in keep: n = par[n]
    return n


if __name__ == "__main__": main()
