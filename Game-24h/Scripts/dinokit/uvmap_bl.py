"""Blender side of the uv stage: unwrap every slot with given seams, equal texel density (times a chart factor), pack. args: in.npz out.npz"""
import bpy, sys, numpy as np, time
a, b = sys.argv[sys.argv.index("--") + 1:][:2]; d = np.load(a); P, T, slot, chart, seams = d["P"], d["T"], d["slot"], d["chart"], d["seams"]; UV = np.zeros((len(T), 3, 2), np.float32)
n = len(P); sk = set((np.minimum(seams[:, 0], seams[:, 1]).astype(np.int64) * n + np.maximum(seams[:, 0], seams[:, 1])).tolist())
# The startup cube must not enter multi-object edit mode with each island.
bpy.ops.object.select_all(action="DESELECT")
for s in np.unique(slot):
    if "--mouth" in sys.argv and s != 4: continue
    t0 = time.time(); fi = np.nonzero(slot == s)[0]; F = T[fi]; u, inv = np.unique(F, return_inverse=True); inv = inv.reshape(-1, 3); me = bpy.data.meshes.new("m"); me.vertices.add(len(u)); me.vertices.foreach_set("co", P[u].astype(np.float32).ravel()); me.loops.add(3 * len(F)); me.loops.foreach_set("vertex_index", inv.ravel().astype(np.int32)); me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, 3 * len(F), 3, dtype=np.int32)); me.update(calc_edges=True)
    ob = bpy.data.objects.new("m", me); bpy.context.scene.collection.objects.link(ob); bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    ev = np.zeros(len(me.edges) * 2, np.int32); me.edges.foreach_get("vertices", ev); ev = u[ev.reshape(-1, 2)]; key = np.minimum(ev[:, 0], ev[:, 1]).astype(np.int64) * n + np.maximum(ev[:, 0], ev[:, 1])
    c = chart[fi]; le = np.zeros(3 * len(F), np.int32); me.loops.foreach_get("edge_index", le); fc = np.repeat(c, 3); mn = np.full(len(ev), 1 << 30); mx = np.full(len(ev), -1); np.minimum.at(mn, le, fc); np.maximum.at(mx, le, fc)
    se = (mn != mx) | np.isin(key, np.fromiter(sk, np.int64) if sk else np.zeros(0, np.int64)); me.edges.foreach_set("use_seam", se)
    me.uv_layers.new(name="uv"); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    ok = False
    for kw in (dict(method="MINIMUM_STRETCH", iterations=30, fill_holes=True, margin=0.0), dict(method="ANGLE_BASED", fill_holes=True, margin=0.0)):
        try: bpy.ops.uv.unwrap(**kw); ok = True; print("uv slot", s, "faces", len(F), kw["method"], f"{time.time()-t0:.0f}s"); break
        except Exception as e: print("uv failed", kw["method"], e)
    bpy.ops.uv.select_all(action="SELECT"); bpy.ops.uv.average_islands_scale(); bpy.ops.object.mode_set(mode="OBJECT")
    q = np.zeros(6 * len(F), np.float32); me.uv_layers[0].data.foreach_get("uv", q); q = q.reshape(-1, 3, 2); UV[fi] = q
    du = q[:, 1] - q[:, 0]; dv = q[:, 2] - q[:, 0]; A = np.abs(du[:,0]*dv[:,1] - du[:,1]*dv[:,0]) / 2; p = P[F]; A3 = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2; r = np.sqrt(A / np.maximum(A3, 1e-12)); print("uv slot", s, f"used {A.sum():.2f}, area {A3.sum():.1f} m2, texel/m at 4096: 5/50/95% ", np.round(np.percentile(np.repeat(r, 1), [5, 50, 95]) * 4096), f"{time.time()-t0:.0f}s", flush=True); bpy.data.objects.remove(ob)
np.savez(b, uv=UV)
