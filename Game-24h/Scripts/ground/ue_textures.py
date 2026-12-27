"""Editor: import Source_Assets/ground/tex into /Game/Ground/Textures and pack the two arrays.  python Tools/ued.py --sb gro run Scripts/ground/ue_textures.py"""
import unreal, os, sys
sys.path.insert(0, ROOT + "/Scripts/ground")
for m in ("gmat",): sys.modules.pop(m, None)
import gmat
from gmat import EAL
L = "forest_floor mud_wet moss_dense meadow_soil gravel_river rock_cliff lake_silt riverbed granite_lichen litter_aspen thatch_dry snow_fresh snow_crust wood_silver wood_rotten bark_douglasfir mountain_rock forest_top alpine_meadow".split()
D = "/Game/Ground/Textures"; S = ROOT + "/Source_Assets/ground/tex/"
def imp(file, name, srgb):
    p = f"{D}/{name}"; stamp = str(int(os.path.getmtime(file)))
    if EAL.does_asset_exist(p) and EAL.get_metadata_tag(unreal.load_asset(p), "src") == stamp: return unreal.load_asset(p), False
    t = unreal.AssetImportTask(); t.filename = file; t.destination_path = D; t.destination_name = name; t.replace_existing = True; t.automated = True; t.save = False
    f = unreal.TextureFactory(); f.set_editor_property("suppress_import_overwrite_dialog", True) if False else None; t.factory = f
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t]); x = unreal.load_asset(p)
    x.set_editor_property("srgb", srgb); x.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_BC7); x.set_editor_property("compression_no_alpha", False)
    EAL.set_metadata_tag(x, "src", stamp); EAL.save_loaded_asset(x, False); return x, True
def main():
    C, N, missing = [], [], []
    for n in L:
        m = n if os.path.exists(S + n + "_CH.png") else "lake_silt"
        if m != n: missing.append(n)
        for suf, lst, s in (("CH", C, True), ("NRO", N, False)):
            x, new = imp(f"{S}{m}_{suf}.png", f"T_{m}_{suf}", s); lst.append(x)
        yield
    yield "shaders"
    for name, lst, s in (("TA_Ground_CH", C, True), ("TA_Ground_NRO", N, False)):
        a = gmat.asset(f"{D}/{name}", unreal.Texture2DArray, unreal.Texture2DArrayFactory())
        a.set_editor_property("srgb", s); a.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_BC7)
        for ax in "xyz": 
            try: a.set_editor_property("address_" + ax, unreal.TextureAddress.TA_WRAP)
            except Exception as e: pass
        a.set_editor_property("source_textures", lst); a.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD)
        yield "shaders"
        EAL.save_loaded_asset(a, False); print(name, len(lst), "slices")
    if os.path.exists(S + "litter_C.png"): imp(S + "litter_C.png", "T_Litter_C", True)
    for k in "AB":
        if os.path.exists(S + f"World{k}.png"): x, _ = imp(S + f"World{k}.png", f"T_World{k}", False); x.set_editor_property("never_stream", True); x.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS); EAL.save_loaded_asset(x, False)
    print("placeholders for:", missing)
