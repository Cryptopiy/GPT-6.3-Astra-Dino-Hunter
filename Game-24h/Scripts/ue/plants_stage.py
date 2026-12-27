"""Look-dev pictures. args: {"set":"single","plants":["SM_X",...],"light":"over|morning|gray","out":"Work/plants/x_{}.png","nature":{...},"cam":[dist,height_factor],"size":[1600,900]}"""
import math, random
import unreal, shot, plants_lib as pl
EAL = unreal.EditorAssetLibrary
LV = "/Game/Plants/Dev/L_Stage"
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem); les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)

def spawn(cls, loc=(0, 0, 0), rot=(0, 0, 0)): return eas.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(roll=rot[2], pitch=rot[0], yaw=rot[1]))
def light(kind):
    """sun yaw/pitch: direction the light travels"""
    K = {"over": dict(lux=9000, pitch=-52, yaw=200, sky=3.2, ang=14, fog=.012, col=(1, .96, .9), ev=(10.4, 10.4)),
         "morning": dict(lux=42000, pitch=-17, yaw=205, sky=1.3, ang=.8, fog=.03, col=(1, .86, .68), ev=(11.4, 11.4)),
         "side": dict(lux=60000, pitch=-35, yaw=60, sky=1.2, ang=.6, fog=.01, col=(1, .95, .88), ev=(12.6, 12.6)),
         "gray": dict(lux=22000, pitch=-50, yaw=130, sky=2.6, ang=8, fog=.0, col=(1, .98, .95), ev=(11.7, 11.7)),
         "dusk": dict(lux=1500, pitch=-30, yaw=205, sky=2.2, ang=20, fog=.02, col=(.75, .82, 1), ev=(8.2, 8.2))}[kind]
    K.update(ARGS.get("lightset", {}))
    s = spawn(unreal.DirectionalLight, (0, 0, 500), (K["pitch"], K["yaw"], 0)); c = s.light_component; c.set_mobility(unreal.ComponentMobility.MOVABLE); c.set_intensity(K["lux"]); c.set_light_color(unreal.LinearColor(*K["col"], 1)); c.set_editor_property("light_source_angle", K["ang"]); c.set_editor_property("atmosphere_sun_light", True)
    spawn(unreal.SkyAtmosphere); k = spawn(unreal.SkyLight).light_component; k.set_mobility(unreal.ComponentMobility.MOVABLE); k.set_editor_property("real_time_capture", True); k.set_intensity(K["sky"])
    if K["fog"]:
        f = spawn(unreal.ExponentialHeightFog).component; f.set_editor_property("fog_density", K["fog"]); f.set_editor_property("enable_volumetric_fog", True)
    p = spawn(unreal.PostProcessVolume); p.set_editor_property("unbound", True); q = p.get_editor_property("settings")
    for n, v in (("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM), ("auto_exposure_min_brightness", K["ev"][0]), ("auto_exposure_max_brightness", K["ev"][1]), ("auto_exposure_bias", ARGS.get("ev", 0.0)), ("motion_blur_amount", 0.0), ("vignette_intensity", 0.2)): q.set_editor_property("override_" + n, True); q.set_editor_property(n, v)
    p.set_editor_property("settings", q)

def ground(color=(.045, .032, .022), z=0, size=60):
    m = pl.EAL.load_asset("/Game/Plants/Dev/M_Ground") if EAL.does_asset_exist("/Game/Plants/Dev/M_Ground") else None
    if not m:
        m = pl.TOOLS.create_asset("M_Ground", "/Game/Plants/Dev", unreal.Material, unreal.MaterialFactoryNew()); b = pl.B(m); v = b.e("VectorParameter", parameter_name="Color", default_value=unreal.LinearColor(*color, 1)); pl.MEL.connect_material_property(v, "", unreal.MaterialProperty.MP_BASE_COLOR); r = b.e("Constant", r=.9); pl.MEL.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS); pl.MEL.recompile_material(m); EAL.save_loaded_asset(m)
    a = spawn(unreal.StaticMeshActor, (0, 0, z)); a.static_mesh_component.set_static_mesh(EAL.load_asset("/Engine/BasicShapes/Plane")); a.set_actor_scale3d(unreal.Vector(size, size, 1)); a.static_mesh_component.set_material(0, m); return a

def plant(name, loc=(0, 0, 0), yaw=0, sc=1.0):
    m = EAL.load_asset("/Game/Plants/Meshes/" + name)
    if not m: print("no mesh", name); return None
    a = spawn(unreal.StaticMeshActor, loc, (0, yaw, 0)); a.static_mesh_component.set_static_mesh(m); a.set_actor_scale3d(unreal.Vector(sc, sc, sc)); return a

def fresh():
    les.new_level(LV) if not EAL.does_asset_exist(LV) else les.load_level(LV)
    for a in eas.get_all_level_actors(): eas.destroy_actor(a)

def main():
    fresh(); light(ARGS.get("light", "gray")); nat = dict(WindSpeed=1.5, WindPhase=10.0); nat.update(ARGS.get("nature", {})); pl.set_nature(**nat); ground()
    size = tuple(ARGS.get("size", (1200, 900)))
    if ARGS.get("row"):                       # several plants side by side in one picture
        x = 0; gap = ARGS.get("gap", 1.25); acts = []
        for n in ARGS["plants"]:
            m = EAL.load_asset("/Game/Plants/Meshes/" + n)
            if not m: print("no mesh", n); continue
            b = m.get_bounding_box(); w = max(b.max.y - b.min.y, b.max.x - b.min.x) * .5 - 25; x += w * gap; plant(n, (0, x, 0)); acts.append((x, b.max.z - 25)); x += w * gap
        h = max(a[1] for a in acts); fov = ARGS.get("fov", 30); d = max(x * .5 / math.tan(math.radians(fov / 2)), h * size[0] / size[1] * .62 / math.tan(math.radians(fov / 2))) * ARGS.get("dist", 1.05); el = math.radians(ARGS.get("elev", 14))
        yield from shot.take(ROOT + "/" + ARGS["out"].format("row"), (-d * math.cos(el), x / 2, h * .45 + d * math.sin(el)), look_at=(0, x / 2, h * .42), fov=fov, size=size); return
    for n in ARGS["plants"]:
        a = plant(n)
        if not a: continue
        b = a.static_mesh_component.static_mesh.get_bounding_box(); h = b.max.z - 25; w = max(b.max.y - b.min.y, b.max.x - b.min.x) - 50; fov = ARGS.get("fov", 35); r = max(w * .5, h * .5 * size[0] / size[1]) * ARGS.get("dist", 1.0) * 1.1; d = r / math.tan(math.radians(fov / 2)); el = math.radians(ARGS.get("elev", 16)); off = ARGS.get("aim", .45)
        yield from shot.take(ROOT + "/" + ARGS["out"].format(n), (-d * math.cos(el), 0, h * off + d * math.sin(el)), look_at=(0, 0, h * off), fov=fov, size=size); eas.destroy_actor(a)
