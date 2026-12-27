"""blender -b --python blender_uv.py -- cage.npz uv.npy : unwraps a quad cage along given cut edges, equal texel density, packed into 0..1."""
import sys

import bpy
import numpy as np

src, out = sys.argv[sys.argv.index("--") + 1:][:2]
z = np.load(src)
P, q, cut = z["P"], z["q"], z["cut"]
me = bpy.data.meshes.new("cage")
me.from_pydata(P.tolist(), [], q.tolist())
o = bpy.data.objects.new("cage", me)
bpy.context.scene.collection.objects.link(o)
bpy.context.view_layer.objects.active = o
o.select_set(True)
key = {tuple(sorted(e.vertices)): e.index for e in me.edges}
seam = np.zeros(len(me.edges), bool)
for a, b in cut:
    seam[key[tuple(sorted((int(a), int(b))))]] = True
me.edges.foreach_set("use_seam", seam)
me.uv_layers.new(name="UV")
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
try:
    bpy.ops.uv.unwrap(method="MINIMUM_STRETCH", iterations=60, margin=0.004)
except Exception as e:
    print("UV fallback", e)
    bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.004)
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.average_islands_scale()
bpy.ops.uv.pack_islands(rotate=True, margin=0.006, shape_method="CONCAVE")
bpy.ops.object.mode_set(mode="OBJECT")
uv = np.empty(len(me.loops) * 2, np.float32)
me.uv_layers[0].data.foreach_get("uv", uv)
uv = uv.reshape(-1, 4, 2)
A = 0
for f in range(4):
    a, b = uv[:, f], uv[:, (f + 1) % 4]
    A = A + 0.5 * (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
print("UV area used", float(np.abs(A).sum()), "flipped", int((np.sign(A) != np.sign(A.sum())).sum()), "range", uv.reshape(-1, 2).min(0), uv.reshape(-1, 2).max(0))
np.save(out, uv)
