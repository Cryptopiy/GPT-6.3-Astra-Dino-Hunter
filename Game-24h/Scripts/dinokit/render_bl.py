"""Cycles pictures of the finished body.dmesh with its textures (Blender side). args: job.json
job: {"mesh","tex" (prefix folder), "name","pose": {bone:[[axis,deg]]} or null, "shots":[{"out","cam":"side"|[yaw,pitch],"at":[x,y,z],"w":metres,"size":[w,h],"light":"even|sun|soft","persp":fov or null,"hide":[...]}], "samples":64, "clay":false}"""
import bpy, sys, json, os, numpy as np, math
from mathutils import Matrix, Vector
J = json.load(open(sys.argv[sys.argv.index("--") + 1])); ROOT = J["root"]; sys.path[:0] = [os.path.join(ROOT, "Tools"), os.path.join(ROOT, "Scripts", "dinokit")]
import dmesh
VIEWS = {"side": (90, 0), "front": (0, 0), "back": (180, 0), "top": (90, 89.999), "bottom": (90, -89.999)}
m = dmesh.load(J["mesh"]); P = m["P"].astype(np.float64); N = m["N"].astype(np.float64)
if J.get("pose"):
    B = m["bones"]; W = np.zeros((len(P), len(B))); np.put_along_axis(W, m["BI"].astype(int), 0, 1)
    for k in range(m["BI"].shape[1]): W[np.arange(len(P)), m["BI"][:, k]] += m["BW"][:, k]
    def rot(a, d):
        a_, c, s = a, math.cos(math.radians(d)), math.sin(math.radians(d)); return {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]), "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]), "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[a_]
    G, X = [], []; Q = np.zeros_like(P); QN = np.zeros_like(N)
    for i, b in enumerate(B):
        p = np.array(b["pos"], float); R = np.eye(3); mv = np.zeros(3)
        for a, v in J["pose"].get(b["name"], []):
            if a == "move": mv = np.array(v, float)
            else: R = rot(a, v) @ R
        q = b["parent"]
        if q < 0: G.append(R); X.append(p + mv)
        else: G.append(G[q] @ R); X.append(X[q] + G[q] @ (p - np.array(B[q]["pos"]) + mv))
        w = W[:, i:i + 1]; Q += w * ((P - p) @ G[i].T + X[i]); QN += w * (N @ G[i].T)
    P, N = Q, QN / np.maximum(np.linalg.norm(QN, axis=1, keepdims=True), 1e-9)
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
me = bpy.data.meshes.new("dino"); T = m["T"].astype(np.int32); me.vertices.add(len(P)); me.vertices.foreach_set("co", P.astype(np.float32).ravel()); me.loops.add(3 * len(T)); me.loops.foreach_set("vertex_index", T.ravel()); me.polygons.add(len(T)); me.polygons.foreach_set("loop_start", np.arange(0, 3 * len(T), 3, dtype=np.int32)); me.polygons.foreach_set("material_index", m["MAT"].astype(np.int32)); me.update(calc_edges=True)
uv = me.uv_layers.new(name="uv"); uv.data.foreach_set("uv", m["UV0"][T.ravel()].astype(np.float32).ravel()); me.polygons.foreach_set("use_smooth", np.ones(len(T), bool)); me.normals_split_custom_set_from_vertices(N.astype(np.float32).tolist())
if "UV1" in m:
    ca = me.color_attributes.new("tint", "FLOAT_COLOR", "POINT"); k_ = m["COL"][:, :1] ** 1.0 * 2.0 if "COL" in m else 2.0; ca.data.foreach_set("color", np.c_[m["UV1"] * k_, m["UV2"][:, :1] * k_, np.ones(len(P))].astype(np.float32).ravel())
ob = bpy.data.objects.new("dino", me); sc.collection.objects.link(ob)


def tex_mat(name):
    mt = bpy.data.materials.new(name); mt.use_nodes = True; nt = mt.node_tree; bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"); pre = os.path.join(J["tex"], f"T_{J['name']}_{name}_")
    def img(k, cs):
        if not os.path.exists(pre + k + ".png"): return None
        n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(pre + k + ".png"); n.image.colorspace_settings.name = cs; n.interpolation = "Cubic"; return n
    c = img("C", "sRGB") if not J.get("clay") else None
    if c: nt.links.new(c.outputs[0], bs.inputs["Base Color"])
    else: bs.inputs["Base Color"].default_value = {"Eye": (.35, .13, .02, 1), "Mouth": (.25, .09, .08, 1)}.get(name, (.35, .33, .31, 1))
    if name == "Feathers" and "UV1" in m and c:                      # tufts of down.py: grey detail x colour of the coat
        at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "tint"; mu = nt.nodes.new("ShaderNodeMixRGB"); mu.blend_type = "MULTIPLY"; mu.inputs[0].default_value = 1; nt.links.new(c.outputs[0], mu.inputs[1]); nt.links.new(at.outputs[0], mu.inputs[2]); nt.links.new(mu.outputs[0], bs.inputs["Base Color"])
        gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = .38; nt.links.new(c.outputs[1], gt.inputs[0]); nt.links.new(gt.outputs[0], bs.inputs["Alpha"]); bs.inputs["Roughness"].default_value = .62; return mt
    o = img("ORM", "Non-Color")
    if o:
        s = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(o.outputs[0], s.inputs[0]); nt.links.new(s.outputs[1], bs.inputs["Roughness"])
        if c: mx = nt.nodes.new("ShaderNodeMixRGB"); mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = J.get("ao", .55); nt.links.new(c.outputs[0], mx.inputs[1]); nt.links.new(s.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], bs.inputs["Base Color"])
    else: bs.inputs["Roughness"].default_value = .12 if name == "Eye" else .5
    n = img("N", "Non-Color")
    if n: nm = nt.nodes.new("ShaderNodeNormalMap"); nm.uv_map = "uv"; nt.links.new(n.outputs[0], nm.inputs["Color"]); nt.links.new(nm.outputs[0], bs.inputs["Normal"])
    if name == "Eye": bs.inputs["Roughness"].default_value = .08
    bs.inputs["Specular IOR Level"].default_value = .4; return mt


for n in m["materials"]: me.materials.append(tex_mat(n))
sc.render.engine = "CYCLES"; pf = bpy.context.preferences.addons["cycles"].preferences
try:
    pf.compute_device_type = "OPTIX"; pf.get_devices()
    for d in pf.devices: d.use = d.type == "OPTIX"
    sc.cycles.device = "GPU"
except Exception as e: print("cpu", e)
sc.cycles.samples = J.get("samples", 64); sc.cycles.use_denoising = True; sc.view_settings.view_transform = "Standard"; sc.render.film_transparent = False
wd = bpy.data.worlds.new("w"); sc.world = wd; wd.use_nodes = True; nt = wd.node_tree; bg = nt.nodes["Background"]; gr = None
# light: gradient sky for "even" / "soft"; the camera sees plain grey
lp = nt.nodes.new("ShaderNodeLightPath"); b2 = nt.nodes.new("ShaderNodeBackground"); b2.inputs[0].default_value = (.2159, .2159, .2159, 1); mix = nt.nodes.new("ShaderNodeMixShader"); nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0]); nt.links.new(bg.outputs[0], mix.inputs[1]); nt.links.new(b2.outputs[0], mix.inputs[2]); nt.links.new(mix.outputs[0], nt.nodes["World Output"].inputs[0])
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun); sun.data.angle = .02
gm = bpy.data.meshes.new("g"); gm.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)]); go = bpy.data.objects.new("g", gm); sc.collection.objects.link(go); gmat = bpy.data.materials.new("g"); gmat.use_nodes = True; next(n for n in gmat.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (.18, .17, .14, 1); gm.materials.append(gmat)
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam
for s in J["shots"]:
    y, p = (math.radians(q) for q in (VIEWS[s["cam"]] if isinstance(s["cam"], str) else s["cam"])); d = Vector((math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), math.sin(p))); r = Vector((-math.sin(y), math.cos(y), 0)); u = d.cross(r); at = Vector(s["at"])
    if s.get("persp"): dist = s["w"] / 2 / math.tan(math.radians(s["persp"]) / 2); cam.data.type = "PERSP"; cam.data.angle = math.radians(s["persp"])
    else: dist = 30; cam.data.type = "ORTHO"; cam.data.ortho_scale = s["w"] if s["size"][0] >= s["size"][1] else s["w"] * s["size"][1] / s["size"][0]
    cam.data.sensor_fit = "HORIZONTAL" if s["size"][0] >= s["size"][1] else "VERTICAL"
    if s.get("persp"): cam.data.sensor_fit = "HORIZONTAL"
    M = Matrix((r, u, d)).transposed().to_4x4(); M.translation = at + d * dist; cam.matrix_world = M; cam.data.clip_end = 500
    L = s.get("light", "even"); go.hide_render = L == "even"; sun.hide_render = L == "even"
    if L == "even": bg.inputs[0].default_value = (1, 1, 1, 1); bg.inputs[1].default_value = s.get("power", 1.0)
    else:
        bg.inputs[0].default_value = (.55, .70, 1.0, 1); bg.inputs[1].default_value = .55 if L == "sun" else 1.0; sun.data.energy = 3.6 if L == "sun" else .8; sun.data.color = (1, .90, .74); a, e = s.get("sun", [math.degrees(y) + 45, 38]); a, e = math.radians(a), math.radians(e)
        sd = Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))); sun.rotation_euler = sd.to_track_quat("Z", "Y").to_euler()
    sc.render.film_transparent = bool(s.get("alpha")); sc.render.image_settings.color_mode = "RGBA" if s.get("alpha") else "RGB"
    sc.render.resolution_x, sc.render.resolution_y = s["size"]; sc.render.filepath = os.path.join(ROOT, s["out"]); sc.render.image_settings.file_format = "PNG"; bpy.ops.render.render(write_still=True); print("shot", s["out"], flush=True)
