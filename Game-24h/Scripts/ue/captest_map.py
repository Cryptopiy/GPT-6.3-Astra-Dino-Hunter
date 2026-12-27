"""Builds /Game/CapTest/CapTest, the test stage of the recorder. python Tools/ued.py --sb cap run Scripts/ue/captest_map.py"""
import unreal, os, wave, struct, math
D = "/Game/CapTest"
eal, tools = unreal.EditorAssetLibrary, unreal.AssetToolsHelpers.get_asset_tools()

def click():
    f = ROOT + "/Source_Assets/captest/click.wav"
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with wave.open(f, "wb") as w:  # 10 ms of 3 kHz, starts with full amplitude at sample 0
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
        w.writeframes(b"".join(struct.pack("<h", int(24000 * math.cos(2 * math.pi * 3000 * i / 48000) * (1 - i / 480))) for i in range(480)))
    t = unreal.AssetImportTask(); t.filename = f; t.destination_path = D; t.destination_name = "S_Click"; t.automated = t.replace_existing = t.save = True
    tools.import_asset_tasks([t])
    return unreal.load_asset(D + "/S_Click")

def mat(name, rgb):
    p = f"{D}/{name}"
    if eal.does_asset_exist(p): return unreal.load_asset(p)
    m = tools.create_asset(name, D, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    c = unreal.MaterialEditingLibrary.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, -300, 0)
    c.set_editor_property("constant", unreal.LinearColor(*rgb, 1))
    unreal.MaterialEditingLibrary.connect_material_property(c, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    unreal.MaterialEditingLibrary.recompile_material(m); eal.save_asset(p)
    return m

def main():
    snd, white, orange = click(), mat("M_White", (4, 4, 4)), mat("M_Orange", (3, 0.6, 0.05))
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if eal.does_asset_exist(D + "/CapTest"): eal.delete_asset(D + "/CapTest")
    les.new_level(D + "/CapTest")
    V, R = unreal.Vector, unreal.Rotator
    cube, grey = unreal.load_asset("/Engine/BasicShapes/Cube"), unreal.load_asset("/Engine/BasicShapes/BasicShapeMaterial")
    def box(loc, scale, m=grey, rot=R(0, 0, 0), mob=unreal.ComponentMobility.STATIC, mesh=cube):
        a = eas.spawn_actor_from_class(unreal.StaticMeshActor, loc, rot)
        a.static_mesh_component.set_editor_property("mobility", mob)
        a.static_mesh_component.set_static_mesh(mesh); a.static_mesh_component.set_material(0, m); a.set_actor_scale3d(scale)
        return a
    sun = eas.spawn_actor_from_class(unreal.DirectionalLight, V(0, 0, 1000), R(roll=0, pitch=-40, yaw=60)); sun.light_component.set_editor_property("intensity", 8)
    sun.light_component.set_editor_property("atmosphere_sun_light", True)
    eas.spawn_actor_from_class(unreal.SkyAtmosphere, V(0, 0, 0)); sky = eas.spawn_actor_from_class(unreal.SkyLight, V(0, 0, 500)); sky.light_component.set_editor_property("real_time_capture", True)
    pp = eas.spawn_actor_from_class(unreal.PostProcessVolume, V(0, 0, 0)); pp.unbound = True
    s = pp.settings
    s.set_editor_property("override_auto_exposure_method", True); s.set_editor_property("auto_exposure_method", unreal.AutoExposureMethod.AEM_MANUAL)
    s.set_editor_property("override_auto_exposure_apply_physical_camera_exposure", True); s.set_editor_property("auto_exposure_apply_physical_camera_exposure", False)
    s.set_editor_property("override_auto_exposure_bias", True); s.set_editor_property("auto_exposure_bias", 0.0)
    s.set_editor_property("override_bloom_intensity", True); s.set_editor_property("bloom_intensity", 0.0)
    s.set_editor_property("override_vignette_intensity", True); s.set_editor_property("vignette_intensity", 0.0)
    pp.set_editor_property("settings", s)
    box(V(1500, 0, -50), V(100, 100, 1))                               # floor, top at z = 0
    import random
    rnd = random.Random(3)
    for i in range(60):                                                # trunks
        a, d = rnd.uniform(0, 6.283), rnd.uniform(1250, 2600)
        box(V(2500 + d * math.cos(a), d * math.sin(a), 400), V(0.5, 0.5, 8), mesh=unreal.load_asset("/Engine/BasicShapes/Cylinder"))
    cam = eas.spawn_actor_from_class(unreal.CameraActor, V(-900, 0, 300), R(0, 0, 0)); cam.camera_component.set_editor_property("constrain_aspect_ratio", False)
    cam.camera_component.set_editor_property("field_of_view", 60)
    walker = box(V(3400, 0, 150), V(4, 1.2, 2), orange, mob=unreal.ComponentMobility.MOVABLE); walker.set_editor_property("tags", ["Triceratops"])
    t = eas.spawn_actor_from_class(unreal.load_class(None, "/Script/DinoHunter.DinoCaptureTest"), V(100, 0, 300), R(0, 0, 0))
    bar, panel = t.get_editor_property("bar"), t.get_editor_property("panel")
    bar.set_static_mesh(cube); bar.set_material(0, white); bar.set_relative_scale3d(V(0.1, 0.2, 2)); bar.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    panel.set_static_mesh(cube); panel.set_material(0, white); panel.set_relative_scale3d(V(0.1, 4, 0.8)); panel.set_relative_location(V(0, 0, 180), False, False); panel.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    t.set_editor_property("click", snd); t.set_editor_property("view_from", cam); t.set_editor_property("walker", walker)
    eas.spawn_actor_from_class(unreal.PlayerStart, V(-600, -200, 150), R(0, 0, 0))
    les.save_current_level()
    print("saved", [a.get_name() for a in eas.get_all_level_actors()][:5], eal.list_assets(D))
main()
