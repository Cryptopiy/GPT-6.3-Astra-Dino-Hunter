"""Blender: MikkTSpace tangents. args: in.npz(P,T,UV,N per vertex) out.npz(tan per corner, sign)"""
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]
for i in range(0, len(a), 2):
    d = np.load(a[i]); P, T, UV, N = d["P"], d["T"], d["UV"], d["N"]; m = bpy.data.meshes.new("g"); m.from_pydata((P * .01).tolist(), [], T.tolist()); m.update(); l = m.uv_layers.new(name="UV"); l.data.foreach_set("uv", UV[T].astype(np.float32).ravel())
    m.polygons.foreach_set("use_smooth", np.ones(len(T), bool)); assert len(m.loops) == 3 * len(T); m.normals_split_custom_set_from_vertices(N.tolist()); m.calc_tangents(uvmap="UV"); n = len(m.loops); t, s, nn = np.empty(n * 3, np.float32), np.empty(n, np.float32), np.empty(n * 3, np.float32)
    m.loops.foreach_get("tangent", t); m.loops.foreach_get("bitangent_sign", s); m.loops.foreach_get("normal", nn); np.savez(a[i + 1], t=t.reshape(-1, 3, 3), s=s.reshape(-1, 3), n=nn.reshape(-1, 3, 3)); print("tangents", a[i], n)
