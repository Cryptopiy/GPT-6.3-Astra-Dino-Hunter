"""Builds the rifle, cartridge, case and bullet meshes.
  python Tools/slot.py blender -- "blender.exe" --factory-startup -b --python Scripts/rifle/build.py
Writes Source_Assets/rifle/*.dmesh, rifle_rig.json and Work/rifle/build.npz (per triangle part data for the texture step)."""
import sys, os, json, time
import numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")); sys.path[:0] = [os.path.join(ROOT, "Scripts", "rifle"), os.path.join(ROOT, "Tools")]
import kit, metal as mt, stock as st, dmesh
from kit import *

ORIGIN = np.array([-60.0, 0.0, -45.0])      # file origin (bone `rifle`): middle of the pistol grip, in bore coordinates


def finish(M, texsize, origin):
    """normals, uv packing, one vertex list"""
    groups = {}
    for i, p in enumerate(M.patches): groups.setdefault((p["part"], p["bone"], p.get("side", 0), p["mat"], p.get("smooth")), []).append(i)
    for key, idx in groups.items():
        idx = [i for i in idx if M.patches[i].get("N") is None]
        if not idx: continue
        P = np.concatenate([M.patches[i]["P"] for i in idx]); off = np.cumsum([0] + [len(M.patches[i]["P"]) for i in idx]); T = np.concatenate([M.patches[i]["T"] + o for i, o in zip(idx, off)])
        _, w = np.unique(np.round(P, 3), axis=0, return_inverse=True); w = w.reshape(-1); W = w[T]
        e1 = P[T[:, 1]] - P[T[:, 0]]; e2 = P[T[:, 2]] - P[T[:, 0]]; fn = np.cross(e1, e2); ar = np.linalg.norm(fn, axis=1, keepdims=True); fu = fn / np.maximum(ar, 1e-12)
        ang = []
        for k in range(3):
            a = P[T[:, (k + 1) % 3]] - P[T[:, k]]; b = P[T[:, (k + 2) % 3]] - P[T[:, k]]; ang.append(np.arccos(np.clip((a * b).sum(1) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-12), -1, 1)))
        ang = np.stack(ang, 1); vv = W.ravel(); order = np.argsort(vv, kind="stable"); ff = np.repeat(np.arange(len(T)), 3); wt = (ang * ar).ravel(); cn = np.zeros((len(vv), 3)); cs = np.cos(np.radians(M.patches[idx[0]]["smooth"])); s = np.r_[0, np.nonzero(np.diff(vv[order]))[0] + 1, len(vv)]
        for a, b in zip(s[:-1], s[1:]):
            c = order[a:b]; f = fu[ff[c]]; g = (f @ f.T) > cs; cn[c] = g @ (f * wt[c][:, None])
        cn /= np.maximum(np.linalg.norm(cn, axis=1, keepdims=True), 1e-12); cn = cn.reshape(-1, 3, 3)
        for i, a in zip(idx, np.cumsum([0] + [len(M.patches[i]["T"]) for i in idx])): M.patches[i]["CN"] = cn[a:a + len(M.patches[i]["T"])]
    for p in M.patches:
        if "CN" not in p: p["CN"] = p["N"][p["T"]]
        t = p["T"]; f = np.cross(p["P"][t[:, 1]] - p["P"][t[:, 0]], p["P"][t[:, 2]] - p["P"][t[:, 0]]); f /= np.maximum(np.linalg.norm(f, axis=1, keepdims=True), 1e-12); m = (p["CN"] * f[:, None]).sum(2) < .02; p["CN"] = np.where(m[..., None], f[:, None], p["CN"])      # steep steps: never lean behind the face
    # charts
    mats = list(dict.fromkeys(p["mat"] for p in M.patches)); info = {}
    for mat in mats:
        ch = {}
        for i, p in enumerate(M.patches):
            if p["mat"] != mat: continue
            c = p.get("chart"); c = {"Cgrip": "A", "Cfore": "B"}.get(c, c); ch.setdefault(("st", c, p["side"]) if c else i, []).append(i)
        ts = texsize.get(mat, 2048)
        if mat.startswith("lens"):      # discs fill the unit square
            for i, p in enumerate(M.patches):
                if p["mat"] == mat: c = p["P"][:, 1:]; m = (c.max(0) + c.min(0)) / 2; r = (c.max(0) - c.min(0)).max() / 2; p["uv"] = np.stack([.5 - (c[:, 0] - m[0]) / r * .5, .5 + (c[:, 1] - m[1]) / r * .5], 1)
            continue
        L = []
        for k, ids in ch.items():
            uv = np.concatenate([M.patches[i]["UV"] for i in ids]); lo, hi = uv.min(0), uv.max(0); L.append([k, ids, lo, hi - lo, M.patches[ids[0]]["dens"]])
        print(mat, 'biggest charts', [(M.patches[c[1][0]]['part'], np.round(c[3]).astype(int).tolist()) for c in sorted(L, key=lambda c: -c[3].prod() * c[4] ** 2)[:12]])
        lo_s, hi_s = .5, 200.
        def pack(sc):
            pad = 5; rect = []
            for k, ids, lo, sz, dn in L:
                w, h = sz * sc * dn; rot = h > w and not (isinstance(k, tuple)); 
                if rot: w, h = h, w
                rect.append((int(np.ceil(w)) + 2 * pad, int(np.ceil(h)) + 2 * pad, rot))
            sky = np.zeros(ts, int); pos = [None] * len(L)      # skyline bottom-left
            for j in sorted(range(len(L)), key=lambda j: (-rect[j][1], -rect[j][0])):
                w, h, _ = rect[j]
                if w > ts: return None
                step = 8; xs = np.arange(0, ts - w + 1, step); mx = np.lib.stride_tricks.sliding_window_view(sky, w)[::step].max(1); q = int(np.argmin(mx))
                if mx[q] + h > ts: return None
                pos[j] = (xs[q], mx[q]); sky[xs[q]:xs[q] + w] = mx[q] + h
            return pos, rect
        for _ in range(26):
            m = (lo_s * hi_s) ** .5; r = pack(m); lo_s, hi_s = (m, hi_s) if r else (lo_s, m)
        pos, rect = pack(lo_s)
        for (k, ids, lo, sz, dn), (x, y), (w, h, rot) in zip(L, pos, rect):
            for i in ids:
                q = (M.patches[i]["UV"] - lo) * lo_s * dn
                if rot: q = np.stack([q[:, 1], sz[0] * lo_s * dn - q[:, 0]], 1)
                M.patches[i]["uv"] = (q + [x + 5, y + 5]) / ts * [1, 1]
        info[mat] = dict(px_per_mm=round(lo_s, 2), charts=len(L), tex=ts); print(mat, info[mat], flush=True)
    # winding: uv must not matter, positions decide. gather
    P, T, UV, N, MT, BN, PT, TG, src = [], [], [], [], [], [], [], [], 0
    parts = list(dict.fromkeys(p["part"] for p in M.patches)); bones = M.bones
    for p in M.patches:
        a, t, uv, n, sr = dmesh.split_by_corner(p["P"], p["T"], p["uv"][p["T"]], p["CN"]); P.append(a); T.append(t + src); UV.append(uv); N.append(n); src += len(a); k = len(t)
        MT.append(np.full(k, mats.index(p["mat"]))); PT.append(np.full(k, parts.index(p["part"]))); TG.append(np.full(k, p["tag"])); BN.append(np.full(len(a), bones.index(p["bone"])))
    P, T, UV, N, MT, PT, TG, BN = map(np.concatenate, (P, T, UV, N, MT, PT, TG, BN)); fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    bad = (fn * N[T].sum(1)).sum(1) < 0; print("triangles against their normal:", int(bad.sum()), {parts[k]: int((PT[bad] == k).sum()) for k in np.unique(PT[bad])})
    return dict(P=(P - origin).astype(np.float32) / 1000., T=T, UV=UV, N=N, MAT=MT, PART=PT, TAG=TG, BONE=BN, parts=parts, mats=mats, info=info)


NAMES = {"wood": "M_Rifle_Wood", "metal": "M_Rifle_Metal", "scope": "M_Rifle_Scope", "lens_eye": "M_Rifle_LensEye", "lens_front": "M_Rifle_LensFront", "brass": "M_Rifle_Brass"}


def main():
    t0 = time.time(); S = st.Stock(); M = Model(); M.bones = ["rifle", "shroud", "bolt", "firing_pin", "trigger", "follower", "safety", "floorplate"]
    st.build(M, S); print("stock", time.time() - t0, flush=True); st.pad_and_cap(M, S)
    M.rim = lambda x: float(st.top_edge(np.array([x]))[0][0])
    mt.barrel(M); mt.receiver(M); mt.handle(M); mt.bottom(M, S.zb)
    z = lambda x: float(np.interp(x, S.a, S.zt)); mt.safety(M, z); mt.mounts(M); mt.scope(M)
    m = finish(M, dict(wood=4096, metal=4096, scope=4096), ORIGIN); out = os.path.join(ROOT, "Source_Assets", "rifle"); os.makedirs(out, exist_ok=True)
    o = lambda p: [round(float(v) / 1000, 6) for v in (np.asarray(p, float) - ORIGIN)]
    pos = dict(rifle=ORIGIN, shroud=(0, 0, 0), bolt=(0, 0, 0), firing_pin=M.cock * [1, 0, 0], trigger=M.trigger, follower=M.follower, safety=M.safety, floorplate=M.floor_hinge, muzzle=(mt.MUZZLE, 0, 0), ejection=(125, -14, 8), chamber=(mt.FACE - 3.2, 0, 0),
               mag_top=(mt.MAG[0] + .8, 0, -13.6 + 6.1 - 2), eye=(M.lens_eye[0] - 90, 0, mt.SC_Z), objective=M.lens_front, grip_r=(-88, 0, -62), support_l=(285, 0, S.zb(285.)), knob=M.knob)
    parent = dict(bolt="shroud", firing_pin="shroud", knob="bolt"); names = list(pos); par = [-1] + [names.index(parent.get(n, "rifle")) for n in names[1:]]
    order = names; bones = [dict(name=n, parent=p, pos=o(pos[n]), quat=[1, 0, 0, 0]) for n, p in zip(order, par)]
    remap = np.array([names.index(b) for b in M.bones]); BI = remap[m["BONE"]][:, None]; BW = np.ones_like(BI, float)
    dmesh.save(out + "/rifle.dmesh", m["P"], m["T"], N=m["N"], UV0=m["UV"], MAT=m["MAT"], materials=[NAMES[k] for k in m["mats"]], bones=bones, BI=BI, BW=BW, meta=dict(uv=m["info"]))
    np.savez(os.path.join(ROOT, "Work", "rifle", "build.npz"), **{k: v for k, v in m.items() if k not in ("info",)}); u, c = np.unique(m["PART"], return_counts=True)
    print("tris", len(m["T"]), "verts", len(m["P"]), {m["parts"][k]: int(n) for k, n in zip(u, c)}); print("size mm", np.round(np.ptp(m["P"], axis=0) * 1000, 1))
    for name, C in zip(("cartridge", "case", "bullet"), mt.cartridge_parts()):
        C.bones = ["root"]; q = finish(C, dict(brass=2048), np.zeros(3)); np.savez(os.path.join(ROOT, "Work", "rifle", f"build_{name}.npz"), **{k: v for k, v in q.items() if k != "info"})
        dmesh.save(f"{out}/{name}.dmesh", q["P"], q["T"], N=q["N"], UV0=q["UV"], MAT=q["MAT"], materials=["M_Rifle_Brass"]); print(name, len(q["T"]))
    rig = dict(units="metres, file space of rifle.dmesh (X muzzle, Y left, Z up), degrees", origin_in_bore_mm=ORIGIN.tolist(), bones={n: dict(parent=names[p] if p >= 0 else None, pos=o(pos[n])) for n, p in zip(order, par)},
        bolt=dict(axis=[1, 0, 0], turn_deg=mt.TURN, travel_m=mt.TRAVEL / 1000, order="turn `bolt` about +X by turn_deg, then move `shroud` by -travel_m along X"), firing_pin=dict(fall_m=.007, note="0 = cocked (rest pose), +X 7 mm = fired"),
        trigger=dict(axis=[0, 1, 0], pull_deg=6.5, first_stage_deg=2.5, finger_point=o(M.trigger_mid)), follower=dict(axis=[0, 0, -1], per_round_m=.0098, rounds=3), safety=dict(axis=[1, 0, 0], travel_m=-.0045, note="rest = fire (forward), back = safe"),
        floorplate=dict(axis=[0, 1, 0], open_deg=95), scope=dict(axis_z=o((0, 0, mt.SC_Z))[2], eye_lens=o(M.lens_eye), eye_lens_radius=M.lens_r[0] / 1000, front_lens=o(M.lens_front), front_lens_radius=M.lens_r[1] / 1000, eye_relief_m=.090, exit_pupil_m=.009, tube_radius=mt.TUBE / 1000),
        knob_radius=.0116, cartridge=dict(origin="centre of the case head, +X to the tip", length_m=.0848, case_m=.0633, bullet_radius=.00391), muzzle=o((mt.MUZZLE, 0, 0)), stock_top=[o((float(x), 0, z(x))) for x in range(-340, -80, 20)])
    json.dump(rig, open(out + "/rifle_rig.json", "w"), indent=1); print("done", round(time.time() - t0, 1))


main()
