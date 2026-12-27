"""/Game/Water: render targets, MPC_Water, textures, quad mesh. Run: python Tools/ued.py --sb wat run Scripts/ue/water/make_water_assets.py"""
import unreal, json, os
AT = unreal.AssetToolsHelpers.get_asset_tools(); EL = unreal.EditorAssetLibrary; P = "/Game/Water"

def rt(name, n, fmt, mips, wrap=True, uav=True):
    path = f"{P}/{name}"
    t = unreal.load_asset(path) if EL.does_asset_exist(path) else AT.create_asset(name, P, unreal.TextureRenderTarget2D, unreal.TextureRenderTargetFactoryNew())
    a = unreal.TextureAddress.TA_WRAP if wrap else unreal.TextureAddress.TA_CLAMP
    for k, v in dict(size_x=n, size_y=n, render_target_format=fmt, address_x=a, address_y=a, auto_generate_mips=mips, supports_uav=uav, clear_color=unreal.LinearColor(0, 0, 0, 0), mips_address_u=a, mips_address_v=a,
                     filter=unreal.TextureFilter.TF_DEFAULT, lod_group=unreal.TextureGroup.TEXTUREGROUP_WORLD).items():
        try: t.set_editor_property(k, v)
        except Exception as e: print(name, k, "not set:", str(e)[:120])
    EL.save_loaded_asset(t); return t

def tex(name, srgb, comp, wrap):
    f = f"{ROOT}/Source_Assets/water/{name}.png"
    if not os.path.exists(f): print("missing", f); return
    t = unreal.AssetImportTask(); t.filename = f; t.destination_path = P; t.destination_name = name; t.automated = True; t.replace_existing = True; t.save = False
    AT.import_asset_tasks([t]); a = unreal.load_asset(f"{P}/{name}")
    m = unreal.TextureAddress.TA_WRAP if wrap else unreal.TextureAddress.TA_CLAMP
    for k, v in dict(srgb=srgb, compression_settings=comp, address_x=m, address_y=m, virtual_texture_streaming=False, lod_group=unreal.TextureGroup.TEXTUREGROUP_WORLD).items(): a.set_editor_property(k, v)
    EL.save_loaded_asset(a); print("texture", name, a.blueprint_get_size_x())

def main():
    F = unreal.TextureRenderTargetFormat; C = unreal.TextureCompressionSettings
    EL.make_directory(P)
    for n in ("RT_Wave0", "RT_Wave1", "RT_WaveRiver"): rt(n, 256, F.RTF_RGBA16F, True)
    for n in ("RT_CausticLake", "RT_CausticRiver"): rt(n, 512, F.RTF_R16F, True)
    rt("RT_WaterRipple", 1024, F.RTF_RGBA16F, True)
    rt("RT_WaterMapA", 2017, F.RTF_RGBA16F, False, wrap=False, uav=False); rt("RT_WaterMapB", 2017, F.RTF_RGBA8, False, wrap=False, uav=False); rt("RT_WaterMapZ", 2017, F.RTF_R32F, False, wrap=False, uav=False)
    path = f"{P}/MPC_Water"
    c = unreal.load_asset(path) if EL.does_asset_exist(path) else AT.create_asset("MPC_Water", P, unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    if len(c.get_editor_property("vector_parameters")) != 3:
        S = []
        for n, v in (("WaterTime", 0.0), ("WaveWind", 2.0)):
            q = unreal.CollectionScalarParameter(); q.set_editor_property("parameter_name", n); q.set_editor_property("default_value", v); S.append(q)
        V = []
        for n in ("RippleCenter", "WaterMap", "NearSheet"):
            q = unreal.CollectionVectorParameter(); q.set_editor_property("parameter_name", n); q.set_editor_property("default_value", unreal.LinearColor(0, 0, 0, 0)); V.append(q)
        c.set_editor_property("scalar_parameters", S); c.set_editor_property("vector_parameters", V); EL.save_loaded_asset(c)
    tex("T_WaterFoam_M", False, C.TC_MASKS, True); tex("T_WaterIce_C", True, C.TC_BC7, True)
    tex("T_WaterDrops_C", True, C.TC_BC7, False); tex("T_WaterSpray_C", True, C.TC_BC7, False)
    unreal.DinoEditorLibrary.import_static_mesh(ROOT + "/Source_Assets/water/fx_quad.dmesh", f"{P}/SM_FxQuad", json.dumps({"nanite": False, "collision": "none"}))
    unreal.DinoEditorLibrary.import_static_mesh(ROOT + "/Source_Assets/water/near_sheet.dmesh", f"{P}/SM_WaterNear", json.dumps({"nanite": False, "collision": "none", "bounds_extend": 2500}))
    yield 0.5
    print("assets done")
