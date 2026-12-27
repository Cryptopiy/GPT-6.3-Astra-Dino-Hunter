"""Neutral stage to calibrate the skin of the animals against References/dinos/<sp>/side.png and head_side.png.  Docs/DINO_BODY.md, "Skin calibration"
    python Tools/ued.py --sb skn run Scripts/ue/skin_stage.py --args '{"shots":[{"species":"trex","view":"side","light":"ref"}],"out":"Work/skn/a"}'
view: side | head | flank | far (30 m away, 30 deg), or cam/at [m]; light: ref (white dome + soft key, grey card backdrop of 18 %), sun (low blue sky, hard warm sun), shade (sky only).
Also: coat 0..3, wet, dirt, line (cm), id, scars, size_px, mids {parameter: value} to try values without saving, film (true = tone curve of NatureDirector).
Picture <out>/<species>_<view>_<light>[_<tag>].png"""
import unreal, math
S = lambda c: unreal.get_editor_subsystem(c)
SP = dict(triceratops=unreal.DinoSpecies.TRICERATOPS, parasaurolophus=unreal.DinoSpecies.PARASAUROLOPHUS, trex=unreal.DinoSpecies.T_REX, deinonychus=unreal.DinoSpecies.DEINONYCHUS, pachycephalosaurus=unreal.DinoSpecies.PACHYCEPHALOSAURUS, ankylosaurus=unreal.DinoSpecies.ANKYLOSAURUS, gallimimus=unreal.DinoSpecies.GALLIMIMUS)
LIGHT = dict(ref=dict(sun=1.35, el=48, az=235, src=25, sky=1.0, cube=True, col=(1, .98, .95), ev=.4), sun=dict(sun=9, el=38, az=235, src=.6, sky=1.0, cube=False, col=(1, .95, .88), ev=-.9), shade=dict(sun=0.0, el=48, az=235, src=.6, sky=1.0, cube=False, col=(1, 1, 1), ev=2.0))
A = {}


def grey(a, v):
    m = a.static_mesh_component.create_dynamic_material_instance(0, unreal.load_asset("/Engine/BasicShapes/BasicShapeMaterial")); m.set_vector_parameter_value("Color", unreal.LinearColor(v, v, v, 1))


def stage():
    e = S(unreal.EditorActorSubsystem)
    for a in e.get_all_level_actors():
        if str(a.get_actor_label()).startswith("DS_") or isinstance(a, unreal.Dinosaur): e.destroy_actor(a)
    def sp(c, n, z=0): a = e.spawn_actor_from_class(c, unreal.Vector(0, 0, z)); a.set_actor_label("DS_" + n); A[n] = a; return a
    c = sp(unreal.DirectionalLight, "sun").get_component_by_class(unreal.DirectionalLightComponent); c.set_mobility(unreal.ComponentMobility.MOVABLE); c.set_editor_property("atmosphere_sun_light", True)
    sp(unreal.SkyAtmosphere, "atmo"); k = sp(unreal.SkyLight, "sky").get_component_by_class(unreal.SkyLightComponent); k.set_mobility(unreal.ComponentMobility.MOVABLE); k.set_editor_property("lower_hemisphere_is_black", False)
    pl = unreal.load_asset("/Engine/BasicShapes/Plane")
    f = e.spawn_actor_from_object(pl, unreal.Vector(0, 0, 0)); f.set_actor_label("DS_floor"); f.set_actor_scale3d(unreal.Vector(400, 400, 1)); grey(f, .18); A["floor"] = f
    p = sp(unreal.PostProcessVolume, "pp"); p.set_editor_property("unbound", True)


def post(ev, film):
    p = A["pp"]; q = p.get_editor_property("settings")
    d = dict(auto_exposure_method=unreal.AutoExposureMethod.AEM_MANUAL, auto_exposure_bias=ev, auto_exposure_apply_physical_camera_exposure=False, vignette_intensity=0.0, bloom_intensity=.1)
    if film: d.update(film_slope=.84, film_toe=.5, film_shoulder=.28, film_black_clip=0.0, film_white_clip=.04, expand_gamut=.4, blue_correction=.6)
    for n, v in d.items(): q.set_editor_property("override_" + n, True); q.set_editor_property(n, v)
    p.set_editor_property("settings", q)


def light(L):
    s = A["sun"]; s.set_actor_rotation(unreal.Rotator(roll=0, pitch=-L["el"], yaw=L["az"] + 180), False); c = s.get_component_by_class(unreal.DirectionalLightComponent)
    c.set_editor_property("intensity", max(L["sun"], .0001)); c.set_editor_property("light_source_angle", L["src"]); c.set_light_color(unreal.LinearColor(*L["col"], 1)); c.set_editor_property("atmosphere_sun_light", not L["cube"])
    k = A["sky"].get_component_by_class(unreal.SkyLightComponent); k.set_editor_property("real_time_capture", not L["cube"])
    k.set_editor_property("source_type", unreal.SkyLightSourceType.SLS_SPECIFIED_CUBEMAP if L["cube"] else unreal.SkyLightSourceType.SLS_CAPTURED_SCENE)
    if L["cube"]: k.set_editor_property("cubemap", unreal.load_asset("/Engine/EngineResources/GrayLightTextureCube"))
    k.set_editor_property("intensity", L["sky"]); k.recapture_sky(); A["atmo"].set_actor_hidden_in_game(L["cube"]); A["atmo"].set_is_temporarily_hidden_in_editor(L["cube"])


def main():
    unreal.SystemLibrary.execute_console_command(None, 'r.Streaming.FullyLoadUsedTextures 1'); stage(); yield .5; e = S(unreal.EditorActorSubsystem); import shot
    for d in ARGS["shots"]:
        n = d.get("light", "ref"); L = dict(LIGHT[n]); L.update(d.get("lamp", {}))
        if n == "shade": L["sun"] = .0
        light(L); post(L["ev"] + d.get("ev", 0), d.get("film", ARGS.get("film", True)))
        a = e.spawn_actor_from_class(unreal.Dinosaur, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0)); sp = d["species"]
        a.dev_setup(SP[sp], d.get("id", 3), d.get("age", 1.0), 1.0, d.get("coat", 0), d.get("scars", 0.0)); a.dev_skin(d.get("wet", 0.0), d.get("dirt", .3), d.get("line", 0.0), 0.0)
        b = a.get_editor_property("body")
        for m in b.get_materials():
            for k, v in {**ARGS.get("mids", {}), **d.get("mids", {})}.items():
                if isinstance(m, unreal.MaterialInstanceDynamic): (m.set_vector_parameter_value(k, unreal.LinearColor(*v)) if isinstance(v, list) else m.set_scalar_parameter_value(k, v))
        yield .3
        bb = unreal.SystemLibrary.get_component_bounds(b); o, x = bb[0], bb[1]; o = [o.x, o.y, o.z]; x = [x.x, x.y, x.z]; v = d.get("view", "side"); fov = 14
        h = a.dev_organ("brain") if v == "head" else None
        W = max(x[0], x[2] * 1.75) / 1.15; D = W / math.tan(math.radians(fov / 2)) * 1.12
        if "cam" in d: c, t, fov = [q * 100 for q in d["cam"]], [q * 100 for q in d["at"]], d.get("fov", 30)
        elif v == "head": r = d.get("r", x[0] * (.24 if sp == 'triceratops' else .17)); D = r / math.tan(math.radians(9)); t = [h.x + r * (.1 if sp == 'triceratops' else .25), 0, h.z - r * .15]; c = [t[0] + D * .42, -D * .9, t[2] + D * .06]; fov = 18
        elif v == "flank": t = [o[0] + x[0] * .1, 0, o[2]]; c = [t[0], -max(300, x[1] + 200), t[2] + 40]; fov = 40
        elif v == "far": t = o; c = [o[0], -3000, 170]; fov = 40
        else: D *= 1.1; q = o[0] + x[0] * .06; t = [q, 0, o[2] * .97]; c = [q, -D, o[2] * 1.08]
        bg = e.spawn_actor_from_object(unreal.load_asset("/Engine/BasicShapes/Plane"), unreal.Vector(0, 900, 0)); bg.set_actor_label("DS_bg"); bg.set_actor_rotation(unreal.Rotator(roll=-90, pitch=0, yaw=0), False); bg.set_actor_scale3d(unreal.Vector(400, 400, 1)); grey(bg, .18)
        if n != "ref": bg.set_actor_location(unreal.Vector(0, 6000, 0), False, False)
        yield from shot.take(f"{ROOT}/{ARGS.get('out', 'Work/skn/stage')}/{sp}_{v}_{n}{'_' + d['tag'] if d.get('tag') else ''}.png", c, look_at=t, fov=fov, size=tuple(d.get("size_px", ARGS.get("size_px", (1600, 900)))), warm=d.get("warm", 3.0))
        e.destroy_actor(a); e.destroy_actor(bg)
