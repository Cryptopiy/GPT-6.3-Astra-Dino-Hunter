"""Cycles look-dev: python Tools/slot.py gpu -- "blender.exe" --factory-startup -b --python Scripts/camp/preview.py -- '{"out":"Work/camp/x.png","items":[{"m":"table","loc":[0,0,0],"rz":0}],"cam":[2,-2,1.6],"at":[0,0,.5],"lens":35}'"""
import sys, os, json, math, bpy, numpy as np
from mathutils import Vector
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")); sys.path[:0] = [os.path.join(ROOT, "Tools")]
import dmesh
A = json.loads(sys.argv[sys.argv.index("--") + 1]); bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
T = lambda p: next((os.path.join(ROOT, q) for q in p if os.path.exists(os.path.join(ROOT, q))), None)
TEX = {"Boards": (["References/textures/boards_weathered.png"], (.33, .31, .28), .85, 0), "Wood": (["References/textures/wood_silver.png"], (.35, .32, .28), .85, 0), "Bark": (["References/textures/bark_douglasfir.png"], (.1, .07, .05), .9, 0), "SplitWood": (["References/camp_tex/split_fir.png"], (.5, .33, .18), .8, 0),
 "LogEnd": ([], (.45, .32, .2), .85, 0), "Char": (["References/camp_tex/charred_log.png"], (.015, .015, .016), .7, 0), "Ash": (["References/textures/charcoal_ash.png"], (.3, .29, .28), .95, 0), "Stone": (["References/textures/granite_lichen.png"], (.2, .19, .18), .8, 0), "Steel": (["References/camp_tex/steel_mug.png"], (.35, .34, .33), .42, 1), "Coffee": ([], (.012, .005, .002), .05, 0),
 "Brass": (["References/camp_tex/brass_old.png"], (.45, .3, .12), .38, 1), "Copper": ([], (.6, .28, .15), .3, 1), "Card": ([], (.5, .38, .2), .9, 0), "CardIn": ([], (.35, .28, .2), .95, 0), "Leather": (["References/journal/leather_C.png"], (.07, .03, .015), .55, 0), "PageEdge": ([], (.55, .45, .3), .95, 0), "Page": (["References/journal/paper_C.png"], (.7, .6, .42), .95, 0),
 "Canvas": (["References/camp_tex/canvas_tent.png"], (.55, .5, .4), .95, 0), "Wool": (["References/camp_tex/wool_blanket.png"], (.25, .08, .05), .95, 0), "Rope": ([], (.4, .32, .2), .95, 0), "Waxed": (["References/textures/canvas_waxed.png"], (.1, .1, .05), .6, 0), "Button": ([], (.4, .35, .25), .35, 1)}
def mat(n):
    if n in bpy.data.materials: return bpy.data.materials[n]
    files, col, ro, me = TEX.get(n, ([], (.4, .4, .4), .6, 0)); m = bpy.data.materials.new(n); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = ro; b.inputs["Metallic"].default_value = me
    f = None if A.get("clay") else T(files); L = nt.links; att = nt.nodes.new("ShaderNodeVertexColor"); att.layer_name = "COL"; sep = nt.nodes.new("ShaderNodeSeparateColor"); L.new(att.outputs[0], sep.inputs[0])
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.inputs[7].default_value = (*(np.array(col) * .08), 1); mx.inputs[6].default_value = (*col, 1)
    if f: t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(f, check_existing=True); L.new(t.outputs[0], mx.inputs[6])
    mm = nt.nodes.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; mm.inputs[1].default_value = .85; L.new(sep.outputs[0], mm.inputs[0]); L.new(mm.outputs[0], mx.inputs[0]); L.new(mx.outputs[2], b.inputs["Base Color"])
    if n in ("Char", "Ash", "Bark", "SplitWood", "LogEnd"): b.inputs["Emission Color"].default_value = (1, .13, .01, 1); e = nt.nodes.new("ShaderNodeMath"); e.operation = "MULTIPLY"; e.inputs[1].default_value = A.get("glow", 4); L.new(sep.outputs[2], e.inputs[0]); L.new(e.outputs[0], b.inputs["Emission Strength"])
    if n == "Glass": b.inputs["Transmission Weight"].default_value = 1; b.inputs["Roughness"].default_value = .02; b.inputs["Base Color"].default_value = (.95, .95, .9, 1); b.inputs["IOR"].default_value = 1.1
    if n == "Flame": b.inputs["Emission Color"].default_value = (1, .55, .15, 1); b.inputs["Emission Strength"].default_value = 12
    return m
def load(it):
    d = dmesh.load(os.path.join(ROOT, "Source_Assets/camp", it["m"] + ".dmesh")); P, N, F = d["P"], d["N"], d["T"].astype(np.int32); me = bpy.data.meshes.new(it["m"]); me.vertices.add(len(P)); me.vertices.foreach_set("co", P.ravel()); me.loops.add(F.size); me.loops.foreach_set("vertex_index", F.ravel()); me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, F.size, 3, dtype=np.int32)); me.polygons.foreach_set("material_index", d["MAT"].astype(np.int32)); me.update(calc_edges=True)
    me.uv_layers.new(name="UV0").data.foreach_set("uv", d["UV0"][F.ravel()].ravel()); c = me.color_attributes.new("COL", "FLOAT_COLOR", "POINT"); c.data.foreach_set("color", d["COL"].ravel()); me.polygons.foreach_set("use_smooth", np.ones(len(F), bool)); me.normals_split_custom_set_from_vertices(N.tolist())
    for m in d["materials"]: me.materials.append(mat(m))
    o = bpy.data.objects.new(it["m"], me); sc.collection.objects.link(o); o.location = it.get("loc", (0, 0, 0)); o.rotation_euler = [math.radians(x) for x in it.get("rot", (0, 0, it.get("rz", 0)))]; s = it.get("s", 1); o.scale = (s, s, s)
for it in A["items"]: load(it)
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, A.get("ground", 0))); g = bpy.context.object; gm = bpy.data.materials.new("g"); gm.use_nodes = True; gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.09, .1, .05, 1); gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1; g.data.materials.append(gm)
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.55, .65, .8, 1); w.node_tree.nodes["Background"].inputs[1].default_value = A.get("sky", .7)
l = bpy.data.lights.new("s", "SUN"); l.energy = A.get("sun", 3.5); l.angle = .02; l.color = (1, .88, .7); o = bpy.data.objects.new("s", l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(A.get("sunel", 58)), 0, math.radians(A.get("sunaz", 40)))
c = bpy.data.cameras.new("c"); o = bpy.data.objects.new("c", c); sc.collection.objects.link(o); o.location = A["cam"]; o.rotation_euler = (Vector(A["at"]) - Vector(A["cam"])).to_track_quat("-Z", "Y").to_euler(); c.lens = A.get("lens", 35); c.clip_start = .01; sc.camera = o
sc.render.engine = "CYCLES"; pr = bpy.context.preferences.addons["cycles"].preferences; pr.compute_device_type = "OPTIX"; pr.get_devices()
for d in pr.devices: d.use = d.type == "OPTIX"
sc.cycles.device = "GPU"; sc.cycles.samples = A.get("samples", 48); sc.cycles.use_denoising = True; sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"; sc.render.resolution_x, sc.render.resolution_y = A.get("res", (1600, 900)); sc.render.filepath = os.path.join(ROOT, A["out"]); bpy.ops.render.render(write_still=True)
