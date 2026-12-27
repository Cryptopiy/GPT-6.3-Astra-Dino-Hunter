"""Editor: import Source_Assets/ground/mesh/*.dmesh to /Game/Ground/Meshes/SM_<name>.  args {"only": ["Boulder", ...]} prefixes, {"force": true}"""
import unreal, os, sys, json, glob
G = "/Game/Ground"; S = ROOT + "/Source_Assets/ground/mesh"; EAL = unreal.EditorAssetLibrary
KEEP = ("Litter", "Pebbles", "Patch", "MossMound")
SLOT = {"Rock": "MI_Granite", "Cliff": "MI_Cliff", "Cobble": "MI_Cobble", "MossSprig": "M_MossSprig", "Snow": "M_SnowCap", "Bark": "MI_DeadBark", "Twig": "MI_Twig" if EAL.does_asset_exist("/Game/Ground/MI_Twig") else "MI_DeadBark", "Silver": "MI_WoodSilver", "Rotten": "MI_WoodRotten", "Soil": "MI_Soil", "Litter": "M_Litter", "Ground": "M_GroundPatch"}
def main():
    only = ARGS.get("only")
    for f in sorted(glob.glob(S + "/*.dmesh")):
        n = os.path.basename(f)[:-6]
        if n[0].isupper() and not n.startswith(KEEP): continue
        if only and not any(n.startswith(o) for o in only): continue
        if ARGS.get("exact") and n not in ARGS["exact"]: continue
        p = f"{G}/Test/SM_{n}" if n.startswith("Patch") else f"{G}/SM_{n}"; st = str(int(os.path.getmtime(f)))
        if EAL.does_asset_exist(p) and EAL.get_metadata_tag(unreal.load_asset(p), "src") == st and not ARGS.get("force"): continue
        thin = n.startswith(("branch", "Litter", "Pebbles", "cobble")); patch = n.startswith("Patch")
        o = {"materials": {k: f"{G}/{v}" for k, v in SLOT.items() if EAL.does_asset_exist(f"{G}/{v}")}, "nanite": True, "collision": "none" if thin else "complex", "fallback_error": 1.5 if not patch else 0.5}
        if n.startswith("Litter"): o["nanite_shape"] = "area"
        unreal.DinoEditorLibrary.import_static_mesh(f"Source_Assets/ground/mesh/{n}.dmesh", p, json.dumps(o)); a = unreal.load_asset(p); EAL.set_metadata_tag(a, "src", st); EAL.save_loaded_asset(a, False)
        print(n, os.path.getsize(f) // 1000000, "MB ->", round(os.path.getsize(ROOT + "/Content" + p[5:] + ".uasset") / 1e6, 1), "MB"); yield
