"""Tiny material builder for the ground team (editor Python)."""
import unreal
MEL = unreal.MaterialEditingLibrary; EAL = unreal.EditorAssetLibrary
MP = unreal.MaterialProperty
def asset(path, cls, factory):
    if EAL.does_asset_exist(path): return unreal.load_asset(path)
    d, n = path.rsplit("/", 1); return unreal.AssetToolsHelpers.get_asset_tools().create_asset(n, d, cls, factory)
def save(a, tries=240):
    """a running game of another team may hold the file open: then Unreal only logs a warning and the old asset stays on disk"""
    import time
    for i in range(tries):
        if EAL.save_loaded_asset(a, False): return
        time.sleep(1)
    raise RuntimeError("NOT SAVED (file in use): " + a.get_path_name())
class Mat:
    def __init__(s, path):
        s.m = asset(path, unreal.Material, unreal.MaterialFactoryNew()); s.path = path; from mat_clear import clear_graph; clear_graph(s.m); s.y = 0
    def node(s, cls, **p):
        s.y += 90; n = MEL.create_material_expression(s.m, getattr(unreal, "MaterialExpression" + cls), -900, s.y)
        for k, v in p.items(): n.set_editor_property(k, v)
        return n
    def set(s, **p):
        for k, v in p.items(): s.m.set_editor_property(k, v)
        return s
    def scalar(s, name, v): return s.node("ScalarParameter", parameter_name=name, default_value=float(v))
    def vector(s, name, v): return s.node("VectorParameter", parameter_name=name, default_value=unreal.LinearColor(*v))
    def nature(s, name, default=0.0):
        """parameter of MPC_Nature; before the collection exists a plain parameter of the same name"""
        p = "/Game/Core/MPC_Nature"
        if EAL.does_asset_exist(p):
            c = unreal.load_asset(p); n = s.node("CollectionParameter"); n.set_editor_property("collection", c); n.set_editor_property("parameter_name", name); return n
        return s.scalar("Dbg" + name, default)
    def texobj(s, name, tex):
        n = s.node("TextureObjectParameter", parameter_name=name); n.set_editor_property("texture", tex)
        st = {unreal.TextureCompressionSettings.TC_BC7: unreal.MaterialSamplerType.SAMPLERTYPE_COLOR if tex.get_editor_property("srgb") else unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR}.get(tex.get_editor_property("compression_settings"))
        if st is not None: n.set_editor_property("sampler_type", st)
        return n
    def custom(s, code, inputs, outs=(), ret=3, name="G", includes=("/Dino/Ground.ush",)):
        """inputs {name: node | (node, output)}, outs [(name, dim)]"""
        n = s.node("Custom"); ty = {1: "CMOT_FLOAT1", 2: "CMOT_FLOAT2", 3: "CMOT_FLOAT3", 4: "CMOT_FLOAT4"}; t = lambda d: getattr(unreal.CustomMaterialOutputType, ty[d])
        L = []
        for k in inputs:
            c = unreal.CustomInput(); c.set_editor_property("input_name", k); L.append(c)
        n.set_editor_property("inputs", L); A = []
        for k, d in outs:
            o = unreal.CustomOutput(); o.set_editor_property("output_name", k); o.set_editor_property("output_type", t(d)); A.append(o)
        n.set_editor_property("additional_outputs", A); n.set_editor_property("output_type", t(ret)); n.set_editor_property("include_file_paths", list(includes)); n.set_editor_property("description", name); n.set_editor_property("code", code)
        for k, v in inputs.items():
            a, o = v if isinstance(v, tuple) else (v, "")
            if not MEL.connect_material_expressions(a, o, n, k): raise RuntimeError(f"cannot connect {k} ({a.get_class().get_name()} '{o}')")
        return n
    def link(s, a, out, b, inp):
        if not MEL.connect_material_expressions(a, out, b, inp): raise RuntimeError(f"link {out}->{inp}")
    def out(s, n, o, prop):
        if not MEL.connect_material_property(n, o, prop): raise RuntimeError(f"cannot connect output {o} to {prop}")
    def attributes(s, **pins):
        """everything through a MakeMaterialAttributes node (the only way to reach Displacement from Python); pins {PinName: (node, output)}"""
        a = s.node("MakeMaterialAttributes")
        for k, (n, o) in pins.items(): s.link(n, o, a, k)
        s.set(use_material_attributes=True); s.out(a, "", MP.MP_MATERIAL_ATTRIBUTES)
    def finish(s):
        for u in ("used_with_nanite", "used_with_instanced_static_meshes", "used_with_voxels"):
            try: s.m.set_editor_property(u, True)
            except Exception as e: print(u, e)
        MEL.recompile_material(s.m); save(s.m)
def instance(path, parent, scalars={}, vectors={}, textures={}):
    i = asset(path, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew()); MEL.set_material_instance_parent(i, parent if not isinstance(parent, str) else unreal.load_asset(parent))
    for k, v in scalars.items(): MEL.set_material_instance_scalar_parameter_value(i, k, float(v))
    for k, v in vectors.items(): MEL.set_material_instance_vector_parameter_value(i, k, unreal.LinearColor(*v))
    for k, v in textures.items(): MEL.set_material_instance_texture_parameter_value(i, k, v)
    MEL.update_material_instance(i); EAL.save_loaded_asset(i, False); return i
def errors(m):
    e = list(unreal.DinoEditorLibrary.get_material_errors(m)); 
    if e: print("MATERIAL ERRORS", m.get_name(), "\n  ".join(e[:12]))
    return e
