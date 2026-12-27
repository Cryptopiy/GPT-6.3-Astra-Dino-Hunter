"""Clay preview of .dmesh files in a row: blender -b --python Scripts/ground/bl_preview.py -- out.png a.dmesh b.dmesh ... [--yaw 30] [--pitch 20] [--color]"""
import bpy, sys, os, math, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../Tools")); import dmesh
a = sys.argv[sys.argv.index("--") + 1:]; opt = {}
while any(x.startswith("--") for x in a):
    i = next(i for i, x in enumerate(a) if x.startswith("--")); opt[a[i][2:]] = a[i + 1]; del a[i:i + 2]
out, files = a[0], a[1:]; yaw, pitch = math.radians(float(opt.get("yaw", 35))), math.radians(float(opt.get("pitch", 18)))
C = bpy.context; bpy.ops.wm.read_factory_settings(use_empty=True)
COL = {"MossSprig": (.16, .24, .02), "Snow": (.8, .8, .82)}
right = np.array([-math.sin(yaw), math.cos(yaw), 0]); x = 0; zmax = 0
for f in files:
    m = dmesh.load(f); P = m["P"]; r = P @ right; w = r.max() - r.min(); P = P + right * (x - r.min()); x += w * 1.08; zmax = max(zmax, P[:, 2].max())
    me = bpy.data.meshes.new("m"); me.from_pydata([], [], []); me.vertices.add(len(P)); me.vertices.foreach_set("co", P.reshape(-1).astype(np.float32))
    t = m["T"]; me.loops.add(t.size); me.loops.foreach_set("vertex_index", t.reshape(-1).astype(np.int32)); me.polygons.add(len(t)); me.polygons.foreach_set("loop_start", np.arange(0, t.size, 3, dtype=np.int32))
    me.polygons.foreach_set("material_index", m["MAT"].astype(np.int32)); me.update(calc_edges=True); me.validate()
    if "COL" in m:
        ca = me.color_attributes.new("C", "FLOAT_COLOR", "POINT"); ca.data.foreach_set("color", m["COL"].reshape(-1))
    for s in m["materials"]:
        mt = bpy.data.materials.new(s); mt.use_nodes = True; nt = mt.node_tree; b = nt.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value = .8
        vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "C"; sp = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(vc.outputs[0], sp.inputs[0])
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.inputs[6].default_value = (*COL.get(s, (.35, .34, .33)), 1); mx.inputs[7].default_value = (.13, .18, .02, 1); nt.links.new(sp.outputs[1], mx.inputs[0])
        if s == "MossSprig": mx.inputs[6].default_value = (.03, .05, .005, 1); mx.inputs[7].default_value = (.25, .36, .04, 1)
        ml = nt.nodes.new("ShaderNodeMix"); ml.data_type = "RGBA"; ml.blend_type = "MULTIPLY"; ml.inputs[0].default_value = 1; nt.links.new(mx.outputs[2], ml.inputs[6]); nt.links.new(sp.outputs[0], ml.inputs[7]); nt.links.new(ml.outputs[2], b.inputs[0])
        me.materials.append(mt)
    o = bpy.data.objects.new("o", me); C.scene.collection.objects.link(o); me.polygons.foreach_set("use_smooth", np.ones(len(t), bool))
    if "N" in m: me.normals_split_custom_set_from_vertices(m["N"])
bpy.ops.mesh.primitive_plane_add(size=200); bpy.context.object.data.materials.append(bpy.data.materials.new("g"))
W = x; ctr = right * (W / 2) + np.array([0, 0, zmax * float(opt.get("cz", .42))]); f = np.array([math.cos(yaw) * math.cos(pitch), math.sin(yaw) * math.cos(pitch), math.sin(pitch)])
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); C.scene.collection.objects.link(cam); C.scene.camera = cam; cam.data.lens = 70; rx, ry = int(opt.get("w", 1600)), int(opt.get("h", 700)); asp = rx / ry
dist = max(W * .53 / math.tan(math.atan(18 / 70)), zmax * asp * .75 / math.tan(math.atan(18 / 70))) / float(opt.get("zoom", 1)); cam.location = ctr + f * dist
from mathutils import Vector
cam.rotation_euler = Vector(-f).to_track_quat("-Z", "Y").to_euler()
s = bpy.data.objects.new("s", bpy.data.lights.new("s", "SUN")); s.data.energy = 3.0; s.data.angle = .05; s.rotation_euler = (math.radians(55), 0, yaw + math.radians(90 + 60)); C.scene.collection.objects.link(s)
wd = bpy.data.worlds.new("w"); C.scene.world = wd; wd.use_nodes = True; wd.node_tree.nodes["Background"].inputs[0].default_value = (.55, .65, .8, 1); wd.node_tree.nodes["Background"].inputs[1].default_value = .7
S = C.scene; S.render.engine = "CYCLES"; S.cycles.samples = 24; S.cycles.use_denoising = True; S.cycles.max_bounces = 3
if opt.get("gpu"):
    pr = C.preferences.addons["cycles"].preferences; pr.compute_device_type = "OPTIX"; pr.get_devices(); [setattr(d, "use", True) for d in pr.devices]; S.cycles.device = "GPU"
S.render.resolution_x, S.render.resolution_y = rx, ry; S.view_settings.view_transform = "AgX"; S.render.filepath = os.path.abspath(out); bpy.ops.render.render(write_still=True)
