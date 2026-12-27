"""Build or update /Game/World/L_Reserve from Source_Assets/world. Real ground + runtime nature by default.
   python Tools/ued.py --sb <name> run Scripts/ue/world_build.py --args '{"steps":["materials","landscape","backdrop","light","views"]}' --timeout 1500
Without args everything is done. Existing materials on the landscape and the backdrop are kept (pass "reset_materials": true for the placeholders).
Lights, sky and fog are only added when the map has none. Needs DinoWorldLibrary (C++) and Source_Assets/world made by Scripts/world/gen.py."""
import unreal, json, sys, importlib
sys.path.insert(0, ROOT + "/Scripts/world")
MAP = "/Game/World/L_Reserve"
LAYERS = ["ForestFloor", "Mud", "Moss", "Grass", "Gravel", "Rock", "LakeBed"]
COL = dict(ForestFloor=(.075, .052, .032), Mud=(.045, .032, .022), Moss=(.05, .085, .025), Grass=(.10, .13, .035), Gravel=(.20, .19, .175), Rock=(.15, .15, .155), LakeBed=(.10, .10, .085))
ST = ARGS.get("steps") or ["landscape", "backdrop", "views"]
EAL, MEL, AT = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary, unreal.AssetToolsHelpers.get_asset_tools()
MP = unreal.MaterialProperty


def new_mat(path):
    if EAL.does_asset_exist(path):
        m = EAL.load_asset(path); from mat_clear import clear_graph; clear_graph(m); return m
    d, n = path.rsplit("/", 1)
    return AT.create_asset(n, d, unreal.Material, unreal.MaterialFactoryNew())


def node(m, cls, x, y, **kw):
    e = MEL.create_material_expression(m, getattr(unreal, "MaterialExpression" + cls), x, y)
    for k, v in kw.items(): e.set_editor_property(k, v)
    return e


def materials():
    """placeholders only: layer colours; the ground team replaces them"""
    con = MEL.connect_material_expressions
    m = new_mat("/Game/World/M_GroundPlaceholder"); m.set_editor_property("used_with_nanite", True); prev = None
    for i, l in enumerate(LAYERS):
        w = node(m, "LandscapeLayerSample", -900, i * 160, parameter_name=l)
        c = node(m, "Constant3Vector", -900, i * 160 + 70, constant=unreal.LinearColor(*COL[l], 1))
        a = node(m, "Multiply", -650, i * 160); con(c, "", a, "A"); con(w, "", a, "B")
        if prev is None: prev = a
        else:
            s = node(m, "Add", -450, i * 160); con(prev, "", s, "A"); con(a, "", s, "B"); prev = s
    MEL.connect_material_property(prev, "", MP.MP_BASE_COLOR)
    r = node(m, "Constant", -300, 300, r=0.9); MEL.connect_material_property(r, "", MP.MP_ROUGHNESS)
    MEL.recompile_material(m); EAL.save_loaded_asset(m)
    m = new_mat("/Game/World/M_BackdropPlaceholder"); m.set_editor_property("used_with_nanite", True)
    v = node(m, "VertexColor", -1100, 0)
    i0 = unreal.CustomInput(); i0.set_editor_property("input_name", "V")
    i1 = unreal.CustomInput(); i1.set_editor_property("input_name", "A")
    c = node(m, "Custom", -600, 0, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, code="""float3 g = float3(.055,.075,.028), f = float3(.018,.032,.013), r = float3(.17,.17,.175), s = float3(.72,.75,.80);
float3 c = lerp(g, r, V.z); c = lerp(c, f, V.y); c = lerp(c, s, smoothstep(.3,.6,V.x)); return c * lerp(.6, 1, A);""")
    c.set_editor_property("inputs", [i0, i1])
    con(v, "", c, "V"); con(v, "A", c, "A"); MEL.connect_material_property(c, "", MP.MP_BASE_COLOR)
    r = node(m, "Constant", -300, 300, r=0.92); MEL.connect_material_property(r, "", MP.MP_ROUGHNESS)
    MEL.recompile_material(m); EAL.save_loaded_asset(m)


def main():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    ground_mat, back_mat = "/Game/Ground/M_Reserve", "/Game/Ground/M_Backdrop"
    if "materials" in ST:
        ground_mat, back_mat = "/Game/World/M_GroundPlaceholder", "/Game/World/M_BackdropPlaceholder"
        materials(); yield "shaders"
    for path in (ground_mat, back_mat):
        if not EAL.does_asset_exist(path): raise RuntimeError("Missing world material "+path)
    if EAL.does_asset_exist(MAP): les.load_level(MAP)
    else:
        les.new_level(MAP); les.save_current_level()
    yield 0.5
    acts = lambda c: [a for a in eas.get_all_level_actors() if isinstance(a, c)]
    reset = ARGS.get("reset_materials", False)
    if "backdrop" in ST:
        for n in ("near", "peaks", "far"):
            f = "Source_Assets/world/backdrop_%s.dmesh" % n; p = "/Game/World/Backdrop/SM_Backdrop_" + n.capitalize()
            keep = EAL.does_asset_exist(p) and not reset
            o = {"collision": "none", "fallback_percent": 12, "df_scale": 0.15}
            if not keep: o["materials"] = {"*": back_mat}
            unreal.DinoEditorLibrary.import_static_mesh(f, p, json.dumps(o))
            lab = "Backdrop_" + n.capitalize(); a = [x for x in eas.get_all_level_actors() if x.get_actor_label() == lab]
            a = a[0] if a else eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0))
            a.set_actor_label(lab); a.static_mesh_component.set_static_mesh(EAL.load_asset(p)); a.set_folder_path("World"); yield 0.2
        print("backdrop placed")
    if "landscape" in ST:
        old = acts(unreal.Landscape); mat = None if old and not reset else EAL.load_asset(ground_mat)
        d = ROOT + "/Source_Assets/world/"
        L = unreal.DinoWorldLibrary.build_landscape(d + "height.npy", d + "layers.npy", LAYERS, 75.0, mat, ARGS.get("nanite", True))
        if not L: raise RuntimeError("Landscape import failed")
        L.set_folder_path("World"); yield 1.0
        for i in range(900):
            if unreal.DinoWorldLibrary.is_landscape_ready(L): break
            yield 1.0
        else: raise RuntimeError("Landscape not ready after 900 seconds")
        print("landscape ready after", i, "s"); yield "shaders"
    if "light" in ST and not acts(unreal.DirectionalLight):
        s = eas.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 50000), unreal.Rotator(roll=0, pitch=-32, yaw=300)); s.set_actor_label("Sun")
        c = s.light_component; c.set_mobility(unreal.ComponentMobility.MOVABLE); c.set_editor_property("atmosphere_sun_light", True); c.set_intensity(8.0)
        for k, n in ((unreal.SkyAtmosphere, "SkyAtmosphere"), (unreal.SkyLight, "SkyLight"), (unreal.ExponentialHeightFog, "HeightFog")):
            if not acts(k):
                a = eas.spawn_actor_from_class(k, unreal.Vector(0, 0, 100)); a.set_actor_label(n)
                if k is unreal.SkyLight:
                    a.light_component.set_mobility(unreal.ComponentMobility.MOVABLE); a.light_component.set_editor_property("real_time_capture", True)
                if k is unreal.ExponentialHeightFog: a.component.set_editor_property("fog_density", 0.006)
    if "views" in ST:
        with open(ROOT + "/Content/Data/views.json", encoding="utf-8") as file:
            views = json.load(file)
        have = {a.get_actor_label(): a for a in eas.get_all_level_actors()}
        for n, v in views.items():
            x, y, e, yaw, pit, fov = (v[k] for k in ("x","y","eye","yaw","pitch","hfov"))
            z = v["z"] - e
            l = "View_" + n
            a = have.get(l) or eas.spawn_actor_from_class(unreal.CameraActor, unreal.Vector(0, 0, 0)); a.set_actor_label(l); a.set_folder_path("Views")
            a.set_actor_location_and_rotation(unreal.Vector(x * 100, y * 100, (z + e) * 100), unreal.Rotator(roll=0, pitch=pit, yaw=yaw), False, True)
            a.camera_component.set_editor_property("field_of_view", fov); a.camera_component.set_editor_property("constrain_aspect_ratio", False)
            if n == "Camp":
                ps = acts(unreal.PlayerStart); ps = ps[0] if ps else eas.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0, 0, 0))
                ps.set_actor_location_and_rotation(unreal.Vector(x * 100, y * 100, z * 100 + 100), unreal.Rotator(roll=0, pitch=0, yaw=yaw), False, True)
    yield 0.5
    if not les.save_current_level(): raise RuntimeError("Could not save reserve")
    print("saved", MAP)
