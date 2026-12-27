"""Pictures of animals in the editor with a neutral daylight stage.  Docs/DINO_BODY.md
    python Tools/ued.py --sb bod run Scripts/ue/dino_stage.py --args '{"shots":[{"name":"side","species":"triceratops"}]}'
A shot: name, species, id, age, size, coat, scars, wet, dirt, line (water line cm), seconds (blood runs), fire [[organ or [x,y,z] bind cm, azimuth of the shooter deg, elevation], ...],
        view "side|front|tq|head|flank|eye|feet|wound" or cam [x,y,z] + at [x,y,z] (model metres, Unreal space), fov, light "soft|sun|low|back", size [w,h], actors: several such dicts with "pos".
Pictures -> Work/body/shots/<name>.png"""
import unreal, math, json, shot
S = lambda c: unreal.get_editor_subsystem(c)
SP = dict(triceratops=unreal.DinoSpecies.TRICERATOPS, parasaurolophus=unreal.DinoSpecies.PARASAUROLOPHUS, trex=unreal.DinoSpecies.T_REX, deinonychus=unreal.DinoSpecies.DEINONYCHUS, pachycephalosaurus=unreal.DinoSpecies.PACHYCEPHALOSAURUS, ankylosaurus=unreal.DinoSpecies.ANKYLOSAURUS, gallimimus=unreal.DinoSpecies.GALLIMIMUS)
LIGHT = dict(soft=dict(sun=1.6, el=52, az=200, sky=1.5, src=18.0), sun=dict(sun=7.0, el=42, az=225, sky=1.0, src=.6), low=dict(sun=6.0, el=9, az=250, sky=.8, src=.6), back=dict(sun=6.0, el=24, az=70, sky=1.0, src=.6))
A = {}


def _tp(a): X = a.get_actor_transform(); return lambda v: unreal.MathLibrary.transform_location(X, v)


def stage():
    S(unreal.LevelEditorSubsystem).new_level("/Game/Dinos/Core/L_DinoStage_tmp") if False else None
    e = S(unreal.EditorActorSubsystem); w = S(unreal.UnrealEditorSubsystem).get_editor_world()
    for a in e.get_all_level_actors():
        if str(a.get_actor_label()).startswith("DS_") or isinstance(a, unreal.Dinosaur): e.destroy_actor(a)
    def sp(c, n, z=0): a = e.spawn_actor_from_class(c, unreal.Vector(0, 0, z)); a.set_actor_label("DS_" + n); A[n] = a; return a
    s = sp(unreal.DirectionalLight, "sun"); c = s.get_component_by_class(unreal.DirectionalLightComponent); c.set_mobility(unreal.ComponentMobility.MOVABLE); c.set_editor_property("atmosphere_sun_light", True)
    sp(unreal.SkyAtmosphere, "atmo"); k = sp(unreal.SkyLight, "sky").get_component_by_class(unreal.SkyLightComponent); k.set_mobility(unreal.ComponentMobility.MOVABLE); k.set_editor_property("real_time_capture", True)
    f = e.spawn_actor_from_object(unreal.load_asset("/Engine/BasicShapes/Plane"), unreal.Vector(0, 0, 0)); f.set_actor_label("DS_floor"); f.set_actor_scale3d(unreal.Vector(400, 400, 1)); f.static_mesh_component.set_material(0, unreal.load_asset("/Engine/BasicShapes/BasicShapeMaterial")); A["floor"] = f
    p = sp(unreal.PostProcessVolume, "pp"); p.set_editor_property("unbound", True); q = p.get_editor_property("settings")
    for n, v in dict(auto_exposure_method=unreal.AutoExposureMethod.AEM_MANUAL, auto_exposure_bias=0.0, auto_exposure_apply_physical_camera_exposure=False, vignette_intensity=0.0, bloom_intensity=.15).items(): q.set_editor_property("override_" + n, True); q.set_editor_property(n, v)
    p.set_editor_property("settings", q)


def light(n):
    L = LIGHT[n]; s = A["sun"]; s.set_actor_rotation(unreal.Rotator(roll=0, pitch=-L["el"], yaw=L["az"] + 180), False); c = s.get_component_by_class(unreal.DirectionalLightComponent); c.set_editor_property("intensity", L["sun"]); c.set_editor_property("light_source_angle", L["src"])
    A["sky"].get_component_by_class(unreal.SkyLightComponent).set_editor_property("intensity", L["sky"])


def animal(d):
    e = S(unreal.EditorActorSubsystem); a = e.spawn_actor_from_class(unreal.Dinosaur, unreal.Vector(*d.get("pos", (0, 0, 0))), unreal.Rotator(0, 0, d.get("yaw", 0)))
    a.dev_setup(SP[d["species"]], d.get("id", 1), d.get("age", 1.0), d.get("size", 1.0), d.get("coat", 0), d.get("scars", 0.0)); b = a.get_editor_property("body")
    for f in d.get("fire", []):
        t = a.dev_organ(f[0]) if isinstance(f[0], str) else _tp(a)(unreal.Vector(*f[0])); az, el = math.radians(f[1]), math.radians(f[2] if len(f) > 2 else 0)
        o = unreal.Vector(math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)); r = a.dev_shoot(t + o * 3000.0, t); print("  shot:", r); d.setdefault("_hits", []).append(r)
    a.dev_skin(d.get("wet", 0.0), d.get("dirt", .35), d.get("line", 0.0), d.get("seconds", 0.0)); return a


def view(v, a, s):
    T = _tp(a); P = lambda x, y, z: T(unreal.Vector(x * 100, y * 100, z * 100)); h = lambda n: a.dev_organ(n)
    # left side of the animal = -Y; the references look at it from the left (snout to the left)
    R = dict(side=((1.0, -19, 1.7), (.85, 0, 1.65), 26), front=((16, 0, 1.8), (0, 0, 1.75), 16), tq=((11, -9, 2.2), (1.2, 0, 1.6), 30), back=((-15, 0, 2), (0, 0, 1.7), 18), head=((6.3, -4.2, 2.5), (4.1, 0, 2.35), 34), flank=((1.2, -4.0, 2.1), (1.2, 0, 2.0), 26), eye=((4.7, -1.55, 2.32), (4.12, -.42, 2.27), 22), feet=((2.4, -4, .5), (1.6, -.7, .45), 40))[v]
    return P(*[x * s for x in R[0]]), P(*[x * s for x in R[1]]), R[2]


def main():
    stage(); yield 1.0; e = S(unreal.EditorActorSubsystem)
    for d in ARGS["shots"]:
        light(d.get("light", "soft")); L = [animal(x) for x in d.get("actors", [d])]; a = L[0]; k = d.get("scale", 1.0)
        if "cam" in d: T = _tp(a); c, t, fov = T(unreal.Vector(*[x * 100 for x in d["cam"]])), T(unreal.Vector(*[x * 100 for x in d["at"]])), 30
        elif d.get("view") == "wound":
            import re
            r = d.get("actors", [d])[0]["_hits"][d.get("hit", 0)]; m = [float(x) for x in re.findall(r"-?\d+\.?\d*", r.split("on")[0])][:3]; t = unreal.Vector(*m); dirn = math.radians(d.get("cam_az", -90)); c = t + unreal.Vector(math.cos(dirn), math.sin(dirn), .12) * d.get("dist", 160.0); t = t + unreal.Vector(0, 0, d.get("drop", -18.0)); fov = 30
        else: c, t, fov = view(d.get("view", "side"), a, k)
        fov = d.get("fov", fov); yield "shaders"
        yield from shot.take(f"{ROOT}/Work/body/shots/{d['name']}.png", (c.x, c.y, c.z), look_at=(t.x, t.y, t.z), fov=fov, size=tuple(d.get("size_px", (1600, 900))), warm=d.get("warm", 2.5))
        if not d.get("keep"): [e.destroy_actor(x) for x in L]
