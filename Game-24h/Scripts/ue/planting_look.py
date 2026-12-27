"""Pictures of the planting without the final map: test ground, sun, sky, ADinoForest, ADinoGroundCover in a transient empty level.
ARGS: views [names], out (folder in Work/planting/shots), data (folder with cover.bin, forest.dfor, views.json; default Content/Data), season, sun [yaw, pitch],
      cams [[name, x, y, eye, yaw, pitch, hfov], ...] metres above the ground, keep (true = scene of the last job is reused), size [w, h], stats"""
import unreal, json, os, math
import shot
DATA = ARGS.get("data", "Content/Data"); DATA = DATA if os.path.isabs(DATA) else ROOT + "/" + DATA
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem); les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)


def scene():
    les.new_level("/Temp/PlantingTest") if False else unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
    D = "/Game/Planting/Standin/SM_"
    for f in sorted(os.listdir(ROOT + "/Work/planting/meshes_ground")):
        m = unreal.load_asset(D + f[:-6]); a = eas.spawn_actor_from_object(m, unreal.Vector(0, 0, 0)); a.static_mesh_component.set_editor_property("cast_shadow", not f.startswith("water"))
    s = eas.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 0)); c = s.light_component; c.set_mobility(unreal.ComponentMobility.MOVABLE); c.set_editor_property("intensity", 9.0); c.set_editor_property("atmosphere_sun_light", True); s.set_actor_label("Sun"); c.set_editor_property("light_source_angle", .7)
    eas.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0)); k = eas.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 0)); k.light_component.set_mobility(unreal.ComponentMobility.MOVABLE); k.light_component.set_editor_property("real_time_capture", True)
    f = eas.spawn_actor_from_class(unreal.ExponentialHeightFog, unreal.Vector(0, 0, 0)); f.component.set_editor_property("fog_density", .012); f.component.set_editor_property("fog_height_falloff", .05); f.component.set_editor_property("volumetric_fog", True)
    p = eas.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0)); p.set_editor_property("unbound", True); q = p.get_editor_property("settings")
    for n, v in (("auto_exposure_method", unreal.AutoExposureMethod.AEM_MANUAL), ("auto_exposure_bias", ARGS.get("ev", 11.0)), ("auto_exposure_apply_physical_camera_exposure", False)): q.set_editor_property("override_" + n, True); q.set_editor_property(n, v)
    p.set_editor_property("settings", q)
    if hasattr(unreal, "DinoForest") and ARGS.get("forest", True):
        F = eas.spawn_actor_from_class(unreal.DinoForest, unreal.Vector(0, 0, 0))
        for n in ("forest.dfor", "forest_far.dfor"):
            if os.path.exists(DATA + "/" + n): F.load_list(DATA + "/" + n)
        print(F.describe())
    else: print("no ADinoForest in this build: only the ground cover")
    C = eas.spawn_actor_from_class(unreal.DinoGroundCover, unreal.Vector(0, 0, 0)); C.set_editor_property("data_folder", DATA); return C


def actors(c): return [a for a in eas.get_all_level_actors() if isinstance(a, c)]


def main():
    C = actors(unreal.DinoGroundCover)
    if C and ARGS.get("keep"):
        C = C[0]
        if ARGS.get("reload"): C.set_editor_property("data_folder", DATA); C.reload()
    else: C = scene()
    yield 1.0
    sun = [a for a in actors(unreal.DirectionalLight)][0]; sy, sp = ARGS.get("sun", [115, 22]); r = unreal.Rotator(roll=0, pitch=-sp, yaw=sy + 180); sun.set_actor_rotation(r, False)
    C.set_editor_property("season_override", float(ARGS.get("season", 1.2)))
    if ARGS.get("ev"): 
        p = actors(unreal.PostProcessVolume)[0]; q = p.get_editor_property("settings"); q.set_editor_property("auto_exposure_bias", ARGS["ev"]); p.set_editor_property("settings", q)
    V = json.load(open(DATA + "/views.json")); cams = []
    for n in ARGS.get("views", [] if ARGS.get("cams") else list(V)): v = V[n]; cams.append((n, v["x"], v["y"], v["z"], v["yaw"], v["pitch"], v["hfov"]))
    for n, x, y, e, yaw, pit, fov in ARGS.get("cams", []): cams.append((n, x, y, C.ground_height_at(x * 100, y * 100) / 100 + e, yaw, pit, fov))
    out = f"{ROOT}/Work/planting/shots/{ARGS.get('out', 'a')}"
    for n, x, y, z, yaw, pit, fov in cams:
        loc = (x * 100, y * 100, z * 100); C.set_editor_property("camera_override", unreal.Vector(*loc)); C.flush_at(unreal.Vector(*loc)); yield .5
        yield from shot.take(f"{out}/{n}.png", loc, rot=(pit, yaw), fov=fov, size=tuple(ARGS.get("size", [1672, 941])), warm=ARGS.get("warm", 3))
        if ARGS.get("stats"): print(n, C.get_stats())
