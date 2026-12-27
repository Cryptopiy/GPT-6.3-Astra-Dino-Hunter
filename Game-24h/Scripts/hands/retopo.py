"""Blender: quadriflow. args: in.npz out.npz quads"""
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]; d = np.load(a[0])
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
m = bpy.data.meshes.new("g"); m.from_pydata((d["P"] * .1).tolist(), [], d["Q"].tolist()); m.update(); o = bpy.data.objects.new("g", m); bpy.context.scene.collection.objects.link(o)
bpy.context.view_layer.objects.active = o; o.select_set(True)
print(bpy.ops.object.quadriflow_remesh(mode="FACES", target_faces=int(a[2]), use_preserve_boundary=True, use_preserve_sharp=False, seed=3))
m = o.data; P = np.array([v.co[:] for v in m.vertices]) * 10; F = [tuple(p.vertices) for p in m.polygons]
print(len(P), len(F), "non quads", sum(len(f) != 4 for f in F)); Q = np.array([f if len(f) == 4 else (*f, f[-1]) for f in F]); np.savez(a[1], P=P, Q=Q)
