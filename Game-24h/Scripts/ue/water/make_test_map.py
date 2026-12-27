"""/Game/Water/L_WaterTest from Work/water/world (Scripts/water/test_world.py, build_water.py --test)."""
import unreal, json, glob, os
AT = unreal.AssetToolsHelpers.get_asset_tools(); EL = unreal.EditorAssetLibrary; ML = unreal.MaterialEditingLibrary; MP = unreal.MaterialProperty
D = "/Game/Water/Test"; L = unreal.DinoEditorLibrary; F1, F3 = unreal.CustomMaterialOutputType.CMOT_FLOAT1, unreal.CustomMaterialOutputType.CMOT_FLOAT3

def tex(png, name, srgb=True, comp=None):
    if not os.path.exists(png): return None
    t = unreal.AssetImportTask(); t.filename = png; t.destination_path = D; t.destination_name = name; t.automated = True; t.replace_existing = True
    AT.import_asset_tasks([t]); a = unreal.load_asset(f"{D}/{name}"); a.set_editor_property("srgb", srgb)
    if comp: a.set_editor_property("compression_settings", comp)
    EL.save_loaded_asset(a); return a

def mat(name, code, outs, texs, **props):
    path = f"{D}/{name}"; m = unreal.load_asset(path) if EL.does_asset_exist(path) else AT.create_asset(name, D, unreal.Material, unreal.MaterialFactoryNew())
    ML.delete_all_material_expressions(m)
    for k, v in props.items(): m.set_editor_property(k, v)
    c = ML.create_material_expression(m, unreal.MaterialExpressionCustom, -300, 0); c.set_editor_property("code", code); c.set_editor_property("output_type", F3)
    src = {"N": ML.create_material_expression(m, unreal.MaterialExpressionVertexNormalWS, -800, 0), "VC": (ML.create_material_expression(m, unreal.MaterialExpressionVertexColor, -800, 80))}
    r = ML.create_material_expression(m, unreal.MaterialExpressionPerInstanceRandom, -800, 160); src["Rnd"] = r
    for i, n in enumerate(("SnowCover", "Wetness")):
        x = ML.create_material_expression(m, unreal.MaterialExpressionScalarParameter if not EL.does_asset_exist("/Game/Core/MPC_Nature") else unreal.MaterialExpressionCollectionParameter, -800, 240 + 80 * i)
        if EL.does_asset_exist("/Game/Core/MPC_Nature"): x.set_editor_property("collection", unreal.load_asset("/Game/Core/MPC_Nature"))
        x.set_editor_property("parameter_name", n); src[n] = x
    for n, (t, st) in texs.items():
        x = ML.create_material_expression(m, unreal.MaterialExpressionTextureObject, -800, 500); x.set_editor_property("texture", t); x.set_editor_property("sampler_type", st); src[n] = x
    I = []
    for k in src: q = unreal.CustomInput(); q.set_editor_property("input_name", k); I.append(q)
    c.set_editor_property("inputs", I); O = []
    for n, w, _ in outs[1:]: q = unreal.CustomOutput(); q.set_editor_property("output_name", n); q.set_editor_property("output_type", F3 if w == 3 else F1); O.append(q)
    c.set_editor_property("additional_outputs", O)
    for k, v in src.items(): ML.connect_material_expressions(v, "", c, k)
    for n, w, p in outs: ML.connect_material_property(c, n, p)
    ML.recompile_material(m); EL.save_loaded_asset(m); return path

GROUND = """float3 W = LWCHackToFloat(GetWorldPosition(Parameters)) * 0.01; float2 p = W.xy;
float3 st = Stones.Sample(StonesSampler, p / 1.7).rgb; float3 s2 = Stones.Sample(StonesSampler, float2(p.y, -p.x) / 4.3 + 0.3).rgb;
st = lerp(st, s2, 0.35); float g = dot(st, 0.333);
float big = Stones.SampleBias(StonesSampler, p / 37.0, 1).g;
float3 grass = lerp(float3(0.040, 0.062, 0.018), float3(0.095, 0.105, 0.035), saturate(big * 1.6 + (g - 0.3) * 0.8)) * (0.55 + g);
float shore = VC.r; float k = saturate((shore - 0.35) * 3.0 + (g - 0.35));
float3 col = lerp(grass, st * 0.62, k);
float far = saturate((length(p) - 330) / 100); col = lerp(col, float3(0.028, 0.042, 0.018) * (0.6 + big), far);
float slope = 1 - N.z; col = lerp(col, float3(0.2, 0.2, 0.205) * (0.6 + big), saturate((slope - 0.25) * 5 + (W.z - 600) / 200) * saturate(W.z / 60));
col = lerp(col, 0.78, saturate((W.z - lerp(760, 380, SnowCover)) / 260 + (big - 0.4)) * saturate((0.62 - slope) * 4) * step(300, W.z));
float below = saturate((0.10 - W.z) / 0.10) * step(length(p), 700) * step(p.x, 14);                     // dark wet band at the lake
float wet = saturate(max(below, max(saturate((shore - 0.86) * 9), Wetness)));
col *= lerp(1, 0.50, wet);
float sn = saturate(SnowCover * 1.7 - 0.25 - (1 - big) * 0.4 - g * 0.5) * saturate(N.z * 2 - 1) * (1 - saturate((shore - 0.88) * 9)); col = lerp(col, 0.80, sn);
Rough = lerp(lerp(0.92, 0.35, wet), 0.8, sn); return col;"""
LEAF = """float3 c = lerp(float3(0.016, 0.030, 0.012), float3(0.040, 0.062, 0.020), Rnd); c = lerp(c, 0.75, saturate(SnowCover * 1.4 - 0.4) * saturate(N.z * 1.4)); Rough = 0.75; return c;"""

def main():
    ST = unreal.MaterialSamplerType
    src = [p for p in (ROOT + "/References/textures/river_bed.png", ROOT + "/References/textures/riverbed_stones.png", ROOT + "/References/textures/river_gravel.png", ROOT + "/References/textures/lake_silt.png") if os.path.exists(p)]
    t = tex(src[0], "T_TestStones"); print("stones:", src[0])
    g = mat("M_TestGround", GROUND, [("return", 3, MP.MP_BASE_COLOR), ("Rough", 1, MP.MP_ROUGHNESS)], {"Stones": (t, ST.SAMPLERTYPE_COLOR)}, used_with_nanite=True, used_with_instanced_static_meshes=True)
    lf = mat("M_TestLeaf", LEAF, [("return", 3, MP.MP_BASE_COLOR), ("Rough", 1, MP.MP_ROUGHNESS)], {}, used_with_nanite=True, used_with_instanced_static_meshes=True, two_sided=True)
    S = "Source_Assets/"
    J = json.dumps
    L.import_static_mesh(S + "water/test_terrain.dmesh", f"{D}/SM_TestTerrain", J({"materials": {"Ground": g}, "collision": "none", "fallback_percent": 20}))
    L.import_static_mesh(S + "water/test_ring.dmesh", f"{D}/SM_TestRing", J({"materials": {"Ground": g}, "collision": "none"}))
    L.import_static_mesh(S + "nature/test_far.dmesh", f"{D}/SM_TestFar", J({"materials": {"Ground": g}, "collision": "none", "fallback_percent": 12}))
    L.import_static_mesh(S + "nature/test_rock.dmesh", f"{D}/SM_TestRock", J({"materials": {"Ground": g}, "collision": "none"}))
    L.import_static_mesh(S + "nature/test_tree.dmesh", f"{D}/SM_TestTree", J({"materials": {"*": lf}, "collision": "none", "nanite_shape": "area", "df_two_sided": True}))
    tiles = []
    for f in sorted(glob.glob(ROOT + "/Source_Assets/water/test_water_*.dmesh")):
        n = "SM_" + os.path.basename(f)[:-6]; L.import_static_mesh(f, f"{D}/{n}", J({"nanite": False, "collision": "none", "materials": {"Water": "/Game/Water/M_Water"}})); tiles.append(unreal.load_asset(f"{D}/{n}"))
    yield 0.5
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if EL.does_asset_exist("/Game/Water/L_WaterTest"): les.load_level("/Game/Water/L_WaterTest"); [eas.destroy_actor(a) for a in eas.get_all_level_actors()]
    else: les.new_level("/Game/Water/L_WaterTest")
    V = unreal.Vector; yield 0.5
    def sm(name, mesh):
        a = eas.spawn_actor_from_class(unreal.StaticMeshActor, V(0, 0, 0)); a.set_actor_label(name); a.static_mesh_component.set_static_mesh(unreal.load_asset(mesh)); return a
    for n in ("Terrain", "Ring", "Far"): sm(n, f"{D}/SM_Test{n}")
    def many(name, mesh, X):
        a = eas.spawn_actor_from_class(unreal.Actor, V(0, 0, 0)); a.set_actor_label(name)
        sub = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem); h = sub.k2_gather_subobject_data_for_instance(a)
        p = unreal.AddNewSubobjectParams(parent_handle=h[0], new_class=unreal.HierarchicalInstancedStaticMeshComponent, blueprint_context=None); r, _ = sub.add_new_subobject(p)
        c = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(sub.k2_find_subobject_data_from_handle(r)); c.set_static_mesh(unreal.load_asset(mesh)); c.add_instances(X, False, True); return c
    R = json.load(open(ROOT + "/Work/water/world/rocks.json")); T = json.load(open(ROOT + "/Work/water/world/trees.json"))
    many("Rocks", f"{D}/SM_TestRock", [unreal.Transform(V(r[0] * 100, r[1] * 100, r[2] * 100), unreal.Rotator(0, 0, r[4]), V(r[3], r[3], r[3])) for r in R])
    many("Trees", f"{D}/SM_TestTree", [unreal.Transform(V(r[0] * 100, r[1] * 100, r[2] * 100), unreal.Rotator(0, 0, r[4]), V(r[3], r[3], r[3])) for r in T])
    w = eas.spawn_actor_from_class(unreal.DinoWater, V(0, 0, 0)); w.set_actor_label("Water")
    w.set_editor_property("data_file", "Data/water_test.bin"); w.set_editor_property("meshes", tiles); w.set_editor_property("material", unreal.load_asset("/Game/Water/M_Water")); w.rebuild()
    s = eas.spawn_actor_from_class(unreal.DirectionalLight, V(0, 0, 0)); s.set_actor_label("Sun"); c = s.light_component
    c.set_mobility(unreal.ComponentMobility.MOVABLE); c.set_editor_property("atmosphere_sun_light", True); c.set_editor_property("intensity", 100000.0 / 1000 * 1.0)
    eas.spawn_actor_from_class(unreal.SkyAtmosphere, V(0, 0, 0)); k = eas.spawn_actor_from_class(unreal.SkyLight, V(0, 0, 0)); k.light_component.set_mobility(unreal.ComponentMobility.MOVABLE); k.light_component.set_editor_property("real_time_capture", True)
    k.light_component.set_editor_property("lower_hemisphere_is_black", False)
    f = eas.spawn_actor_from_class(unreal.ExponentialHeightFog, V(0, 0, 0)); f.set_actor_label("Fog")
    vc = eas.spawn_actor_from_class(unreal.VolumetricCloud, V(0, 0, 0)); vc.set_actor_label("Clouds")
    pp = eas.spawn_actor_from_class(unreal.PostProcessVolume, V(0, 0, 0)); pp.set_editor_property("unbound", True); pp.set_actor_label("PP")
    les.save_current_level(); print("map done")
