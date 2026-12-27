"""Look at the finished meshes without Unreal: blender -b --python Assets/rifle/bl_view.py -- shots.json out_prefix [name ...]
Simple materials by slot; normals and seams are the real ones."""
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "Tools"), str(ROOT / "Assets/rifle")]
import dmesh
a = sys.argv[sys.argv.index("--") + 1:]
J, prefix, only = json.loads(Path(a[0]).read_text()), a[1], a[2:]
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
S = dict(wood=((.18, .065, .025), 0, .3), checker=((.09, .035, .015), 0, .5), rubber=((.015,) * 3, 0, .7), spacer=((.01,) * 3, 0, .3), blued=((.10, .11, .13), 1, .35), bore=((.2,) * 3, 1, .3),
         bright=((.5,) * 3, 1, .3), bolt=((.22, .22, .23), 1, .3), matte=((.02,) * 3, 0, .45), brass=((.75, .5, .2), 1, .25), inside=((.004,) * 3, 0, .7), glass=((.03, .05, .08), 1, .03),
         brass_case=((.75, .5, .2), 1, .25), primer=((.75, .55, .3), 1, .25), copper=((.7, .33, .2), 1, .25), lead=((.2,) * 3, 1, .5), case_fired=((.5, .33, .16), 1, .3))
MAT = {}
for k, (c, m, r) in S.items():
    M = bpy.data.materials.new(k)
    M.use_nodes = True
    b = M.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*c, 1)
    b.inputs["Metallic"].default_value, b.inputs["Roughness"].default_value = m, r
    MAT[k] = M
ME = {}


def mesh(path):
    n = path.split("/")[-1].split(".")[0]
    if n not in ME:
        f = ROOT / f"Assets/build/rifle/{n}.dmesh"
        h, d = dmesh.load(f if f.exists() else ROOT / f"Assets/build/camp/mesh/{n}.dmesh")
        P, N, F = d["pos"] * [1, -1, 1], d["nrm"] * [1, -1, 1], d["tri"]
        me = bpy.data.meshes.new(n)
        me.vertices.add(len(P)); me.vertices.foreach_set("co", P.astype(np.float32).ravel())
        me.loops.add(F.size); me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
        me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, F.size, 3, dtype=np.int32))
        me.polygons.foreach_set("material_index", d["mat"].astype(np.int32))
        for s in h["slots"]:
            me.materials.append(MAT.get(s) or MAT['wood' if s == 'wood' else 'blued'])
        me.update()
        me.normals_split_custom_set_from_vertices(N.astype(np.float32).tolist())
        ME[n] = me
    return ME[n]


def ue(r):
    """Unreal rotator -> matrix in mirrored (right-handed) axes."""
    from camfit import rot
    M = rot(*r).T
    f = np.diag([1, -1, 1])
    return f @ M @ f


def place(L):
    o = []
    for s in L:
        ob = bpy.data.objects.new("x", mesh(s["mesh"]))
        M = np.eye(4)
        M[:3, :3] = ue(s["rot"])
        M[:3, 3] = np.array(s["pos"]) * [1, -1, 1]
        ob.matrix_world = Matrix(M.tolist())
        bpy.context.collection.objects.link(ob)
        o.append(ob)
    return o


sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device, sc.cycles.samples, sc.cycles.use_denoising = "CPU", 48, False
sc.cycles.max_bounces = 4
sc.render.threads_mode, sc.render.threads = "FIXED", 6
sc.render.resolution_x, sc.render.resolution_y = 1200, 676
sc.view_settings.view_transform = "Standard"
W = bpy.data.worlds.new("w")
sc.world = W
W.use_nodes = True
nt = W.node_tree
bg = nt.nodes["Background"]
tc, sx, rm = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeSeparateXYZ"), nt.nodes.new("ShaderNodeValToRGB")
nt.links.new(tc.outputs["Generated"], sx.inputs[0]); nt.links.new(sx.outputs["Z"], rm.inputs[0]); nt.links.new(rm.outputs[0], bg.inputs[0])
rm.color_ramp.elements[0].color, rm.color_ramp.elements[1].color = (.05, .05, .05, 1), (.9, .95, 1, 1)
rm.color_ramp.elements[0].position, rm.color_ramp.elements[1].position = 0.0, 0.8
sun = bpy.data.objects.new("s", bpy.data.lights.new("s", "SUN"))
sun.data.energy, sun.data.angle = 2.5, .1
sun.rotation_euler = (math.radians(40), math.radians(15), math.radians(20))
bpy.context.collection.objects.link(sun)
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
cam.data.clip_start, cam.data.clip_end = 1, 5000
bpy.context.collection.objects.link(cam)
sc.camera = cam
base = place(J.get("spawn", []))
for s in J["shots"]:
    if only and s["name"] not in only:
        continue
    ex = place(s.get("spawn", []))
    p = Vector((s["pos"][0], -s["pos"][1], s["pos"][2]))
    if "look" in s:
        t = Vector((s["look"][0], -s["look"][1], s["look"][2]))
        q = (t - p).to_track_quat("-Z", "Y").to_matrix()
    else:
        R = Matrix(ue(s["rot"]).tolist())
        q = Matrix((-R.col[1] * -1 * -1, R.col[2], -R.col[0])).transposed()
    cam.matrix_world = Matrix.Translation(p) @ q.to_4x4()
    cam.data.angle = math.radians(s["fov"])
    sc.render.filepath = str(ROOT / f"{prefix}{s['name']}.png")
    bpy.ops.render.render(write_still=True)
    for o in ex:
        bpy.data.objects.remove(o)
