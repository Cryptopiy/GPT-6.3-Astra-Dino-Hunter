"""Editor: look-dev scenes and pictures. args {"scene": "trail|shore|bar|row", "light": "overcast|morning|noon", "shots": ["a"], "nat": {"SnowCover": 1}, "tag": "x", "items": [...], "cam": [[x,y,z],[tx,ty,tz],fov] (metres)}"""
import unreal, sys, math, json, random, os
import shot
G = "/Game/Ground"; V = unreal.Vector; EAS = unreal.get_editor_subsystem(unreal.EditorActorSubsystem); EAL = unreal.EditorAssetLibrary
def sm(name, x, y, z=0., yaw=0., s=1., mat=None, pitch=0., roll=0.):
    m = unreal.load_asset(f"{G}/SM_{name}") or unreal.load_asset(f"{G}/Test/SM_{name}"); 
    if m is None: print("missing", name); return None
    a = EAS.spawn_actor_from_class(unreal.StaticMeshActor, V(x * 100, y * 100, z * 100), unreal.Rotator(roll=roll, pitch=pitch, yaw=yaw)); c = a.static_mesh_component; c.set_static_mesh(m); a.set_actor_scale3d(V(s, s, s))
    if mat: c.set_material(0, unreal.load_asset(mat))
    return a
def light(kind):
    """forest | overcast | morning | noon | snowday : dome with a sky light and a sun"""
    P = {"forest": dict(sun=(38, 40, 1.6, 12., (1, .95, .82)), hor=(.030, .045, .018), zen=(1.2, 1.28, 1.15), leaves=1., sky=1.0, fog=.015, fc=(.05, .07, .035)), "overcast": dict(sun=(55, 200, 1.0, 40., (1, 1, 1)), hor=(.75, .80, .86), zen=(1.25, 1.3, 1.38), leaves=.25, sky=1., fog=.02, fc=(.6, .66, .72)),
         "morning": dict(sun=(13, 118, 7., .7, (1, .80, .56)), hor=(.75, .68, .62), zen=(.42, .62, 1.0), leaves=.15, sky=1.0, fog=.03, fc=(.62, .56, .50)), "noon": dict(sun=(46, 165, 7., .6, (1, .96, .90)), hor=(.65, .78, .95), zen=(.28, .50, 1.0), leaves=.1, sky=1., fog=.01, fc=(.5, .6, .75)),
         "snowday": dict(sun=(30, 60, .6, 40., (1, 1, 1)), hor=(.55, .60, .68), zen=(1.1, 1.17, 1.28), leaves=.35, sky=1., fog=.04, fc=(.5, .56, .64))}[kind]
    e, yw, i, ang, col = P["sun"]; s = EAS.spawn_actor_from_class(unreal.DirectionalLight, V(0, 0, 1000), unreal.Rotator(roll=0, pitch=-e, yaw=yw + 180)); c = s.light_component; c.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE); c.set_intensity(i); c.set_editor_property("light_source_angle", ang); c.set_light_color(unreal.LinearColor(*col, 1)); c.set_editor_property("atmosphere_sun_light", False)
    d = EAS.spawn_actor_from_class(unreal.StaticMeshActor, V(0, 0, 0)); d.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Sphere")); d.set_actor_scale3d(V(3000, 3000, 3000)); m = d.static_mesh_component.create_dynamic_material_instance(0, unreal.load_asset(f"{G}/Test/M_TestSky")); d.static_mesh_component.set_editor_property("cast_shadow", False)
    L = lambda t: unreal.LinearColor(*t, 1); m.set_vector_parameter_value("Horizon", L(P["hor"])); m.set_vector_parameter_value("Zenith", L(P["zen"])); m.set_scalar_parameter_value("Leaves", P["leaves"]); a, b = math.radians(yw), math.radians(e); m.set_vector_parameter_value("GlowDir", L((math.cos(b) * math.cos(a), math.cos(b) * math.sin(a), math.sin(b)))); m.set_vector_parameter_value("Glow", L([x * i * .4 for x in col]))
    k = EAS.spawn_actor_from_class(unreal.SkyLight, V(0, 0, 500)).light_component; k.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE); k.set_editor_property("real_time_capture", True); k.set_intensity(P["sky"]); k.set_editor_property("lower_hemisphere_is_black", False)
    f = EAS.spawn_actor_from_class(unreal.ExponentialHeightFog, V(0, 0, 0)).component; f.set_editor_property("fog_density", P["fog"]); f.set_editor_property("fog_inscattering_luminance", L(P["fc"])); f.set_editor_property("start_distance", 600.)
    pp = EAS.spawn_actor_from_class(unreal.PostProcessVolume, V(0, 0, 0)); pp.set_editor_property("unbound", True); q = pp.settings
    for a, b in (("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM), ("auto_exposure_bias", ARGS.get("ev", -.5 if kind == "forest" else .2)), ("auto_exposure_speed_up", 50.), ("auto_exposure_speed_down", 50.), ("bloom_intensity", .2), ("vignette_intensity", 0.)): q.set_editor_property("override_" + a, True); q.set_editor_property(a, b)
    pp.set_editor_property("settings", q)
def nature(d):
    """test values: before MPC_Nature exists they are parameters DbgXxx of throw-away instances, afterwards the collection itself is changed in memory only"""
    p = "/Game/Core/MPC_Nature"
    if EAL.does_asset_exist(p):
        w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world(); c = unreal.load_asset(p)
        for k, v in d.items(): unreal.MaterialLibrary.set_scalar_parameter_value(w, c, k, float(v))
        return
    for a in EAS.get_all_level_actors():
        if isinstance(a, unreal.StaticMeshActor):
            c = a.static_mesh_component
            for i in range(c.get_num_materials()):
                m = c.get_material(i)
                if m and m.get_path_name().startswith(G):
                    x = c.create_dynamic_material_instance(i, m)
                    for k, v in d.items(): x.set_scalar_parameter_value("Dbg" + k, float(v))
class ground:
    def __init__(s, name):
        import array, struct
        d = open(ROOT + f"/Source_Assets/ground/mesh/{name}_z.bin", "rb").read(); s.n, s.m = struct.unpack("<ii", d[:8]); s.a = array.array("f"); s.a.frombytes(d[8:])
    def __getitem__(s, ij): i, j = ij; return s.a[max(0, min(s.n - 1, i)) * s.m + max(0, min(s.m - 1, j))]
def scene(n):
    R = random.Random(4)
    if n == "row":
        x = 0; pl = EAS.spawn_actor_from_class(unreal.StaticMeshActor, V(0, 0, 0)); pl.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Plane")); pl.set_actor_scale3d(V(200, 200, 1)); pl.static_mesh_component.set_material(0, unreal.load_asset("/Engine/BasicShapes/BasicShapeMaterial"))
        for i, it in enumerate(ARGS["items"]):
            nm, yaw = (it if isinstance(it, list) else (it, 0)); a = sm(nm, 0, 0, 0, yaw)
            if not a: continue
            o, e = a.get_actor_bounds(False); y = x + e.y / 100; a.set_actor_location(V(-o.x, y * 100 - o.y, 0), False, False); x = y + e.y / 100 + .25
        return ([-8, x / 2, 1.6], [0, x / 2, .35], 2 * math.degrees(math.atan(x * .54 / 8)))
    if n == "trail":
        Z = ground("Patch_Trail"); z = lambda x, y: float(Z[int((x + 3) / .025), int((y + 5) / .025)]); sm("Patch_Trail", 0, 0); put = lambda m, x, y, dz=0, **k: sm(m, x, -y, z(x, y) + dz, **k)      # file +Y (left) is Unreal -Y
        put("log_rotten_a", .55, -.95, -.02, yaw=52, s=.62); put("boulder_a", 3.6, -1.75, -.08, yaw=200, s=1.1); put("boulder_c", 7.6, 1.9, -.05, yaw=30, s=.8); put("boulder_b", 9., -2.9, -.1, yaw=80, s=1.6); put("log_mossy_c", 9.5, 3.4, .0, yaw=70); put("MossMound_A", 1.5, 1.35, -.02, yaw=20, s=1.1); put("MossMound_B", 2.9, 1.7, -.03, yaw=80); put("MossMound_C", .6, 1.1, -.02, yaw=140)
        for i in range(26):
            x = R.uniform(-.2, 10); y = _tc(x) + R.uniform(-.8, .8); put(f"stone_{'abcdef'[i % 6]}_nomoss", x, y, -.015, yaw=R.uniform(0, 360), s=R.uniform(.25, .75))
        for i in range(30): x = R.uniform(-.5, 9); y = _tc(x) + R.uniform(-1.6, 1.6); put(("Litter_Needles", "Litter_Twigs", "Litter_Cedar", "Litter_Needles", "Litter_Leaves")[i % 5], x, y, .004, yaw=R.uniform(0, 360), s=R.uniform(.7, 1.1))
        for i in range(12): x = R.uniform(0, 9); y = _tc(x) + R.uniform(-1.4, 1.4); put(f"branch_{'acef'[i % 4]}", x, y, .01, yaw=R.uniform(0, 360), s=R.uniform(.2, .45))
        return ([-1.2, -_tc(-1.2), .85 + z(-1.2, _tc(-1.2))], [2.4, -_tc(2.0) - .05, .02], 58)
    if n == "shore":
        Z = ground("Patch_Shore"); z = lambda x, y: float(Z[int((x + 5) / .025), int((y + 7) / .025)]); sm("Patch_Shore", 0, 0); put = lambda m, x, y, dz=0, **k: sm(m, x, -y, z(x, y) + dz, **k)
        put("boulder_a", 2.1, -1.0, -.08, yaw=20, s=1.0); put("boulder_c", 1.1, 2.6, -.08, yaw=100, s=.9); put("boulder_f", -1.9, .1, -.05, yaw=0, s=.75); put("stone_a_nomoss", .3, 1.3, -.02, yaw=40); put("stone_d_nomoss", .5, .7, 0, yaw=140); put("snag_forked", 2.75, 1.9, .02, yaw=205, s=.44)
        for i in range(8): x = R.uniform(-.8, 1.0); put(("cobble_a", "cobble_c", "Pebbles_A", "Pebbles_B")[i % 4], x, R.uniform(-4, 4), -.01, yaw=R.uniform(0, 360), s=.8)
        for i in range(18): put(f"stone_{'abcdef'[i % 6]}_nomoss", R.uniform(-.8, 1.9), R.uniform(-3, 3), -.02, yaw=R.uniform(0, 360), s=R.uniform(.25, .8))
        for i in range(14): put(("Litter_Twigs", "Litter_Needles")[i % 2], R.uniform(1.1, 4), R.uniform(-3, 3), .004, yaw=R.uniform(0, 360))
        for i in range(7): put(f"branch_{'abdf'[i % 4]}", R.uniform(.9, 3.6), R.uniform(-2.6, 2.6), .01, yaw=R.uniform(0, 360), s=R.uniform(.25, .5))
        w = EAS.spawn_actor_from_class(unreal.StaticMeshActor, V(-10000 + 0, 0, 0)); w.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Plane")); w.set_actor_scale3d(V(200, 200, 1)); w.static_mesh_component.set_material(0, unreal.load_asset(f"{G}/Test/M_TestWater")); w.static_mesh_component.set_editor_property("cast_shadow", False)
        return ([4.7, .3, 1.35], [0, -.1, .0], 60)
    if n == "bar":
        Z = ground("Patch_Bar"); z = lambda x, y: float(Z[int((x + 4) / .04), int((y + 12) / .04)]); sm("Patch_Bar", 0, 0); put = lambda m, x, y, dz=0, **k: sm(m, x, -y, z(x, y) + dz, **k)
        for i in range(110):
            r = R.random() ** .7; x = r * 22; y = R.uniform(-.55, .55) * (x + 2.5); put(("cobble_a", "cobble_b", "cobble_c", "cobble_d", "Pebbles_A", "Pebbles_B", "Pebbles_C")[i % 7], x, max(-11, min(11, y)), -.015, yaw=R.uniform(0, 360), s=R.uniform(.7, 1.2))
        put("driftwood_a", 11, 4.5, .0, yaw=65, s=.8); put("driftwood_b", 10, -3.2, .0, yaw=-100, s=.75); put("driftwood_d", 15, -6, .02, yaw=100); put("driftwood_c", 8.5, 2.4, .0, yaw=130, s=.5)
        return ([-1.5, 0, 1.2], [8, 0, .1], 60)
    if n == "ledge":
        sm("Patch_Trail", 0, 0); sm("ledge_a", 7, 1.5, -.1, yaw=170); sm("ledge_b", 8.5, -2.5, .1, yaw=185); sm("ledge_d", 11, .5, .4, yaw=178); sm("ledge_c", 5.6, -2.0, -.1, yaw=160, s=.8); sm("ledge_e", 6.2, 4.5, 0, yaw=190)
        return ([-1.5, .3, 1.6], [7, 0, .9], 60)
def _tc(x): return .55 * math.sin(x * .55 + .3) + .035 * x * abs(x) * .35
def main():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); les.new_level(f"{G}/Test/L_Tmp{random.randrange(1 << 30)}") if False else unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
    for c in (ARGS.get("cvars") or []): unreal.SystemLibrary.execute_console_command(None, c)
    n = ARGS["scene"]; loc, to, fov = scene(n); light(ARGS.get("light", {"trail": "forest", "shore": "morning"}.get(n, "overcast")))
    cams = ARGS.get("cams") or [[loc, to, fov]]; first = True
    for tag, nt in (ARGS.get("states") or {"": {}}).items():
        d = {"SnowCover": 0, "Frost": 0, "Wetness": 0, "Puddles": 0, "Rain": 0, "AutumnTint": 0, "LeafFall": 0, "GrassDry": 0}; d.update(nt); nature(d)
        yield "shaders"; yield (4.0 if first else 1.0); first = False
        for i, (l, t, f) in enumerate(cams): yield from shot.take(f"{ROOT}/Work/ground/shots/{n}{ARGS.get('tag', '')}{'_' + tag if tag else ''}{'_' + str(i) if len(cams) > 1 else ''}.png", [v * 100 for v in l], look_at=[v * 100 for v in t], fov=f, size=tuple(ARGS.get("size", (1672, 941))), warm=1.5)
