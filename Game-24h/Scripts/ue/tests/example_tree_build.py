"""Builds the example tree of Scripts/foliage/example_tree.py and takes pictures of it swaying: Work/fol/ex_sway_0..1.png, ex_near.png"""
import unreal, json, time, sys
sys.path.insert(0, ROOT + "/Scripts/ue")
import treewind, treebuild, shot
mel = unreal.MaterialEditingLibrary; MP = unreal.MaterialProperty; D = "/Game/FolTest/Ex/"


def material(name, leaf, color, rough, wind):
    p = D + name
    if unreal.EditorAssetLibrary.does_asset_exist(p): m = unreal.load_asset(p); mel.delete_all_material_expressions(m)
    else: m = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, D[:-1], unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("two_sided", leaf); m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE if leaf else unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    vc = treewind.node(m, unreal.MaterialExpressionVertexColor, -900, 0)
    a = treewind.node(m, unreal.MaterialExpressionConstant3Vector, -900, 150, constant=unreal.LinearColor(*[c * .55 for c in color], 1)); b = treewind.node(m, unreal.MaterialExpressionConstant3Vector, -900, 250, constant=unreal.LinearColor(*[c * 1.35 for c in color], 1))
    l = treewind.node(m, unreal.MaterialExpressionLinearInterpolate, -600, 0); mel.connect_material_expressions(a, "", l, "A"); mel.connect_material_expressions(b, "", l, "B"); mel.connect_material_expressions(vc, "G", l, "Alpha")
    mel.connect_material_property(l, "", MP.MP_BASE_COLOR)
    if leaf:
        k = treewind.node(m, unreal.MaterialExpressionMultiply, -300, 200, const_b=.8); mel.connect_material_expressions(l, "", k, "A"); mel.connect_material_property(k, "", MP.MP_SUBSURFACE_COLOR)
    r = treewind.node(m, unreal.MaterialExpressionConstant, -300, 400, r=rough); mel.connect_material_property(r, "", MP.MP_ROUGHNESS)
    if wind: treewind.connect(m, height_m=38, reach_m=5, fade_m=ARGS.get("fade", (140, 160)))
    mel.recompile_material(m); unreal.EditorAssetLibrary.save_loaded_asset(m); return m


def main():
    if not ARGS.get("only_shots"):
        material("M_ExBark", False, (.12, .085, .06), .85, True); material("M_ExNeedles", True, (.035, .075, .022), .55, True)
        yield "shaders"
        for n in ("M_ExBark", "M_ExNeedles"): print(n, unreal.DinoEditorLibrary.get_material_errors(unreal.load_asset(D + n)))
        for j, a in ARGS.get("trees", [["Source_Assets/foltest/ex_fir.json", D + "SM_ExFir"]]):
            t = time.time(); r = (unreal.DinoFoliageLibrary.build_tree if ARGS.get("cpp") else treebuild.build)(j, a); print("built", [str(x) for x in r], "%.0f s" % (time.time() - t))
            if hasattr(unreal, "DinoFoliageLibrary"): [print(unreal.DinoFoliageLibrary.describe_mesh(str(x))) for x in r]
            yield
    if ARGS.get("no_shots"): return
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    les.new_level("/Game/FolTest/Tmp_Ex")
    def sp(c, l=(0, 0, 0), r=(0, 0, 0)): return eas.spawn_actor_from_class(c, unreal.Vector(*l), unreal.Rotator(roll=r[0], pitch=r[1], yaw=r[2]))
    s = sp(unreal.DirectionalLight, r=(0, -38, 60)); s.root_component.set_mobility(unreal.ComponentMobility.MOVABLE); s.light_component.set_intensity(75000)
    s.light_component.set_editor_property("atmosphere_sun_light", True)
    sp(unreal.SkyAtmosphere); k = sp(unreal.SkyLight); k.root_component.set_mobility(unreal.ComponentMobility.MOVABLE); k.light_component.set_editor_property("real_time_capture", True)
    pp = sp(unreal.PostProcessVolume); pp.set_editor_property("unbound", True); st = pp.settings
    for n, v in (("auto_exposure_min_brightness", 13.5), ("auto_exposure_max_brightness", 13.5)): st.set_editor_property("override_" + n, True); st.set_editor_property(n, v)
    pp.set_editor_property("settings", st)
    g = sp(unreal.StaticMeshActor); g.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Plane")); g.set_actor_scale3d(unreal.Vector(400, 400, 1)); g.static_mesh_component.set_material(0, unreal.load_asset("/Game/FolTest/M_TGround"))
    for i, (x, y) in enumerate(((0, 0), (900, 700), (1500, -500), (2300, 600), (-600, 1500))):
        a = sp(unreal.StaticMeshActor, (x, y, 0), (0, 0, i * 77)); c = a.static_mesh_component; c.set_static_mesh(unreal.load_asset(D + ("SM_ExFir" if i != 3 else "SM_ExFir_Bare"))); c.set_editor_property("shadow_cache_invalidation_behavior", unreal.ShadowCacheInvalidationBehavior.RIGID)
    for i in range(3): yield from shot.take(ROOT + f"/Work/fol/ex_sway_{i}.png", (-3800, -1200, 170), look_at=(400, 300, 1900), fov=60, size=(1600, 900), warm=1.0 + .6 * i)
    yield from shot.take(ROOT + "/Work/fol/ex_near.png", (-420, -260, 1300), look_at=(60, 40, 1620), fov=60, size=(1600, 900))
    les.new_level("/Game/FolTest/Tmp_Ex2") if False else None
