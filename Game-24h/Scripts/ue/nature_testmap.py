"""Builds /Game/Nature/L_NatureTest from Source_Assets/nature/test_* (make them with Scripts/nature/make_testland.py).
Stand-in land with the geography of Docs/WORLD.md: lake, twin peaks, rough forest. Only for look development of sky and weather."""
import unreal, json
D = "/Game/Nature"; L = unreal.DinoEditorLibrary; EAL = unreal.EditorAssetLibrary; MEL = unreal.MaterialEditingLibrary; P = unreal.MaterialProperty; E = unreal
AT = unreal.AssetToolsHelpers.get_asset_tools(); MPC = "/Game/Core/MPC_Nature"


def mat(name, code, outs, mpc=("SnowCover", "Wetness", "Frost", "AutumnTint", "SpringTint", "GrassDry"), **props):
    path = f"{D}/{name}"; m = unreal.load_asset(path) if EAL.does_asset_exist(path) else AT.create_asset(name, D, unreal.Material, unreal.MaterialFactoryNew())
    MEL.delete_all_material_expressions(m)
    for k, v in props.items(): m.set_editor_property(k, v)
    c = MEL.create_material_expression(m, E.MaterialExpressionCustom, -300, 0); F1, F3 = E.CustomMaterialOutputType.CMOT_FLOAT1, E.CustomMaterialOutputType.CMOT_FLOAT3
    c.set_editor_property("code", code); c.set_editor_property("output_type", F3); c.set_editor_property("include_file_paths", ["/Dino/NatureFX.ush"])
    wp = MEL.create_material_expression(m, E.MaterialExpressionWorldPosition, -800, 0); wp.set_editor_property("world_position_shader_offset", E.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE)
    n = MEL.create_material_expression(m, E.MaterialExpressionVertexNormalWS, -800, 120); r = MEL.create_material_expression(m, E.MaterialExpressionPerInstanceRandom, -800, 200)
    noise = MEL.create_material_expression(m, E.MaterialExpressionTextureObject, -800, 300); noise.set_editor_property("texture", unreal.load_asset(f"{D}/T_NatWeather_M")); noise.set_editor_property("sampler_type", E.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    src = {"Rel": wp, "N": n, "Rnd": r, "T": noise}
    has = EAL.does_asset_exist(MPC)
    for i, k in enumerate(mpc):
        if has:
            x = MEL.create_material_expression(m, E.MaterialExpressionCollectionParameter, -800, 400 + 80 * i); x.set_editor_property("collection", unreal.load_asset(MPC)); x.set_editor_property("parameter_name", k)
        else: x = MEL.create_material_expression(m, E.MaterialExpressionConstant, -800, 400 + 80 * i)
        src[k] = x
    ins = []
    for k in src: i = E.CustomInput(); i.set_editor_property("input_name", k); ins.append(i)
    c.set_editor_property("inputs", ins); ex = []
    for nme, w, _ in outs[1:]: o = E.CustomOutput(); o.set_editor_property("output_name", nme); o.set_editor_property("output_type", F3 if w == 3 else F1); ex.append(o)
    c.set_editor_property("additional_outputs", ex)
    for k, v in src.items(): MEL.connect_material_expressions(v, "", c, k)
    for nme, w, prop in outs: MEL.connect_material_property(c, nme, prop)
    MEL.recompile_material(m); EAL.save_loaded_asset(m); return path


GROUND = """float3 W = Rel - NfxPreView(); float z = W.z * 0.01; float2 q = W.xy * 0.01;
#define TX(s) T.SampleLevel(TSampler, q / (s), max(0, log2(length(Rel) * 0.01 / (s) * 1.6)))
float a = TX(3.1).a, b = TX(23.0).r, c = TX(190.0).a, d = TX(0.9).g; float slope = 1 - N.z;
float3 grass = lerp(float3(0.045, 0.075, 0.018), float3(0.10, 0.115, 0.035), a * 0.6 + b * 0.4); grass = lerp(grass, float3(0.20, 0.155, 0.07) * (0.6 + 0.6 * a), GrassDry * 0.85);
float3 soil = lerp(float3(0.055, 0.038, 0.024), float3(0.10, 0.075, 0.05), d), rock = lerp(float3(0.13, 0.13, 0.135), float3(0.30, 0.295, 0.285), a * 0.5 + b * 0.5);
float3 forest = lerp(float3(0.020, 0.032, 0.014), float3(0.045, 0.06, 0.024), a);
float3 col = lerp(grass, soil, saturate((a + d - 1.15) * 3)); float far = saturate((z - 60) / 40 + (length(q) - 1500) / 300);
col = lerp(col, forest * (0.7 + 0.6 * d), far); float rk = saturate((slope - 0.22) * 5 + (z - 560) / 180 + (b - 0.5) * 0.8) * saturate(z / 40 - 0.5 + slope * 4); col = lerp(col, rock, rk);
col = lerp(col, float3(0.14, 0.13, 0.115) * (0.5 + d), saturate(1 - abs(z + 0.15) / 0.55));
float sn = saturate((z - lerp(760, 380, SnowCover)) / 260 + (c - 0.5) * 1.3 + (b - .5)) * saturate((0.62 - slope) * 4) * step(300, z); sn = max(sn, saturate(SnowCover * 1.9 - (1 - b) * 0.5 - a * 0.45 - slope * 1.3 + (1 - a) * 0.15) * step(0.02, SnowCover) * step(-0.05, z)); sn = max(sn, Frost * 0.35 * a * (1 - far));
Rough = lerp(0.92, 0.42, Wetness * saturate(N.z * 1.5 - 0.5) * (1 - rk * 0.4)); col *= lerp(1, 0.52, Wetness * (1 - sn)); col = lerp(col, float3(0.80, 0.83, 0.87), sn); Rough = lerp(Rough, 0.75, sn); return col;"""
LEAF = """float3 W = Rel - NfxPreView(); float a = T.SampleLevel(TSampler, W.xy * 0.004 + W.z * 0.003, 0).a; float3 c = lerp(float3(0.018, 0.034, 0.013), float3(0.045, 0.070, 0.022), a * 0.6 + Rnd * 0.4);
c = lerp(c, float3(0.78, 0.81, 0.86), saturate(SnowCover * 1.5 - 0.35 - a * 0.6) * saturate(N.z * 1.3 + 0.2)); Sub = c * 0.7; Rough = lerp(0.8, 0.5, Wetness); return c * lerp(1, 0.72, Wetness);"""
WATER = "float3 W = Rel - NfxPreView(); Rough = 0.05; return float3(0.006, 0.010, 0.010);"
WN = """float3 W = Rel - NfxPreView(); return 0;"""


def main():
    g = mat("M_NatTestGround", GROUND, [("return", 3, P.MP_BASE_COLOR), ("Rough", 1, P.MP_ROUGHNESS)], used_with_nanite=True, used_with_instanced_static_meshes=True)
    lf = mat("M_NatTestLeaf", LEAF, [("return", 3, P.MP_BASE_COLOR), ("Rough", 1, P.MP_ROUGHNESS), ("Sub", 3, P.MP_SUBSURFACE_COLOR)], used_with_nanite=True, used_with_instanced_static_meshes=True, two_sided=True, shading_model=E.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    w = mat("M_NatTestWater", WATER, [("return", 3, P.MP_BASE_COLOR), ("Rough", 1, P.MP_ROUGHNESS)])
    S = "Source_Assets/nature/"
    L.import_static_mesh(S + "test_near.dmesh", f"{D}/SM_TestNear", json.dumps({"materials": {"Ground": g}, "collision": "complex", "fallback_percent": 12}))
    L.import_static_mesh(S + "test_far.dmesh", f"{D}/SM_TestFar", json.dumps({"materials": {"Ground": g}, "collision": "none", "fallback_percent": 12}))
    L.import_static_mesh(S + "test_rock.dmesh", f"{D}/SM_TestRock", json.dumps({"materials": {"Ground": g}, "collision": "none"}))
    L.import_static_mesh(S + "test_tree.dmesh", f"{D}/SM_TestTree", json.dumps({"materials": {"*": lf}, "collision": "none", "nanite_shape": "area", "df_two_sided": True}))
    yield "shaders"
    for m in (g, lf, w): e = L.get_material_errors(unreal.load_asset(m)); print(m, "OK" if not e else list(e)[:5])
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem); mp = f"{D}/L_NatureTest"
    if EAL.does_asset_exist(mp):
        les.load_level(mp)
        for a in eas.get_all_level_actors():
            if not isinstance(a, (unreal.WorldSettings, unreal.Brush)): eas.destroy_actor(a)
    else: les.new_level(mp)
    V = unreal.Vector; R0 = unreal.Rotator(0, 0, 0)
    def sm(mesh, loc=V(0, 0, 0), scale=None, material=None, label=None):
        a = eas.spawn_actor_from_class(unreal.StaticMeshActor, loc, R0); c = a.static_mesh_component; c.set_static_mesh(unreal.load_asset(mesh)); a.set_actor_label(label or mesh.split("/")[-1])
        if scale: a.set_actor_scale3d(V(*scale))
        if material: c.set_material(0, unreal.load_asset(material))
        return a
    sm(f"{D}/SM_TestNear"); sm(f"{D}/SM_TestFar"); sm("/Engine/BasicShapes/Plane", V(-65000, -40000, 0), (1400, 1100, 1), w, "Water")
    J = json.load(open(ROOT + "/Source_Assets/nature/test_scatter.json")); import random; R = random.Random(3)
    holder = eas.spawn_actor_from_class(unreal.Actor, V(0, 0, 0), R0); holder.set_actor_label("Trees")
    sub = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem); h = sub.k2_gather_subobject_data_for_instance(holder)[0]
    def ism(mesh, pts, smin, smax):
        q = unreal.AddNewSubobjectParams(parent_handle=h, new_class=unreal.InstancedStaticMeshComponent, blueprint_context=None); nh, _ = sub.add_new_subobject(q)
        c = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(nh)); c.set_static_mesh(unreal.load_asset(mesh))
        T = [unreal.Transform(V(p[0] * 100, p[1] * 100, p[2] * 100), unreal.Rotator(0, 0, R.uniform(0, 360)), V(*[R.uniform(smin, smax)] * 3)) for p in pts]
        c.add_instances(T, False, True); return c
    ism(f"{D}/SM_TestTree", J["far"], .7, 1.5); ism(f"{D}/SM_TestRock", J["rocks"], .15, .9)
    k = unreal.load_asset("/ProceduralVegetationEditor/SampleAssets/StarterContent/ConiferTree_01/PVE_Conifer_01"); print("conifer", type(k), k.get_bounds().box_extent if hasattr(k, "get_bounds") else "")
    for p in J["near"]:
        a = eas.spawn_actor_from_class(unreal.SkeletalMeshActor, V(p[0] * 100, p[1] * 100, p[2] * 100 - 10), unreal.Rotator(0, 0, R.uniform(0, 360))); s = R.uniform(.75, 1.25); a.set_actor_scale3d(V(s, s, s)); a.skeletal_mesh_component.set_skinned_asset_and_update(k)
    d = eas.spawn_actor_from_class(unreal.NatureDirector, V(0, 0, 0), R0); d.set_editor_property("nature_map", "Data/nature_test.bin")
    c = J["cam"]; ps = eas.spawn_actor_from_class(unreal.PlayerStart, V(c[0] * 100, c[1] * 100, c[2] * 100 + 100), unreal.Rotator(0, 0, 197))
    les.save_current_level(); print("saved", mp, len(J["far"]), "far trees")
