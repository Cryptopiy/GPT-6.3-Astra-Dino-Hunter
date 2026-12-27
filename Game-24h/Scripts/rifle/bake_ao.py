"""Ambient occlusion of the rifle into its uv charts (bolt group and the rest separately, so open parts are not black).
  python Tools/slot.py blender -- "blender.exe" --factory-startup -b --python Scripts/rifle/bake_ao.py -- [cpu|gpu]"""
import sys, os, numpy as np, bpy
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")); sys.path[:0] = [os.path.join(ROOT, "Tools")]
import dmesh
gpu = "gpu" in sys.argv; W = os.path.join(ROOT, "Work", "rifle"); sc = bpy.context.scene; bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; sc.render.engine = "CYCLES"
if gpu:
    pr = bpy.context.preferences.addons["cycles"].preferences; pr.compute_device_type = "OPTIX"; pr.get_devices()
    for d in pr.devices: d.use = d.type == "OPTIX"
    sc.cycles.device = "GPU"
sc.cycles.samples = 32; sc.world = bpy.data.worlds.new("w"); sc.world.light_settings.distance = .022; sc.render.bake.margin = 3; sc.render.bake.use_clear = False
SIZE = {"M_Rifle_Wood": 3072, "M_Rifle_Metal": 2048, "M_Rifle_Scope": 2048}


def run(path, tag, groups):
    d = dmesh.load(path); names = [b["name"] for b in d["bones"]]; mats = d["materials"]; imgs = {}
    for m in mats: s = SIZE.get(m, 1024); imgs[m] = bpy.data.images.new(m + tag, s, s, float_buffer=False, alpha=False); imgs[m].generated_color = (1, 1, 1, 1)
    tb = d["BI"][d["T"][:, 0], 0] if d["bones"] else np.zeros(len(d["T"]), int)
    for g in groups:
        sel = np.isin(tb, [names.index(n) for n in g]) if d["bones"] else np.ones(len(d["T"]), bool)
        if g == groups[0] and d["bones"]: sel = ~np.isin(tb, [names.index(n) for n in groups[1]])
        T = d["T"][sel].astype(np.int32); me = bpy.data.meshes.new("m"); me.vertices.add(len(d["P"])); me.vertices.foreach_set("co", d["P"].ravel()); me.loops.add(T.size); me.loops.foreach_set("vertex_index", T.ravel()); me.polygons.add(len(T)); me.polygons.foreach_set("loop_start", np.arange(0, T.size, 3, dtype=np.int32)); me.polygons.foreach_set("material_index", d["MAT"][sel].astype(np.int32)); me.update(calc_edges=True)
        me.uv_layers.new(name="u").data.foreach_set("uv", d["UV0"][T.ravel()].ravel()); me.polygons.foreach_set("use_smooth", np.ones(len(T), bool)); me.normals_split_custom_set_from_vertices([tuple(n) for n in d["N"]])
        for m in mats:
            M = bpy.data.materials.new(m); M.use_nodes = True; n = M.node_tree.nodes.new("ShaderNodeTexImage"); n.image = imgs[m]; M.node_tree.nodes.active = n; me.materials.append(M)
        o = bpy.data.objects.new("o", me); sc.collection.objects.link(o); bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.bake(type="AO"); bpy.data.objects.remove(o)
    for m, i in imgs.items():
        if "Lens" in m: continue
        i.filepath_raw = os.path.join(W, f"ao_{m[8:].lower()}{tag}.png"); i.file_format = "PNG"; i.save(); print("saved", i.filepath_raw)


S = os.path.join(ROOT, "Source_Assets", "rifle")
run(S + "/rifle.dmesh", "", [["rifle"], ["shroud", "bolt", "firing_pin", "knob"]])
for n in ("cartridge", "case"): run(f"{S}/{n}.dmesh", "_" + n, [["root"]])
