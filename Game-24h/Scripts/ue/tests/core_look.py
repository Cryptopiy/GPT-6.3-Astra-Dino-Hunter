"""Look test of M_Solid / M_Leaf: dry, wet, snowy, autumn; wind and trample on grass. Pictures in Work/import/look_*.png. ARGS: {"states": [...], "only": "boulder|branch|grass", "import": false}"""
import unreal, shot, json, texlib, matlib, math
L = unreal.DinoEditorLibrary; S = "Source_Assets/coretest/"; A = "/Game/Core/Test/"
STATES = {
    "dry":    dict(Wetness=0, Puddles=0, Rain=0, SnowCover=0, Frost=0, AutumnTint=0, GrassDry=.1, GameSeconds=1.0),
    "wet":    dict(Wetness=1, Puddles=.6, Rain=.8, SnowCover=0, Frost=0, AutumnTint=0, GrassDry=.1, GameSeconds=1.3),
    "snow":   dict(Wetness=.1, Puddles=0, Rain=0, SnowCover=.75, Frost=.3, AutumnTint=.0, GrassDry=.6, GameSeconds=1.0),
    "autumn": dict(Wetness=0, Puddles=0, Rain=0, SnowCover=0, Frost=0, AutumnTint=.85, GrassDry=.7, GameSeconds=1.0)}


def assets():
    t = {n: texlib.tex(S + n + ".png", A + "T_" + n) for n in ("granite_C", "granite_N", "granite_ORM", "moss_C", "leaf_C", "leaf_N", "leaf_ORM")}
    rock = matlib.instance(A + "MI_Boulder", "/Game/Core/M_Solid", Color=t["granite_C"], Normal=t["granite_N"], ORM=t["granite_ORM"], MossColor=t["moss_C"], UseMoss=True, MossAmount=.55, Porosity=.6, DetailStrength=.6, DetailNormal=t["granite_N"], DetailTile=5.0, NormalStrength=1.2)
    ground = matlib.instance(A + "MI_Ground", "/Game/Core/M_Solid", Color=t["moss_C"], Tint=(.55, .36, .22), Normal=t["granite_N"], ORM=t["granite_ORM"], Tile=20.0, Porosity=1.0, NormalStrength=1.5)
    bark = matlib.instance(A + "MI_Twig", "/Game/Core/M_Solid", Color=t["granite_C"], Tint=(.42, .30, .20), Tile=4.0, Porosity=.8, RoughnessMul=1.0)
    kw = dict(Color=t["leaf_C"], Normal=t["leaf_N"], ORT=t["leaf_ORM"], AutumnKind=.55, PlantHeightCm=170.0, FlutterCm=1.0, Stiffness=.8)
    leaf, card = matlib.instance(A + "MI_Leaf", "/Game/Core/M_Leaf", **kw), matlib.instance(A + "MI_LeafCard", "/Game/Core/M_LeafMasked", **kw)
    grass = matlib.instance(A + "MI_Grass", "/Game/Core/M_Leaf", Color=t["leaf_C"], WindPlant=True, PlantHeightCm=45.0, Stiffness=.1, FlutterCm=.6, NormalStrength=0.0, RoughnessMul=1.1, AutumnKind=0.0)
    o = lambda **k: json.dumps(k)
    L.import_static_mesh(S + "boulder.dmesh", A + "SM_Boulder", o(materials={"Rock": rock}))
    L.import_static_mesh(S + "branch_geo.dmesh", A + "SM_BranchGeo", o(materials={"Bark": bark, "Leaf": leaf}, collision="none", df_two_sided=True, nanite_shape="area", bounds_extend=20))
    L.import_static_mesh(S + "branch_card.dmesh", A + "SM_BranchCard", o(materials={"Bark": bark, "Leaf": card}, collision="none", df_two_sided=True, nanite_shape="area", bounds_extend=20))
    L.import_static_mesh(S + "tuft.dmesh", A + "SM_Tuft", o(materials={"Leaf": grass}, collision="none", nanite_shape="area", bounds_extend=20))
    return ground


def main():
    want, only = ARGS.get("states") or list(STATES), ARGS.get("only", "")
    ground = assets() if ARGS.get("import", True) else A + "MI_Ground"
    yield "shaders"
    matlib.check(*[A + "MI_" + n for n in ("Boulder", "Ground", "Twig", "Leaf", "LeafCard", "Grass")])
    for q in ("Shadow", "GlobalIllumination", "Reflection", "PostProcess", "Texture", "Effects", "Foliage", "Shading", "ViewDistance", "AntiAliasing"): unreal.SystemLibrary.execute_console_command(None, f"sg.{q}Quality 3")
    unreal.SystemLibrary.execute_console_command(None, "r.ScreenPercentage 100")
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem); unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Engine/Maps/Entry")
    for a in eas.get_all_level_actors():
        if a.get_actor_label().startswith("T_"): eas.destroy_actor(a)
    def put(path, loc, yaw=0):
        a = eas.spawn_actor_from_object(unreal.load_asset(path), unreal.Vector(*loc), unreal.Rotator(yaw=yaw)); a.set_actor_label("T_x"); return a
    def act(cls, loc=(0, 0, 0), rot=None): a = eas.spawn_actor_from_class(cls, unreal.Vector(*loc), rot or unreal.Rotator()); a.set_actor_label("T_a"); return a
    f = put("/Engine/BasicShapes/Plane", (0, 0, 0)); f.set_actor_scale3d(unreal.Vector(80, 80, 1)); f.static_mesh_component.set_material(0, unreal.load_asset(ground))
    put(A + "SM_Boulder", (0, 0, -6), 20); put(A + "SM_Boulder", (150, 150, -14), 140).set_actor_scale3d(unreal.Vector(.7, .7, .7))
    put(A + "SM_BranchGeo", (0, 1000, 0), 90); put(A + "SM_BranchCard", (0, 1300, 0), 90)
    w = put("/Engine/BasicShapes/Cube", (420, 1100, 120)); w.set_actor_scale3d(unreal.Vector(.2, 14, 5)); w.static_mesh_component.set_material(0, unreal.load_asset(A + "MI_Twig"))
    import random; random.seed(3)
    for i in range(700 if only in ("", "grass") else 0): put(A + "SM_Tuft", (random.uniform(-150, 260), 2200 + random.uniform(-200, 200), 0), random.uniform(0, 360)).set_actor_scale3d(unreal.Vector(*[random.uniform(.8, 1.25)] * 3))
    sun = act(unreal.DirectionalLight, (0, 0, 800)); lc = sun.light_component; lc.set_intensity(7); lc.set_editor_property("atmosphere_sun_light", True); lc.set_editor_property("light_source_angle", .54)
    act(unreal.SkyAtmosphere); sk = act(unreal.SkyLight, (0, 0, 300)).light_component; sk.set_editor_property("real_time_capture", True); sk.set_intensity(1)
    pp = act(unreal.PostProcessVolume); pp.unbound = True; st = pp.settings
    for k, v in dict(auto_exposure_method=unreal.AutoExposureMethod.AEM_HISTOGRAM, auto_exposure_min_brightness=-10, auto_exposure_max_brightness=20, auto_exposure_bias=-.3, auto_exposure_speed_up=50, auto_exposure_speed_down=50).items(): st.set_editor_property("override_" + k, True); st.set_editor_property(k, v)
    pp.settings = st
    matlib.set_nature(WindSpeed=1.0, WindGust=.2, WindPhase=3.0, WindDir=(.8, .6), TrampleSize=0)
    out = ROOT + "/Work/import/look_"
    for s in want:
        matlib.set_nature(**STATES[s])
        if only in ("", "boulder"):
            sun.set_actor_rotation(unreal.Rotator(roll=0, pitch=-42, yaw=40), False)
            yield 1.5
            yield from shot.take(out + f"boulder_{s}.png", (-185, -20, 95), look_at=(0, 0, 32), fov=45, size=(1200, 900))
        if only in ("", "branch"):
            sun.set_actor_rotation(unreal.Rotator(roll=0, pitch=-24, yaw=150), False)  # behind the branch, upper left
            yield 1.5
            yield from shot.take(out + f"branch_{s}.png", (-150, 1062, 118), look_at=(0, 1062, 137), fov=48, size=(1200, 900))
            yield from shot.take(out + f"card_{s}.png", (-150, 1362, 118), look_at=(0, 1362, 137), fov=48, size=(1200, 900))
    if only in ("", "grass"):
        matlib.set_nature(**STATES["dry"]); sun.set_actor_rotation(unreal.Rotator(roll=0, pitch=-35, yaw=60), False)
        cam = dict(look_at=(40, 2200, 15), fov=60, size=(1200, 700))
        for n, k in (("calm", dict(WindSpeed=0.0)), ("wind_a", dict(WindSpeed=9.0, WindGust=.6, WindPhase=10.0, WindDir=(0, 1))), ("wind_b", dict(WindPhase=10.6)), ("storm", dict(WindSpeed=20.0, WindGust=1.0))):
            matlib.set_nature(**k); yield from shot.take(out + f"grass_{n}.png", (-330, 2200, 90), **cam)
        # a trample track along X: pushed forward, flat in the middle
        m = matlib.Mat(A + "M_TrampleStamp", shading="Unlit", usage=[]); m.out(EmissiveColor=m.hlsl("float d = abs(UV0.x - .5); float k = smoothstep(.06, .03, d); return float3(k, 0, k);")); yield from m.done()
        rt = unreal.load_asset("/Game/Core/RT_Trample"); wd = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
        unreal.RenderingLibrary.draw_material_to_render_target(wd, rt, m.asset)
        matlib.set_nature(WindSpeed=1.0, TrampleSize=800.0, TrampleOrigin=(0, 2200)); yield 1
        yield from shot.take(out + "grass_trample.png", (-330, 2200, 140), **cam)
        unreal.RenderingLibrary.clear_render_target2d(wd, rt, unreal.LinearColor(0, 0, 0, 0))
