"""Body data of a species for the wound model (Docs/DINO_BODY.md).

    python Scripts/dino/body_data.py [species ...]        default: all that have a rig

Input  Source_Assets/dinos/<sp>/{rig.json, body.dmesh, organs.json (optional)}; falls back to Work/anim/standin/<sp>/
Output Content/Data/dinos/<sp>_hit.bin      decimated skinned skin for exact bullet hits
       Content/Data/dinos/<sp>_organs.json  organs in file space, metres (made here when the sculptor gave none)
"""
import json, struct, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
import dmesh

SPECIES = ["triceratops", "parasaurolophus", "trex", "deinonychus", "pachycephalosaurus", "ankylosaurus", "gallimimus"]
QUAD = {"triceratops", "ankylosaurus", "parasaurolophus"}
TARGET_TRIS = 60000
SLOT_KIND = [("tooth", 1), ("horn", 1), ("claw", 1), ("beak", 1), ("nail", 1), ("eye", 2), ("mouth", 3), ("tongue", 3), ("feather", 4), ("osteoderm", 5), ("armour", 5), ("armor", 5), ("club", 1)]


def source(sp):
    a, b = ROOT / "Source_Assets/dinos" / sp, ROOT / "Work/anim/standin" / sp
    d = a if (a / "rig.json").exists() and (a / "body.dmesh").exists() else b
    return d, d is a


def slot_kind(name):
    n = name.lower()
    for k, v in SLOT_KIND:
        if k in n: return v
    return 0


def decimate(P, T, target):
    if len(T) <= target: return P, T
    import fast_simplification
    P2, T2 = fast_simplification.simplify(P.astype(np.float32), T.astype(np.int32), target_reduction=1 - target / len(T), agg=4)
    return np.asarray(P2), np.asarray(T2)


def hit_mesh(m):
    """weld by position, decimate every kind of slot by itself, take the weights of the nearest original vertices"""
    from scipy.spatial import cKDTree
    P, T = m["P"].astype(np.float64), m["T"].astype(np.int64)
    kinds = np.array([slot_kind(x) for x in m["materials"]])[m["MAT"]]
    keep = kinds != 4  # feathers do not stop a bullet: the skin below is what counts
    if (kinds == 0).sum() == 0: keep[:] = True
    BI, BW = m["BI"].astype(np.int64), m["BW"].astype(np.float64)
    o = np.argsort(-BW, 1)[:, :4]
    BI4, BW4 = np.take_along_axis(BI, o, 1), np.take_along_axis(BW, o, 1)
    if BI4.shape[1] < 4:
        z = np.zeros((len(BI4), 4 - BI4.shape[1])); BI4 = np.hstack([BI4, z.astype(int)]); BW4 = np.hstack([BW4, z])
    BW4 /= np.maximum(BW4.sum(1, keepdims=True), 1e-9)
    outP, outT, outK, base = [], [], [], 0
    total = keep.sum()
    for k in np.unique(kinds[keep]):
        t = T[keep & (kinds == k)]
        u, inv = np.unique(np.round(P[t.reshape(-1)], 5), axis=0, return_inverse=True)
        t2 = inv.reshape(-1, 3)
        t2 = t2[(t2[:, 0] != t2[:, 1]) & (t2[:, 1] != t2[:, 2]) & (t2[:, 0] != t2[:, 2])]
        p2, t2 = decimate(u, t2, max(200, int(TARGET_TRIS * len(t) / total)))
        outP.append(p2); outT.append(t2 + base); outK.append(np.full(len(t2), k, np.uint8)); base += len(p2)
    HP, HT, HK = np.concatenate(outP), np.concatenate(outT), np.concatenate(outK)
    used = np.unique(T[keep]); tree = cKDTree(P[used]); d, i = tree.query(HP, k=3)
    w = 1 / np.maximum(d, 1e-5); w /= w.sum(1, keepdims=True)
    if "armour_bits" in m.get("meta",{}):
        import base64,zlib
        meta=m["meta"]
        bits=np.unpackbits(np.frombuffer(zlib.decompress(base64.b64decode(meta["armour_bits"])),np.uint8))
        assert meta["armour_count"]==len(P) and len(P)<=len(bits)<len(P)+8
        protected=(w*bits[used[i]]).sum(axis=1)
        # Vote at the centre and the vertices of each new face. Preserve
        # flesh at the seams and inside the neck without cutting the mesh.
        c=HP[HT].mean(axis=1)
        nearest=tree.query(c,k=3)[1]
        vote=protected[HT].mean(axis=1)*.52+bits[used[nearest]].mean(axis=1)*.48
        HK[(HK==0)&(vote>=.49)]=5
        print("  labelled osteoderms",int((HK==5).sum()),"of",len(HK),"faces")
    W = np.zeros((len(HP), len(m["bones"])))
    for c in range(3):
        for b in range(4):
            np.add.at(W, (np.arange(len(HP)), BI4[used[i[:, c]], b]), w[:, c] * BW4[used[i[:, c]], b])
    o = np.argsort(-W, 1)[:, :4]; w4 = np.take_along_axis(W, o, 1); w4 /= w4.sum(1, keepdims=True)
    # deviation of the decimated skin from the real one, both ways would need a proximity query; one way is enough here
    err = cKDTree(np.concatenate([HP, HP[HT].mean(1)] + [(HP[HT] * np.array(c)[None, :, None]).sum(1) for c in ((.6, .2, .2), (.2, .6, .2), (.2, .2, .6), (.5, .5, 0), (0, .5, .5), (.5, 0, .5))])).query(P[used[::7]])[0]
    return HP, HT, HK, o, w4, float(np.percentile(err, 99))


def section(P, x, half):
    """half width, bottom, top of the trunk skin round station x"""
    q = P[np.abs(P[:, 0] - x) < half]
    if len(q) < 8: return None
    return np.percentile(np.abs(q[:, 1]), 99), np.percentile(q[:, 2], .5), np.percentile(q[:, 2], 99.5)


def make_organs(sp, rig, m):
    B = {b["name"]: np.array(b["pos"], float) for b in rig["bones"]}
    M = float(rig["mass_kg"]); k = (M / 7500) ** (1 / 3)
    names = [b["name"] for b in m["bones"]]
    dom = np.array(names)[np.take_along_axis(m["BI"], m["BW"].argmax(1)[:, None], 1)[:, 0]]
    trunk = np.isin(dom, ["hips", "belly"] + [f"spine_{i:02d}" for i in range(1, 5)])
    P = m["P"][trunk]
    hx, sx = B["hips"][0], B["spine_04"][0]; L = sx - hx                       # hip to shoulder
    arm_x = B["upperarm_l"][0]
    out = []
    spine = ["hips"] + [f"spine_{i:02d}" for i in range(1, 5)]
    def bone_at(x): return min(spine, key=lambda n: abs((B[n][0]) - x))
    def sec(x):
        s = section(P, x, .06 * L)
        for g in (.12, .25, .5):
            if s is None: s = section(P, x, g * L)
        return s
    def ell(name, organ, x, y, z, axes, bone=None, rot=None):
        o = {"name": name, "organ": organ, "bone": bone or bone_at(x), "shape": "ellipsoid", "center": [round(float(v), 4) for v in (x, y, z)], "axes": [round(float(v), 4) for v in axes]}
        if rot is not None: o["rot"] = [round(float(v), 5) for v in rot]
        out.append(o)
    def cap(name, organ, bone, a, b, r): out.append({"name": name, "organ": organ, "bone": bone, "shape": "capsule", "a": [round(float(v), 4) for v in a], "b": [round(float(v), 4) for v in b], "r": round(float(r), 4)})
    def vol_axes(mass, ratio):  # ellipsoid of a given mass with these proportions
        r = (mass / 1050 * 3 / (4 * np.pi) / np.prod(ratio)) ** (1 / 3); return [r * q for q in ratio]
    # --- chest
    xh = arm_x - .10 * L if sp in QUAD else arm_x - .12 * L
    w, zb, zt = sec(xh); h = zt - zb
    zs = np.interp(xh, [B[n][0] for n in spine], [B[n][2] for n in spine])      # height of the vertebral column there
    ha = vol_axes(.0060 * M, (1.15, .85, 1.1))
    zh = zb + .30 * h
    ell("heart", "Heart", xh, .06 * w, zh, ha)
    xl = xh - .16 * L; wl, zbl, ztl = sec(xl); zsl = np.interp(xl, [B[n][0] for n in spine], [B[n][2] for n in spine])
    lz0, lz1 = zbl + .30 * (ztl - zbl), min(zsl - .02 * h, ztl - .14 * (ztl - zbl))
    for s, n in ((1, "l"), (-1, "r")):
        ell(f"lung_{n}", "Lung", xl, s * .42 * wl, (lz0 + lz1) / 2, (.30 * L, .33 * wl, (lz1 - lz0) / 2))
    xv = xh - .47 * L; wv, zbv, ztv = sec(xv)
    ell("liver", "Liver", xv, -.10 * wv, zbv + .36 * (ztv - zbv), vol_axes(.016 * M, (.75, 1.5, 1.0)))
    xg = hx + .22 * L; wg, zbg, ztg = sec(xg)
    ell("gut", "Gut", xg, 0, zbg + .40 * (ztg - zbg), (.40 * L, .72 * wg, .32 * (ztg - zbg)))
    # --- vertebral column: bony tube with the cord inside
    rv = .075 * k * (1.05 if sp in QUAD else 1.); neck = sorted(n for n in B if n.startswith("neck_")); tail = sorted(n for n in B if n.startswith("tail_"))
    chain = spine + neck + ["head"]
    for a, b in zip(chain[:-1], chain[1:]):
        r = rv if a in spine else rv * .85
        cap("vertebrae_" + a, "Bone", a, B[a], B[b], r); cap("cord_" + a, "Spine", a, B[a], B[b], r * .42)
    for i, (a, b) in enumerate(zip(["hips"] + tail[:-1], tail)):
        r = rv * (1 - .085 * i); cap("tail_" + b, "Bone", a if a != "hips" else "hips", B[a], B[b], r)
    # --- arteries
    cap("aorta_front", "Artery", bone_at(xh), (xh, 0, zh + ha[2]), (xh - .1 * L, 0, zs - rv * 1.6), .028 * k)
    p0 = np.array((xh - .1 * L, 0, zs - rv * 1.6))
    for a, b in zip(spine[:-1][::-1], spine[1:][::-1]):
        q0, q1 = B[b] - [0, 0, rv * 1.6], B[a] - [0, 0, rv * 1.6]
        if q0[0] <= p0[0] + .01: cap("aorta_" + a, "Artery", a, q0, q1, .024 * k)
    for s, n in ((1, "l"), (-1, "r")):
        pts = [np.array((xh, s * .03 * k, zh + ha[2]))] + [B[q] + [0, s * .06 * k, -.14 * k] for q in neck] + [B["head"] + [0, s * .07 * k, -.12 * k]]
        for i, q in enumerate(["spine_04"] + neck): cap(f"carotid_{n}_{i}", "Artery", q, pts[i], pts[i + 1], .016 * k)
        t0, t1 = B[f"thigh_{n}"], B[f"shin_{n}"]
        cap(f"femoral_{n}", "Artery", f"thigh_{n}", t0 + [0, -s * .10 * k, -.04 * k], t1 + [0, -s * .09 * k, 0], .017 * k)
    # --- limb bones
    cubic = k * (1.0 if sp in QUAD else 1.02)
    for n in "lr":
        for a, b, r in (("thigh", "shin", .088), ("shin", "foot", .066), ("foot", "toes", .062)):
            cap(f"{a}bone_{n}", "Leg", f"{a}_{n}", B[f"{a}_{n}"], B[f"{b}_{n}"], r * cubic)
        f = 1. if sp in QUAD else {"trex": .32, "gallimimus": .55}.get(sp, .5)
        for a, b, r in (("upperarm", "lowerarm", .080), ("lowerarm", "hand", .058), ("hand", "finger", .055)):
            cap(f"{a}bone_{n}", "Leg", f"{a}_{n}", B[f"{a}_{n}"], B[f"{b}_{n}"], r * cubic * f)
        # shoulder blade: thin plate from the shoulder joint up and back
        u = B[f"upperarm_{n}"]; top = np.array((u[0] - .16 * L, u[1] * .92, min(zs + .02 * h, u[2] + .42 * h))); d = top - u; ln = np.linalg.norm(d); d /= ln
        ax = np.array((d[0], 0, d[2])); ax /= np.linalg.norm(ax); ang = np.arctan2(ax[2], ax[0]); q = (np.cos(ang / 2), 0, -np.sin(ang / 2), 0)
        c = (u + top) / 2; ell(f"scapula_{n}", "Bone", c[0], c[1], c[2], (ln * .56, .022 * k * (1 if sp in QUAD else .7), .11 * h * .6), bone=f"shoulder_{n}", rot=q)
        s = 1 if n == "l" else -1
        ell(f"pelvis_{n}", "Bone", hx, s * .55 * abs(B[f"thigh_{n}"][1]), B["hips"][2] - .02 * k, (.20 * L, .030 * k, .10 * k + .06 * h))
    # --- ribs: a shell with gaps
    xr = xl - .05 * L; wr, zbr, ztr = sec(xr)
    out.append({"name": "ribs", "organ": "Bone", "bone": bone_at(xr), "shape": "ribs", "center": [round(float(v), 4) for v in (xr, 0, (zbr + ztr) / 2)],
                "axes": [round(float(v), 4) for v in (.46 * L, .86 * wr, .44 * (ztr - zbr))], "thickness": round(.022 * k, 4), "pitch": round(.125 * k, 4), "width": round(.052 * k, 4), "slant": .35})
    # --- head
    e = (B["eye_l"] + B["eye_r"]) / 2; hd = B["head"]; s = (M / 7500) ** .25; wid = abs(B["eye_l"][1])
    c = hd + (e - hd) * .55; c[2] = max(c[2], e[2] - .1 * wid) + .05 * wid
    ell("brain", "Brain", c[0], 0, c[2], (.105 * s, .055 * s, .06 * s), bone="head")
    cap("brainstem", "Brain", "head", c - [.09 * s, 0, .02 * s], hd, .028 * s)
    ell("skull", "Bone", e[0] - .1 * (e[0] - hd[0]), 0, e[2] - .05 * wid, (abs(e[0] - hd[0]) * .75 + .05 * s, wid * .8, wid * .85), bone="head")
    return {"species": sp, "space": "metres, bind pose, X forward, Y left, Z up", "mass_kg": M, "generated_by": "Scripts/dino/body_data.py", "organs": out}


def from_sculptor(o, own):
    """organs.json of Scripts/dinokit/anatomy.py -> our names and kinds; what it does not have (ribs, flat shoulder blades, pelvis plates) comes from the generated set"""
    out = []; bone = dict(humerus="upperarm", radius="lowerarm", femur="thigh", tibia="shin", metatarsus="foot", metacarpus="hand")
    for x in o["organs"]:
        n, y = x["name"], {k: v for k, v in x.items() if k not in ("kind", "centre", "name")}; b = n.split("_")[0]
        if "centre" in x: y["center"] = x["centre"]
        if n in ("heart",): k = "Heart"
        elif b == "lung":                                               # the sculptor ends them behind the shoulder; they reach between the shoulder blades
            k = "Lung"; ax = y["axes"][0]; y["axes"] = [round(ax * 1.3, 4)] + y["axes"][1:]; y["center"] = [round(y["center"][0] + .28 * ax, 4)] + y["center"][1:]
        elif n == "liver" or b == "kidney": k = "Liver"
        elif n in ("gut", "stomach"): k = "Gut"
        elif n == "brain": k = "Brain"
        elif b == "skull": n, k = ("skull" if n.endswith("front") else n), "Bone"
        elif b == "spine":                                              # vertebrae with the cord inside
            q = n[6:]; out.append({"name": "vertebrae_" + q, "organ": "Bone", **y}); n, k = "cord_" + q, "Spine"; y = dict(y, r=round(y["r"] * .42, 4))
        elif b == "tailbone": n, k = "tail_" + n[9:], "Bone"
        elif b.startswith("carotid") or b in ("aorta", "femoral", "brachial"): k = "Artery"
        elif b in bone: n, k = bone[b] + "bone_" + n[-1], "Leg"
        elif b == "jawbone" or n.startswith("jaw_angle_"): k = "Bone"
        elif b in ("scapula", "pelvis"): continue
        else: print("  unknown organ", n); continue
        out.append({"name": n, "organ": k, **y})
    have = {x["name"] for x in out}
    return dict(own, organs=out + [x for x in own["organs"] if x["name"].split("_")[0] in ("ribs", "scapula", "pelvis", "handbone", "brainstem") and x["name"] not in have], generated_by="Scripts/dinokit/anatomy.py, names by Scripts/dino/body_data.py")


def write(sp, folder=None, tag="", extra_organs=()):
    d, real = source(sp)
    if folder: d = Path(folder)
    if not (d / "rig.json").exists(): print("no rig for", sp); return
    rig = json.load(open(d / "rig.json")); m = dmesh.load(str(d / "body.dmesh"))
    P, T, K, BI, BW, err = hit_mesh(m)
    dst = ROOT / "Content/Data/dinos"; dst.mkdir(parents=True, exist_ok=True)
    # Unreal space: cm, Y right, winding turned
    Q = (P * [100, -100, 100]).astype("<f4"); T = T[:, ::-1].astype("<u4")
    with open(dst / f"{sp}{tag}_hit.bin", "wb") as f:
        f.write(b"DHIT0001"); f.write(struct.pack("<iiii", len(m["bones"]), len(Q), len(T), 0))
        for b in m["bones"]:
            n = b["name"].encode(); f.write(struct.pack("<ii", b["parent"], len(n)) + n); p = b["pos"]; f.write(struct.pack("<fff", p[0] * 100, -p[1] * 100, p[2] * 100))
        f.write(Q.tobytes()); f.write(T.tobytes()); f.write(K.tobytes()); f.write(BI.astype(np.uint8).tobytes()); f.write(np.round(BW * 65535).astype("<u2").tobytes())
    given = d / "organs.json"; org = None
    if given.exists():
        try:
            o = json.load(open(given))
            if o.get("organs") and "kind" in o["organs"][0]: o = from_sculptor(o, make_organs(sp, rig, m))
            org = o if isinstance(o.get("organs"), list) and {"organ", "bone", "shape"} <= set(o["organs"][0]) else None
        except Exception as e: print("  organs.json unreadable:", e)
        if org is None: print("  organs.json of the sculptor has another format, generating my own")
    if org is None: org = make_organs(sp, rig, m)
    if extra_organs:
        known={x["name"] for x in org["organs"]}
        org["organs"].extend(x for x in extra_organs if x["name"] not in known)
    org.setdefault("markers", {}); org["markers"] = rig.get("markers", {}); org["marker_bones"] = rig.get("marker_bones", {})
    json.dump(org, open(dst / f"{sp}{tag}_organs.json", "w"), indent=1)
    print(f"{sp+tag:20s} {'sculpted' if real else 'STAND-IN'}  skin {len(m['T'])} -> {len(T)} tris, 99% within {err*100:.2f} cm, {len(org['organs'])} organs")


if __name__ == "__main__":
    for s in sys.argv[1:] or SPECIES: write(s)
