"""Joins what the model generator knows about an animal with the hand-tuned numbers of its body.

    python Assets/dinos/common/make_data.py Triceratops

in:  Assets/build/dinos/<species>/<Species>[_<Variant>].json   (Docs/CREATURE_ASSETS.md)
     Assets/dinos/<species>/body.json                          (Docs/CREATURE_BODY.md; "variants": {"Juvenile": {...}} overrides)
out: DinoHunter/Content/DinoData/<Species>[_<Variant>].json
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
# organ name -> zone, seconds until the animal has bled out through it, breaks a carrying bone
ORGANS = [(r"brain", "Brain", 0, 0), (r"heart", "Heart", 8, 0), (r"lung", "Lungs", 24, 0), (r"spine|cord", "Spine", 0, 0), (r"carotid|jugular", "Neck", 30, 0),
          (r"femur|tibia|humerus|scapula|radius|forearm", "Leg", 600, 1), (r"liver", "Gut", 90, 0), (r"kidney", "Gut", 110, 0), (r"gut|stomach|intest", "Gut", 420, 0)]


def ref(o, k):
    v = o[k]
    return v["ref"] if isinstance(v, dict) else v


def to_component(bones, bone, p):
    b = bones[bone]
    x, y, z, w = b["quat"]
    v = p
    t = [2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])]
    r = [v[0] + w * t[0] + y * t[2] - z * t[1], v[1] + w * t[1] + z * t[0] - x * t[2], v[2] + w * t[2] + x * t[1] - y * t[0]]
    return [round(r[i] + b["pos"][i], 2) for i in range(3)]


def convert(src, body):
    g = json.loads(src.read_text()) if src.exists() else {}
    out = {}
    if g:
        bones = {b["name"]: b for b in g["bones"]}
        out["mass"] = g["mass_kg"]
        P = g["points"]
        if "muzzle" in P:
            out["muzzle"] = ref(P, "beak_tip" if "beak_tip" in P else "muzzle")
        if "horn_tip_r" in P:
            out["horn_tip"] = ref(P, "horn_tip_r")
        organs = []
        for o in g["organs"]:
            for pat, zone, sec, brk in ORGANS:
                if re.search(pat, o["name"]):
                    e = {"name": o["name"], "zone": zone, "bone": o["bone"], "r": o["r"]}
                    for k in "ab":
                        e[k] = ref(o, k) if isinstance(o[k], dict) else to_component(bones, o["bone"], o[k])
                    if sec:
                        e["bleed_sec"] = sec
                    if brk:
                        e["breaks"] = True
                    organs.append(e)
                    break
            else:
                print("organ without a rule:", o["name"])
        out["organs"] = organs
        armor, seen = [], set()
        for a in g.get("armour", []):
            if a["region"] in seen:
                continue
            seen.add(a["region"])
            zone = {"horn": "Horn", "beak": "Horn", "frill": "Armor", "head": "Head", "skin": "Flesh"}.get(a["region"], "Armor")
            armor.append({"slot": a["region"], "stop": a["stop"], "graze_deg": a["ricochet_deg"], "zone": zone})
        out["armor"] = armor
        f = {x["leg"]: x for x in g["feet"]}
        out["print_hind_cm"], out["print_front_cm"] = f["HL"]["sole_len"], f["FL"]["sole_len"]
    out.update(body)
    if g and g.get("length_factor", 1) != 1:
        # A variant mesh already has age-specific dimensions. Traits.Scale remains
        # relative to the adult for the herd, senses, audio and game cameras.
        factor = g["length_factor"]
        out["reference_scale"] = factor
        out["mass"] = g["mass_kg"]
        for key in ("belly_clear", "body_radius", "breath_cm"):
            if key in body:
                out[key] = round(body[key] * factor, 3)
        # At equal Froude number, length scales as L and velocity as sqrt(L).
        # Duty cycle, phase, bounce and sway are dimensionless.
        ratio = factor ** .5
        for key in ("walk_speed", "run_speed", "max_speed"):
            if key in body:
                out[key] = round(body[key] * ratio, 4)
        if "gaits" in body:
            units = {"stride": factor, "lift": factor, "speed": ratio}
            out["gaits"] = [dict(gait, **{k: round(gait[k] * m, 4)
                               for k, m in units.items() if k in gait})
                            for gait in body["gaits"]]
    return out


if __name__ == "__main__":
    for sp in sys.argv[1:]:
        d = ROOT / "Assets/build/dinos" / sp.lower()
        bf = ROOT / "Assets/dinos" / sp.lower() / "body.json"
        body = json.loads(bf.read_text()) if bf.exists() else {}
        var = body.pop("variants", {})
        names = {""} | {m.stem.split("_", 1)[1] for m in d.glob(f"{sp}_*.json")}
        for v in sorted(names):
            n = sp + (f"_{v}" if v else "")
            o = convert(d / f"{n}.json", {**body, **var.get(v, {})})
            p = ROOT / "DinoHunter/Content/DinoData" / f"{n}.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(o, indent=1))
            print(p.relative_to(ROOT), len(o.get("organs", [])), "organs")
