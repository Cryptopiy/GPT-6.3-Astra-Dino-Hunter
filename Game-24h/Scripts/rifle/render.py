"""Cycles pictures of the rifle.
  python Tools/slot.py gpu -- "blender.exe" --factory-startup -b --python Scripts/rifle/render.py -- '{"out":"Work/rifle/x","views":["side","top"],"clay":true,"open":0,"samples":48}'
Coordinates of views are bore millimetres (see kit.py)."""
import sys, os, json, math
import numpy as np, bpy
from mathutils import Matrix, Vector
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")); sys.path[:0] = [os.path.join(ROOT, "Tools"), os.path.join(ROOT, "Scripts", "rifle")]
import dmesh
A = json.loads(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else {}
O = np.array([-60, 0, -45.]); SA = os.path.join(ROOT, "Source_Assets", "rifle")
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
VIEWS = {  # position, target, ortho width (mm) or lens
 "side": ((200, -3000, -30), (200, 0, -30), ("o", 1180), (1900, 560)), "left": ((200, 3000, -30), (200, 0, -30), ("o", 1180), (1900, 560)), "top": ((200, 0, 3000), (200, 0, 0), ("o", 1180), (1900, 320)), "bottom": ((200, 0, -3000), (200, 0, 0), ("o", 1180), (1900, 320)),
 "act": ((-60, -330, 190), (60, 0, 0), ("p", 45), (1600, 900)), "actside": ((40, -700, 0), (40, 0, -15), ("o", 330), (1600, 900)), "rear": ((-330, 90, 130), (0, 0, 0), ("p", 40), (1600, 900)), "port": ((60, -190, 175), (110, 0, 0), ("p", 45), (1600, 900)), "port2": ((40, -90, 200), (120, 0, -10), ("p", 45), (1600, 900)),
 "eye": ((-190, -70, 95), (-30, 0, 35), ("p", 40), (1600, 900)), "obj": ((420, -170, 130), (200, 0, 35), ("p", 40), (1600, 900)), "muz": ((820, -120, 70), (735, 0, 3), ("p", 50), (1600, 900)), "grip": ((-160, -300, 0), (-80, 0, -55), ("p", 45), (1600, 900)), "fore": ((290, -260, 60), (270, 0, -20), ("p", 45), (1600, 900)),
 "trig": ((60, -260, -170), (10, 0, -80), ("p", 45), (1600, 900)), "butt": ((-560, -330, 60), (-270, 0, -65), ("p", 45), (1600, 900)), "ring": ((60, -150, 110), (62, 0, 35), ("p", 50), (1600, 900)), "check": ((-95, -120, -40), (-95, -10, -62), ("p", 60), (1600, 900)), "nose": ((-230, -160, 90), (-120, 0, -30), ("p", 45), (1600, 900)), "leftrear": ((-200, 230, 150), (40, 0, 0), ("p", 40), (1600, 900)), "well": ((120, -60, -330), (120, 0, -50), ("p", 50), (1600, 900)), "tip": ((560, -170, 70), (430, 0, -10), ("p", 50), (1600, 900)), "cap": ((-190, -170, -230), (-125, 0, -100), ("p", 45), (1600, 900)),
}


def tex(nt, f, cs):
    n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(f, check_existing=True); n.image.colorspace_settings.name = cs; return n


def material(name, clay, base):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]; k = name.replace("M_Rifle_", "").lower(); f = lambda s: os.path.join(SA, f"rifle_{k}_{s}.png")
    col = {"wood": (.22, .09, .035), "metal": (.03, .032, .037), "scope": (.02, .02, .022), "brass": (.75, .5, .2)}.get(k, (.01, .01, .012)); b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = {"wood": .35, "metal": .32, "scope": .5}.get(k, .25); b.inputs["Metallic"].default_value = 1. if k in ("metal", "brass") else 0
    if k.startswith("lens"):
        b.inputs["Roughness"].default_value = .02; b.inputs["Base Color"].default_value = (.004, .005, .008, 1); b.inputs["Specular IOR Level"].default_value = .8; b.inputs["Coat Weight"].default_value = 1; b.inputs["Coat IOR"].default_value = 1.7; b.inputs["Coat Roughness"].default_value = .0; b.inputs["Coat Tint"].default_value = (.65, .75, 1, 1); return m
    if clay == 3:      # back faces magenta: finds flipped triangles
        g = nt.nodes.new("ShaderNodeNewGeometry"); e = nt.nodes.new("ShaderNodeEmission"); e.inputs[0].default_value = (1, 0, 1, 1); mx = nt.nodes.new("ShaderNodeMixShader"); nt.links.new(g.outputs["Backfacing"], mx.inputs[0]); nt.links.new(b.outputs[0], mx.inputs[1]); nt.links.new(e.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs[0]); b.inputs["Base Color"].default_value = (.3, .3, .3, 1); return m
    if clay: b.inputs["Base Color"].default_value = (.3, .3, .3, 1) if clay != 2 else b.inputs["Base Color"].default_value; b.inputs["Metallic"].default_value = 0 if clay != 2 else b.inputs["Metallic"].default_value; b.inputs["Roughness"].default_value = .38; return m
    if os.path.exists(f("C")):
        c = tex(nt, f("C"), "sRGB"); o = tex(nt, f("ORM"), "Non-Color"); n = tex(nt, f("N"), "Non-Color"); s = nt.nodes.new("ShaderNodeSeparateColor"); nm = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(o.outputs[0], s.inputs[0]); mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = .7
        nt.links.new(c.outputs[0], mx.inputs[6]); nt.links.new(s.outputs[0], mx.inputs[7]); nt.links.new(mx.outputs[2], b.inputs["Base Color"]); nt.links.new(s.outputs[1], b.inputs["Roughness"]); nt.links.new(n.outputs[0], nm.inputs["Color"]); nt.links.new(nm.outputs[0], b.inputs["Normal"])
        nt.links.new(s.outputs[2], b.inputs["Metallic"])
        if k == "wood":
            b.inputs["Metallic"].default_value = 0
            for l in list(b.inputs["Metallic"].links): nt.links.remove(l)
            b.inputs["Coat Roughness"].default_value = .22; b.inputs["Coat IOR"].default_value = 1.45; nt.links.new(s.outputs[2], b.inputs["Coat Weight"])
    return m


def load(path, clay=False, open_=None, name=None, tri_filter=None):
    """dmesh -> object(s), bones posed by a dict {bone: 4x4 in file space}"""
    d = dmesh.load(path); P = d["P"].astype(float).copy(); N = d["N"].astype(float).copy()
    if d["bones"] and open_:
        names = [b["name"] for b in d["bones"]]; G = []
        for b in d["bones"]:
            L = open_.get(b["name"], np.eye(4)); p = np.array(b["pos"]); T = np.eye(4); T[:3, 3] = p; Ti = np.eye(4); Ti[:3, 3] = -p; g = T @ L @ Ti; G.append(g if b["parent"] < 0 else G[b["parent"]] @ g)
        G = np.stack(G); bi = d["BI"][:, 0]; P = np.einsum("nij,nj->ni", G[bi][:, :3, :3], P) + G[bi][:, :3, 3]; N = np.einsum("nij,nj->ni", G[bi][:, :3, :3], N)
    me = bpy.data.meshes.new(name or d["name"]); T = d["T"].astype(np.int32); me.vertices.add(len(P)); me.vertices.foreach_set("co", P.astype(np.float32).ravel()); me.loops.add(T.size); me.loops.foreach_set("vertex_index", T.ravel()); me.polygons.add(len(T)); me.polygons.foreach_set("loop_start", np.arange(0, T.size, 3, dtype=np.int32)); me.polygons.foreach_set("material_index", d["MAT"].astype(np.int32)); me.update(calc_edges=True)
    uv = me.uv_layers.new(name="UV0"); uv.data.foreach_set("uv", d["UV0"][T.ravel()].ravel()); me.polygons.foreach_set("use_smooth", np.ones(len(T), bool)); me.normals_split_custom_set_from_vertices([tuple(n) for n in N])
    for m in d["materials"]: me.materials.append(material(m, clay, None))
    o = bpy.data.objects.new(me.name, me); sc.collection.objects.link(o); return o


def bolt_pose(t):
    """t 0..1 turn, 1..2 slide"""
    a = math.radians(-66 * min(t, 1)); r = np.eye(4); r[1:3, 1:3] = [[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]; s = np.eye(4); s[0, 3] = -.108 * max(0, t - 1); return {"bolt": r, "shroud": s}


def area(loc, tgt, size, power, col=(1, 1, 1), sy=None):
    l = bpy.data.lights.new("a", "AREA"); l.energy = power; l.size = size; l.color = col
    if sy: l.shape = "RECTANGLE"; l.size_y = sy
    o = bpy.data.objects.new("a", l); sc.collection.objects.link(o); o.location = loc; o.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return o


def world(col, s=1.):
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (*col, 1); w.node_tree.nodes["Background"].inputs[1].default_value = s


def setup(samples, gpu=True):
    sc.render.engine = "CYCLES"; pr = bpy.context.preferences.addons["cycles"].preferences if "cycles" in bpy.context.preferences.addons else None
    if gpu and pr:
        pr.compute_device_type = "OPTIX"; pr.get_devices()
        for d in pr.devices: d.use = d.type == "OPTIX"
        sc.cycles.device = "GPU"
    sc.cycles.samples = samples; sc.cycles.use_denoising = A.get("clay") != 3; sc.render.threads_mode = 'AUTO'; sc.cycles.max_bounces = 6; sc.render.image_settings.file_format = "PNG"; sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast" if A.get("contrast") else "None"


def f(p): return tuple((np.array(p, float) - O) / 1000)


def cam_rv(c, res=(1672, 941)):
    """camera from camsolve.py: focal px, rotation vector (world->camera, y down), position in bore mm"""
    a = Vector(c[1:4]); M = np.array(Matrix.Rotation(a.length, 3, a.normalized())); w = np.eye(4); w[:3, 0] = M[0]; w[:3, 1] = -M[1]; w[:3, 2] = -M[2]; w[:3, 3] = f(c[4:7]); cd = bpy.data.cameras.new("c"); o = bpy.data.objects.new("c", cd); sc.collection.objects.link(o)
    o.matrix_world = Matrix(w.tolist()); cd.angle = 2 * math.atan(res[0] / 2 / c[0]); cd.clip_start = .01; sc.camera = o; sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = int(100 * A.get("scale", 1)); return o


def cam(v):
    if isinstance(v, dict): return cam_rv(v["rv"])
    pos, tgt, (k, x), res = v; c = bpy.data.cameras.new("c"); o = bpy.data.objects.new("c", c); sc.collection.objects.link(o); o.location = f(pos); d = Vector(f(tgt)) - Vector(f(pos)); o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    if abs(d.normalized().z) > .99: o.matrix_world = Matrix(((0, 0, 0, 0),) * 4) if False else o.matrix_world; o.rotation_euler = (0, 0, -math.pi / 2 * 0) if d.z < 0 else (math.pi, 0, 0)
    if k == "o": c.type = "ORTHO"; c.ortho_scale = x / 1000
    else: c.angle = math.radians(x)
    c.clip_start = .005; sc.camera = o; sc.render.resolution_x, sc.render.resolution_y = res; s = A.get("scale", 1); sc.render.resolution_percentage = int(100 * s)


def studio():
    world((.5, .53, .58), .55)
    area(f((-300, -900, 1100)), f((100, 0, 0)), 1.0, 42, (1, .95, .88)); area(f((700, 700, 900)), f((100, 0, 0)), .5, 26, (.85, .92, 1)); area(f((100, -900, -500)), f((100, 0, 0)), 1.2, 9)


if __name__ == "__main__" and not A.get("lib"):
    setup(A.get("samples", 48), not A.get("cpu")); studio(); pose = bolt_pose(A.get("open", 0))
    if A.get("round"):
        pass
    load(os.path.join(SA, "rifle.dmesh"), A.get("clay", False), pose)
    if A.get("live"):
        o = load(os.path.join(SA, "cartridge.dmesh"), A.get("clay", False)); o.location = f(A["live"])
    for v in A["views"]:
        cam(VIEWS[v] if isinstance(v, str) else v); nm = v if isinstance(v, str) else v["name"]; sc.render.filepath = os.path.join(ROOT, A["out"] + "_" + nm + ".png"); bpy.ops.render.render(write_still=True)
