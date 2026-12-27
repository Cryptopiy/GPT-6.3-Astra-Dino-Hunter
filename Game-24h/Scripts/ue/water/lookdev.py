"""Pictures of the test map. ARGS: {"views": ["lake"], "cond": ["morning"], "tag": "a", "size": [1600, 900], "legs": false, "seq": 0, "step": 0.0667, "settle": 3.0, "map": "/Game/Water/L_WaterTest"}
Conditions set sun, fog and MPC_Nature numbers by hand (the nature team's director is not needed here)."""
import unreal, json, shot, math, time
C = {   # azimuth, elevation, lux, sky, fog density, fog colour scale, ev, MPC
    "morning": dict(az=112, el=9, lux=25, fog=0.03, wind=0.8, cloud=False),
    "noon": dict(az=185, el=43, lux=100, fog=0.006, wind=3.0),
    "breeze": dict(az=150, el=30, lux=80, fog=0.006, wind=5.5),
    "evening": dict(az=245, el=5, lux=14, fog=0.015, wind=1.5),
    "storm": dict(az=200, el=35, lux=5, fog=0.05, wind=13.0, m=dict(Rain=1.0, Wetness=1.0)),
    "rain": dict(az=200, el=40, lux=8, fog=0.03, wind=2.0, m=dict(Rain=0.7, Wetness=1.0)),
    "winter": dict(az=250, el=2.0, lux=3, fog=0.02, wind=0.5, m=dict(IceCover=0.55, SnowCover=0.7, Frost=0.5)),
    "moon": dict(az=210, el=32, lux=0.35, fog=0.02, wind=1.0, m=dict(Daylight=0.03), ev=2.0),
}
def actor(cls, label=None):
    for a in unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors():
        if a.get_class().get_name() == cls and (label is None or a.get_actor_label() == label): return a

def setup(name, W):
    c = C[name]; s = actor("DirectionalLight"); el, az = math.radians(c["el"]), math.radians(c["az"])
    s.set_actor_rotation(unreal.Rotator(roll=0, pitch=-c["el"], yaw=c["az"] + 180), False); s.light_component.set_intensity(c["lux"]); s.light_component.set_editor_property("light_source_angle", 0.53)
    f = actor("ExponentialHeightFog").component; f.set_editor_property("fog_density", c["fog"]); f.set_editor_property("fog_height_falloff", 0.05 if c["fog"] > .02 else .2); f.set_editor_property("enable_volumetric_fog", True)
    pp = actor("PostProcessVolume"); st = pp.settings
    for k, v in dict(override_auto_exposure_method=True, auto_exposure_method=unreal.AutoExposureMethod.AEM_HISTOGRAM, override_auto_exposure_bias=True, auto_exposure_bias=c.get("ev", 0) - (2.5 if c["lux"] < 1 else 0.3),
                     override_auto_exposure_speed_up=True, auto_exposure_speed_up=20, override_auto_exposure_speed_down=True, auto_exposure_speed_down=20).items(): st.set_editor_property(k, v)
    pp.set_editor_property("settings", st)
    m = unreal.load_asset("/Game/Core/MPC_Nature") if unreal.EditorAssetLibrary.does_asset_exist("/Game/Core/MPC_Nature") else None
    v = dict(Rain=0, Wetness=0, IceCover=0, SnowCover=0, Frost=0, Daylight=1, WindSpeed=c["wind"]); v.update(c.get("m", {}))
    sun = (math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el))
    if m:
        for k, q in v.items(): unreal.MaterialLibrary.set_scalar_parameter_value(W, m, k, q)
        unreal.MaterialLibrary.set_vector_parameter_value(W, m, "SunDir", unreal.LinearColor(*sun, 0)); unreal.MaterialLibrary.set_vector_parameter_value(W, m, "WindDir", unreal.LinearColor(-0.45, 0.89, 0, 0))
    else:
        for a in ("M_Water",): 
            w = unreal.load_asset("/Game/Water/MI_WaterTest")
            for k, q in v.items(): unreal.MaterialEditingLibrary.set_material_instance_scalar_parameter_value(w, k, q)
            unreal.MaterialEditingLibrary.set_material_instance_vector_parameter_value(w, "SunDir", unreal.LinearColor(*sun, 0)); unreal.MaterialEditingLibrary.update_material_instance(w)
    return c

def main():
    mp = ARGS.get("map", "/Game/Water/L_WaterTest"); ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem); les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if ues.get_editor_world().get_path_name().split(".")[0] != mp: les.load_level(mp); yield 1.0
    W = ues.get_editor_world(); sub = unreal.SubsystemBlueprintLibrary.get_world_subsystem(W, unreal.DinoWaterSubsystem)
    print("data", sub.has_data())
    for k, v in (ARGS.get("cvar") or {}).items(): unreal.SystemLibrary.execute_console_command(W, f"{k} {v}")
    V = json.load(open(ROOT + "/Work/water/world/views.json")); size = ARGS.get("size", [1600, 900])
    for cn in ARGS.get("cond", ["morning"]):
        c = setup(cn, W); sub.set_test_wind(c["wind"]); yield 2.0
        for vn in ARGS.get("views", ["lake"]):
            v = V[vn]; loc = v["loc"]; sub.set_focus(unreal.Vector(*loc), True)
            y, p = math.radians(v["yaw"]), math.radians(v["pitch"])
            sub.set_manual(True); n = ARGS.get("seq", 0); st = ARGS.get("step", 1 / 15)
            legs = legpath(loc, v, ARGS.get("legs"), sub) if ARGS.get("legs") else None
            t = 0.0
            for i in range(int(ARGS.get("settle", 3.0) * 60)):
                if legs: legs(t, 1 / 60)
                sub.step(1 / 60); t += 1 / 60
                if i % 4 == 0: yield
            for i in range(max(n, 1)):
                nm = f"{ROOT}/Work/water/shots/{ARGS.get('tag','a')}_{vn}_{cn}" + (f"_{i:02d}" if n else "") + ".png"
                yield from shot.take(nm, tuple(loc), rot=(v["pitch"], v["yaw"]), fov=v["fov"], size=tuple(size), warm=0.8 if n else 1.5, compile_first=(i == 0))
                for q in range(max(1, round(st * 60))):
                    if legs: legs(t, 1 / 60)
                    sub.step(1 / 60); t += 1 / 60
            sub.set_manual(False)

LEG = []
def legpath(loc, v, spec, sub):
    """stand-in animal: four vertical cylinders. spec {"dist": m ahead, "side": m, "speed": m/s, "dir": yaw relative to the view, "r": radius cm, "len": m between fore and hind}"""
    global LEG
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if a.get_actor_label().startswith("TestLeg"): eas.destroy_actor(a)
    y = math.radians(v["yaw"]); cx = loc[0] / 100 + spec["dist"] * math.cos(y) - spec.get("side", 0) * math.sin(y); cy = loc[1] / 100 + spec["dist"] * math.sin(y) + spec.get("side", 0) * math.cos(y)
    d = y + math.radians(spec.get("dir", 90)); fw, sd = (math.cos(d), math.sin(d)), (-math.sin(d), math.cos(d)); r = spec.get("r", 22); L = spec.get("len", 2.6); S = spec.get("speed", 0.0)
    cyl = unreal.load_asset("/Engine/BasicShapes/Cylinder"); acts = []
    for i in range(4):
        a = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0)); a.set_actor_label(f"TestLeg{i}"); a.static_mesh_component.set_static_mesh(cyl); a.set_actor_scale3d(unreal.Vector(r / 50, r / 50, 2.4)); acts.append(a)
    T0 = spec.get("t0", 0.0); prev = {}
    def go(t, dt):
        for i, a in enumerate(acts):
            fore, left = i // 2, i % 2; base = (0.5 - fore) * L; lat = (0.45 if left else -0.45) * (1 + r / 60)
            stride = 1.5; ph = (t * S / stride + (0.0 if fore ^ left else 0.5)) % 1.0
            if S > 0: st = 0.65; sw = ph > st; q = (stride * st * 0.5 - ph * stride) if not sw else (-stride * st * 0.5 + (ph - st) / (1 - st) * stride * st); lift = math.sin((ph - st) / (1 - st) * math.pi) * 0.42 if sw else 0.0
            else: q = 0; lift = 0; sw = False
            bx = S * (t - T0) + base + q; x, yy = cx + fw[0] * bx + sd[0] * lat, cy + fw[1] * bx + sd[1] * lat
            P = unreal.Vector(x * 100, yy * 100, 0); w = sub.water_at(P); gz = w.surface_z - max(w.depth, 0) + lift * 100
            a.set_actor_location(unreal.Vector(x * 100, yy * 100, gz + 120), False, False)
            o = prev.get(i, (P, sw)); vel = unreal.Vector((P.x - o[0].x) / dt, (P.y - o[0].y) / dt, 0)
            if abs(vel.x) + abs(vel.y) > 2000: vel = unreal.Vector(0, 0, 0)
            if w.water and gz < w.surface_z: sub.add_disturbance(unreal.Vector(P.x, P.y, w.surface_z), r, 1.0, vel)
            if o[1] and not sw and S > 0: sub.splash(unreal.Vector(P.x, P.y, w.surface_z), r, 120 + 90 * S, unreal.Vector(fw[0], fw[1], 0))
            prev[i] = (P, sw)
    return go
