"""Cloth of the camp by Blender's cloth solver -> Source_Assets/camp/{tent,bedroll,jacket}.dmesh
python Tools/slot.py blender -- "blender.exe" --factory-startup -b --python Scripts/camp/cloth.py -- tent bedroll jacket"""
import sys, os, math, bpy, bmesh, numpy as np
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE]
sys.dont_write_bytecode = True
import kit
from kit import M, grid, tube, line, lathe, smooth_prof, noise, join, save, welded_normals
import math as _m
names = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["tent", "bedroll", "jacket"]
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene

def obj(name, P, F):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(p) for p in P], [], [tuple(int(i) for i in f) for f in F]); me.update(); o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); return o
def quads(nu, nv): u, v = np.meshgrid(np.arange(nu - 1), np.arange(nv - 1), indexing="ij"); a = (u * nv + v).reshape(-1); return np.stack([a, a + nv, a + nv + 1, a + 1], 1)
def cloth(o, pins, frames, mass=.35, slack=.0, bend=.6, tension=40, selfcol=True, move=None, air=1.5, weights=None, quality=10, gap=.004):
    """pins: {vertex: weight}; move: fn(frame 0..1) -> {vertex: xyz} animates the pinned target through shape keys"""
    g = o.vertex_groups.new(name="pin")
    for v, w in pins.items(): g.add([int(v)], w, "REPLACE")
    if move:
        o.shape_key_add(name="Basis"); k = o.shape_key_add(name="to"); tgt = move
        for v, p in tgt.items(): k.data[int(v)].co = p
        k.value = 0; k.keyframe_insert("value", frame=1); k.value = 1; k.keyframe_insert("value", frame=int(frames * .55))
    m = o.modifiers.new("c", "CLOTH"); s = m.settings; s.quality = quality; s.mass = mass; s.vertex_group_mass = "pin"; s.tension_stiffness = tension; s.compression_stiffness = tension; s.shear_stiffness = tension * .35; s.bending_stiffness = bend; s.tension_damping = 12; s.compression_damping = 12; s.shear_damping = 8; s.bending_damping = 1.0; s.air_damping = air; s.shrink_min = -slack; s.pin_stiffness = 6
    if move: s.use_dynamic_mesh = False
    c = m.collision_settings; c.use_collision = True; c.distance_min = gap; c.use_self_collision = selfcol; c.self_distance_min = gap; c.collision_quality = 4; m.point_cache.frame_start = 1; m.point_cache.frame_end = frames; return m
def collider(o, thick=.004, fric=12): m = o.modifiers.new("col", "COLLISION"); o.collision.thickness_outer = thick; o.collision.cloth_friction = fric; o.collision.damping = .6
def run(frames):
    sc.frame_start = 1; sc.frame_end = frames
    for f in range(1, frames + 1): sc.frame_set(f)
def result(o, sub=1):
    if sub: m = o.modifiers.new("s", "SUBSURF"); m.levels = m.render_levels = sub
    d = bpy.context.evaluated_depsgraph_get(); e = o.evaluated_get(d); me = e.to_mesh(); P = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", P); P = P.reshape(-1, 3); me.calc_loop_triangles(); T = np.empty(len(me.loop_triangles) * 3, int); me.loop_triangles.foreach_get("vertices", T); T = T.reshape(-1, 3)
    UV = None
    if me.uv_layers:
        uv = np.empty(len(me.loops) * 2); me.uv_layers[0].data.foreach_get("uv", uv); uv = uv.reshape(-1, 2); L = np.empty(len(me.loops), int); me.loops.foreach_get("vertex_index", L); UV = np.zeros((len(P), 2)); UV[L] = uv
    P = np.array(P); T = np.array(T); e.to_mesh_clear(); return P, T, UV
def setuv(o, UV): l = o.data.uv_layers.new(name="u"); L = np.empty(len(o.data.loops), int); o.data.loops.foreach_get("vertex_index", L); l.data.foreach_set("uv", np.asarray(UV)[L].ravel())
def clear():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
def canvas(P, T, UV, slot="Canvas", soot=0., tile=.6, thick=.0012):
    """one sheet, the material is two sided (light shines through the canvas)"""
    N = welded_normals(P, T); a = M(P, T, UV / tile, slot=slot); a.COL[:] = (soot, .5, 0, 0); return [a]
    a = M(P + N * thick, T, UV / tile, slot=slot); b = M(P - N * thick, T[:, ::-1], UV / tile, slot=slot); a.COL[:] = (soot, .5, 0, 0); b.COL[:] = (soot + .12, .5, 0, 0); return [a, b]
def rope(pts, r=.0042, sag=0., n=60):
    a, b = np.array(pts[0], float), np.array(pts[-1], float); t = np.linspace(0, 1, n)[:, None]; p = a * (1 - t) + b * t if len(pts) == 2 else np.array([np.interp(t[:, 0], np.linspace(0, 1, len(pts)), np.array(pts)[:, i]) for i in range(3)]).T; p[:, 2] -= (sag * 4 * t * (1 - t))[:, 0]
    m = tube(p, r, 10, "Rope", (.02, .06)); L = np.tile(np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))], 11); ang = np.repeat(np.linspace(0, 2 * math.pi, 11), n); base = np.tile(p, (11, 1)); k = len(base); d = m.P[:k] - base; m.P[:k] = base + d * (1 + .16 * np.cos(3 * ang + L / r * 1.3))[:, None]; m.N = None; m.COL[:] = (.15, .5, 0, 0); return m
def knot(p, r=.012, seed=0): rng = np.random.default_rng(seed); return [rope([np.array(p) + rng.normal(0, r * .55, 3) for _ in range(6)] , .0042, 0, 60)]
def peg(p, dirv, L=.24):
    d = np.array(dirv, float); d /= np.linalg.norm(d); p = np.array(p, float); m = tube(np.array([p - d * L * .72, p - d * L * .70, p + d * L * .22, p + d * L * .28]), np.array([.001, .004, .0105, .0095]), 9, "Wood", (.3, .3)); m.COL[:] = (.2, .7, 0, 0); return m
def pole(a, b, r0, r1, seed):
    p = line(a, b, 60, .012, seed); m = tube(p, np.linspace(r0, r1, 60), 20, "Wood", (.45, .45)); n = m.normals().N; m.P = m.P + n * (noise(m.P * (20, 20, 8) + seed, 1, seed, 3) * .0016 + np.clip(noise(m.P * 6 + seed, 1, seed + 4, 2) - .45, 0, 1) * .012)[:, None]; m.N = None; m.COL[:] = (.1, .3, 0, 0); return m

L0, W0, H0 = 2.35, 1.06, 1.56   # length, half width, ridge
def tent():
    parts = []; xb, xf = -L0 / 2, L0 / 2; nx, nv = 85, 111; x = np.linspace(xb, xf, nx); v = np.linspace(-1, 1, nv)
    slope = math.hypot(W0, H0 - .05); X, V = np.meshgrid(x, v, indexing="ij"); Y = V * W0; Z = H0 - np.abs(V) * (H0 - .05); P = np.stack([X, Y, Z], -1).reshape(-1, 3); F = quads(nx, nv); o = obj("roof", P, F); UV = np.stack([X.ravel(), V.ravel() * slope], 1); setuv(o, UV)
    idx = lambda i, j: i * nv + j; pins = {}
    for i in range(nx): pins[idx(i, nv // 2)] = 1.0
    pegs = [0, 21, 42, 63, nx - 1]
    for i in pegs:
        for j in (0, nv - 1): pins[idx(i, j)] = 1.0
    for j in range(nv): pins.setdefault(idx(nx - 1, j), .22); pins.setdefault(idx(0, j), .22)     # the hems carry the pull
    # ridge pole and ground
    r = obj("pole", *(lambda m: (m.P, m.T))(tube(np.array([(xb - .06, 0, H0 - .032), (xf + .10, 0, H0 - .032)]), .026, 12, cap=False))); collider(r, .003); cloth(o, pins, 70, mass=.30, slack=.022, bend=1.6, tension=30, air=2.5); run(70); Pr, Tr, Ur = result(o, 1); parts += canvas(Pr, Tr, Ur); roof = Pr
    clear()
    # back wall: a triangle, pinned to the roof hem, slack
    def wall(x0, nz=60, ny=81, slack=.02):
        a = np.linspace(0, 1, nz); b = np.linspace(-1, 1, ny); A, B = np.meshgrid(a, b, indexing="ij"); Yy = B * (1 - A) * (W0 - .01); Zz = .03 + A * (H0 - .06); Pw = np.stack([0 * A + x0, Yy, Zz], -1).reshape(-1, 3); return Pw, quads(nz, ny), np.stack([Yy.ravel(), Zz.ravel() + 5], 1), nz, ny
    Pw, Fw, Uw, nz, ny = wall(xb + .012); o = obj("back", Pw[: (nz - 1) * ny], quads(nz - 1, ny)); setuv(o, Uw[: (nz - 1) * ny]); pins = {}
    for i in range(nz - 1): pins[i * ny] = 1; pins[i * ny + ny - 1] = 1
    for j in range(ny): pins[(nz - 2) * ny + j] = 1.0
    for j in (0, 20, 40, 60, ny - 1): pins[j] = 1.0
    cloth(o, pins, 60, slack=.02, bend=1.6, tension=30); run(60); parts += canvas(*result(o, 1), soot=.05); clear()
    # front flaps: sewn to the sloping hem, the free edge is pulled to the side and tied
    for s in (-1, 1):
        nz, ny = 95, 46; a = np.linspace(0, .965, nz); b = np.linspace(0, 1, ny); A, B = np.meshgrid(a, b, indexing="ij"); hem = (1 - A) * (W0 - .005); Yy = s * hem * (1 - B); Zz = .03 + A * (H0 - .06); xx = xf - .012 + .02 * np.sin(B * 9 + A * 4) * B; Pw = np.stack([xx, Yy, Zz], -1).reshape(-1, 3); o = obj("flap", Pw, quads(nz, ny)); setuv(o, np.stack([(hem * (1 - B)).ravel() * s + 9, Zz.ravel()], 1)); pins = {}
        for i in range(nz): pins[i * ny] = 1.0
        for j in range(ny): pins[(nz - 1) * ny + j] = 1.0
        tie = {}; it = int(nz * .47)
        for di in range(-2, 3):
            for j in range(ny - 26, ny): k = (it + di) * ny + j; pins[k] = 1.0; q = (j - (ny - 26)) / 25; hy = (1 - a[it + di]) * W0; tie[k] = Vector((xf + .035 + .045 * math.sin(q * math.pi * 3.2), s * (hy - .045 - .055 * (1 - abs(2 * q - 1)) - .02 * q), .03 + a[it + di] * (H0 - .06) + .02 * di * .2 + .015))
        g = obj("gr", [(-3, -3, 0), (3, -3, 0), (3, 3, 0), (-3, 3, 0)], [(0, 1, 2, 3)]); collider(g, .004); cloth(o, pins, 130, slack=.0, bend=.9, tension=22, move=tie, air=2., gap=.006); run(130); Pf, Tf, Uf = result(o, 1); parts += canvas(Pf, Tf, Uf, soot=.03); clear()
        c = np.mean([tuple(v) for v in tie.values()], 0); an = np.linspace(0, 2 * math.pi, 40); ring = np.stack([c[0] + .052 * np.cos(an) + .004, c[1] + s * .062 * np.sin(an), c[2] + .006 * np.sin(2 * an)], 1); t = rope(ring, .005); parts.append(t); parts.append(rope([c + (.05, 0, 0), c + (.065, s * .01, -.05), c + (.06, s * .02, -.14)], .0045)); parts += knot(c + (.055, 0, 0), .010, 3 + s)
    # hem tubes along the free roof edges, seams, reinforcements
    gx, gy = 2 * nx - 1, 2 * nv - 1; D = np.linalg.norm
    def snap(pts): from_ = np.array(pts); return np.array([roof[np.argmin(D(roof - p, axis=1))] for p in from_])
    for s in (-1, 1): e = roof[np.abs(np.abs(Ur[:, 1]) - slope) < 1e-4]; e = e[np.sign(e[:, 1]) == s]; e = e[np.argsort(e[:, 0])]; t = tube(e, .0045, 8, "Canvas", (.6, .6)); t.COL[:] = (.25, .5, 0, 0); parts.append(t)
    for xx in (xf, xb): e = roof[np.abs(Ur[:, 0] - xx) < 1e-4]; e = e[np.argsort(e[:, 1])]; t = tube(e, .0045, 8, "Canvas", (.6, .6)); t.COL[:] = (.2, .5, 0, 0); parts.append(t)
    for xx in (xb + L0 / 3, xb + 2 * L0 / 3):  # flat-felled seams
        k = np.unique(Ur[:, 0]); xx = k[np.argmin(np.abs(k - xx))]; e = roof[np.abs(Ur[:, 0] - xx) < 1e-4]; e = e[np.argsort(e[:, 1])]; w = .011; P2 = np.concatenate([e + (-w, 0, .0022), e + (0, 0, .0040), e + (w, 0, .0022)]); n = len(e); T2 = np.concatenate([grid(3, n)]); P2 = P2.reshape(3, n, 3).reshape(-1, 3); m = M(P2, T2, np.stack([np.repeat([0, .02, .04], n), np.tile(np.linspace(0, 6, n), 3)], 1), slot="Canvas"); f = m.P[m.T[n]]; m.COL[:] = (.18, .5, 0, 0)
        if np.cross(f[1] - f[0], f[2] - f[0])[2] < 0: m.flip()
        parts.append(m)
    # poles, pegs, ropes
    parts.append(pole((xb - .10, 0, H0 - .032), (xf + .16, 0, H0 - .032), .027, .024, 1)); parts.append(pole((xf + .035, .012, -.12), (xf + .035, .004, H0 + .02), .030, .024, 2)); parts.append(pole((xb - .03, -.01, -.12), (xb - .03, 0, H0 + .02), .028, .024, 3))
    parts += knot((xf + .04, 0, H0 - .03), .03, 5) + knot((xb - .03, 0, H0 - .03), .03, 6)
    for i in range(3): an = np.linspace(0, 2 * math.pi, 30); parts.append(rope(np.stack([xf + .035 + .031 * np.cos(an), .030 * np.sin(an), H0 - .050 + .007 * i + .006 * np.sin(an)], 1), .0042))
    for x_, s in ((xf + .04, 1), (xb - .03, -1)): p = np.array([x_ + s * 1.45, .06 * s, .06]); parts.append(rope([(x_, 0, H0 - .02), p + (0, 0, .02)], .0045, .035)); parts.append(peg(p, (s * .55, 0, 1)))
    for i in pegs:
        for s in (-1, 1):
            c = np.array([x[i], s * W0, .045]); q = c + (0, s * .30, -.02) if i in (0, 42, nx - 1) else c + (0, s * .07, -.02); parts.append(rope([c, q + (0, 0, .03)], .004, .004)); parts.append(peg(q, (0, s * .45, 1)))
            if i in (0, nx - 1): parts.append(rope([c * (1, .72, 1) + (0, 0, .42), c + (np.sign(x[i]) * .30, s * .62, .02)], .004, .02)); parts.append(peg(c + (np.sign(x[i]) * .30, s * .62, -.02), (np.sign(x[i]) * .2, s * .45, 1)))
    save("tent", parts)

def bedroll():
    """inside the tent: canvas mattress, crumpled wool blanket, rolled blanket as a pillow"""
    parts = []; cx, cy = -.10, .34; Lx, Wy, Hz = 1.86, .66, .075
    m = kit.block((Lx, Wy, Hz), .014, .030, "Canvas", uv=.6); q = m.P; m.P = q + np.stack([0 * q[:, 0], 0 * q[:, 0], np.clip(q[:, 2] / Hz, 0, 1) * (.012 * noise(q * 3.1, 1, 4, 2) + .012 * np.cos(q[:, 0] / .31 * 2 * math.pi) * np.cos(q[:, 1] / .33 * 2 * math.pi))], 1); m.N = None; m.COL[:] = (.22, .2, 0, 0); m.move((cx, cy, .004)); parts.append(m)
    body = obj("mat", m.P, m.T); collider(body, .004, 18); g = obj("gr", [(-3, -3, 0), (3, -3, 0), (3, 3, 0), (-3, 3, 0)], [(0, 1, 2, 3)]); collider(g, .004, 18)
    nu, nv = 100, 90; u = np.linspace(0, 1, nu); v = np.linspace(0, 1, nv); U, V = np.meshgrid(u, v, indexing="ij"); X = cx - .85 + U * 1.28; Y = cy - .53 + V * 1.05; Z = .20 + .05 * np.sin(U * 13 + V * 3) + .05 * np.sin(V * 11 - U * 5) + .03 * np.sin(U * 31 + 9 * V); X = X + .05 * np.sin(V * 9 + U * 4); o = obj("bl", np.stack([X, Y, Z], -1).reshape(-1, 3), quads(nu, nv)); setuv(o, np.stack([U.ravel() * 1.45, V.ravel() * 1.15], 1)); cloth(o, {}, 90, mass=.5, slack=.0, bend=2.2, tension=15, air=1.2, gap=.008); run(90); P, T, UV = result(o, 1)
    N = welded_normals(P, T); a = M(P, T, UV / .4, slot="Wool"); a.COL[:] = (.05, .5, 0, 0); parts += [a]; clear()
    # roll: spiral, tied with two straps
    th = np.linspace(0, 2 * math.pi * 4.6, 260); r = .018 + .0135 * th / (2 * math.pi); r = r * (1 + .025 * np.sin(th * 2 + 1)); ln = np.linspace(-.29, .29, 40); S = np.r_[0, np.cumsum(np.hypot(np.diff(r * np.cos(th)), np.diff(r * np.sin(th))))]
    for off, fl in ((.0, False),):
        P = np.stack([np.repeat(((r + off) * np.cos(th)), 40), np.tile(ln, 260), np.repeat(((r + off) * np.sin(th)), 40)], 1); y = P[:, 1]; pinch = 1 - .10 * sum(np.exp(-((y - k) / .022) ** 2) for k in (-.15, .15)); P[:, 0] *= pinch; P[:, 2] *= pinch * .92; P += noise(P * 14, 1, 3, 3)[:, None] * .004 * np.array([1, 0, 1]); m = M(P, grid(260, 40), np.stack([np.tile(ln, 260) / .4, np.repeat(S, 40) / .4], 1), slot="Wool"); n = m.normals().N; rad = P * (1, 0, 1)
        if ((n * rad).sum(1).mean() < 0) != fl: m.flip()
        m.N = None; m.COL[:] = (.12, .8, 0, 0); m.move((cx - .80, cy, .085 + .080)); parts.append(m)
    for k in (-.15, .15): an = np.linspace(0, 2 * math.pi, 50); parts.append(rope(np.stack([cx - .80 + .0755 * np.cos(an), 0 * an + cy + k, .165 + .0695 * np.sin(an)], 1), .0045))
    save("bedroll", parts)

def jacket():
    """old waxed canvas jacket thrown on the end of the table: body, collar and one sleeve as double cloth. Origin on the table top."""
    parts = []; tb = kit.block((1.5, .93, .046), .05, .008).move((-.52, .16, -.046)); t = obj("tab", tb.P, tb.T); collider(t, .004, 25); lump = obj("lump", *(lambda V, F: (V * (.20, .13, .050) + (0, .02, .01), F))(*kit.ico(3))); collider(lump, .004, 25)
    def sheet(fn, nu, nv, size, frames=110, z=.10, bend=1.1, name="Waxed"):
        u = np.linspace(0, 1, nu); v = np.linspace(0, 1, nv); U, V = np.meshgrid(u, v, indexing="ij"); P = fn(U, V); o = obj("sh", np.stack(P, -1).reshape(-1, 3), quads(nu, nv)); setuv(o, np.stack([U.ravel() * size[0], V.ravel() * size[1]], 1)); return o
    # body folded lengthwise: a U shaped sheet, upper layer a little shorter and shifted
    def body(U, V):
        s = U * 2 - 1; fold = np.abs(s); x = -.02 + (V - .5) * .60 + .03 * np.sin(U * 5); y = .20 - fold * .42 + .02 * np.sin(V * 7) * (s > 0); z = .150 + np.where(s > 0, .055, 0.) * np.clip(fold * 4, 0, 1) + .012 * np.sin(V * 15) + .010 * np.sin(fold * 14); return x, y, z
    def keep(q, uvk):
        P, T, UV = result(q, 1); parts.extend(canvas(P, T, UV, "Waxed", 0., .45)); lim_ = [(k, f(UV[:, k])) for k in uvk for f in (np.min, np.max)]
        for k, lim in lim_:
            i = np.flatnonzero(np.abs(UV[:, k] - lim) < 1e-5); i = i[np.argsort(UV[i, 1 - k])]; h = tube(P[i], .0032, 8, "Waxed", (.45, .45)); h.COL[:] = (.2, .5, 0, 0); parts.append(h)
        return P, T, UV
    o = sheet(body, 100, 70, (.90, .62)); cloth(o, {}, 110, mass=.45, bend=1.4, tension=22, gap=.006, air=1.); run(110); P, T, UV = keep(o, (0, 1)); clear()
    collider(obj("tab", tb.P, tb.T), .004, 25); collider(obj("body", P, T), .006, 25)
    def sleeve(U, V):
        an = U * 2 * math.pi; r = .062 - .018 * V; x = .10 - V * .44 + .05 * np.sin(V * 3); y = .06 + r * np.cos(an) * 1.15 - .16 * V; z = .300 + r * np.sin(an) * .55 + .012 * np.sin(V * 30 + an); return x, y, z
    o2 = sheet(sleeve, 49, 76, (.42, .55)); cloth(o2, {}, 110, mass=.45, bend=1.4, tension=22, gap=.006, air=1.); run(110); keep(o2, (1,))
    P, T, UV = parts[0].P, parts[0].T, parts[0].UV * .45; N = welded_normals(P, T)
    for v in (.10, .28, .46): i = np.argmin(np.hypot(UV[:, 0] - .872, UV[:, 1] - v)); b = lathe(smooth_prof([(.0085, 0, .0008), (.0082, .0022, .001), (.006, .0030, .001), (.0055, .0024, .0005), (0, .0024)], 5), 24, "Button"); q = Vector((0, 0, 1)).rotation_difference(Vector(N[i])); R = np.array(q.to_matrix()); b.P = b.P @ R.T + P[i]; b.N = None; b.COL[:] = (.1, .5, 0, 0); parts.append(b)
    save("jacket", parts); clear()

for n in names: globals()[n](); clear()
