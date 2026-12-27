"""Test files for the import library -> Source_Assets/coretest. Run: python Scripts/import/make_test_assets.py"""
import sys, os, numpy as np
R = os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")); sys.path.insert(0, R + "/Tools")
import dmesh
from PIL import Image, ImageDraw, ImageFont
O = R + "/Source_Assets/coretest/"; os.makedirs(O, exist_ok=True)


class B:
    """little mesh builder with per face vertices"""
    def __init__(s): s.P, s.N, s.U, s.C, s.T, s.M = [], [], [], [], [], []
    def quad(s, a, b, c, d, mat=0, uv=((0, 0), (1, 0), (1, 1), (0, 1)), col=(1, 1, 1, 1)):  # a,b,c,d counter-clockwise from outside
        a, b, c, d = map(np.array, (a, b, c, d)); n = np.cross(b - a, d - a); n = n / np.linalg.norm(n); i = len(s.P)
        s.P += [a, b, c, d]; s.N += [n] * 4; s.U += list(uv); s.C += [col] * 4; s.T += [[i, i + 1, i + 2], [i, i + 2, i + 3]]; s.M += [mat] * 2
    def tri(s, a, b, c, mat=0, col=(1, 1, 1, 1)):
        a, b, c = map(np.array, (a, b, c)); n = np.cross(b - a, c - a); n = n / np.linalg.norm(n); i = len(s.P)
        s.P += [a, b, c]; s.N += [n] * 3; s.U += [(0, 0), (1, 0), (.5, 1)]; s.C += [col] * 3; s.T += [[i, i + 1, i + 2]]; s.M += [mat]
    def box(s, lo, hi, mat=0, col=(1, 1, 1, 1)):
        x0, y0, z0 = lo; x1, y1, z1 = hi
        s.quad((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), mat, col=col)  # back (-X), seen from behind: left is +Y
        s.quad((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1), mat, col=col)
        s.quad((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), mat, col=col)
        s.quad((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), mat, col=col)
        s.quad((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), mat, col=col)
        s.quad((x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0), mat, col=col)
    def save(s, f, mats, **k): dmesh.save(O + f, s.P, s.T, N=s.N, UV0=s.U, COL=s.C, MAT=s.M, materials=mats, **k)


# 1. letter F, read by somebody who stands behind the model (-X) and looks forward; bars go to the right (-Y). Red arrow = forward (+X), blue block = left (+Y)
b = B()
b.box((-.1, .1, 0), (.1, .4, 2), 0); b.box((-.1, -.6, 1.7), (.1, .1, 2), 0); b.box((-.1, -.35, .95), (.1, .1, 1.25), 0)
b.box((.1, .2, 2.05), (.9, .3, 2.15), 1)
for sgn in (1,):  # arrow head, a pyramid towards +X
    a = [(.9, .05, 1.9), (.9, .45, 1.9), (.9, .45, 2.3), (.9, .05, 2.3)]; tip = (1.4, .25, 2.1)
    b.tri(a[0], a[1], tip, 1); b.tri(a[1], a[2], tip, 1); b.tri(a[2], a[3], tip, 1); b.tri(a[3], a[0], tip, 1); b.quad(a[0], a[3], a[2], a[1], 1)
b.box((-.1, .7, 0), (.1, .9, .2), 2)
b.quad((-.3, 1.6, .0 + 2.3), (-.3, -.8, 2.3), (-.3, -.8, 3.1), (-.3, 1.6, 3.1), 3)  # text board above
b.save("f_test.dmesh", ["White", "Red", "Blue", "Text"])
im = Image.new("RGB", (768, 256), (235, 225, 190)); d = ImageDraw.Draw(im); f = ImageFont.truetype("arialbd.ttf", 92)
d.text((20, 10), "TOP LEFT", (20, 20, 20), f); d.text((250, 140), "right R", (160, 20, 20), f); d.rectangle((0, 0, 767, 255), outline=(0, 90, 0), width=8); im.save(O + "text_C.png")

# 2. dome as geometry and the same dome as an OpenGL normal map on a flat square, both face -X
n = 129; y, z = np.meshgrid(np.linspace(-1, 1, n), np.linspace(-1, 1, n), indexing="xy")
h = lambda u, v: .35 * np.maximum(0, 1 - (u * u + v * v) / .5) ** 2
# u = screen right seen from behind = -Y, v = up; surface x = -h
idx = np.arange(n * n).reshape(n, n); a, bb, c, dd = idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]
P = np.stack([-h(y, z), -y, z + 1], -1).reshape(-1, 3); T = np.concatenate([np.stack([a, bb, c], -1).reshape(-1, 3), np.stack([a, c, dd], -1).reshape(-1, 3)])
UV = np.stack([(y + 1) / 2, (z + 1) / 2], -1).reshape(-1, 2)
dmesh.save(O + "dome_geo.dmesh", P, T, UV0=UV, materials=["M"])
P2 = P.copy(); P2[:, 0] = 0; dmesh.save(O + "dome_flat.dmesh", P2, T, UV0=UV, materials=["M"])
r = 1024; u, v = np.meshgrid((np.arange(r) + .5) / r * 2 - 1, 1 - (np.arange(r) + .5) / r * 2); e = 1e-3
nx = -(h(u + e, v) - h(u - e, v)) / (2 * e); ny = -(h(u, v + e) - h(u, v - e)) / (2 * e); N = np.stack([nx, ny, np.ones_like(nx)], -1); N /= np.linalg.norm(N, axis=-1, keepdims=True)
Image.fromarray(np.round((N * .5 + .5) * 255).astype(np.uint8)).save(O + "dome_N.png")

# 3. vertex colours: patches with known linear values, uv1..uv3 carry known numbers too
b = B(); vals = [.0, .1, .25, .5, .75, .9, 1.]
for i, val in enumerate(vals): b.box((0, -i * .3 - .25, 0), (.2, -i * .3, .25), 0, (val, 1 - val, val * .5, val))
b.save("vcol.dmesh", ["M"], UV1=np.full((len(b.P), 2), (.3, .8)), UV2=np.full((len(b.P), 2), (2.5, -1.)), UV3=np.full((len(b.P), 2), (7., .125)))

# 4. two bone post: rest pose straight up, bones look along Z with their X axis. Bends to the LEFT (+Y), then the root walks forward (+X)
def q_axis(ax, deg): t = np.radians(deg) / 2; ax = np.array(ax, float); return np.array([np.cos(t), *(np.sin(t) * ax / np.linalg.norm(ax))])
def qmul(a, b):
    w1, x1, y1, z1 = a; w2, x2, y2, z2 = b
    return np.array([w1*w2-x1*x2-y1*y2-z1*z2, w1*x2+x1*w2+y1*z2-z1*y2, w1*y2-x1*z2+y1*w2+z1*x2, w1*z2+x1*y2-y1*x2+z1*w2])
def qinv(q): return q * [1, -1, -1, -1]
def qrot(q, v): return qmul(qmul(q, np.array([0, *v])), qinv(q))[1:]
rest = q_axis((0, 1, 0), -90)  # X axis of the bone -> up
rest2 = qmul(rest, q_axis((1, 0, 0), 25))  # some twist to make it nasty
bones = [dict(name="root", parent=-1, pos=[0, 0, 0], quat=[1, 0, 0, 0]), dict(name="low", parent=0, pos=[0, 0, 0], quat=list(rest)), dict(name="high", parent=1, pos=[0, 0, 1], quat=list(rest2))]
nz, na = 41, 24; zz, aa = np.meshgrid(np.linspace(0, 2, nz), np.linspace(0, 2 * np.pi, na + 1), indexing="ij")
rad = .12 + .03 * (zz > 1.95); P = np.stack([rad * np.cos(aa), rad * np.sin(aa), zz], -1).reshape(-1, 3)
idx = np.arange(nz * (na + 1)).reshape(nz, na + 1); a, bb, c, dd = idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]
T = np.concatenate([np.stack([a, bb, c], -1).reshape(-1, 3), np.stack([a, c, dd], -1).reshape(-1, 3)])
UV = np.stack([aa / (2 * np.pi), zz / 2], -1).reshape(-1, 2); w = np.clip((P[:, 2] - .85) / .3, 0, 1)
MAT = (P[T].mean(1)[:, 0] > 0).astype(int)  # front half red
morph = np.zeros_like(P); g = np.exp(-((P[:, 2] - .5) / .15) ** 2); morph[:, 1] = g * .3 * np.clip(np.sin(aa.reshape(-1)), 0, 1)  # belly to the left (+Y)
F = 31; loc = np.zeros((F, 3, 3)); quat = np.zeros((F, 3, 4))
wr = [np.array(x["quat"], float) for x in bones]
for f in range(F):
    k = f / (F - 1); bend = q_axis((1, 0, 0), -70 * k)  # world rotation of the upper bone, +Z goes to +Y
    w0 = q_axis((0, 0, 1), 0); w1 = wr[1]; w2 = qmul(bend, wr[2])
    loc[f, 0] = [max(0, k - .5) * 2, 0, 0]; quat[f, 0] = w0; quat[f, 1] = qmul(qinv(w0), w1); quat[f, 2] = qmul(qinv(w1), w2)
    loc[f, 2] = qrot(qinv(w1), [0, 0, 1])
dmesh.save(O + "post.dmesh", P, T, UV0=UV, MAT=MAT, materials=["Back", "Front"], bones=bones, BI=np.tile([1, 2], (len(P), 1)), BW=np.stack([1 - w, w], -1),
           morphs={"belly": morph}, anims={"post_bend": dict(fps=30, loc=loc, quat=quat)})
import json
json.dump({"bodies": [
    {"bone": "low", "mass": 40, "shapes": [{"type": "capsule", "space": "model", "from": [0, 0, 12], "to": [0, 0, 88], "radius": 12}]},
    {"bone": "high", "mass": 20, "shapes": [{"type": "capsule", "center": [50, 0, 0], "quat": [.70710678, 0, .70710678, 0], "length": 76, "radius": 12}, {"type": "box", "space": "model", "center": [0, 25, 190], "size": [10, 30, 10]}]}],
    "constraints": [{"child": "high", "parent": "low", "swing1": 40, "swing2": 10, "twist": 5}]}, open(O + "post_physics.json", "w"), indent=1)
for x in ("f_test", "dome_geo", "vcol", "post"): m = dmesh.load(O + x + ".dmesh"); print(x, len(m["P"]), len(m["T"]), m["P"].min(0), m["P"].max(0))
