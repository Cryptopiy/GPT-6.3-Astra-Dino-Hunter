import sys
import time

import bmesh
import bpy
import numpy as np

work = sys.argv[sys.argv.index("--") + 1]
d = np.load(work + "/uv_in.npz")
v, t, chart, sets, seams, margin, scale = (d[k] for k in ("v", "t", "chart", "sets", "seams", "margin", "scale"))
out = np.zeros((len(t), 3, 2), np.float32)
sk = set()
for a, b in seams:
    sk.add((min(a, b), max(a, b)))
for s in np.unique(sets):
    t0 = time.time()
    f = np.where(sets == s)[0]
    u, i = np.unique(t[f], return_inverse=True)
    i = i.reshape(-1, 3)
    me = bpy.data.meshes.new("m")
    me.from_pydata(v[u].tolist(), [], i.tolist())
    me.update()
    ob = bpy.data.objects.new("o", me)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    ch = chart[f]
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    for e in bm.edges:
        q = [x.index for x in e.link_faces]
        a, b = int(u[e.verts[0].index]), int(u[e.verts[1].index])
        if len(q) != 2 or ch[q[0]] != ch[q[1]] or (min(a, b), max(a, b)) in sk:
            e.seam = True
    bm.to_mesh(me)
    bm.free()
    me.uv_layers.new(name="uv")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.unwrap(method="ANGLE_BASED", fill_holes=True, correct_aspect=False, margin=0.001)
    try:
        bpy.ops.uv.unwrap(method="MINIMUM_STRETCH", fill_holes=True, correct_aspect=False, no_flip=True, iterations=30, margin=0.001)
    except Exception as ex:
        print("UV minimum stretch failed:", ex)
        bpy.ops.uv.minimize_stretch(iterations=60)
    bpy.ops.uv.average_islands_scale()
    # density factors of single charts
    bpy.ops.object.mode_set(mode="OBJECT")
    n = len(me.loops)
    a = np.empty(n * 2, np.float32)
    me.uv_layers[0].data.foreach_get("uv", a)
    a = a.reshape(-1, 3, 2) * scale[ch][:, None, None]
    me.uv_layers[0].data.foreach_set("uv", a.ravel())
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.select_all(action="SELECT")
    m = float(margin[min(int(s), len(margin) - 1)])
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="ANY", scale=True, margin_method="FRACTION", margin=m, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")
    a = np.empty(n * 2, np.float32)
    me.uv_layers[0].data.foreach_get("uv", a)
    out[f] = a.reshape(-1, 3, 2)
    w = out[f]
    d1, d2 = w[:, 1] - w[:, 0], w[:, 2] - w[:, 0]
    ar = (d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / 2
    print(f"UV set {s}: {len(f)} triangles, filled {np.abs(ar).sum():.3f}, flipped {(ar < 0).sum()}, box {w.min():.3f}..{w.max():.3f}, {time.time() - t0:.0f} s")
    bpy.data.objects.remove(ob)
np.savez(work + "/uv_out.npz", uv=out)
