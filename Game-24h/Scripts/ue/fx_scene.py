"""Look-dev stage of the fx team: flat grounds, sun, sky, helpers. import fx_scene as S"""
import unreal, math
import matlib, shot
G = "/Game/Fx/"; V = unreal.Vector
EAS = lambda: unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
W = lambda: unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
F = unreal.DinoFxTest if hasattr(unreal, "DinoFxTest") else None
SURF = {"Forest": "FOREST_FLOOR", "Mud": "MUD", "Moss": "MOSS", "Grass": "GRASS", "Gravel": "GRAVEL", "LakeBed": "LAKE_BED", "Snow": "SNOW", "Water": "WATER", "Rock": "ROCK", "Wood": "WOOD", "Flesh": "FLESH", "Bone": "BONE", "Armour": "ARMOUR"}
def surf(n): return getattr(unreal.DinoSurface, SURF[n])
def sp(n): return getattr(unreal.DinoSpecies, n)
STATE = {}

def stage(ground="Mud", size=60):
    """new empty level with a plane of `size` metres. ground: a name of MI_Test* or a material path"""
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).new_level("/Temp/FxStage")
    a = EAS(); pl = a.spawn_actor_from_class(unreal.StaticMeshActor, V(0, 0, 0)); c = pl.static_mesh_component; c.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Plane")); pl.set_actor_scale3d(V(size, size, 1))
    c.set_material(0, unreal.load_asset(ground if "/" in ground else G + f"Test/MI_Test{ground}")); STATE["plane"] = c
    s = a.spawn_actor_from_class(unreal.DirectionalLight, V(0, 0, 500)); l = s.get_component_by_class(unreal.DirectionalLightComponent); l.set_mobility(unreal.ComponentMobility.MOVABLE)
    l.set_editor_property("atmosphere_sun_light", True); STATE["sun"] = (s, l)
    a.spawn_actor_from_class(unreal.SkyAtmosphere, V(0, 0, 0)); k = a.spawn_actor_from_class(unreal.SkyLight, V(0, 0, 300)); kc = k.get_component_by_class(unreal.SkyLightComponent); kc.set_mobility(unreal.ComponentMobility.MOVABLE); kc.set_editor_property("real_time_capture", True); STATE["sky"] = kc
    f = a.spawn_actor_from_class(unreal.ExponentialHeightFog, V(0, 0, 0)); fc = f.get_component_by_class(unreal.ExponentialHeightFogComponent); fc.set_editor_property("fog_density", .006); fc.set_editor_property("volumetric_fog", True); STATE["fog"] = fc
    p = a.spawn_actor_from_class(unreal.PostProcessVolume, V(0, 0, 0)); p.set_editor_property("unbound", True); STATE["pp"] = p
    light("morning")

def expose(ev):
    p = STATE["pp"]; q = p.get_editor_property("settings")
    for k, v in dict(auto_exposure_method=unreal.AutoExposureMethod.AEM_MANUAL, auto_exposure_apply_physical_camera_exposure=False, auto_exposure_bias=float(-ev + 0.0)).items(): q.set_editor_property("override_" + k, True); q.set_editor_property(k, v)
    p.set_editor_property("settings", q)

LIGHTS = {  # azimuth (yaw towards the sun), elevation, lux, temperature, exposure value, sky factor, daylight
    "morning": (120, 24, 42000, 4900, 12.6, 1.0, 1.0), "low": (70, 9, 14000, 3700, 10.9, 1.2, .8), "noon": (180, 52, 100000, 5700, 14.0, 1.0, 1.0), "overcast": (150, 48, 900, 6500, 10.6, 2.6, .8), "night": (150, 40, .30, 7500, -1.2, 1.0, .02), "back": (12, 13, 24000, 4200, 11.4, 1.1, .9)}
def light(name, ev=None):
    az, el, lux, kel, e, sky, day = LIGHTS[name]; s, l = STATE["sun"]; s.set_actor_rotation(unreal.Rotator(roll=0, pitch=-el, yaw=az + 180), False); l.set_intensity(lux); l.set_editor_property("use_temperature", True); l.set_editor_property("temperature", kel)
    l.set_editor_property("light_source_angle", 24.0 if name == "overcast" else .55); STATE["sky"].set_intensity(sky); expose(e if ev is None else ev)
    a, b = math.radians(az), math.radians(el); d = (math.cos(b) * math.cos(a), math.cos(b) * math.sin(a), math.sin(b)); matlib.set_nature(SunDir=(d[0] if name != "overcast" else 0, d[1] if name != "overcast" else 0, d[2] if name != "overcast" else 1), Daylight=day, SunElevation=el, WindDir=(.3, 1, 0), WindSpeed=1.5)

def weather(Wetness=0, Puddles=0, Rain=0, SnowCover=0, Frost=0, **k): matlib.set_nature(Wetness=Wetness, Puddles=Puddles, Rain=Rain, SnowCover=SnowCover, Frost=Frost, SnowFall=0, **k)
def ground(n): STATE["plane"].set_material(0, unreal.load_asset(G + f"Test/MI_Test{n}"))
def track(species, x, y, yaw, length, ground, left=False, fore=False, hunter=False, speed=1.7, animal=1): return F.track(W(), sp(species), hunter, left, fore, V(x, y, 0), V(0, 0, 1), yaw, length, speed, surf(ground), animal)
def adv(t, cam=(0, 0, 150), step=1 / 60): F.advance(W(), t, V(*cam), step)
