"""Blender: unwrap the glove along the seams. args: glove_cut.npz out.npz(UV per corner)"""
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]; d = np.load(a[0]); P, T, E = d["P"], d["T"], d["E"]
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
m = bpy.data.meshes.new("g"); m.from_pydata((P * .01).tolist(), [], T.tolist()); m.update(); o = bpy.data.objects.new("g", m); bpy.context.scene.collection.objects.link(o)
bpy.context.view_layer.objects.active = o; o.select_set(True); m.uv_layers.new(name="UV")
cs = set(map(tuple, np.sort(E, 1).tolist()))
for e in m.edges: e.use_seam = tuple(sorted(e.vertices)) in cs
bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
try: print("unwrap", bpy.ops.uv.unwrap(method="MINIMUM_STRETCH", iterations=60, margin=.006))
except Exception as x: print(x); bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=.006)
bpy.ops.uv.select_all(action="SELECT"); bpy.ops.uv.average_islands_scale(); print(bpy.ops.uv.pack_islands(rotate=True, margin=.006, shape_method="CONCAVE"))
bpy.ops.object.mode_set(mode="OBJECT"); uv = np.empty(len(m.loops) * 2, np.float32); m.uv_layers[0].data.foreach_get("uv", uv); np.savez(a[1], UV=uv.reshape(-1, 3, 2))
