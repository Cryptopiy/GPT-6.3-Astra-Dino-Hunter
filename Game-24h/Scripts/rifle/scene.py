"""Comparison renders from the cameras of Style/08, 09, 01 (Work/rifle/cams.json): boards, olive cloth, leaf shadows, surroundings from env.py.
  python Tools/slot.py gpu -- "blender.exe" --factory-startup -b --python Scripts/rifle/scene.py -- '{"lib":1,"shots":["08","09","01"],"out":"Work/rifle/cmp","samples":128}'"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import *
CAM = json.load(open(ROOT + "/Work/rifle/cams.json")); PITCH = {"08": 25, "09": 22, "01": 6}


def frame(c, pitch):
    """rows: scene right, into the picture, up, given in rifle axes"""
    a = Vector(c[1:4]); M = np.array(Matrix.Rotation(a.length, 3, a.normalized())); p = math.radians(pitch); u = -math.cos(p) * M[1] - math.sin(p) * M[2]; Y = M[2] - (M[2] @ u) * u; Y /= np.linalg.norm(Y); return np.stack([np.cross(Y, u), Y, u])


def cycles_world(img, R, s):
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; nt = w.node_tree; e = nt.nodes.new("ShaderNodeTexEnvironment"); e.image = bpy.data.images.load(img); tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.vector_type = "POINT"; mp.inputs["Rotation"].default_value = Matrix(R.tolist()).to_euler()
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"]); nt.links.new(mp.outputs[0], e.inputs[0]); nt.links.new(e.outputs[0], nt.nodes["Background"].inputs[0]); nt.nodes["Background"].inputs[1].default_value = s


def sun(R, d, power, col, ang=.6, gobo=0., seed=0, tgt=(0, 0, 0)):
    l = bpy.data.lights.new("s", "SUN"); l.energy = power; l.color = col; l.angle = math.radians(ang); o = bpy.data.objects.new("s", l); sc.collection.objects.link(o); v = Vector((np.array(d, float) / np.linalg.norm(d)) @ R); o.rotation_euler = v.to_track_quat("Z", "Y").to_euler()
    if gobo:        # leaves between the sun and the table: a card with holes
        bpy.ops.mesh.primitive_plane_add(size=5); p = bpy.context.object; p.location = Vector(tgt) + v * 2.2; p.rotation_euler = o.rotation_euler; p.visible_camera = False; p.visible_glossy = False; p.visible_diffuse = False
        m = bpy.data.materials.new("g"); m.use_nodes = True; nt = m.node_tree; n = nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 3.2; n.inputs["Detail"].default_value = 5; n.inputs["Roughness"].default_value = .62; r = nt.nodes.new("ShaderNodeValToRGB"); r.color_ramp.elements[0].position = gobo - .025; r.color_ramp.elements[1].position = gobo + .025; mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (seed * 1.7, seed * .9, 0); tc = nt.nodes.new("ShaderNodeTexCoord"); t = nt.nodes.new("ShaderNodeBsdfTransparent"); mx = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(tc.outputs["Object"], mp.inputs[0]); nt.links.new(mp.outputs[0], n.inputs["Vector"]); nt.links.new(n.outputs[0], r.inputs[0]); nt.links.new(r.outputs[0], mx.inputs[0]); nt.links.new(nt.nodes["Principled BSDF"].outputs[0], mx.inputs[1]); nt.links.new(t.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs[0]); nt.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 0, 0, 1); p.data.materials.append(m)


def vnoise(x, y, seed):
    g = np.random.default_rng(seed).random((256, 256)); i = np.floor(x).astype(int); j = np.floor(y).astype(int); u = x - i; v = y - j; u = u * u * (3 - 2 * u); v = v * v * (3 - 2 * v); q = lambda a, b: g[a % 256, b % 256]; return (q(i, j) * (1 - u) + q(i + 1, j) * u) * (1 - v) + (q(i, j + 1) * (1 - u) + q(i + 1, j + 1) * u) * v - .5


def table(R, P, cloth=True):
    """boards below the rifle and a cloth that carries it. P: rifle vertices (m)"""
    Q = P @ R.T; z0 = Q[:, 2].min() - .001; c = Q[:, :2].mean(0); g = .008; lo = np.array([-.75, -.45]); n = (240, 140); X, Y = np.meshgrid(lo[0] + c[0] + np.arange(n[0]) * g, lo[1] + c[1] + np.arange(n[1]) * g, indexing="ij")
    E = np.full(n, 9.); i = ((Q[:, 0] - X[0, 0]) / g).round().astype(int); j = ((Q[:, 1] - Y[0, 0]) / g).round().astype(int); ok = (i >= 0) & (j >= 0) & (i < n[0]) & (j < n[1]); np.minimum.at(E, (i[ok], j[ok]), Q[ok, 2])
    for _ in range(2): E = np.minimum.reduce([E, np.roll(E, 1, 0), np.roll(E, -1, 0), np.roll(E, 1, 1), np.roll(E, -1, 1)])
    me = bpy.data.meshes.new("b"); import bmesh; o = bpy.data.objects.new("boards", me); sc.collection.objects.link(o); bm = bmesh.new()
    for k in range(-6, 3):     # planks along the scene X axis, slightly turned
        y0 = c[1] + k * .145; y1 = y0 + .141; dz = np.random.default_rng(k + 50).uniform(-.0015, .0015); vs = [bm.verts.new(v) for v in ((-3, y0, dz), (3, y0, dz), (3, y1, dz), (-3, y1, dz), (-3, y0, dz - .04), (3, y0, dz - .04), (3, y1, dz - .04), (-3, y1, dz - .04))]
        for f_ in ((0, 1, 2, 3), (0, 4, 5, 1), (3, 2, 6, 7)): bm.faces.new([vs[a] for a in f_])
    bmesh.ops.bevel(bm, geom=[e for e in bm.edges if len(e.link_faces) == 2], offset=.003, segments=2, affect="EDGES"); bm.to_mesh(me); bm.free(); T = Matrix(((*R[0], 0), (*R[1], 0), (*R[2], 0), (0, 0, 0, 1))).transposed(); T.translation = Vector(R[2] * z0); o.matrix_world = T
    m = bpy.data.materials.new("boards"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]; tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (2.2, 60, 60); mp.inputs["Rotation"].default_value = (0, 0, .02); a = nt.nodes.new("ShaderNodeTexNoise"); a.inputs["Scale"].default_value = 2; a.inputs["Detail"].default_value = 9; a.inputs["Roughness"].default_value = .68; r = nt.nodes.new("ShaderNodeValToRGB"); el = r.color_ramp.elements; el[0].position = .33; el[0].color = (.035, .027, .021, 1); el[1].position = .68; el[1].color = (.33, .28, .235, 1); bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = .002
    nt.links.new(tc.outputs["Object"], mp.inputs[0]); nt.links.new(mp.outputs[0], a.inputs["Vector"]); nt.links.new(a.outputs[0], r.inputs[0]); nt.links.new(r.outputs[0], b.inputs["Base Color"]); nt.links.new(a.outputs[0], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"]); b.inputs["Roughness"].default_value = .8; me.materials.append(m)
    if not cloth: return
    x, y = X - c[0], Y - c[1]; w = np.clip(1.25 - ((x + .02) / .52) ** 4 - ((y - .03) / .22) ** 4 + .5 * vnoise(x * 6, y * 6, 1), 0, 1); w = w * w * (3 - 2 * w); fold = .030 * vnoise(x * 11 + 3 * vnoise(x * 4, y * 4, 2), y * 7, 3) + .018 * (1 - 2 * np.abs(vnoise(x * 9 + y * 5, y * 13 - x * 6, 4))) + .008 * vnoise(x * 34, y * 26, 5)
    top = np.clip(np.where(E < 5, E - z0, np.where(y > 0, .06, .012)), .004, .075); 
    for _ in range(14): s = .25 * (np.roll(top, 1, 0) + np.roll(top, -1, 0) + np.roll(top, 1, 1) + np.roll(top, -1, 1)); top = np.minimum(s, np.where(E < 5, E - z0, 9))
    hz = np.minimum((top * .8 + fold * np.where(y > .05, 1, .55)) * w - .012 * (1 - w), np.where(E < 5, E - z0 - .0015 - .012 * (np.abs(x + .1) < .12), 9)); V = np.stack([X, Y, hz], 2).reshape(-1, 3); a_, b_ = np.meshgrid(np.arange(n[0] - 1), np.arange(n[1] - 1), indexing="ij"); a_ = a_.ravel() * n[1] + b_.ravel(); F_ = np.stack([a_, a_ + n[1], a_ + n[1] + 1, a_ + 1], 1)
    me = bpy.data.meshes.new("cloth"); me.from_pydata(V.tolist(), [], F_.tolist()); me.polygons.foreach_set("use_smooth", np.ones(len(F_), bool)); uv = me.uv_layers.new(name="u"); uv.data.foreach_set("uv", (V[F_.ravel()][:, :2] * 3.2).ravel()); o = bpy.data.objects.new("cloth", me); sc.collection.objects.link(o); o.matrix_world = T; md = o.modifiers.new("s", "SUBSURF"); md.levels = md.render_levels = 2
    m = bpy.data.materials.new("cloth"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value = .62; b.inputs["Base Color"].default_value = (.055, .055, .025, 1); f = ROOT + "/References/hands/waxed_cotton_C.png"
    if os.path.exists(f): t = tex(nt, f, "sRGB"); h = nt.nodes.new("ShaderNodeHueSaturation"); h.inputs["Value"].default_value = .8; nt.links.new(t.outputs[0], h.inputs["Color"]); nt.links.new(h.outputs[0], b.inputs["Base Color"]); bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = .0006; nt.links.new(t.outputs[0], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    me.materials.append(m)


def clear():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)


if __name__ == "__main__":
    setup(A.get("samples", 96), not A.get("cpu")); sc.view_settings.look = "AgX - Medium High Contrast"; sc.view_settings.exposure = A.get("ev", 0)
    for s in A["shots"]:
        clear(); c = CAM[s]; R = frame(c, PITCH[s]); turn = {"09": .35}.get(s, 0); load(os.path.join(SA, "rifle.dmesh"), A.get("clay", False), bolt_pose(turn)); P = dmesh.load(os.path.join(SA, "rifle.dmesh"))["P"].astype(float)
        cycles_world(ROOT + f"/Work/rifle/env_{'01' if s == '01' else '08'}.hdr", R, {"01": .55}.get(s, .75))
        if s == "01": sun(R, (-.75, .55, .42), 5.5, (1, .80, .55), .8, .50, 3, (0, 0, .05))
        else: table(R, P); sun(R, (.35, .55, .80), 7.5, (1, .90, .74), .7, .50, {"08": 1, "09": 6}[s], tuple(R[2] * 0))
        cam_rv(c); sc.render.filepath = os.path.join(ROOT, A["out"] + f"_{s}.png"); bpy.ops.render.render(write_still=True); print("shot", s, flush=True)
