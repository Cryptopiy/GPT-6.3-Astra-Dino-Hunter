"""Undergrowth in the editor: textures, M_Plant with one instance per atlas, mesh import. Used by plants_import.py and plants_stage.py"""
import unreal, os, json, glob, re
ROOT = os.path.abspath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())).replace("\\", "/").split("/Work/sb/")[0]
SRC = ROOT + "/Source_Assets/plants"
EAL, MEL = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
G = "/Game/Plants"
MPC = "/Game/Core/MPC_Nature"; MPC_DEV = G + "/Dev/MPC_NatureDev"
SCAL = dict(Season=1.3, SpringTint=0, AutumnTint=0, LeafFall=0, GrassDry=0, FernDead=0, SnowCover=0, Frost=0, IceCover=0, Wetness=0, Puddles=0, Rain=0, SnowFall=0, WindSpeed=3, WindGust=.3, WindPhase=0, Daylight=1, SunElevation=30, GameSeconds=0, TrampleSize=6400)
VECT = dict(WindDir=(1, 0, 0, 0), SunDir=(0, 1, .4, 0), CameraPos=(0, 0, 0, 0), TrampleOrigin=(1e7, 1e7, 0, 0))

def mpc():
    if EAL.does_asset_exist(MPC): return EAL.load_asset(MPC)
    if EAL.does_asset_exist(MPC_DEV): return EAL.load_asset(MPC_DEV)
    c = TOOLS.create_asset("MPC_NatureDev", G + "/Dev", unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    s = []; 
    for k, v in SCAL.items(): p = unreal.CollectionScalarParameter(); p.set_editor_property("parameter_name", k); p.set_editor_property("default_value", v); s.append(p)
    w = []
    for k, v in VECT.items(): p = unreal.CollectionVectorParameter(); p.set_editor_property("parameter_name", k); p.set_editor_property("default_value", unreal.LinearColor(*v)); w.append(p)
    c.set_editor_property("scalar_parameters", s); c.set_editor_property("vector_parameters", w); EAL.save_loaded_asset(c); return c

def set_nature(**kw):
    """change the default values of the DEV collection, or world values if it is the shared one (never saved)"""
    c = mpc(); w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    for k, v in kw.items():
        if isinstance(v, (tuple, list)): unreal.MaterialLibrary.set_vector_parameter_value(w, c, k, unreal.LinearColor(*v))
        else: unreal.MaterialLibrary.set_scalar_parameter_value(w, c, k, float(v))

def texture(name, kind, size=0):
    f = f"{SRC}/{name}.png"
    if not os.path.exists(f): return None
    path = f"{G}/Textures/{name}"; stamp = str(int(os.path.getmtime(f)))
    t = EAL.load_asset(path) if EAL.does_asset_exist(path) else None
    if t and EAL.get_metadata_tag(t, "src") == stamp: return t
    k = unreal.AssetImportTask(); k.filename = f; k.destination_path = G + "/Textures"; k.destination_name = name; k.automated = True; k.replace_existing = True; k.save = False
    TOOLS.import_asset_tasks([k]); t = EAL.load_asset(path)
    if kind == "N":
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP); t.set_editor_property("srgb", False); t.set_editor_property("flip_green_channel", True); t.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD_NORMAL_MAP)
    else:
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_BC7); t.set_editor_property("srgb", True); t.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_SHARPEN1)
    if size: t.set_editor_property("max_texture_size", size)
    EAL.set_metadata_tag(t, "src", stamp); EAL.save_loaded_asset(t); print("texture", name); return t

class B:
    """tiny graph builder"""
    def __init__(s, m): s.m = m; s.y = 0
    def e(s, cls, **p):
        x = MEL.create_material_expression(s.m, getattr(unreal, "MaterialExpression" + cls), -900 - 260 * (s.y % 3), 70 * s.y); s.y += 1
        for k, v in p.items(): x.set_editor_property(k, v)
        return x
    def link(s, a, b, pin, out=""): 
        if not MEL.connect_material_expressions(a, out, b, pin): raise RuntimeError(f"link {a.get_name()}.{out} -> {b.get_name()}.{pin}")
    def custom(s, code, inputs, rtype, outs=()):
        c = s.e("Custom"); c.set_editor_property("code", code); c.set_editor_property("output_type", getattr(unreal.CustomMaterialOutputType, rtype)); c.set_editor_property("include_file_paths", ["/Dino/Plants.ush"])
        L = []
        for n, _ in inputs: i = unreal.CustomInput(); i.set_editor_property("input_name", n); L.append(i)
        c.set_editor_property("inputs", L); O = []
        for n, t in outs: o = unreal.CustomOutput(); o.set_editor_property("output_name", n); o.set_editor_property("output_type", getattr(unreal.CustomMaterialOutputType, t)); O.append(o)
        c.set_editor_property("additional_outputs", O)
        for n, src in inputs:
            a, o = src if isinstance(src, tuple) else (src, ""); s.link(a, c, n, o)
        return c

def master():
    path = G + "/M_Plant"; m = EAL.load_asset(path) if EAL.does_asset_exist(path) else TOOLS.create_asset("M_Plant", G, unreal.Material, unreal.MaterialFactoryNew())
    from mat_clear import clear_graph; clear_graph(m); b = B(m); col = mpc()
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE); m.set_editor_property("two_sided", True); m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    for u in ("MATUSAGE_NANITE", "MATUSAGE_INSTANCED_STATIC_MESHES", "MATUSAGE_VOXELS"): MEL.set_material_usage(m, getattr(unreal.MaterialUsage, u))
    P = lambda n: b.e("CollectionParameter", collection=col, parameter_name=n)
    def S(n, v, grp="Plant"): return b.e("ScalarParameter", parameter_name=n, default_value=v, group=grp)
    vc = b.e("VertexColor"); rgba = b.e("AppendVector"); b.link(vc, rgba, "A"); b.link(vc, rgba, "B", "A")
    uv0, uv1, uv2 = b.e("TextureCoordinate"), b.e("TextureCoordinate", coordinate_index=1), b.e("TextureCoordinate", coordinate_index=2); rnd = b.e("PerInstanceRandom")
    wpa = b.e("WorldPosition", world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS); wp = b.e("TruncateLWC"); b.link(wpa, wp, "")
    # instance foot and leaf foot in the world
    def toworld(src, pin=""):
        t = b.e("TransformPosition", transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_INSTANCE, transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD); b.link(src, t, "", pin); k = b.e("TruncateLWC"); b.link(t, k, ""); return k
    zero = b.e("Constant3Vector"); base = toworld(zero)
    pv = b.custom("return float3(U1.xy, U2.x) * 100;", [("U1", uv1), ("U2", uv2)], "CMOT_FLOAT3"); pivot = toworld(pv)
    # the instance position goes to the pixel shader too (varies per plant only)
    tr = b.e("TextureObjectParameter", parameter_name="TrampleTex", group="Plant"); rt = "/Game/Core/RT_Trample"; blk = EAL.load_asset(rt) if EAL.does_asset_exist(rt) else EAL.load_asset("/Engine/EngineResources/Black")
    tr.set_editor_property("texture", blk); tr.set_editor_property("sampler_type", MEL.get_default_sampler_type(blk) if hasattr(MEL, "get_default_sampler_type") else unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR if "Core" in blk.get_path_name() else unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    code = """float drop = saturate(LeafFall * DropAmt);
return FPlants::Offset(P, BaseP, Pivot, Col, U2.y, Rnd, WDir.xy, %s, WGust, WPhase, Snow, drop, Bend, Flutter, %s, SnowBend, TrTex, TrTexSampler, TrO.xy, TrS);"""
    pins = [("P", wp), ("BaseP", base), ("Pivot", pivot), ("Col", rgba), ("U2", uv2), ("Rnd", rnd), ("WDir", P("WindDir")), ("WSpeed", P("WindSpeed")), ("WGust", P("WindGust")), ("WPhase", __import__("windphase").wind_phase(m, col)), ("Snow", P("SnowCover")), ("LeafFall", P("LeafFall")),
         ("DropAmt", S("LeafDrop", 0)), ("Bend", S("Bend", .8)), ("Flutter", S("Flutter", .8)), ("Trample", S("Trample", 1.1)), ("SnowBend", S("SnowBend", .5)), ("TrTex", tr), ("TrO", P("TrampleOrigin")), ("TrS", P("TrampleSize"))]
    live, calm = b.custom(code % ("WSpeed", "Trample"), pins, "CMOT_FLOAT3"), b.custom(code % ("0", "0"), pins, "CMOT_FLOAT3")
    w = b.e("ShadowReplace"); b.link(live, w, "Default"); b.link(calm, w, "Shadow")      # Docs/FOLIAGE_TECH.md: wind never goes into the shadow map
    MEL.connect_material_property(w, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    def tex(n, st, default):
        t = b.e("TextureSampleParameter2D", parameter_name=n, group="Textures"); t.set_editor_property("texture", EAL.load_asset(default)); t.set_editor_property("sampler_type", st); return t
    d = "/Engine/EngineResources/WhiteSquareTexture"
    tc = tex("C", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, d); ta = tex("A", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, d); tn = tex("N", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, "/Engine/EngineMaterials/DefaultNormal")
    vn = b.e("VertexNormalWS"); sd = b.e("TwoSidedSign"); cam = b.e("CameraPositionWS"); camt = b.e("TruncateLWC"); b.link(cam, camt, "")
    V = lambda n, v: b.e("VectorParameter", parameter_name=n, default_value=unreal.LinearColor(*v), group="Plant")
    sh = b.custom("""float3 dn, sub; float ro, sp, ao, sm;
float3 g = FPlants::Shade(UV, UV * LeafScale, float4(C, CA), A, Col, U2.y, Rnd, P, Nv, Side, float3(Aut, Fern, Dry), Spring, Snow, Frost, Wet, Rain, Mode.xyz, Tint.rgb, Vary, Rough, BackPale, SnowAmt, Cam, Drops, sub, ro, sp, ao, dn, sm);
OutSub = sub * SubAmt; OutRough = ro; OutSpec = sp * SpecAmt; OutAO = ao;
float3 n = Nt; n.xy = n.xy * NStr * (1 - .8 * sm) + dn.xy; if (Side < 0) n.xy *= .6; OutN = normalize(float3(n.xy, max(n.z, .15)));
return g;""",
        [("UV", uv0), ("LeafScale", S("DropScale", 1)), ("C", (tc, "RGB")), ("CA", (tc, "A")), ("A", (ta, "RGB")), ("Col", rgba), ("U2", uv2), ("Rnd", rnd), ("P", wp), ("Nv", vn), ("Side", sd), ("Aut", P("AutumnTint")), ("Fern", P("FernDead")), ("Dry", P("GrassDry")), ("Spring", P("SpringTint")),
         ("Snow", P("SnowCover")), ("Frost", P("Frost")), ("Wet", P("Wetness")), ("Rain", P("Rain")), ("Mode", V("SeasonMode", (1, 0, 0, 0))), ("Tint", V("Tint", (1, 1, 1, 1))), ("Vary", S("Vary", 1)), ("Rough", S("Rough", .55)), ("BackPale", S("BackPale", .6)), ("SnowAmt", S("SnowAmount", 1)), ("Cam", camt), ("Drops", S("Drops", 1)),
         ("SubAmt", S("SubAmount", 1)), ("SpecAmt", S("SpecAmount", 1)), ("Nt", (tn, "RGB")), ("NStr", S("NormalStrength", 1))], "CMOT_FLOAT3", [("OutSub", "CMOT_FLOAT3"), ("OutRough", "CMOT_FLOAT1"), ("OutSpec", "CMOT_FLOAT1"), ("OutAO", "CMOT_FLOAT1"), ("OutN", "CMOT_FLOAT3")])
    MP = unreal.MaterialProperty
    for o, p in (("return", MP.MP_BASE_COLOR), ("OutSub", MP.MP_SUBSURFACE_COLOR), ("OutRough", MP.MP_ROUGHNESS), ("OutSpec", MP.MP_SPECULAR), ("OutAO", MP.MP_AMBIENT_OCCLUSION), ("OutN", MP.MP_NORMAL)):
        if not MEL.connect_material_property(sh, o, p): raise RuntimeError("output " + o)
    MEL.recompile_material(m); EAL.save_loaded_asset(m); return m

# per atlas parameters
MI = {
    "SwordFern": dict(SeasonMode=(0, .12, 0), Rough=.46, Bend=.55, Flutter=.5, SnowBend=.55, Vary=.8, SubAmount=.9, DropScale=1.4),
    "LadyFern": dict(SeasonMode=(.35, 1, 0), Rough=.6, Bend=.8, Flutter=.8, SnowBend=.7, SubAmount=1.15, DropScale=1.2),
    "Bracken": dict(SeasonMode=(.35, 1, 0), Rough=.62, Bend=.6, Flutter=.7, SnowBend=.6, SubAmount=1.0, DropScale=1.2),
    "Blueberry": dict(SeasonMode=(1, 0, 0), LeafDrop=1.1, Rough=.5, Bend=.35, Flutter=.8, SnowBend=.25),
    "Salal": dict(SeasonMode=(0, 0, 0), Rough=.36, Bend=.35, Flutter=.5, SnowBend=.4, SubAmount=.6),
    "Maple": dict(SeasonMode=(1, 0, 0), LeafDrop=1.1, Rough=.58, Bend=.3, Flutter=1.0, SnowBend=.1, SubAmount=1.25),
    "Hazel": dict(SeasonMode=(1, 0, 0), LeafDrop=1.1, Rough=.62, Bend=.3, Flutter=1.0, SnowBend=.1, SubAmount=1.15),
    "Willow": dict(SeasonMode=(1, 0, 0), LeafDrop=1.1, Rough=.52, Bend=.5, Flutter=1.0, SnowBend=.2),
    "Rose": dict(SeasonMode=(1, 0, 0), LeafDrop=1.1, Rough=.6, Bend=.4, Flutter=.8, SnowBend=.25),
    "Sorrel": dict(SeasonMode=(0, .5, 0), Rough=.55, Bend=.45, Flutter=.5, SnowBend=.7, SubAmount=1.1),
    "Moss": dict(SeasonMode=(0, 0, 0), Rough=.9, Bend=.0, Flutter=.1, SnowBend=0, SubAmount=.22, Drops=.5, SpecAmount=.2, Tint=(.56, .66, .66)),
    "Umbel": dict(SeasonMode=(0, 0, 1), Rough=.65, Bend=.9, Flutter=.6),
    "Flowers": dict(SeasonMode=(0, 0, 1), Rough=.65, Bend=.8, Flutter=.6),
    "WhiteFlowers": dict(SeasonMode=(0, .5, 0), Rough=.6, Bend=.5, Flutter=.6),
    "Mushroom": dict(SeasonMode=(0, 0, 0), Rough=.45, Bend=0, Flutter=0, SubAmount=.3, Vary=.3, SnowBend=0),
    "Litter": dict(SeasonMode=(0, 0, 0), Rough=.75, Bend=0, Flutter=0, SubAmount=.35, Trample=0, SnowBend=0, Vary=.6, SpecAmount=.6),
    "Grass": dict(SeasonMode=(0, 0, 1), Rough=.62, Bend=1.15, Flutter=.5, SnowBend=.9, SubAmount=.62, SpecAmount=.5, Drops=.7, DropScale=1., Tint=(.66, .68, .62), Vary=1.35),
}
def instances(only=None):
    m = EAL.load_asset(G + "/M_Plant"); out = {}
    for n, p in MI.items():
        if only and n not in only: continue
        c = texture(f"T_{n}_C", "C"); nn = texture(f"T_{n}_N", "N", 1024)
        if not c: continue
        a = texture(f"T_{n}_A", "C", 1024) or c; path = f"{G}/MI_{n}"
        i = EAL.load_asset(path) if EAL.does_asset_exist(path) else TOOLS.create_asset("MI_" + n, G, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        MEL.set_material_instance_parent(i, m); MEL.clear_all_material_instance_parameters(i)
        for k, t in (("C", c), ("A", a), ("N", nn)): MEL.set_material_instance_texture_parameter_value(i, k, t)
        for k, v in p.items():
            if isinstance(v, tuple): MEL.set_material_instance_vector_parameter_value(i, k, unreal.LinearColor(*v, *([1] if k == "Tint" else [0] if len(v) == 3 else [])))
            else: MEL.set_material_instance_scalar_parameter_value(i, k, v)
        MEL.update_material_instance(i); EAL.save_loaded_asset(i); out[n] = i
    return out

import ctypes
class _M(ctypes.Structure): _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("tp", "ap", "tpf", "apf", "tv", "av", "x")]
def commit_free():
    m = _M(); m.l = ctypes.sizeof(_M); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); return m.apf / 1e9
def meshes(pattern="SM_*"):
    """generator: waits while the PC is short of commit memory (an allocation failure kills the editor)"""
    L = unreal.DinoEditorLibrary; n = 0
    for f in sorted(glob.glob(f"{SRC}/{pattern}.dmesh")):
        name = os.path.basename(f)[:-6]; path = f"{G}/Meshes/{name}"; st = str(int(os.path.getmtime(f))) + "area"
        old = EAL.load_asset(path) if EAL.does_asset_exist(path) else None
        if old and EAL.get_metadata_tag(old, "src") == st: continue
        import struct, time
        t0 = time.time()
        while commit_free() < 3.0 and time.time() - t0 < 600: yield 2.0
        with open(f, "rb") as h: h.read(8); k = struct.unpack("<I", h.read(4))[0]; hd = json.loads(h.read(k))
        mats = {s: f"{G}/MI_{s}" for s in hd["materials"] if EAL.does_asset_exist(f"{G}/MI_{s}")}
        L.import_static_mesh(f, path, json.dumps({"materials": mats, "nanite_shape": "area", "fallback_percent": 8, "collision": "none", "df_two_sided": True, "bounds_extend": 25, "lerp_uvs": True}))
        a = EAL.load_asset(path); EAL.set_metadata_tag(a, "src", st); EAL.save_loaded_asset(a); n += 1; print("mesh", name, hd["arrays"]["T"]["shape"][0]); unreal.SystemLibrary.collect_garbage(); yield
    print('imported meshes', n)
