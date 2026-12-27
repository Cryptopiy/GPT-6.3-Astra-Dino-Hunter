"""Small material builder. Docs/IMPORT.md, part "matlib".

    import matlib
    def main():
        m = matlib.Mat("/Game/Rocks/M_Rock", usage=["nanite", "instanced"])
        uv  = m.uv(0) * m.scalar("Tile", 1.0)
        c   = m.tex("Color", "C", uv)                     # texture parameters: kind C N ORM H M gives the default texture and the sampler
        n   = m.tex("Normal", "N", uv)
        orm = m.tex("ORM", "ORM", uv)
        h = m.hlsl('''
            FDnWet w = DnWetSurface(C, R, N, WNORMAL, 1, .5, WPOS, .6, MPC_Wetness, MPC_Puddles, MPC_Rain, MPC_GameSeconds);
            Rough = w.Rough;  return w.Color; ''',
            dict(C=c.rgb, R=orm.g, N=m.t2w(n.rgb)), returns=3, outs=dict(Rough=1))
        m.out(BaseColor=h, Roughness=h.Rough, Normal=n.rgb, AmbientOcclusion=orm.r)
        yield from m.done()                              # compiles, waits, raises with the real shader errors, saves
        matlib.instance("/Game/Rocks/MI_Rock", m, Color="/Game/Rocks/T_Rock_C", Tile=2.0)

Inside hlsl() these words are wired by themselves: MPC_<any name of MPC_Nature>, WPOS (absolute world position), WPOS0 (without offsets), WNORMAL (vertex normal), PIXN (final pixel normal),
VCOL (float4 vertex colour), CAM (camera position), OBJPOS (pivot of the mesh or instance), RND (random 0..1 per instance), UV0..UV3, TIME, FACE (+1 front, -1 back), SCREENPOS, and the texture TRAMPLE / RIPPLES (sampler: TRAMPLESampler).
"""
import unreal, re

MEL, L = unreal.MaterialEditingLibrary, unreal.DinoEditorLibrary
EAL = unreal.EditorAssetLibrary
MPC = "/Game/Core/MPC_Nature"
E = lambda n: getattr(unreal, "MaterialExpression" + n)
OUT_T = {1: "CMOT_FLOAT1", 2: "CMOT_FLOAT2", 3: "CMOT_FLOAT3", 4: "CMOT_FLOAT4", "attributes": "CMOT_MATERIAL_ATTRIBUTES"}
DEFAULT_TEX = {"C": "White_C", "N": "Flat_N", "ORM": "Default_ORM", "H": "Mid_H", "M": "White_M"}
USAGE = {"static": "STATIC_MESH", "nanite": "NANITE", "skeletal": "SKELETAL_MESH", "morph": "MORPH_TARGETS", "instanced": "INSTANCED_STATIC_MESHES", "instanced_skinned": "INSTANCED_SKINNED_MESH",
         "spline": "SPLINE_MESH", "sprites": "NIAGARA_SPRITES", "niagara_mesh": "NIAGARA_MESH_PARTICLES", "ribbons": "NIAGARA_RIBBONS", "water": "WATER", "clothing": "CLOTHING", "deformer": "MESH_DEFORMER",
         "volume": "VOLUMETRIC_CLOUD", "hair": "HAIR_STRANDS", "voxels": "VOXELS", "heterogeneous": "HETEROGENEOUS_VOLUMES"}  # name -> unreal.MaterialUsage.MATUSAGE_*


def _enum(cls, name):
    want = re.sub(r"[^a-z0-9]", "", name.lower())
    for k in dir(cls):
        if k.isupper() and re.sub(r"[^a-z0-9]", "", k.split("_", 1)[1].lower() if "_" in k else k.lower()) == want: return getattr(cls, k)
    raise ValueError(f"{name}: {cls.__name__} has {[k for k in dir(cls) if k.isupper()]}")


class Pin:
    """One output of a node. Supports + - * / with pins, numbers and tuples; .r .rg .rgb .a ..."""
    def __init__(s, mat, node, out="", outs=None): s.mat, s.node, s.out, s.outs = mat, node, out, outs or {}
    def __getattr__(s, k):
        if k.startswith("_"): raise AttributeError(k)
        o = s.__dict__.get("outs") or {}
        if k in o: return Pin(s.mat, s.node, o[k])
        if k and all(c in "rgba" for c in k):
            n = s.mat.node("ComponentMask", **{c: (c in k) for c in "rgba"}); s.mat.wire(s, n, ""); return Pin(s.mat, n)
        raise AttributeError(f"no output {k}; outputs: {list(o)}")
    def _op(s, cls, a, b): n = s.mat.node(cls); s.mat.wire(s.mat.pin(a), n, "A"); s.mat.wire(s.mat.pin(b), n, "B"); return Pin(s.mat, n)
    def __add__(s, o): return s._op("Add", s, o)
    def __radd__(s, o): return s._op("Add", o, s)
    def __sub__(s, o): return s._op("Subtract", s, o)
    def __rsub__(s, o): return s._op("Subtract", o, s)
    def __mul__(s, o): return s._op("Multiply", s, o)
    def __rmul__(s, o): return s._op("Multiply", o, s)
    def __truediv__(s, o): return s._op("Divide", s, o)


class Mat:
    def __init__(s, path, shading="DefaultLit", blend="Opaque", domain="Surface", two_sided=False, usage=("nanite", "instanced"), tangent_normal=True, clip=0.3333, displacement=None, fully_rough=False, **props):
        """displacement: None or (magnitude_cm, center 0..1) switches Nanite tessellation on (feed m.out(Displacement=0..1)). props: any editor property of UMaterial by its python name."""
        s.path = path.split(".")[0]; pkg, name = s.path.rsplit("/", 1)
        s.asset = unreal.load_asset(s.path) if EAL.does_asset_exist(s.path) else None
        s.asset = s.asset or unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, pkg, unreal.Material, unreal.MaterialFactoryNew())
        if not isinstance(s.asset, unreal.Material): raise RuntimeError(s.path + " exists and is not a material")
        from mat_clear import clear_graph; clear_graph(s.asset)
        s._auto, s._params = {}, {}
        p = dict(material_domain=_enum(unreal.MaterialDomain, domain), blend_mode=_enum(unreal.BlendMode, blend), shading_model=_enum(unreal.MaterialShadingModel, shading), two_sided=two_sided,
                 tangent_space_normal=tangent_normal, opacity_mask_clip_value=clip, fully_rough=fully_rough, enable_tessellation=displacement is not None, automatically_set_usage_in_editor=False)
        p.update(props)
        for k, v in p.items():
            if s.asset.get_editor_property(k) != v: s.asset.set_editor_property(k, v)
        for u in usage:
            if u not in USAGE: raise ValueError(f"usage {u}: one of {list(USAGE)}")
        for k, v in USAGE.items():
            e, want = getattr(unreal.MaterialUsage, "MATUSAGE_" + v), k in usage or k == "static"
            if MEL.has_material_usage(s.asset, e) != want: MEL.set_base_material_usage(s.asset, e, want)
        if displacement is not None:
            d = unreal.DisplacementScaling(); d.set_editor_property("magnitude", displacement[0]); d.set_editor_property("center", displacement[1]); s.asset.set_editor_property("displacement_scaling", d)

    # ---- nodes
    def node(s, cls, **props):
        n = MEL.create_material_expression(s.asset, E(cls))
        if n is None: raise RuntimeError("cannot create node " + cls)
        for k, v in props.items(): n.set_editor_property(k, v)
        return n
    def pin(s, v):
        if isinstance(v, Pin): return v
        if isinstance(v, bool) or isinstance(v, (int, float)): return Pin(s, s.node("Constant", r=float(v)))
        if isinstance(v, (tuple, list)):
            v = [float(x) for x in v]
            if len(v) == 2: return Pin(s, s.node("Constant2Vector", r=v[0], g=v[1]))
            if len(v) == 3: return Pin(s, s.node("Constant3Vector", constant=unreal.LinearColor(*v, 1)))
            if len(v) == 4: n = s.node("Constant4Vector", constant=unreal.LinearColor(*v)); return Pin(s, n)
        raise TypeError(f"cannot turn {v!r} into a node")
    def wire(s, a, node, inp):
        a = s.pin(a)
        if not MEL.connect_material_expressions(a.node, a.out, node, inp):
            raise RuntimeError(f"cannot connect {a.node.get_name()}.{a.out or '(first)'} -> {node.get_name()}.{inp}; inputs {list(MEL.get_material_expression_input_names(node))}, outputs {list(MEL.get_material_expression_output_names(a.node))}")
    def add(s, cls, inputs=None, **props):
        """Any other node: m.add("Fresnel", {"Normal": n}, exponent=5.0)"""
        n = s.node(cls, **props)
        for k, v in (inputs or {}).items(): s.wire(v, n, k)
        return Pin(s, n, "", {str(o).lower() or "out": str(o) for o in MEL.get_material_expression_output_names(n)})

    def _reg(s, name, make):
        if name in s._params: return s._params[name]
        s._params[name] = make(); return s._params[name]
    def scalar(s, name, default=0.0, group="", lo=None, hi=None, sort=32):
        def f():
            n = s.node("ScalarParameter", parameter_name=name, default_value=float(default), group=group, sort_priority=sort)
            if hi is not None: n.set_editor_property("slider_min", float(lo or 0)); n.set_editor_property("slider_max", float(hi))
            return Pin(s, n)
        return s._reg(name, f)
    def vector(s, name, default=(1, 1, 1, 1), group="", sort=32):
        d = list(default) + [1.0] * (4 - len(default))
        return s._reg(name, lambda: Pin(s, s.node("VectorParameter", parameter_name=name, default_value=unreal.LinearColor(*[float(x) for x in d]), group=group, sort_priority=sort), "", dict(rgb="", r="R", g="G", b="B", a="A", rgba="RGBA")))
    def _load_tex(s, kind, default):
        t = default or f"/Game/Core/Defaults/T_{DEFAULT_TEX[kind]}"
        a = unreal.load_asset(t)
        if a is None: raise RuntimeError(f"no texture {t}" + ("" if default else " (run Scripts/ue/core_assets.py once)"))
        return a
    def tex(s, name, kind="C", uv=None, default=None, group="Textures", sampler_wrap=True, lod=None, bias=None, view_mip_bias=True):
        """Texture parameter, sampled. Outputs .rgb .r .g .b .a. lod: explicit mip (needed in WPO). name=None: a fixed texture, no parameter."""
        t = s._load_tex(kind, default)
        n = s.node("TextureSampleParameter2D", parameter_name=name, group=group) if name else s.node("TextureSample")
        n.set_editor_property("texture", t)
        if not view_mip_bias: n.set_editor_property("automatic_view_mip_bias", False)
        if sampler_wrap: n.set_editor_property("sampler_source", unreal.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS)
        if uv is not None: s.wire(uv, n, "UVs")
        if lod is not None: n.set_editor_property("mip_value_mode", unreal.TextureMipValueMode.TMVM_MIP_LEVEL); s.wire(lod, n, "MipLevel" if "MipLevel" in [str(x) for x in MEL.get_material_expression_input_names(n)] else "Level")
        elif bias is not None: n.set_editor_property("mip_value_mode", unreal.TextureMipValueMode.TMVM_MIP_BIAS); s.wire(bias, n, "MipBias" if "MipBias" in [str(x) for x in MEL.get_material_expression_input_names(n)] else "Bias")
        return Pin(s, n, "", dict(rgb="RGB", r="R", g="G", b="B", a="A", rgba="RGBA"))
    def texobj(s, name, kind="C", default=None, group="Textures"):
        """Texture object for hlsl(): in the code use Texture2DSample(X, XSampler, uv) or X.SampleGrad(...)"""
        t = s._load_tex(kind, default)
        n = s.node("TextureObjectParameter", parameter_name=name, group=group) if name else s.node("TextureObject")
        n.set_editor_property("texture", t); return Pin(s, n)
    def switch(s, name, default, true, false, group="Switches"):
        n = s.node("StaticSwitchParameter", parameter_name=name, default_value=bool(default), group=group); s.wire(true, n, "True"); s.wire(false, n, "False"); return Pin(s, n)
    def mpc(s, name, collection=MPC):
        def f():
            c = unreal.load_asset(collection); n = s.node("CollectionParameter", collection=c, parameter_name=name)
            vec = name in [str(p.get_editor_property("parameter_name")) for p in c.get_editor_property("vector_parameters")]
            if not vec and name not in [str(p.get_editor_property("parameter_name")) for p in c.get_editor_property("scalar_parameters")]: raise RuntimeError(f"{collection} has no parameter {name}")
            if name == "WindPhase":  # correct motion vectors, see windphase.py
                from windphase import wind_phase; return Pin(s, wind_phase(s.asset, c))
            return Pin(s, n)
        return s._a("MPC:" + collection + name, f)
    def _a(s, key, f):
        if key not in s._auto: s._auto[key] = f()
        return s._auto[key]
    def uv(s, i=0): return s._a(f"UV{i}", lambda: Pin(s, s.node("TextureCoordinate", coordinate_index=i)))
    def wpos(s, offsets=True): return s._a(f"WPOS{offsets}", lambda: Pin(s, s.node("WorldPosition", world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_DEFAULT if offsets else unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS)))
    def vcol(s): return s._a("VCOL", lambda: Pin(s, s.node("VertexColor"), "", dict(rgb="", r="R", g="G", b="B", a="A")))
    def camera(s): return s._a("CAM", lambda: Pin(s, s.node("CameraPositionWS")))
    def wnormal(s): return s._a("WNORMAL", lambda: Pin(s, s.node("VertexNormalWS")))
    def random(s): return s._a("RND", lambda: Pin(s, s.node("PerInstanceRandom")))
    def objpos(s):
        """World position of the pivot of the mesh or of the instance (ObjectPositionWS would give the middle of the bounds)"""
        def f():
            n = s.node("TransformPosition", transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_INSTANCE, transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD); s.wire((0, 0, 0), n, ""); return Pin(s, n)
        return s._a("OBJPOS", f)
    def t2w(s, v): return s.transform(v, "TRANSFORMSOURCE_TANGENT", "TRANSFORM_WORLD")
    def w2t(s, v): return s.transform(v, "TRANSFORMSOURCE_WORLD", "TRANSFORM_TANGENT")
    def transform(s, v, a, b): n = s.node("Transform", transform_source_type=getattr(unreal.MaterialVectorCoordTransformSource, a), transform_type=getattr(unreal.MaterialVectorCoordTransform, b)); s.wire(v, n, ""); return Pin(s, n)
    def lerp(s, a, b, t): n = s.node("LinearInterpolate"); s.wire(a, n, "A"); s.wire(b, n, "B"); s.wire(t, n, "Alpha"); return Pin(s, n)

    def _word(s, w):
        if w.startswith("MPC_"): return s.mpc(w[4:])
        if w == "VCOL":
            v = s.vcol(); n = s.node("AppendVector"); s.wire(v, n, "A"); s.wire(v.a, n, "B"); return s._a("VCOL4", lambda: Pin(s, n))
        if w in ("TRAMPLE", "RIPPLES"): return s._a(w, lambda: s.texobj(None, default="/Game/Core/RT_" + w.capitalize()))
        return {"WPOS": s.wpos, "WPOS0": lambda: s.wpos(False), "WNORMAL": s.wnormal, "CAM": s.camera, "OBJPOS": s.objpos, "RND": s.random,
                "PIXN": lambda: s._a(w, lambda: Pin(s, s.node("PixelNormalWS"))), "TIME": lambda: s._a(w, lambda: Pin(s, s.node("Time"))), "FACE": lambda: s._a(w, lambda: Pin(s, s.node("TwoSidedSign"))),
                "SCREENPOS": lambda: s._a(w, lambda: Pin(s, s.node("ScreenPosition"), "ViewportUV"))}.get(w, lambda: s.uv(int(w[2:])))()

    def hlsl(s, code, inputs=None, returns=3, outs=None, includes=("/Dino/Nature.ush",), defines=None, name="hlsl"):
        """Custom HLSL. inputs {name: pin|number|tuple}, returns 1..4, outs {name: 1..4} = extra outputs, assigned in the code and read as node.name."""
        inputs = dict(inputs or {})
        bare = re.sub(r"//[^\n]*|/\*.*?\*/", "", code, flags=re.S)
        for w in sorted(set(re.findall(r"\b(MPC_\w+|WPOS0?|WNORMAL|PIXN|VCOL|CAM|OBJPOS|RND|UV[0-3]|TIME|FACE|SCREENPOS)\b", bare)) | {x for x in ("TRAMPLE", "RIPPLES") if re.search(rf"\b{x}(Sampler)?\b", bare)}):
            if w not in inputs: inputs[w] = s._word(w)
        n = s.node("Custom", description=name, output_type=getattr(unreal.CustomMaterialOutputType, OUT_T[returns]))
        arr = []
        for k in inputs: i = unreal.CustomInput(); i.set_editor_property("input_name", k); arr.append(i)
        n.set_editor_property("inputs", arr)
        if outs:
            arr = []
            for k, c in outs.items(): o = unreal.CustomOutput(); o.set_editor_property("output_name", k); o.set_editor_property("output_type", getattr(unreal.CustomMaterialOutputType, OUT_T[c])); arr.append(o)
            n.set_editor_property("additional_outputs", arr)
        if defines:
            arr = []
            for k, v in defines.items(): d = unreal.CustomDefine(); d.set_editor_property("define_name", k); d.set_editor_property("define_value", str(v)); arr.append(d)
            n.set_editor_property("additional_defines", arr)
        n.set_editor_property("include_file_paths", list(includes)); n.set_editor_property("code", code.strip("\n"))
        for k, v in inputs.items(): s.wire(v, n, k)
        return Pin(s, n, "return" if outs else "", {k: k for k in (outs or {})})

    # ---- outputs
    def out(s, **pins):
        """BaseColor Metallic Specular Roughness Normal EmissiveColor Opacity OpacityMask WorldPositionOffset SubsurfaceColor AmbientOcclusion Refraction PixelDepthOffset Displacement CustomData0/1 CustomizedUVs0..7 Anisotropy Tangent"""
        for k, v in pins.items():
            if v is None: continue
            p = s.pin(v); e = getattr(unreal.MaterialProperty, "MP_" + re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", k).upper(), None)
            if e is None: L.connect_material_output(p.node, p.out, k)     # the ones Python hides
            elif not MEL.connect_material_property(p.node, p.out, e): raise RuntimeError(f"cannot connect {p.node.get_name()}.{p.out} to {k}")
    def water_out(s, scattering, absorption, phase_g=0.0, color_scale=1.0):
        """Single layer water: Mat(shading="SingleLayerWater"); coefficients per cm"""
        n = s.node("SingleLayerWaterMaterialOutput"); names = [str(x) for x in MEL.get_material_expression_input_names(n)]
        for want, v in (("Scattering", scattering), ("Absorption", absorption), ("Phase", phase_g), ("Behind", color_scale)):
            for x in names:
                if want.lower() in x.lower(): s.wire(v, n, x)
    def compile(s):
        s._used = True; MEL.layout_material_expressions(s.asset); return [str(e) for e in MEL.recompile_material(s.asset)]
    def done(s, save=True):
        """yield from m.done(): compile, wait, raise a readable error, save."""
        s.compile(); yield "shaders"; check(s.asset)
        if save: save_sure(s.asset)
        print("material ok", s.path)


def save_sure(asset, seconds=90):
    """Saving fails silently while another editor or game holds the file: try again, then say so."""
    import time
    t = time.time()
    while not EAL.save_loaded_asset(asset, False):
        if time.time() - t > seconds: raise RuntimeError("NOT SAVED, the file is held by another process: " + asset.get_path_name())
        time.sleep(3)


def check(*mats):
    """Raises with the real compiler messages. Call after `yield "shaders"`."""
    bad = []
    for m in mats:
        a = m.asset if isinstance(m, Mat) else unreal.load_asset(m) if isinstance(m, str) else m
        errs = sorted(set(str(e) for e in L.get_material_errors(a)))
        if errs: bad.append(a.get_path_name() + "\n    " + "\n    ".join(errs[:12]))
    if bad: raise RuntimeError("MATERIAL ERRORS\n" + "\n".join(bad))


def instance(path, parent, save=True, two_sided=None, blend=None, clip=None, **params):
    """Creates or updates a material instance. params: number -> scalar, tuple -> vector, "/Game/..." -> texture, bool -> static switch. Parameters not given go back to the parent's value. Unknown names raise."""
    path = path.split(".")[0]; pa = parent.asset if isinstance(parent, Mat) else unreal.load_asset(parent) if isinstance(parent, str) else parent
    if pa is None: raise RuntimeError(f"no parent material {parent}")
    a = unreal.load_asset(path) if EAL.does_asset_exist(path) else None
    a = a or unreal.AssetToolsHelpers.get_asset_tools().create_asset(path.rsplit("/", 1)[1], path.rsplit("/", 1)[0], unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    if not isinstance(a, unreal.MaterialInstanceConstant): raise RuntimeError(path + " exists and is not a material instance")
    MEL.set_material_instance_parent(a, pa); MEL.clear_all_material_instance_parameters(a)
    names = {str(x) for f in (MEL.get_scalar_parameter_names, MEL.get_vector_parameter_names, MEL.get_texture_parameter_names, MEL.get_static_switch_parameter_names) for x in f(pa)}
    for k, v in params.items():
        if k not in names: raise RuntimeError(f"{path}: the parent has no parameter {k}. It has: {sorted(names)}")
        if isinstance(v, bool): MEL.set_material_instance_static_switch_parameter_value(a, k, v, update_material_instance=False)
        elif isinstance(v, (int, float)): MEL.set_material_instance_scalar_parameter_value(a, k, float(v))
        elif isinstance(v, str) or isinstance(v, unreal.Texture):
            t = unreal.load_asset(v) if isinstance(v, str) else v
            if t is None: raise RuntimeError(f"{path}: no texture {v}")
            MEL.set_material_instance_texture_parameter_value(a, k, t)
        else: MEL.set_material_instance_vector_parameter_value(a, k, unreal.LinearColor(*(list(map(float, v)) + [1.0] * (4 - len(v)))))
    if two_sided is not None or blend is not None or clip is not None:
        o = a.get_editor_property("base_property_overrides")
        if two_sided is not None: o.set_editor_property("override_two_sided", True); o.set_editor_property("two_sided", two_sided)
        if blend is not None: o.set_editor_property("override_blend_mode", True); o.set_editor_property("blend_mode", _enum(unreal.BlendMode, blend))
        if clip is not None: o.set_editor_property("override_opacity_mask_clip_value", True); o.set_editor_property("opacity_mask_clip_value", clip)
        a.set_editor_property("base_property_overrides", o)
    MEL.update_material_instance(a)
    if save: save_sure(a)
    return path


def set_nature(**kv):
    """Look-dev: sets MPC_Nature values in the open editor world (not saved): matlib.set_nature(SnowCover=.8, Wetness=0)"""
    w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world(); c = unreal.load_asset(MPC)
    for k, v in kv.items():
        if isinstance(v, (int, float)): unreal.MaterialLibrary.set_scalar_parameter_value(w, c, k, float(v))
        else: unreal.MaterialLibrary.set_vector_parameter_value(w, c, k, unreal.LinearColor(*(list(map(float, v)) + [0.0] * (4 - len(v)))))
