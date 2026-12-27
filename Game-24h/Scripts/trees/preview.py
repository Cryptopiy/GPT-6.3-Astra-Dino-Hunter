"""Cycles look-dev of trees and parts (runs inside Blender through Tools/slot.py gpu).
    blender -b --python Scripts/trees/preview.py -- scene.json
scene: {"out":png,"size":[w,h],"samples":64,"sun":[azimuth,elevation,strength],"sky":1.0,"cam":[x,y,z],"look":[x,y,z],"fov":40,"bg":[r,g,b],
        "ground":true,"meshes":[{"file":dmesh,"loc":[..],"yaw":deg,"scale":1}],"trees":[{"dir":"Source_Assets/trees/x","variant":"","loc":[..],"yaw":..,"scale":1}]}"""
import bpy, sys, json, math, os
import numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")); sys.path.insert(0, os.path.join(ROOT, "Tools")); import dmesh
from mathutils import Matrix, Vector
S = json.load(open(sys.argv[sys.argv.index("--") + 1])); P = lambda p: p if os.path.isabs(p) else os.path.join(ROOT, p)
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
MESH = {}


def nodes(m):
    m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); return nt, nt.nodes, nt.links


def mat_needle(name):
    m = bpy.data.materials.new(name); nt, N, L = nodes(m); o = N.new("ShaderNodeOutputMaterial"); c = N.new("ShaderNodeVertexColor"); c.layer_name = "COL"; sp = N.new("ShaderNodeSeparateColor"); L.new(c.outputs[0], sp.inputs[0])
    uv = N.new("ShaderNodeUVMap"); uv.uv_map = "UV1"; su = N.new("ShaderNodeSeparateXYZ"); L.new(uv.outputs[0], su.inputs[0])
    def mix(f, a, b):
        x = N.new("ShaderNodeMix"); x.data_type = "RGBA"
        if isinstance(f, (int, float)): x.inputs[0].default_value = f
        else: L.new(f, x.inputs[0])
        for i, v in ((6, a), (7, b)):
            if isinstance(v, tuple): x.inputs[i].default_value = (*v, 1)
            else: L.new(v, x.inputs[i])
        return x.outputs[2]
    def is_(k):
        x = N.new("ShaderNodeMath"); x.operation = "COMPARE"; L.new(su.outputs[0], x.inputs[0]); x.inputs[1].default_value = k; x.inputs[2].default_value = .4; return x.outputs[0]
    cedar = "Cedar" in name
    col = mix(sp.outputs[1], (.030, .058, .014) if not cedar else (.045, .085, .018), (.052, .085, .022) if not cedar else (.07, .12, .025)); col = mix(sp.outputs[0], col, (.13, .19, .03)); col = mix(is_(1.), col, (.10, .065, .04)); col = mix(is_(2.), col, (.19, .075, .025)); col = mix(is_(3.), col, (.24, .27, .17)); col = mix(is_(4.), col, (.12, .16, .02)); col = mix(is_(5.), col, (.8, .83, .88))
    ao = N.new("ShaderNodeMix"); ao.data_type = "RGBA"; ao.blend_type = "MULTIPLY"; ao.inputs[0].default_value = .4; L.new(col, ao.inputs[6]); L.new(sp.outputs[2], ao.inputs[7]); col = ao.outputs[2]
    b = N.new("ShaderNodeBsdfPrincipled"); L.new(col, b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .5; tr = N.new("ShaderNodeBsdfTranslucent"); L.new(col, tr.inputs[0]); a = N.new("ShaderNodeMixShader"); a.inputs[0].default_value = .3
    L.new(b.outputs[0], a.inputs[1]); L.new(tr.outputs[0], a.inputs[2]); L.new(a.outputs[0], o.inputs[0]); return m


def mat_tex(name, tex, scale=1.):
    m = bpy.data.materials.new(name); nt, N, L = nodes(m); o = N.new("ShaderNodeOutputMaterial"); b = N.new("ShaderNodeBsdfPrincipled"); t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(P(tex)); u = N.new("ShaderNodeUVMap"); u.uv_map = "UV0"; L.new(u.outputs[0], t.inputs[0])
    c = N.new("ShaderNodeVertexColor"); c.layer_name = "COL"; sp = N.new("ShaderNodeSeparateColor"); L.new(c.outputs[0], sp.inputs[0]); x = N.new("ShaderNodeMix"); x.data_type = "RGBA"; x.inputs[7].default_value = (.09, .12, .015, 1); L.new(sp.outputs[0], x.inputs[0]); L.new(t.outputs[0], x.inputs[6])
    L.new(x.outputs[2], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .85; L.new(b.outputs[0], o.inputs[0]); return m


def mat_leaf(name, tex):
    m = bpy.data.materials.new(name); nt, N, L = nodes(m); o = N.new("ShaderNodeOutputMaterial"); b = N.new("ShaderNodeBsdfPrincipled"); t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(P(tex)); u = N.new("ShaderNodeUVMap"); u.uv_map = "UV0"; L.new(u.outputs[0], t.inputs[0])
    L.new(t.outputs[0], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .45; tr = N.new("ShaderNodeBsdfTranslucent"); L.new(t.outputs[0], tr.inputs[0]); a = N.new("ShaderNodeMixShader"); a.inputs[0].default_value = .45; L.new(b.outputs[0], a.inputs[1]); L.new(tr.outputs[0], a.inputs[2]); L.new(a.outputs[0], o.inputs[0]); return m


MATS = {}
BARK = json.load(open(os.path.join(ROOT, "Scripts/trees/materials.json"))) if os.path.exists(os.path.join(ROOT, "Scripts/trees/materials.json")) else {}


def material(n):
    if n not in MATS:
        d = BARK.get(n, {})
        if "leaf" in d: MATS[n] = mat_leaf(n, d["leaf"])
        elif "color" in d and os.path.exists(P(d["color"])): MATS[n] = mat_tex(n, d["color"])
        else: MATS[n] = mat_needle(n)
    return MATS[n]


def mesh(f):
    if f in MESH: return MESH[f]
    d = dmesh.load(P(f)); me = bpy.data.meshes.new(os.path.basename(f)); n, k = len(d["P"]), len(d["T"])
    me.vertices.add(n); me.vertices.foreach_set("co", d["P"].ravel()); me.loops.add(3 * k); me.loops.foreach_set("vertex_index", d["T"].astype(np.int32).ravel()); me.polygons.add(k); me.polygons.foreach_set("loop_start", np.arange(k, dtype=np.int32) * 3)
    me.polygons.foreach_set("material_index", d["MAT"].astype(np.int32)); me.polygons.foreach_set("use_smooth", np.ones(k, bool)); ix = d["T"].ravel()
    for u in ("UV0", "UV1"):
        if u in d: me.uv_layers.new(name=u).data.foreach_set("uv", d[u][ix].ravel())
    if "COL" in d: me.color_attributes.new("COL", "FLOAT_COLOR", "POINT").data.foreach_set("color", d["COL"].ravel())
    for m in d["materials"]: me.materials.append(material(m))
    me.update(); me.normals_split_custom_set_from_vertices(d["N"].tolist()); MESH[f] = me; return me


COLS = {}


def tree(dir_, variant):
    key = (dir_, variant)
    if key in COLS: return COLS[key]
    c = bpy.data.collections.new(os.path.basename(dir_) + variant); COLS[key] = c; z = np.load(P(dir_ + f"/tree{variant}.npz"), allow_pickle=False); parts = [str(x) for x in z["parts"]]; X = z["xform"]; pi = z["part"]
    c.objects.link(bpy.data.objects.new("trunk", mesh(dir_ + f"/trunk.dmesh")))
    for i, p in enumerate(pi):
        o = bpy.data.objects.new("i", mesh(parts[p])); o.matrix_world = Matrix(np.vstack([X[i], [0, 0, 0, 1]]).tolist()); c.objects.link(o)
    return c


def place(ob, d):
    ob.location = d.get("loc", (0, 0, 0)); ob.rotation_euler = [math.radians(a) for a in d.get("rot", (0, 0, d.get("yaw", 0)))]; ob.scale = [d.get("scale", 1)] * 3; sc.collection.objects.link(ob)


for d in S.get("meshes", []): place(bpy.data.objects.new("m", mesh(d["file"])), d)
for d in S.get("trees", []):
    e = bpy.data.objects.new("t", None); e.instance_type = "COLLECTION"; e.instance_collection = tree(d["dir"], d.get("variant", "")); place(e, d)
if S.get("ground", True):
    me = bpy.data.meshes.new("g"); s = 3000.; me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)]); g = bpy.data.materials.new("g"); nt, N, L = nodes(g); o = N.new("ShaderNodeOutputMaterial"); b = N.new("ShaderNodeBsdfDiffuse"); b.inputs[0].default_value = (.055, .06, .03, 1); L.new(b.outputs[0], o.inputs[0]); me.materials.append(g); sc.collection.objects.link(bpy.data.objects.new("g", me))
w = bpy.data.worlds.new("w"); sc.world = w; nt, N, L = nodes(w); o = N.new("ShaderNodeOutputWorld"); b = N.new("ShaderNodeBackground"); b.inputs[0].default_value = (*S.get("bg", (.75, .8, .85)), 1); b.inputs[1].default_value = S.get("sky", 1.); L.new(b.outputs[0], o.inputs[0])
az, el, st = S.get("sun", (130, 40, 3))
if st > 0:
    l = bpy.data.lights.new("s", "SUN"); l.energy = st; l.angle = .02; l.color = S.get("suncol", (1, .93, .82)); ob = bpy.data.objects.new("s", l); a, e = math.radians(az), math.radians(el); v = Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))); ob.rotation_euler = v.to_track_quat("Z", "Y").to_euler(); sc.collection.objects.link(ob)
cam = bpy.data.cameras.new("c"); cam.angle = math.radians(S.get("fov", 40)); cam.clip_end = 5000; cam.clip_start = .02; co = bpy.data.objects.new("c", cam); co.location = S["cam"]; co.rotation_euler = (Vector(S["look"]) - Vector(S["cam"])).to_track_quat("-Z", "Y").to_euler(); sc.collection.objects.link(co); sc.camera = co
sc.render.engine = "CYCLES"; pr = bpy.context.preferences.addons["cycles"].preferences; pr.compute_device_type = "OPTIX"; pr.get_devices()
for x in pr.devices: x.use = x.type == "OPTIX"
sc.cycles.device = "GPU"; sc.cycles.samples = S.get("samples", 48); sc.cycles.use_denoising = True; sc.cycles.max_bounces = 6; sc.cycles.transmission_bounces = 4
sc.render.resolution_x, sc.render.resolution_y = S.get("size", (1200, 900)); sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = S.get("exposure", 0.); sc.render.filepath = P(S["out"]); os.makedirs(os.path.dirname(P(S["out"])), exist_ok=True); bpy.ops.render.render(write_still=True); print("WROTE", S["out"])
