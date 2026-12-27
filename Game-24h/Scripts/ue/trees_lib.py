"""Trees in the editor: textures, three master materials, one instance per slot and tree size, build_tree calls."""
import unreal, os, json
ROOT = os.path.abspath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())).replace("\\", "/").split("/Work/sb/")[0]
SRC = ROOT + "/Source_Assets/trees"; G = "/Game/Trees"; EAL, MEL = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary; TOOLS = unreal.AssetToolsHelpers.get_asset_tools(); MP = unreal.MaterialProperty; ST = unreal.MaterialSamplerType
MPC = "/Game/Core/MPC_Nature"; MPC_DEV = G + "/Dev/MPC_NatureDev"
SCAL = dict(Season=1.3, SpringTint=0, AutumnTint=0, LeafFall=0, GrassDry=0, FernDead=0, SnowCover=0, Frost=0, IceCover=0, Wetness=0, Puddles=0, Rain=0, SnowFall=0, WindSpeed=3, WindGust=.3, WindPhase=0, Daylight=1, SunElevation=30, GameSeconds=0, TrampleSize=6400)
VECT = dict(WindDir=(1, 0, 0, 0), SunDir=(0, 1, .4, 0), CameraPos=(0, 0, 0, 0), TrampleOrigin=(1e7, 1e7, 0, 0))


def mpc():
    for p in (MPC, MPC_DEV):
        if EAL.does_asset_exist(p): return EAL.load_asset(p)
    c = TOOLS.create_asset("MPC_NatureDev", G + "/Dev", unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew()); s, w = [], []
    for k, v in SCAL.items(): p = unreal.CollectionScalarParameter(); p.set_editor_property("parameter_name", k); p.set_editor_property("default_value", v); s.append(p)
    for k, v in VECT.items(): p = unreal.CollectionVectorParameter(); p.set_editor_property("parameter_name", k); p.set_editor_property("default_value", unreal.LinearColor(*v)); w.append(p)
    c.set_editor_property("scalar_parameters", s); c.set_editor_property("vector_parameters", w); EAL.save_loaded_asset(c); return c


def nature(**kw):
    """world values of the shared collection, never saved"""
    c = mpc(); w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    for k, v in {**{k: v for k, v in SCAL.items()}, **kw}.items():
        if isinstance(v, (tuple, list)): unreal.MaterialLibrary.set_vector_parameter_value(w, c, k, unreal.LinearColor(*v))
        else: unreal.MaterialLibrary.set_scalar_parameter_value(w, c, k, float(v))


def texture(name):
    f = f"{SRC}/tex/{name}.png"
    if not os.path.exists(f): return None
    path = f"{G}/Textures/{name}"; stamp = str(int(os.path.getmtime(f))); t = EAL.load_asset(path) if EAL.does_asset_exist(path) else None
    if t and EAL.get_metadata_tag(t, "src") == stamp: return t
    k = unreal.AssetImportTask(); k.filename = f; k.destination_path = G + "/Textures"; k.destination_name = name; k.automated = True; k.replace_existing = True; k.save = False; TOOLS.import_asset_tasks([k]); t = EAL.load_asset(path); C = unreal.TextureCompressionSettings
    if name.endswith("_N"): t.set_editor_property("compression_settings", C.TC_NORMALMAP); t.set_editor_property("srgb", False); t.set_editor_property("flip_green_channel", True); t.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD_NORMAL_MAP)
    elif name.endswith("_ORM"): t.set_editor_property("compression_settings", C.TC_MASKS); t.set_editor_property("srgb", False)
    else: t.set_editor_property("compression_settings", C.TC_BC7); t.set_editor_property("srgb", True); t.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_SHARPEN1)
    EAL.set_metadata_tag(t, "src", stamp); EAL.save_loaded_asset(t); print("texture", name); return t


class B:
    def __init__(s, m): s.m = m; s.y = 0
    def e(s, cls, **p):
        x = MEL.create_material_expression(s.m, getattr(unreal, "MaterialExpression" + cls), -900 - 260 * (s.y % 3), 70 * s.y); s.y += 1
        for k, v in p.items(): x.set_editor_property(k, v)
        return x
    def link(s, a, b, pin, out=""):
        if not MEL.connect_material_expressions(a, out, b, pin): raise RuntimeError(f"link {a.get_name()}.{out} -> {b.get_name()}.{pin}")
    def custom(s, code, inputs, rtype, outs=()):
        c = s.e("Custom"); T = unreal.CustomMaterialOutputType; c.set_editor_property("code", code); c.set_editor_property("output_type", getattr(T, rtype)); c.set_editor_property("include_file_paths", ["/Dino/Trees.ush"]); L, O = [], []
        for n in inputs: i = unreal.CustomInput(); i.set_editor_property("input_name", n); L.append(i)
        c.set_editor_property("inputs", L)
        for n, t in outs: o = unreal.CustomOutput(); o.set_editor_property("output_name", n); o.set_editor_property("output_type", getattr(T, t)); O.append(o)
        c.set_editor_property("additional_outputs", O)
        for n, src in inputs.items(): a, o = src if isinstance(src, tuple) else (src, ""); s.link(a, c, n, o)
        return c
    def out(s, a, o, p):
        if not MEL.connect_material_property(a, o, p): raise RuntimeError("output " + o)


def master(kind):
    """kind: Needle | Leaf | Bark"""
    n = "M_Tree" + kind; path = f"{G}/{n}"; m = EAL.load_asset(path) if EAL.does_asset_exist(path) else TOOLS.create_asset(n, G, unreal.Material, unreal.MaterialFactoryNew()); from mat_clear import clear_graph; clear_graph(m); b = B(m); col = mpc(); bark = kind == "Bark"
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT if bark else unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE); m.set_editor_property("two_sided", not bark); m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE); m.set_editor_property("tangent_space_normal", not bark)
    for u in ("MATUSAGE_NANITE", "MATUSAGE_INSTANCED_STATIC_MESHES", "MATUSAGE_VOXELS"): MEL.set_material_usage(m, getattr(unreal.MaterialUsage, u))
    P = lambda k: b.e("CollectionParameter", collection=col, parameter_name=k)
    S = lambda k, v, g="Tree": b.e("ScalarParameter", parameter_name=k, default_value=v, group=g)
    V = lambda k, v: b.e("VectorParameter", parameter_name=k, default_value=unreal.LinearColor(*v, 1), group="Tree")
    def tex(k, st, d): t = b.e("TextureSampleParameter2D", parameter_name=k, group="Textures"); t.set_editor_property("texture", EAL.load_asset(d)); t.set_editor_property("sampler_type", st); return t
    def texo(k, st, d): t = b.e("TextureObjectParameter", parameter_name=k, group="Textures"); t.set_editor_property("texture", EAL.load_asset(d)); t.set_editor_property("sampler_type", st); return t
    vc = b.e("VertexColor"); c4 = b.e("AppendVector"); b.link(vc, c4, "A"); b.link(vc, c4, "B", "A"); uv1 = b.e("TextureCoordinate", coordinate_index=1); rnd = b.e("PerInstanceRandom"); vn = b.e("VertexNormalWS")
    def trunc(x): k = b.e("TruncateLWC"); b.link(x, k, ""); return k
    wp0 = trunc(b.e("WorldPosition", world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS)); TS = unreal.MaterialPositionTransformSource
    def toworld(v): t = b.e("TransformPosition", transform_source_type=TS.TRANSFORMPOSSOURCE_INSTANCE, transform_type=TS.TRANSFORMPOSSOURCE_WORLD); b.link(b.e("Constant3Vector", constant=unreal.LinearColor(*v)), t, ""); return trunc(t)
    foot, top = toworld((0, 0, 0)), toworld((0, 0, 100)); H, R = S("Height", 3000), S("Reach", 500); cam = P("CameraPos")
    # ---- wind: the shadow map only sees the snow load
    wc = "float4 c = %s; return FTreeWind::Offset(P, Foot, (Top - Foot) / 100, c, WDir.xy, WSpeed, WGust, WPhase, Snow, Height, Reach, Sway, Bough, Twig, Flutter, SnowLoad, On, Cam.xyz, FadeStart, FadeEnd);" % ("0" if bark else "float4(Col.a, Col.g, U1.x < .5 ? 1 : 0, 0)")
    pins = lambda on: {"P": wp0, "Foot": foot, "Top": top, "Col": c4, "U1": uv1, "WDir": P("WindDir"), "WSpeed": P("WindSpeed"), "WGust": P("WindGust"), "WPhase": __import__("windphase").wind_phase(m, col), "Snow": P("SnowCover"), "Height": H, "Reach": R, "Sway": S("Sway", 1), "Bough": S("Bough", 1), "Twig": S("Twig", 1), "Flutter": S("Flutter", 0 if kind != "Leaf" else 1), "SnowLoad": S("SnowLoad", 1), "On": b.e("Constant", r=on), "Cam": cam, "FadeStart": S("WindFadeStart", 25000), "FadeEnd": S("WindFadeEnd", 32000)}
    live, calm = b.custom(wc, pins(1), "CMOT_FLOAT3"), b.custom(wc, pins(0), "CMOT_FLOAT3"); w = b.e("ShadowReplace"); b.link(live, w, "Default"); b.link(calm, w, "Shadow"); b.out(w, "", MP.MP_WORLD_POSITION_OFFSET)
    F1, F3 = "CMOT_FLOAT1", "CMOT_FLOAT3"; white, flat = "/Engine/EngineResources/WhiteSquareTexture", "/Engine/EngineMaterials/DefaultNormal"
    if kind == "Needle":
        s = b.custom("return FTrees::Needle(Col, U1, P, Foot, N, Rnd, OldC, NewC, WoodC, Reach, Height, Vary, SubAmt, RoughB, Season, Spring, Aut, Snow, Frost, Wet, SnowAmt, OutSub, OutRough, OutSpec, OutAO);",
            {"Col": c4, "U1": uv1, "P": wp0, "Foot": foot, "N": vn, "Rnd": rnd, "OldC": V("OldColor", (.030, .056, .016)), "NewC": V("NewColor", (.105, .165, .030)), "WoodC": V("WoodColor", (.075, .055, .040)), "Reach": R, "Height": H, "Vary": S("Vary", 1), "SubAmt": S("SubAmount", .9), "RoughB": S("Rough", .5), "Season": P("Season"), "Spring": P("SpringTint"), "Aut": P("AutumnTint"), "Snow": P("SnowCover"), "Frost": P("Frost"), "Wet": P("Wetness"), "SnowAmt": S("SnowAmount", 1)}, F3, [("OutSub", F3), ("OutRough", F1), ("OutSpec", F1), ("OutAO", F1)])
    elif kind == "Leaf":
        s = b.custom("return FTrees::Leaf(Tex, Col, U1, P, Foot, N, Side, Rnd, Kind, Reach, Vary, SubAmt, Spring, Aut, Snow, Frost, Wet, OutSub, OutRough, OutSpec, OutAO);",
            {"Tex": (tex("C", ST.SAMPLERTYPE_COLOR, white), "RGB"), "Col": c4, "U1": uv1, "P": wp0, "Foot": foot, "N": vn, "Side": b.e("TwoSidedSign"), "Rnd": rnd, "Kind": S("AutumnKind", 0), "Reach": R, "Vary": S("Vary", 1), "SubAmt": S("SubAmount", 1), "Spring": P("SpringTint"), "Aut": P("AutumnTint"), "Snow": P("SnowCover"), "Frost": P("Frost"), "Wet": P("Wetness")}, F3, [("OutSub", F3), ("OutRough", F1), ("OutSpec", F1), ("OutAO", F1)])
    else:
        nt = b.e("VertexTangentWS"); s = b.custom("float3 T = normalize(Tw - N * dot(Tw, N)); float3 Bn = cross(N, T) * BSign; return FTrees::Bark(C, Orm, Nm, MossC, MossCSampler, MossN, MossNSampler, Col, P, Foot, T, Bn, N, Rnd, Tint.rgb, NStr, Pale, MossScale, MossAmt, BaseWet, Snow, Frost, Wet, Spring, WDir.xy, SnowAmt, OutN, OutRough, OutSpec, OutAO);",
            {"C": (tex("C", ST.SAMPLERTYPE_COLOR, white), "RGB"), "Orm": (tex("ORM", ST.SAMPLERTYPE_MASKS, texture("T_BarkFir_ORM").get_path_name()), "RGB"), "Nm": (tex("N", ST.SAMPLERTYPE_NORMAL, flat), "RGB"), "MossC": texo("MossC", ST.SAMPLERTYPE_COLOR, white), "MossN": texo("MossN", ST.SAMPLERTYPE_NORMAL, flat), "Col": c4, "P": wp0, "Foot": foot, "Tw": nt, "BSign": S("BiSign", 1), "N": vn, "Rnd": rnd, "Tint": V("Tint", (1, 1, 1)), "NStr": S("NormalStrength", 1), "Pale": S("Pale", .5), "MossScale": S("MossScale", 60), "MossAmt": S("MossAmount", 1), "BaseWet": S("BaseWet", .6),
             "Snow": P("SnowCover"), "Frost": P("Frost"), "Wet": P("Wetness"), "Spring": P("SpringTint"), "WDir": P("WindDir"), "SnowAmt": S("SnowAmount", 1)}, F3, [("OutN", F3), ("OutRough", F1), ("OutSpec", F1), ("OutAO", F1)])
        b.out(s, "OutN", MP.MP_NORMAL)
    b.out(s, "return", MP.MP_BASE_COLOR); b.out(s, "OutRough", MP.MP_ROUGHNESS); b.out(s, "OutSpec", MP.MP_SPECULAR); b.out(s, "OutAO", MP.MP_AMBIENT_OCCLUSION)
    if not bark:
        b.out(s, "OutSub", MP.MP_SUBSURFACE_COLOR)
        if kind == "Needle":   # the smooth normal of the shoot is kept on both sides of a needle
            v = b.custom("return float3(0, 0, Side);", {"Side": b.e("TwoSidedSign")}, F3); b.out(v, "", MP.MP_NORMAL)
    MEL.recompile_material(m); EAL.save_loaded_asset(m); return m


# slot -> (master, textures {param: file}, scalars, vectors)
SLOT = {
    "BarkFir": ("Bark", {"C": "T_BarkFir_C", "N": "T_BarkFir_N", "ORM": "T_BarkFir_ORM"}, dict(Pale=.75, BaseWet=.6), dict(Tint=(.80, .84, .86))),
    "BarkYoung": ("Bark", {"C": "T_BarkYoung_C", "N": "T_BarkYoung_N", "ORM": "T_BarkYoung_ORM"}, dict(Pale=.4, BaseWet=.2), dict(Tint=(.8, .8, .8))),
    "BarkCedar": ("Bark", {"C": "T_BarkCedar_C", "N": "T_BarkCedar_N", "ORM": "T_BarkCedar_ORM"}, dict(Pale=.5, BaseWet=.6), dict(Tint=(.9, .9, .9))),
    "BarkAspen": ("Bark", {"C": "T_BarkAspen_C", "N": "T_BarkAspen_N", "ORM": "T_BarkAspen_ORM"}, dict(Pale=.0, BaseWet=.25, MossAmount=.7), {}),
    "AspenTwig": ("Bark", {"C": "T_BarkYoung_C", "N": "T_BarkYoung_N", "ORM": "T_BarkYoung_ORM"}, dict(Pale=.6, BaseWet=0, MossAmount=0, NormalStrength=.4), dict(Tint=(1.25, 1.2, 1.1))),
    "WoodSilver": ("Bark", {"C": "T_WoodSilver_C", "N": "T_WoodSilver_N", "ORM": "T_WoodSilver_ORM"}, dict(Pale=.3, BaseWet=.5), {}),
    "WoodRotten": ("Bark", {"C": "T_WoodRotten_C", "N": "T_WoodRotten_N", "ORM": "T_WoodRotten_ORM"}, dict(Pale=.1, BaseWet=.6), {}),
    "Needle": ("Needle", {}, {}, {}),
    "FarNeedle": ("Needle", {}, dict(Flutter=0.,Twig=0.), {}),
    "Cedar": ("Needle", {}, dict(Rough=.46, SubAmount=1.1), dict(OldColor=(.040, .070, .016), NewColor=(.090, .150, .026), WoodColor=(.085, .050, .030))),
    "SnagTwig": ("Needle", {}, {}, dict(WoodColor=(.21, .20, .18))),
    "AspenLeaf": ("Leaf", {"C": "T_AspenLeaf_C"}, dict(Flutter=1.6, Twig=1.2), {}),
}


def instance(slot, H=3000, R=500, tag="", **over):
    """material instance of a slot for one tree size"""
    kind, tx, sc, ve = SLOT[slot]; n = f"MI_{slot}" + (f"_{tag}" if tag else ""); path = f"{G}/Materials/{n}"
    mi = EAL.load_asset(path) if EAL.does_asset_exist(path) else TOOLS.create_asset(n, G + "/Materials", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew()); MEL.set_material_instance_parent(mi, EAL.load_asset(f"{G}/M_Tree{kind}"))
    if kind == "Bark": tx = dict(tx, MossC="T_Moss_C", MossN="T_Moss_N")
    for k, f in tx.items():
        t = texture(f)
        if t: MEL.set_material_instance_texture_parameter_value(mi, k, t)
        else: print("  no texture", f)
    for k, v in dict(sc, Height=H, Reach=R, **over).items(): MEL.set_material_instance_scalar_parameter_value(mi, k, float(v))
    for k, v in ve.items(): MEL.set_material_instance_vector_parameter_value(mi, k, unreal.LinearColor(*v, 1))
    MEL.update_material_instance(mi); EAL.save_loaded_asset(mi); return path


def build(name, wind=None, budget=0, variants=None, dest=None):
    """tree.json -> /Game/Trees/SM_<name> (+ variants), materials made for the size of this tree"""
    d = f"{SRC}/{name}"; j = json.load(open(d + "/tree.json"))
    if budget:
        import tree_crown,importlib
        importlib.reload(tree_crown)
        j=tree_crown.thin(j,budget)
    if variants is not None: j['variants']={k:v for k,v in j.get("variants",{}).items() if k in variants}
    if not j.get("instances"):
        j["trunk"]["file"]=f"Source_Assets/trees/{name}/trunk.dmesh"
    meta = j.pop("meta", {}) or {}; H, R = meta.get("height", 30) * 100, meta.get("reach", 5) * 100; slots = meta.get("slots", [])
    mats = {s: instance(s, H, R, name, **(wind or {})) for s in slots}; base = {s: instance(s) for s in slots}
    j["materials"] = mats
    for p in j["parts"]: p.setdefault("options", {})["materials"] = {s: base[s] for s in slots if s in p.pop("slots", [])}
    f = f"{ROOT}/Work/trees/_{name}.json"; json.dump(j, open(f, "w")); j2 = json.load(open(f)); j2["trunk"]["file"] = f"Source_Assets/trees/{name}/trunk.dmesh"; json.dump(j2, open(f, "w"))
    out = unreal.DinoFoliageLibrary.build_tree(f, f"{G}/SM_{dest or name}")
    if not out: raise RuntimeError(f"No tree asset built for {name}")
    for p in out:       # the assembly takes the part materials: put the ones of this tree size in
        m = EAL.load_asset(p); sm = m.get_editor_property("static_materials")
        for i, s in enumerate(sm):
            k = str(s.get_editor_property("material_slot_name"))
            if k in mats: m.set_material(i, EAL.load_asset(mats[k]))
        EAL.save_loaded_asset(m); print(unreal.DinoFoliageLibrary.describe_mesh(p).strip()[-330:])
    return [str(p) for p in out]


def loose(name):
    """Import trunk and parts only (no assembly): returns what a stage needs to show the tree as instanced parts. For look-dev when build_tree is not there."""
    L = unreal.DinoEditorLibrary; j = json.load(open(f"{SRC}/{name}/tree.json")); m = j["meta"]; mats = {s: instance(s, m["height"] * 100, m["reach"] * 100, name) for s in m["slots"]}; opt = lambda k: json.dumps({"materials": {s: v for s, v in mats.items() if s in k}, "collision": "none", "nanite_shape": "area"})
    t = f"{G}/Dev/SM_{name}_Trunk"; L.import_static_mesh(f"Source_Assets/trees/{name}/trunk.dmesh", t, json.dumps({"materials": mats, "collision": "none"})); ps = []
    for p in j["parts"]:
        a = f"{G}/Dev/Parts/SM_{p['name']}"; f = f"{SRC}/parts/{p['name']}.dmesh"; stamp = str(int(os.path.getmtime(f)))
        if not (EAL.does_asset_exist(a) and EAL.get_metadata_tag(EAL.load_asset(a), "src") == stamp): L.import_static_mesh(p["file"], a, opt(p["slots"])); q = EAL.load_asset(a); EAL.set_metadata_tag(q, "src", stamp); EAL.save_loaded_asset(q)
        ps.append(a)
    return t, ps, j["instances"], mats
