"""Everything that happens outside the editor before an animal is imported:  python Scripts/dino/prepare.py triceratops [...]
Reads Source_Assets/dinos/<sp> (or the stand-in), writes Content/Data/dinos/<sp>_*.{bin,json} and Work/body/prepared/<sp>.json for Scripts/ue/dino_import.py"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parents[2]
for x in ("Tools", "Scripts/dino"): sys.path.insert(0, str(ROOT / x))
import dmesh, body_data, calf as calf_mod, physics_data
CALVES = {"triceratops", "parasaurolophus", "gallimimus", "pachycephalosaurus"}
ue = lambda p: [round(float(p[0]) * 100, 3), round(-float(p[1]) * 100, 3), round(float(p[2]) * 100, 3)]


def look(folder):
    rig = json.load(open(folder / "rig.json")); m = dmesh.load(str(folder / "body.dmesh")); B = {b["name"]: np.array(b["pos"], float) for b in rig["bones"]}; r = {}
    e = [i for i, n in enumerate(m["materials"]) if "eye" in n.lower()]; c = B["eye_l"]; rad = .05 * (rig["mass_kg"] / 7500) ** .2; ax = np.array([.25, .96, .05])
    if e:
        v = np.unique(m["T"][np.isin(m["MAT"], e)]); q = m["P"][v]; q = q[q[:, 1] > 0]
        if len(q) > 20:
            A = np.c_[2 * q, np.ones(len(q))]; s, *_ = np.linalg.lstsq(A, (q ** 2).sum(1), rcond=None); c = s[:3]; rad = float(np.sqrt(max(1e-9, s[3] + c @ c)))   # the ball
    lid = rig.get("lids", {}).get("lid_l", {})
    if "eye_axis" in lid: ax = np.array(lid["eye_axis"], float)
    ax /= np.linalg.norm(ax); r["eye"] = dict(center=ue(c), axis=[round(float(x), 4) for x in (ax[0], -ax[1], ax[2])], radius=round(rad * 100, 3))
    n = rig["markers"].get("nostril"); k = (rig["mass_kg"] / 7500) ** (1 / 3)
    r["nostril"] = [round(n[0] * 100, 2), round(abs(n[1]) * 100, 2), round(n[2] * 100, 2), round(max(1.2, 11 * k), 2)] if n else [0, 0, 0, 0]
    pj = folder / "physics.json"; ok = False
    if pj.exists() and "joints" in (J := json.load(open(pj))):          # Scripts/dinokit/anatomy.py -> format of CreatePhysicsAsset
        names = [b["bone"] for b in J["bodies"]]; near = lambda *a: [list(x) for x in a if x[0] in names and x[1] in names]
        out = dict(units="m", self_collision=True, bodies=[dict(bone=b["bone"], type="capsule", space="model", **{"from": b["a"], "to": b["b"]}, radius=b["r"], mass=b["mass"], linear_damping=.15, angular_damping=1.2) for b in J["bodies"]],
                   constraints=[dict(child=j["bone"], parent=j["parent"], swing1=j["swing_z"], swing2=j["swing_y"], twist=j["twist"], soft=True, stiffness=60, damping=12) for j in J["joints"]],
                   no_collision=near(("thigh_l", "spine_01"), ("thigh_r", "spine_01"), ("thigh_l", "spine_02"), ("thigh_r", "spine_02"), ("thigh_l", "tail_01"), ("thigh_r", "tail_01"), ("thigh_l", "thigh_r"), ("upperarm_l", "spine_03"), ("upperarm_r", "spine_03"), ("upperarm_l", "neck_01"), ("upperarm_r", "neck_01"), ("upperarm_l", "upperarm_r"), ("head", "neck_01"), ("head", "neck_02"), ("spine_01", "spine_03"), ("spine_02", "spine_04"), ("hips", "spine_02")))
        pj = ROOT / f"Work/body/prepared/physics_{folder.name}.json"; json.dump(out, open(pj, "w"), indent=1)
    if pj.exists():
        try: ok = "bodies" in json.load(open(pj))
        except Exception: pass
    r["physics"] = str(pj if ok else physics_data.make(folder)); return r


def keratin_mask(m, slot, spec, out, n=1024):
    """where horn and beak are inside a slot of skin: the cones of the species file, painted into the uv space"""
    t = m["T"][m["MAT"] == m["materials"].index(slot)].astype(int); P = m["P"].astype(float); w = np.zeros(len(P))
    for K in spec.get("keratin", []):
        b, e = np.array(K["from"], float), np.array(K["to"], float); L = np.linalg.norm(e - b); a = (e - b) / L; q = P - b; s = q @ a / L; r = np.linalg.norm(q - (s * L)[:, None] * a, axis=1); R = K["r0"] + (K["r1"] - K["r0"]) * np.clip(s, 0, 1)
        w = np.maximum(w, np.clip((1.12 - r / R) / .10, 0, 1) * np.clip((s + .02) / .03, 0, 1) * (s < 1.2))
    if w[np.unique(t)].max() < .5: return None
    import cv2
    im = np.zeros((n, n), np.float32); uv = m["UV0"].copy(); uv[:, 1] = 1 - uv[:, 1]; uv = uv * n - .5
    for f in t[w[t].max(1) > .01]:                                      # few triangles, small ones: a flat value each is enough at this size
        cv2.fillConvexPoly(im, np.round(uv[f] * 16).astype(np.int32), float(w[f].mean()), shift=4)
    cv2.imwrite(str(out), (np.dstack([cv2.GaussianBlur(im, (0, 0), 1.0)] * 3) * 255).astype(np.uint8)); return str(out)


def prepare(sp):
    d, real = body_data.source(sp); body_data.write(sp); J = dict(species=sp, source=str(d), sculpted=real, slots={}); J.update(look(d)); m = dmesh.load(str(d / "body.dmesh"))
    spec = json.load(open(ROOT / f"Content/Data/dinos/{sp}.json")); (ROOT / "Work/body/prepared").mkdir(parents=True, exist_ok=True); Name = {"trex": "TRex"}.get(sp, sp.capitalize())
    for s in m["materials"]:
        t = {k: str(d / f"T_{Name}_{s}_{k}.png") for k in ("C", "N", "ORM", "H") if (d / f"T_{Name}_{s}_{k}.png").exists()}; mean = [.10, .082, .062]
        if "C" in t: a = np.asarray(Image.open(t["C"]).convert("RGB").resize((512, 512), Image.BOX)) / 255.; a = a[a.sum(-1) > .06]; mean = [round(float(x), 4) for x in np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4).mean(0)]
        J["slots"][s] = dict(textures=t, mean=mean); k = keratin_mask(m, s, spec, ROOT / f"Work/body/prepared/T_{Name}_{s}_M.png") if body_data.slot_kind(s) == 0 else None
        if k: J["slots"][s]["keratin"] = k
    for k in ("skin_params", "horn_params", "eye_params"):
        if k in spec: J[k] = spec[k]
    if sp in CALVES: calf_mod.make(sp); cd = d / "calf" if real else ROOT / "Work/body/calf" / sp; J["calf"] = dict(source=str(cd), **look(cd))
    o = ROOT / "Work/body/prepared"; o.mkdir(parents=True, exist_ok=True); json.dump(J, open(o / f"{sp}.json", "w"), indent=1); print("prepared", sp, {k: list(v["textures"]) for k, v in J["slots"].items()})


if __name__ == "__main__":
    for x in sys.argv[1:] or body_data.SPECIES: prepare(x)
