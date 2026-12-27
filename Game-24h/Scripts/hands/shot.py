"""Cycles pictures of the arms on the rifle. Blender: shot.py -- '{"lib":1,"arms":["Work/hands/posed_x.npz"],"cam":"09"|{"pos":..,"tgt":..,"lens":35,"res":[1600,900]},"rifle":true,"open":0,"out":"Work/hands/x.png","samples":64,"clay":0,"cpu":0,"scale":1}'
posed_*.npz: P (m, file space of the rifle), T, N, UV, MAT (0 glove 1 sleeve), written by pose_out.py"""
import sys, os; ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")); sys.path[:0] = [os.path.join(ROOT, "Scripts", "rifle")]
from scene import *
HA = os.path.join(ROOT, "Source_Assets", "hands")


def mat(name, clay):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]; f = lambda s: os.path.join(HA, f"T_{name}_{s}.png"); b.inputs["Base Color"].default_value = (.35, .33, .3, 1); b.inputs["Roughness"].default_value = .55; L = nt.links.new
    if os.path.exists(f("N")) and clay < 2:
        n = tex(nt, f("N"), "Non-Color"); nm = nt.nodes.new("ShaderNodeNormalMap"); L(n.outputs[0], nm.inputs["Color"]); L(nm.outputs[0], b.inputs["Normal"])
    if clay or not os.path.exists(f("C")): return m
    c = tex(nt, f("C"), "sRGB"); o = tex(nt, f("ORM"), "Non-Color"); s = nt.nodes.new("ShaderNodeSeparateColor"); L(o.outputs[0], s.inputs[0]); mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = .45; L(c.outputs[0], mx.inputs[6]); L(s.outputs[0], mx.inputs[7]); L(mx.outputs[2], b.inputs["Base Color"]); L(s.outputs[1], b.inputs["Roughness"]); L(s.outputs[2], b.inputs["Metallic"])
    if name == "Sleeve": b.inputs["Sheen Weight"].default_value = .12; b.inputs["Sheen Roughness"].default_value = .4; b.inputs["Specular IOR Level"].default_value = .35
    return m


def arm(path, clay):
    d = np.load(os.path.join(ROOT, path)); T = d["T"]; me = bpy.data.meshes.new("arm"); me.from_pydata(d["P"].tolist(), [], T.tolist()); me.update(); uv = me.uv_layers.new(name="UV0"); uv.data.foreach_set("uv", d["UV"][T.ravel()].astype(np.float32).ravel())
    me.polygons.foreach_set("use_smooth", np.ones(len(T), bool)); me.normals_split_custom_set_from_vertices([tuple(n) for n in d["N"]]); [me.materials.append(mat(n, clay)) for n in ("Glove", "Sleeve")]; me.polygons.foreach_set("material_index", d["MAT"].astype(np.int32)); o = bpy.data.objects.new("arm", me); sc.collection.objects.link(o); return o


def lookcam(c):
    cd = bpy.data.cameras.new("c"); o = bpy.data.objects.new("c", cd); sc.collection.objects.link(o); o.location = Vector(c["pos"]) / 1000; d = Vector(c["tgt"]) / 1000 - o.location; o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler(); cd.lens = c.get("lens", 50); cd.clip_start = .005; sc.camera = o; sc.render.resolution_x, sc.render.resolution_y = c.get("res", (1600, 900)); sc.render.resolution_percentage = int(100 * A.get("scale", 1))


if __name__ == "__main__":
    jobs = A["shots"] if "shots" in A else [A]; setup(A.get("samples", 64), not A.get("cpu")); sc.view_settings.look = "AgX - Medium High Contrast"
    for J in jobs:
        J = {**A, **J}; clear(); clay = J.get("clay", 0); s = J["cam"]
        if J.get("rifle", 1): load(os.path.join(SA, "rifle.dmesh"), clay, bolt_pose(J.get("open", 0)))
        for a in J["arms"]: arm(a, clay)
        for o_, loc in J.get("props", []): load(os.path.join(ROOT, o_), clay).location = [x / 1000 for x in loc]
        if isinstance(s, str):
            c = CAM[s]; R = frame(c, PITCH[s]); P = dmesh.load(os.path.join(SA, "rifle.dmesh"))["P"].astype(float); cycles_world(ROOT + f"/Work/rifle/env_{'01' if s == '01' else '08'}.hdr", R, .55 if s == "01" else .75)
            if s == "01": sun(R, (-.75, .55, .42), 5.5, (1, .80, .55), .8, .50, 3, (0, 0, .05))
            else: table(R, P); sun(R, (.35, .55, .80), 7.5, (1, .90, .74), .7, J.get("gobo", .50), 6, tuple(R[2] * 0))
            cam_rv(c)
        else:
            world((.5, .53, .58), .5); t = np.array(s["tgt"]) / 1000; p = np.array(s["pos"]) / 1000; v = t - p; d = np.linalg.norm(v); v /= d; r = np.cross(v, (0, 0, 1)); r /= max(np.linalg.norm(r), 1e-6); u = np.cross(r, v)
            area(tuple(t + (-v * .6 + u * .9 - r * .8) * .9), tuple(t), .5, 22, (1, .95, .88)); area(tuple(t + (r * 1.0 + u * .4 + v * .3) * .9), tuple(t), .4, 9, (.85, .92, 1)); lookcam(s)
        sc.render.filepath = os.path.join(ROOT, J["out"]); bpy.ops.render.render(write_still=True); print("shot", J["out"], flush=True)
