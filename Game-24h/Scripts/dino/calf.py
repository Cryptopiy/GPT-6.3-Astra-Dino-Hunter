"""Young one of a species: same skin and textures, other proportions (bigger head and eyes, short snout and horns, small frill, longer legs).

    python Scripts/dino/calf.py triceratops     -> Source_Assets/dinos/<sp>/calf/{body.dmesh,rig.json} (stand-ins: Work/body/calf/<sp>), Content/Data/dinos/<sp>_calf_{hit.bin,organs.json,rig.json}

Size stays that of the adult model; the game scales the actor. Proportions: "calf_bones" and "calf_shape" in Content/Data/dinos/<sp>.json.
"""
import json, sys, shutil
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools")); sys.path.insert(0, str(ROOT / "Scripts/dino"))
import dmesh, body_data

SHAPE = dict(horn_length=.30, horn_width=.62, snout=.80, leg=1.08, frill=.80, hands=1.05)


def bone_scale(bones, table):
    s = []
    for b in bones:
        v = next((x for k, x in table.items() if (b["name"].startswith(k[:-1]) if k.endswith("*") else b["name"] == k)), None)
        s.append(v if v is not None else (s[b["parent"]] if b["parent"] >= 0 else 1.0))
    return np.array(s)


def make(sp):
    d, real = body_data.source(sp); m = dmesh.load(str(d / "body.dmesh")); rig = json.load(open(d / "rig.json")); spec = json.load(open(ROOT / f"Content/Data/dinos/{sp}.json"))
    S = dict(SHAPE); S.update(spec.get("calf_shape", {})); table = dict(spec.get("calf_bones", {}))
    for n in ("thigh_*", "shin_*", "foot_*"): table.setdefault(n, S["leg"])
    for n in ("upperarm_*", "lowerarm_*", "hand_*"): table.setdefault(n, S["leg"] if spec["quadruped"] else S["hands"])
    for n in ("shoulder_*",): table.setdefault(n, 1.0)
    bones = m["bones"]; names = [b["name"] for b in bones]; B = np.array([b["pos"] for b in bones], float); s = bone_scale(bones, table)
    P = m["P"].astype(float)
    W = np.zeros((len(P), len(bones))); np.add.at(W, (np.arange(len(P))[:, None], m["BI"].astype(int)), m["BW"])
    head = names.index("head"); kids = {head}; [kids.add(i) for i, b in enumerate(bones) if b["parent"] in kids]; hw = W[:, sorted(kids)].sum(1)
    mk = {k: np.array(v, float) for k, v in rig["markers"].items()}; eye = (B[names.index("eye_l")] + B[names.index("eye_r")]) / 2; hj = B[head]
    # --- horns shrink towards their base: a smooth field round the cones given as "keratin" in the species file (works on welded and on separate horns)
    u, inv = np.unique(np.round(P, 5), axis=0, return_inverse=True); U = u.copy(); H = np.zeros(len(u)); np.maximum.at(H, inv, hw)
    for K in spec.get("keratin", []):
        if not K.get("shrink"): continue
        base, tip = np.array(K["from"], float), np.array(K["to"], float); ax = tip - base; L = np.linalg.norm(ax); ax /= L; q = u - base; t = q @ ax / L; perp = q - (t * L)[:, None] * ax; r = np.linalg.norm(perp, axis=1)
        R = K["r0"] + (K["r1"] - K["r0"]) * np.clip(t, 0, 1); x = np.clip((r / R - 1.2) / .5, 0, 1); w = (1 - x * x * (3 - 2 * x)) * (t > 0) * (t < 1.15) * H; tp = np.maximum(t, 0)
        f = S["horn_length"] * tp + (1 - S["horn_length"]) * .10 * (1 - np.exp(-tp / .10)); g = 1 - np.exp(-tp / .12)
        U += w[:, None] * (ax * ((f - tp) * L)[:, None] - perp * ((1 - S["horn_width"]) * g)[:, None])
        for k in mk:
            if np.linalg.norm(mk[k] - tip) < .25 * L: mk[k] = base + ax * L * (S["horn_length"] + (1 - S["horn_length"]) * .1)
    # --- snout shorter in front of the eyes, frill smaller behind the head joint
    def face(Q, w):
        Q = Q.copy(); f = np.clip((Q[:, 0] - eye[0]) / .001, 0, 1) * w; Q[:, 0] -= f * (Q[:, 0] - eye[0]) * (1 - S["snout"])
        if "crest_tip" in mk:
            # The juvenile has a shorter, shallower tube rather than a
            # miniature adult crest. Anchor it to the brow, keep the nape.
            height = np.maximum(mk["crest_top"][2] - eye[2], 1.e-4)
            t = np.clip((Q[:, 2] - eye[2]) / height * 2.45 - .21, 0., 1.)
            behind = np.maximum(0., eye[0] - Q[:, 0])
            mask = t*t*(3.-2.*t)*w
            Q[:, 0] += behind * (1.-S.get("crest", .54)) * mask
            Q[:, 2] -= np.maximum(0.,Q[:, 2] - eye[2]) * .23 * mask
            Q[:, 1] *= 1.-.1*mask
        if "frill_top" in mk:
            b = np.array([hj[0] + .25 * (eye[0] - hj[0]), 0, hj[2] + .1]); v = Q - b; r = np.linalg.norm(v[:, [0, 2]], axis=1); back = np.clip((b[0] - Q[:, 0]) / .25, 0, 1) * np.clip((r - .35) / .5, 0, 1) * w
            Q -= (v * (1 - S["frill"])) * back[:, None]
        return Q
    U = face(U, H)
    crest = []
    supplied = d/"organs.json"
    if "crest_tip" in mk and supplied.exists():
        for o in json.loads(supplied.read_text(encoding="utf-8"))["organs"]:
            if o["name"].startswith("skull_crest_") and o["bone"] == "head":
                line = face(np.array([o["a"],o["b"]],float),np.ones(2))
                crest.append((o,line))
    for k in mk:
        if rig["marker_bones"].get(k) in ("head", "jaw"): mk[k] = face(mk[k][None], np.ones(1))[0]
    P1 = U[inv]
    # --- bones: absolute scale of every part about its joint, chain put together again
    B1 = np.zeros_like(B)
    B0 = B.copy(); jw = [i for i in kids if i != head]; B0[jw] = face(B[jw], np.ones(len(jw)))
    for i, b in enumerate(bones):
        p = b["parent"]; B1[i] = B0[i] if p < 0 else B1[p] + (B0[i] - B0[p]) * s[p]
    P2 = np.zeros_like(P1)
    for i in range(len(bones)):
        w = W[:, i]; k = w > 0; P2[k] += w[k, None] * (B1[i] + (P1[k] - B0[i]) * s[i])
    drop = P2[:, 2].min(); P2[:, 2] -= drop; B1[1:, 2] -= drop
    u2, inv2 = np.unique(np.round(P, 5), axis=0, return_inverse=True); Pw = np.zeros_like(u2); Pw[inv2] = P2; T2 = inv2[m["T"].astype(int)]
    # turn the old normals by the change of the smooth normals, so hard edges stay hard
    n0, n1 = dmesh.smooth_normals(u2, T2)[inv2], dmesh.smooth_normals(Pw, T2)[inv2]; N = m["N"] + (n1 - n0); N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    nb = [dict(b, pos=[float(x) for x in B1[i]]) for i, b in enumerate(bones)]; idx = {n: i for i, n in enumerate(names)}
    out = d / "calf" if real else ROOT / "Work/body/calf" / sp; out.mkdir(parents=True, exist_ok=True)
    dmesh.save(str(out / "body.dmesh"), P2, m["T"], N=N, UV0=m.get("UV0"), UV1=m.get("UV1"), UV2=m.get("UV2"), COL=m.get("COL"), MAT=m["MAT"], materials=m["materials"], bones=nb, BI=m["BI"], BW=m["BW"], meta={"calf_of": sp})
    r = dict(rig); r["bones"] = nb; r["markers"] = {}
    for k, v in mk.items():
        b = idx.get(rig["marker_bones"].get(k, "head"), head); q = B1[b] + (v - B0[b]) * s[b]; r["markers"][k] = [round(float(x), 4) for x in q]
    json.dump(r, open(out / "rig.json", "w"), indent=1); shutil.copyfile(out / "rig.json", ROOT / f"Content/Data/dinos/{sp}_calf_rig.json")
    # Reuse the silhouette deformation and the *same* head bind transform
    # for the walls of the juvenile nasal passages. Size is applied in UE.
    extra = []
    for o,line in crest:
        q = B1[head] + (line-B0[head])*s[head]
        extra.append(dict(name=o["name"],bone="head",organ="Bone",shape="capsule",
                          a=q[0].round(5).tolist(), b=q[1].round(5).tolist(),
                          r=round(float(o["r"]*s[head]*.86),5)))
    body_data.write(sp, out, "_calf", extra_organs=extra)
    print(f"calf of {sp}: head {np.linalg.norm(np.array(r['markers']['snout']) - B1[head]):.2f} m, adult {np.linalg.norm(np.array(rig['markers']['snout']) - B[head]):.2f}, length {np.ptp(P2[:, 0]):.2f} / {np.ptp(P[:, 0]):.2f}, hip {B1[1][2]:.2f} / {B[1][2]:.2f}")


if __name__ == "__main__":
    for x in sys.argv[1:] or ["triceratops"]: make(x)
