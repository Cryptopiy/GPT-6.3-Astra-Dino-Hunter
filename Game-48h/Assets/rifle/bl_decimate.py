"""Blender side: reduce the raw surface nets. blender -b --python bl_decimate.py -- raw.npz out.npz name=target ..."""
import sys

import bpy
import numpy as np

a = sys.argv[sys.argv.index("--") + 1:]
src, dst = np.load(a[0]), a[1]
out = {}
for item in a[2:]:
    name, target = item.split("=")
    V, F = src[name + "_V"], src[name + "_F"]
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V))
    me.vertices.foreach_set("co", V.astype(np.float32).ravel())
    me.loops.add(F.size)
    me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
    me.polygons.add(len(F))
    me.polygons.foreach_set("loop_start", np.arange(0, F.size, 3, dtype=np.int32))
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    m = ob.modifiers.new("d", "DECIMATE")
    m.ratio = min(1.0, float(target) / max(len(F), 1))
    m.use_collapse_triangulate = True
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me2 = ev.to_mesh()
    v = np.empty(len(me2.vertices) * 3, np.float32)
    me2.vertices.foreach_get("co", v)
    me2.calc_loop_triangles()
    f = np.empty(len(me2.loop_triangles) * 3, np.int32)
    me2.loop_triangles.foreach_get("vertices", f)
    out[name + "_V"], out[name + "_F"] = v.reshape(-1, 3), f.reshape(-1, 3)
    print("DECIMATE", name, len(F), "->", len(f) // 3, flush=True)
    ev.to_mesh_clear()
    bpy.data.objects.remove(ob)
np.savez(dst, **out)
