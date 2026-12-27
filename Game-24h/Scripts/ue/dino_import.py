"""Imports an animal: textures, material instances, skeletal mesh (adult and calf), physics asset -> /Game/Dinos/<Species>.  Docs/DINO_BODY.md

    python Scripts/dino/prepare.py triceratops            first: hit mesh, organs, calf, physics, averages (Work/body/prepared/<sp>.json)
    python Tools/ued.py --sb bod run Scripts/ue/dino_import.py --args '{"species":["triceratops"]}'
Args: species [folder names], what ["tex","mat","mesh"], nanite (default true), save.
"""
import unreal, json, os, matlib, texlib
if not hasattr(unreal.DinoEditorLibrary, 'import_texture'): exec(open(ROOT + '/Work/body/compat.py').read())  # compat, goes away
L = unreal.DinoEditorLibrary; EAL = unreal.EditorAssetLibrary; CORE = "/Game/Dinos/Core"
NAMES = dict(triceratops="Triceratops", parasaurolophus="Parasaurolophus", trex="TRex", deinonychus="Deinonychus", pachycephalosaurus="Pachycephalosaurus", ankylosaurus="Ankylosaurus", gallimimus="Gallimimus")
KIND = [("tooth", "horn"), ("feather", "feather"), ("horn", "horn"), ("claw", "horn"), ("beak", "horn"), ("nail", "horn"), ("club", "horn"), ("eye", "eye"), ("mouth", "mouth"), ("tongue", "mouth")]
MASTER = dict(skin="M_DinoSkin", horn="M_DinoHorn", eye="M_DinoEye", mouth="M_DinoSkin", feather="M_DinoFeather")


def kind(slot): return next((v for k, v in KIND if k in slot.lower()), "skin")


def one(sp, what, nanite):
    N = NAMES[sp]; G = f"/Game/Dinos/{N}"; J = json.load(open(f"{ROOT}/Work/body/prepared/{sp}.json")); D = json.load(open(f"{ROOT}/Content/Data/dinos/{sp}.json")); src = J["source"]; mats = {}
    for slot, S in J["slots"].items():
        k = kind(slot); tx = {}
        update = "tex" in what and (not ARGS.get("slots") or slot in ARGS["slots"])
        if update:
            for suf, f in S["textures"].items():
                a = f"{G}/{os.path.basename(f)[:-4]}"; o = dict(type=suf)
                if suf == "N": o["composite_normal"] = ""
                if k == "feather" and suf=="C": o["coverage"]=.38
                tx[suf] = texlib.tex(f, a, **{x: y for x, y in o.items() if y != ""})
        else: tx = {suf: f"{G}/{os.path.basename(f)[:-4]}" for suf, f in S["textures"].items()}
        par = {{"C": "Color", "N": "Normal", "ORM": "ORM", "H": "Height"}[s]: p for s, p in tx.items() if k in ("skin", "horn", "mouth") or (k == "feather" and s != "H")}
        for calf in ([False, True] if J.get("calf") else [False]):
            I = J["calf"] if calf else J; name = f"{G}/MI_{N}_{slot}" + ("_Calf" if calf else "")
            if calf and k not in ("skin", "eye", "mouth"): mats[(slot, True)] = f"{G}/MI_{N}_{slot}"; continue
            p = dict(par)
            if k == "mouth": p["Kind"] = 2.0
            if k in ("skin", "mouth"): p["CoatMean"] = tuple(S["mean"]) + (1.0,); p["Nostril"] = tuple(I["nostril"]); p["Hip"] = float(D["hip_m"]) * 100; p.update({**J.get("skin_params", {}), **D.get("skin_params", {})})
            if k in ("skin", "mouth") and S.get("keratin"): p["KeratinMask"] = texlib.tex(S["keratin"], f"{G}/T_{N}_{slot}_M", type="M") if update else f"{G}/T_{N}_{slot}_M"
            if k == "horn": p.update(J.get("horn_params", {})); p["Hip"] = float(D["hip_m"]) * 100
            if k == "feather":
                p["CoatMean"] = tuple(S["mean"]) + (1.0,)
                if sp == "gallimimus": p["CoatMean"] = tuple(J["slots"]["Body"]["mean"]) + (1.0,)      # its down carries the colour of the skin
                elif os.path.exists(f"{ROOT}/Source_Assets/dinos/{sp}/tone.json"):     # large pattern of the plumage, Scripts/dino/feather_tone.py
                    p.update(Tone=texlib.tex(f"Source_Assets/dinos/{sp}/T_{N}_Tone_C.png", f"{G}/T_{N}_Tone_C", type="C", address="clamp"), ToneRect=tuple(json.load(open(f"{ROOT}/Source_Assets/dinos/{sp}/tone.json"))["rect"]), ToneAmount=.85, TailBars=0.0)
            if k == "eye":
                p.update(EyeCenter=tuple(I["eye"]["center"]) + (1.0,), EyeAxis=tuple(I["eye"]["axis"]) + (1.0,), EyeRadius=float(I["eye"]["radius"])); p.update({**J.get("eye_params", {}), **D.get("eye_params", {})})
                if "C" in tx and p.get("own_iris"): p["Iris"] = tx["C"]
                p.pop("own_iris", None)
            if "mat" in what: matlib.instance(name, f"{G}/M_DinoDown" if k == "feather" and sp == "gallimimus" else f"{CORE}/{MASTER[k]}", **{a: (tuple(b) if isinstance(b, list) else b) for a, b in p.items()})
            mats[(slot, calf)] = name
    if "mesh" in what:
        for calf in ([False, True] if J.get("calf") else [False]):
            d = J["calf"]["source"] if calf else src; A = f"{G}/SK_{N}" + ("_Calf" if calf else ""); o = dict(materials={s: m for (s, c), m in mats.items() if c == calf}, nanite=nanite, high_precision_weights=True, bounds_extend=60)
            if not nanite: o["lods"] = [dict(percent=100, screen=1.0)][1:] + [dict(percent=40, screen=.35), dict(percent=12, screen=.12), dict(percent=3, screen=.04)]
            L.import_skeletal_mesh(f"{d}/body.dmesh", A, json.dumps(o)); L.create_physics_asset(A, J["calf"]["physics"] if calf else J["physics"]); print("mesh", A)


def main():
    what = ARGS.get("what") or ["tex", "mat", "mesh"]
    for sp in ARGS.get("species") or ["triceratops"]: one(sp, what, bool(ARGS.get("nanite", True))); yield "shaders"
    print("done")
