"""Stage `final`: displacement, normal maps, textures, weights, eyes, teeth, LODs, hit mesh, JSON."""
import importlib
import subprocess

import cv2
import numpy as np

from . import species_name, bake, export, look, rig, sdf, uv
from . import mesh as M

SETS = {0: "Head", 1: "Body", 2: "Mouth"}
SLOTS = ["head", "body", "mouth", "eye"]


def textures(j, tag):
    """writes the pictures, returns the smoothed height per set for the displacement"""
    H = {}
    for s, name in SETS.items():
        p = j.work / f"bake_{s}.npz"
        hc = j.work / f"height_{s}.npy"
        complete = all((j.out / f"T_{species_name(j.species)}{tag}_{name}_{k}.png").exists() for k in "DNMR")
        if complete and (bake.fresh(hc, p, bake.ROOT_KIT / "final.py") or (not p.exists() and hc.exists())):
            H[s] = np.load(hc, mmap_mode="r")
            continue
        d = np.load(p)
        col, h, aux, cov, mpt = d["col"], d["hgt"].astype(np.float32), d["aux"], d["cov"].astype(np.float32), d["mpt"]
        S = len(cov)
        sg = {0: 5.0, 1: 7.0, 2: 3.0}[s] * S / bake.SIZE[s]
        f = bake.push_pull(np.dstack([h, mpt]), cov)
        h, mpt = f[..., 0], np.maximum(f[..., 1], 1e-5)
        lo = cv2.GaussianBlur(h, (0, 0), sg)
        H[s] = lo
        r = h - lo
        gx = np.gradient(r, axis=1) / mpt
        gy = np.gradient(r, axis=0) / mpt
        k = 1 / np.sqrt(1 + gx * gx + gy * gy)
        N = np.stack([k, -gy * k, -gx * k], -1)             # BGR = z, y (green down), x
        N8 = np.clip(N * 127.5 + 128, 0, 255).astype(np.uint8)
        del N, gx, gy, k, r
        out = j.out / f"T_{species_name(j.species)}{tag}_{name}"
        w = [cv2.IMWRITE_PNG_COMPRESSION, 4]
        fine8 = lambda x: np.clip(np.add(x, 0.5, out=x), 0, 255, out=x).astype(np.uint8)
        enamel = s == 2 and getattr(j.parts,"enamel",None)
        keep = (lambda x: x) if enamel else fine8          # bytes at once: seven float planes of 8192 px do not fit beside other jobs
        cf = keep(bake.push_pull(col.astype(np.float32), cov))
        a = np.dstack([keep(bake.push_pull(aux[..., k:k + 3].astype(np.float32), cov)) for k in (0, 3)] + [aux[..., 6]])
        if enamel:
            j.parts.enamel(N8, cf, a)
            cf, a = fine8(np.asarray(cf, np.float32)), fine8(np.asarray(a, np.float32))
        cv2.imwrite(f"{out}_N.png", N8, w)
        del N8
        cv2.imwrite(f"{out}_D.png", cf, w)
        cv2.imwrite(f"{out}_M.png", a[..., [4, 0, 1]], w)       # R occlusion, G roughness, B cavity (1 = ridge)
        cv2.imwrite(f"{out}_R.png", a[..., [5, 3, 2, 6]], w)    # R thin skin, G accent pattern, B keratin, A scars of old animals
        np.save(hc, lo)
        H[s] = np.load(hc, mmap_mode="r")
        print(f"  {out.name}: {S} px", flush=True)
    return H


def corner_height(H, uvc, sets):
    o = np.zeros((len(uvc), 3), np.float32)
    for s, h in H.items():
        f = np.where(sets == s)[0]
        S = len(h)
        o[f] = bake.sample(np.asarray(h), uvc[f].reshape(-1, 2) * [S, -S] + [0, S]).reshape(-1, 3)
    return o


def displace(v, t, n, uvc, sets, H):
    c = corner_height(H, uvc, sets)
    k = np.bincount(t.ravel(), minlength=len(v))
    d = np.bincount(t.ravel(), c.ravel(), len(v)) / np.maximum(k, 1)
    return (v + n * d[:, None]).astype(np.float32)


def split(v, n, t, uvc, extra=()):
    """welded mesh with corner UVs -> vertices with one UV"""
    q = np.round(uvc.reshape(-1, 2) * 2 ** 20).astype(np.int64)
    key = t.ravel().astype(np.int64)
    a = key * (1 << 21) + q[:, 0]
    o = np.lexsort((q[:, 1], a))
    a2, b2 = a[o], q[o, 1]
    new = np.r_[True, (a2[1:] != a2[:-1]) | (b2[1:] != b2[:-1])]
    g = np.cumsum(new) - 1
    idx = np.empty(len(o), np.int64)
    idx[o] = g
    first = o[new]
    vid = key[first]
    return v[vid], n[vid], uvc.reshape(-1, 2)[first], idx.reshape(-1, 3).astype(np.int32), vid


EYE_UV = 0.42          # radius of the equator of the eyeball in UV: planar map around the optical axis


def eyeball(c, axis, r, rings=40, segs=64, bulge=0.07):
    """sphere with a corneal bulge; UV: planar around the optical axis: (0.5, 0.5) = pupil, equator at EYE_UV"""
    a = np.array(axis, float)
    a /= np.linalg.norm(a)
    f = np.cross([0, 0, 1], a)
    f /= np.linalg.norm(f)
    u = np.cross(a, f)
    th = np.pi * (np.linspace(0, 1, rings + 1) ** 1.35)
    P, U = [[0, 0, 1.0]], [[0.5, 0.5]]
    for x in th[1:-1]:
        for k in range(segs):
            p = 2 * np.pi * k / segs
            P.append([np.sin(x) * np.cos(p), np.sin(x) * np.sin(p), np.cos(x)])
            q = EYE_UV * np.sin(x) if x < np.pi / 2 else EYE_UV + (0.5 - EYE_UV) * (2 * x / np.pi - 1)
            U.append([0.5 + q * np.cos(p), 0.5 + q * np.sin(p)])
    P.append([0, 0, -1.0])
    U.append([1.0, 0.5])
    P, U = np.array(P), np.array(U)
    ang = np.arccos(np.clip(P[:, 2], -1, 1))
    k = np.clip(1 - ang / 0.70, 0, 1)
    rad = r * (1 + bulge * (k * k * (3 - 2 * k)))
    V = np.array(c) + (P[:, :1] * f + P[:, 1:2] * u + P[:, 2:] * a) * rad[:, None]
    T = []
    n = len(th) - 2
    for k in range(segs):
        T.append([0, 1 + k, 1 + (k + 1) % segs])
        for i in range(n - 1):
            p, q = 1 + i * segs + k, 1 + i * segs + (k + 1) % segs
            T += [[p, p + segs, q], [q, p + segs, q + segs]]
        e = 1 + (n - 1) * segs
        T.append([e + k, len(P) - 1, e + (k + 1) % segs])
    V, T = V.astype(np.float32), np.array(T, np.int32)
    if M.check(V, T)["volume"] < 0:
        T = T[:, ::-1]
    return V, T, U.astype(np.float32)


def blender_decimate(work, v, t, uvc, sets, target):
    np.savez(work / "dec_in.npz", v=v, t=t, uv=uvc, sets=sets, target=target)
    (work / "dec_out.npz").unlink(missing_ok=True)
    code = ("import bpy,sys,numpy as np\nw=sys.argv[-1]\nd=np.load(w+'/dec_in.npz')\nme=bpy.data.meshes.new('m');me.from_pydata(d['v'].tolist(),[],d['t'].tolist());me.update()\n"
            "for i in range(3): me.materials.append(bpy.data.materials.new(str(i)))\nme.polygons.foreach_set('material_index',d['sets'].astype('i4'))\nu=me.uv_layers.new(name='uv');u.data.foreach_set('uv',d['uv'].astype('f4').ravel())\n"
            "o=bpy.data.objects.new('o',me);bpy.context.collection.objects.link(o)\nm=o.modifiers.new('d','DECIMATE');m.ratio=float(d['target'])/len(d['t']);m.use_collapse_triangulate=True\n"
            "e=o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()\nn=len(e.polygons);V=np.empty(len(e.vertices)*3,'f4');e.vertices.foreach_get('co',V);T=np.empty(n*3,'i4');e.loops.foreach_get('vertex_index',T)\n"
            "U=np.empty(n*6,'f4');e.uv_layers[0].data.foreach_get('uv',U);S=np.empty(n,'i4');e.polygons.foreach_get('material_index',S)\nnp.savez(w+'/dec_out.npz',v=V.reshape(-1,3),t=T.reshape(-1,3),uv=U.reshape(-1,3,2),sets=S)\n")
    (work / "dec.py").write_text(code)
    r = subprocess.run([uv.BLENDER, "-b", "--factory-startup", "--python", str(work / "dec.py"), "--", str(work)], capture_output=True, text=True, errors="replace")
    if not (work / "dec_out.npz").exists():
        raise RuntimeError(r.stdout[-2000:] + r.stderr[-2000:])
    d = np.load(work / "dec_out.npz")
    return d["v"], d["t"], d["uv"], d["sets"]


def layers_of(aux):
    """attributes of the coat in uv1 (root..tip, brightness) and, with four columns, uv2 (place on the hide below)"""
    if not aux:
        return None
    m = max(a.shape[1] for a in aux)
    a = np.concatenate([np.pad(x, ((0, 0), (0, m - x.shape[1]))) for x in aux]).astype(np.float32)
    return {f"uv{k // 2 + 1}": np.ascontiguousarray(a[:, k:k + 2]) for k in range(0, m, 2)}


def pack(j, sk, name, parts, info):
    """parts: list of (v, n, uv, t, slot, idx, w)"""
    o, V, N, U, T, S, I, B = 0, [], [], [], [], [], [], []
    slots, aux = SLOTS, []
    if hasattr(j.parts, "dermal"):
        parts = parts + j.parts.dermal(j, sk, parts[0], int(name[-1]))
    if hasattr(j.parts, "plumage"):
        slots = SLOTS + ["feathers"]
        parts = parts + j.parts.plumage(j, sk, parts[0], int(name[-1]))
        if any(np.isscalar(p[4]) and p[4]==5 for p in parts):
            slots.append("coverts")
    for v, n, u, t, s, i, w, *layer in parts:
        if len(slots) > 4:
            aux.append(layer[0] if layer else np.zeros((len(v),2),np.float32))
        V.append(v), N.append(n), U.append(u), T.append(t + o), S.append(np.full(len(t), s) if np.isscalar(s) else s), I.append(i), B.append(w)
        o += len(v)
    T, S = np.concatenate(T), np.concatenate(S)
    k = np.argsort(S, kind="stable")
    p = export.save_mesh(j.out / f"{name}.dmesh", sk, np.concatenate(V), np.concatenate(N), np.concatenate(U), T[k], S[k], slots, np.concatenate(I), np.concatenate(B), extra=info,
                         uvs=layers_of(aux))
    print(f"  {p.name}: {len(T)} triangles, {o} vertices, {p.stat().st_size / 1e6:.0f} MB", flush=True)


def run(j, tex=True):
    tag = j.tag
    R = importlib.import_module(f"dinos.{j.species}.rig")
    D = importlib.import_module(f"dinos.{j.species}.data")
    name = f"SK_{species_name(j.species)}{tag}"
    sa = rig.Skeleton(R.BONES)                      # weights are made on the adult
    P = lambda p: j.shape(np.atleast_2d(np.asarray(p, float)), False)[0]
    sk = rig.Skeleton([(a, b, P(h), P(e), u) if a != "root" else (a, b, h, e, u) for a, b, h, e, u in R.BONES]) if j.var else sa
    H = textures(j, tag)
    # ---- weights on the base mesh
    b = np.load(j.adult / "uv.npz")
    b = {k: b[k] for k in b.files}
    W, info = R.weights(j.tr, sa, b["v"])
    A = M.adjacency(len(b["v"]), b["t"])
    W = R.relax(j.tr, sa, b["v"], b["t"], A, W, info["rigid"])
    d = np.load(j.adult / "fine.npz")
    v, t, n, uvc, sets, reg = (d[k] for k in ("v", "t", "n", "uv", "sets", "region"))
    rh = j.parts.regions(j.tr, b["v"], M.vertex_normals(b["v"], b["t"])).astype(np.float32)
    # The high-resolution volume must leave a narrow aperture around the
    # mouth for meshing. The lip skin can then be fitted to jaw travel at
    # the actual render resolution, before deriving all LODs and hit mesh.
    if hasattr(j.parts, "fit_surface"):
        v = j.parts.fit_surface(v)
        b["v"] = j.parts.fit_surface(b["v"])
        n = M.vertex_normals(v,t)
    if j.var:
        v = j.shape(v)
        n = M.vertex_normals(v, t)
        b["v"] = j.shape(b["v"])
    # The two-level mesh remains the baking surface. A single level retains
    # every projected parent vertex and avoids replicating a million faces per age.
    levels = getattr(j.parts, "RENDER_LEVELS", 1 if j.var or j.species != "triceratops" else 2)
    if levels not in (1, 2):
        raise ValueError(f"unsupported render level {levels}")
    parent, topo, Wf = M.subdivide(b["v"], b["t"], W.astype(np.float32), times=levels)
    if levels == 1:
        v, t, reg = v[:len(parent)], topo, reg[:len(parent)]
        n = M.vertex_normals(v, t)
        uvc, sets = bake.sub_corner(b["uv"], 1), np.tile(b["sets"], 4)
    if len(Wf) != len(v):
        raise RuntimeError("Run fine before final to synchronise the subdivision and rig")
    idx, w = rig.limit(Wf, 8)
    del Wf
    dv = displace(v, t, n, uvc, sets, H)
    dn = M.vertex_normals(dv, t)
    sp = split(dv, dn, t, uvc)
    eyes, teeth = extras(j, sk, uvc, sets, reg, t)
    pack(j, sk, name + "_LOD0", [(sp[0], sp[1], sp[2], sp[3], sets, idx[sp[4]], w[sp[4]])] + eyes + teeth, {"version": 1})
    c = M.check(dv, t)
    print("  skin", c)
    np.savez(j.work / "final.npz", v=dv, t=t, n=dn, uv=uvc, sets=sets, region=reg, idx=idx, w=w)
    # ---- LOD1: the base mesh, LOD2: decimated, hit mesh
    bn = M.vertex_normals(b["v"], b["t"])
    bv = displace(b["v"], b["t"], bn, b["uv"], b["sets"], H)
    bi, bw = rig.limit(W, 8)
    s1 = split(bv, M.vertex_normals(bv, b["t"]), b["t"], b["uv"])
    small = [(*e[:3], *e[3:]) for e in extras(j, sk, uvc, sets, reg, t, 0.35)[0]] + extras(j, sk, uvc, sets, reg, t, 0.35)[1]
    pack(j, sk, name + "_LOD1", [(s1[0], s1[1], s1[2], s1[3], b["sets"], bi[s1[4]], bw[s1[4]])] + small, {"version": 1})
    from .native import BVH
    bvh = BVH(b["v"], b["t"])

    def carry(q):
        _, ti, bc = bvh.closest(q)
        return rig.limit((W[b["t"][ti]] * bc[..., None]).sum(1), 8), ti
    v2, t2, u2, st2 = blender_decimate(j.work, bv, b["t"], b["uv"], b["sets"], 24000)
    (i2, w2), _ = carry(v2)
    s2 = split(v2, M.vertex_normals(v2, t2), t2, u2)
    pack(j, sk, name + "_LOD2", [(s2[0], s2[1], s2[2], s2[3], st2, i2[s2[4]], w2[s2[4]])] + small, {"version": 1})
    import fast_simplification as fs
    # The hit mesh is used to pair an entry with an exit. A collapse across
    # a lip, claw or thin web can leave four faces sharing an edge.
    for budget in (30000, 36000, 42000, 54000, len(b["t"])):
        if budget < len(b["t"]):
            hv, ht = fs.simplify(b["v"].astype(np.float32), b["t"], target_count=budget)
            hv, ht = M.unpinch(hv.astype(np.float32), ht.astype(np.int32))
        else:
            hv, ht = b["v"], b["t"]
        hv, ht = hv.astype(np.float32), ht.astype(np.int32)
        quality = M.check(hv,ht)
        if not (quality["open_edges"] or quality["nonmanifold_edges"]) and quality["parts"] == 1:
            break
    else:
        raise ValueError(f"{name}: invalid ballistic mesh {quality}")
    (hi, hw), ti = carry(hv)
    rg = rh[b["t"][ti][:, 0]]
    export.save_mesh(j.out / f"{name}_Hit.dmesh", sk, hv, M.vertex_normals(hv, ht), np.zeros((len(hv), 2)), ht, np.zeros(len(ht)), ["hit"], hi, hw, uvs={"uv1": np.c_[rg, rg * 0]})
    print("  hit mesh", M.check(hv, ht))
    mass = j.var["mass"] if j.var else D.MASS
    q = D.describe(j.tr, sk, variant=j.variant, mass=mass, map_=P if j.var else (lambda p: np.asarray(p, float)), unit=j.var["unit"] if j.var else 1.0)
    q["bodies"], vol = D.body_masses(j.tr, sa, mass, sk, P if j.var else None)
    if j.var:
        vol = M.check(b["v"], b["t"])["volume"]
    q["bones"] = sk.export()
    q["volume_m3"] = round(vol, 2)
    export.save_json(j.out / f"{species_name(j.species)}{tag}.json", q)


def extras(j, sk, uvc, sets, reg, t, k=1.0):
    """eyeballs and teeth with one bone each"""
    S = j.sculpt
    e = []
    for s, sfx in ((1, "_l"), (-1, "_r")):
        c, ax, r = np.array(S.EYE) * [1, s, 1], np.array(S.EYE_AXIS) * [1, s, 1], S.EYE_R
        if j.var:
            g = lambda p: j.shape(np.atleast_2d(p), False)[0]
            r = float(np.mean([np.linalg.norm(g(c + e) - g(c - e)) for e in np.array([[0.05, 0, 0], [0, 0, 0.045]])]) / 0.095 * S.EYE_R)
            c = g(c)
        V, T, U = eyeball(c, ax, r, rings=int(40 * k + 4), segs=int(64 * k + 6))
        i = np.zeros((len(V), 8), np.uint16)
        i[:, 0] = sk.idx["eye" + sfx]
        w = np.zeros((len(V), 8), np.float32)
        w[:, 0] = 1
        e.append((V, M.vertex_normals(V, T), U, T, 3, i, w))
    te = []
    for V, T, bone, patch in j.parts.teeth(j.tr, k):
        U = patch if patch is not None else j.parts.tooth_uv(V, uvc, sets, reg, t)
        V = j.shape(V, False)
        i = np.zeros((len(V), 8), np.uint16)
        i[:, 0] = sk.idx[bone]
        w = np.zeros((len(V), 8), np.float32)
        w[:, 0] = 1
        te.append((V, M.vertex_normals(V, T), U, T, 2 if patch is not None else 0, i, w))
    return e, te
