"""Skin weights for a mesh in the bind pose. Works on any mesh of the species (rough or final): the anatomy comes from the
species table (joint chains) and from the part labels of the base volume.

    W = weights(P, T, rig, sp, part)      part (n,) = name index into names; returns (n, bones) float32, rows sum to 1
Idea: (a) spine chain weights are smooth functions of the arc length along neck-spine-tail, (b) each limb has a membership 0..1
found by a harmonic (diffusion) solve between "surely limb" and "surely trunk", (c) along the limb again smooth functions of the arc
length with wider blends at big joints, (d) soft bones are bumps taken from their neighbours, (e) short smoothing, hard parts rigid.
"""
import numpy as np, scipy.sparse as sp_, torch
import mesh as M


def arc(P, C):
    """closest point on polyline C: arc length and distance (first and last segment extended)"""
    C = np.asarray(C, float); s0 = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    best = np.full(len(P), 1e9); S = np.zeros(len(P))
    for i in range(len(C) - 1):
        d = C[i + 1] - C[i]; L = np.linalg.norm(d); t = ((P - C[i]) @ d) / L ** 2
        t = np.clip(t, -9 if i == 0 else 0, 9 if i == len(C) - 2 else 1)
        q = np.linalg.norm(P - C[i] - t[:, None] * d, axis=1); m = q < best
        best[m] = q[m]; S[m] = s0[i] + t[m] * L
    return S, best, s0


def smoothstep(x): x = np.clip(x, 0, 1); return x * x * x * (x * (x * 6 - 15) + 10)


def chain(S, joints, blend):
    """weights of bones 0..n-1 along arc length S. joints[i] = arc position of joint i, blend[i] = full width of the transition at joint i (i>=1)"""
    n = len(joints); W = np.zeros((len(S), n)); step = np.ones((len(S), n + 1)); step[:, n] = 0
    for i in range(1, n): step[:, i] = smoothstep((S - joints[i]) / blend[i] + .5)
    for i in range(1, n): step[:, i] = np.minimum(step[:, i], step[:, i - 1])
    for i in range(n): W[:, i] = step[:, i] - step[:, i + 1]
    return W


def harmonic(P, T, fixed, value, screen=0.0, it=1500):
    """diffused value with Dirichlet points"""
    n = len(P); L = M.cotan(P, T); A = M.vertex_areas(P, T)
    free = ~fixed; Lff = (L[free][:, free] + sp_.diags(A[free] * screen + 1e-9)).tocsr(); b = -L[free][:, fixed] @ value[fixed]
    x0 = np.zeros(free.sum())
    D = 1 / Lff.diagonal()
    from scipy.sparse.linalg import cg
    x, info = cg(Lff, b, x0=x0, rtol=1e-6, maxiter=it, M=sp_.diags(D))
    r = value.astype(float).copy(); r[free] = x
    return np.clip(r, 0, 1)


def weights(P, T, rig, sp, part, names, smooth_it=6):
    P = np.asarray(P, float); names = list(names); ids = {b["name"]: i for i, b in enumerate(rig["bones"])}
    J = {b["name"]: np.array(b["pos"], float) for b in rig["bones"]}
    nb = len(ids); W = np.zeros((len(P), nb)); isp = lambda *a: np.isin(part, [names.index(q) for q in a if q in names])
    R = sp.RIG; cfg = getattr(sp, "SKIN", {})
    # --- trunk: tail tip .. head as one line
    sb = [n for n, *_ in R["spine"]]; tb = [f"tail_{i+1:02d}" for i in range(len(R["tail"]))]
    line = [J[t] for t in tb[::-1]] + [J[s] for s in sb]                     # from the tail tip forward
    tip = 2 * J[tb[-1]] - J[tb[-2]]; C = np.array([tip] + line + [J["head"] + (J["head"] - J[sb[-2]])])
    S, _, s0 = arc(P * [1, 0, 1], C)                                          # sagittal projection
    if cfg.get("trunk_axis", "x") == "x":                                     # the trunk is nearly straight: use x, no jumps from curvature
        xs = C[:, 0]; S = np.interp(P[:, 0], xs, s0, left=None, right=None) if (np.diff(xs) > 0).all() else S
    sj = dict(zip(tb[::-1] + sb, s0[1:-1]))
    # tail bones rotate about their front end: going backwards the order is hips, tail_01, ...
    order = sb; js = [sj[b] for b in order]; seg = np.diff(js)
    bl = [1] + [cfg.get("spine_blend", 1.15) * min(seg[i - 1], seg[i] if i < len(seg) else seg[i - 1]) for i in range(1, len(js))]
    if "head_blend" in cfg: bl[-1] = cfg["head_blend"]
    Wf = chain(S, js, bl)
    jt = [sj["hips"]] + [sj[b] for b in tb]; jt = [jt[0] - q for q in jt]; seg = np.diff(jt)
    bt = [1] + [cfg.get("tail_blend", 1.15) * min(seg[i - 1], seg[i] if i < len(seg) else seg[i - 1]) for i in range(1, len(jt))]
    Wb = chain(jt[0] + sj["hips"] - S, jt, bt)
    trunk = np.zeros((len(P), nb))
    for i, b in enumerate(order): trunk[:, ids[b]] += Wf[:, i]
    back = Wb[:, 1:].sum(1); trunk *= (1 - back)[:, None]
    for i, b in enumerate(tb): trunk[:, ids[b]] += Wb[:, i + 1]
    # head is rigid: everything that belongs to the skull parts
    hd = isp(*cfg.get("head_parts", ["skull", "beak_up", "beak_low", "frill", "scute", "horn", "nosehorn", "nostril"]))
    lim = cfg.get("head_from_x")
    if lim is not None: hd &= P[:, 0] > lim - .25 * isp("frill", "scute")
    g = harmonic(P, T, hd | (P[:, 0] < J["head"][0] - cfg.get("neck_soft", .55)) & ~isp("frill", "scute"), hd.astype(float))
    g = smoothstep(g)
    trunk *= (1 - g)[:, None]; trunk[:, ids["head"]] += g
    W = trunk
    # --- limbs
    edge_smooth = M.uniform_smoother(T, len(P)) if cfg.get("socket_diffusion", 0) else None
    # Fore and hind hooves may share a material. The projection of a
    # strongly bent thigh can pass through the front toenails. Associate
    # each nail with the closer distal chain before solving the limb masks.
    distal = {}
    same_side = P.copy()
    same_side[:, 1] = np.abs(P[:, 1])
    for limb in ("fore", "hind"):
        tip = np.array([J[n + "_l"] for n, *_ in R[limb][-2:]])
        distal[limb] = np.min([np.linalg.norm(same_side - j, axis=1) for j in tip], axis=0)
    front_nail = distal["fore"] < distal["hind"]
    for tag, chainb, up in (("fore", [n for n, *_ in R["fore"]], "spine_04"), ("hind", [n for n, *_ in R["hind"]], "hips")):
        c = cfg.get(tag, {})
        nails = isp("nail") & (front_nail == (tag == "fore"))
        lab = isp(c.get("part", "foreleg" if tag == "fore" else "hindleg")) | nails
        for s, q in (("_l", 1), ("_r", -1)):
            jn = [J[b + s] for b in chainb]; side = P[:, 1] * q > .02
            first = c.get("first", 1 if tag == "fore" else 0)                 # fore: the shoulder blade bone only slides under the skin
            base, nxt = jn[first], jn[first + 1]
            ax = nxt - base; h = ((P - base) @ ax) / (ax @ ax)                 # 0 at the ball joint, 1 at elbow / knee
            near = np.abs(P[:, 0] - (base[0] + h * ax[0])) < c.get("reach", 1.0)
            ins = side & (nails | (lab & (h > c.get("sure", .55)) & near))
            r = np.linalg.norm((P - base) * [1, .8, 1], axis=1)
            outs = ~ins & (~side | (r > c.get("free", 1.0)) & (h < .95) | (~lab & (h > .75)) | hd | (S < sj["hips"] - .95))
            m = harmonic(P, T, ins | outs, ins.astype(float)); m = smoothstep(m) ** c.get("power", 1.0)
            # The medial fold of the hip is adjacent to a stationary belly
            # sample. Relax the mask over the surface, never in Euclidean
            # space across the two sides of the fold.
            if edge_smooth is not None:
                strength = .72*smoothstep((1.58-h)/.43)*(~hd)*(~nails)*side
                for _ in range(c.get("diffuse",cfg["socket_diffusion"])):
                    m += strength*(edge_smooth@m-m)
                m *= side
            SS, _, sl = arc(P, np.array(jn[first:]))
            sg = np.r_[np.diff(sl), np.linalg.norm(np.diff(jn, axis=0)[-1])]
            b = [1] + [c.get("blend", [.62, .75, .8])[i - 1] * min(sg[i - 1], sg[i] * 1.6) for i in range(1, len(sl))]
            if edge_smooth is not None:
                # The closest segment changes discontinuously across a folded knee.
                # Relax the arc coordinate on the skin with fixed distal landmarks.
                t = strength * (SS < sl[1] + .65*sg[1])
                for _ in range(c.get("crease", 28)):
                    SS += t * (edge_smooth@SS-SS)
            Wl = chain(SS, sl, b)
            W *= (1 - m)[:, None]
            for i, bn in enumerate(chainb[first:]): W[:, ids[bn + s]] += Wl[:, i] * m
            if first == 1:                                                    # shoulder blade: a bump on the trunk
                ctr = J[chainb[0] + s] * .45 + jn[1] * .55; e = c.get("blade", (.42, .5, .75))
                d = np.sqrt((((P - ctr) / e) ** 2).sum(1)); w = c.get("blade_max", .75) * smoothstep(1.15 - d) * side * (1 - g)
                k = [ids[x] for x in ids if x.startswith("spine")]; take = W[:, k] * w[:, None]; W[:, k] -= take; W[:, ids[chainb[0] + s]] += take.sum(1)
    # --- soft bones
    for bn, e, mx, par in (("belly", cfg.get("belly_r", (1.35, .95, .55)), .8, ("spine", "hips")), ("throat", cfg.get("throat_r", (.50, .34, .30)), .75, ("neck", "head", "spine"))):
        d = np.sqrt((((P - J[bn]) / e) ** 2).sum(1)); w = mx * smoothstep(1.1 - d) * (1 - g if bn == "belly" else 1)
        k = [i for n, i in ids.items() if n.startswith(par)]; take = W[:, k] * w[:, None]; W[:, k] -= take; W[:, ids[bn]] += take.sum(1)
    # --- jaw
    if hasattr(sp, "jaw_mask"):
        w = np.clip(sp.jaw_mask(P, part, names), 0, 1); k = [ids["head"], ids["throat"]] + [i for n, i in ids.items() if n.startswith("neck")]
        take = W[:, k] * w[:, None]; W[:, k] -= take; W[:, ids["jaw"]] += take.sum(1)
    # --- smoothing (not on hard parts)
    rigid = isp(*cfg.get("rigid", ["horn", "nosehorn", "nail", "beak_up", "beak_low", "scute"]))
    keep = W[rigid].copy(); Sm = M.uniform_smoother(T, len(P)); free = sp_.diags((~rigid).astype(float))
    for _ in range(smooth_it): W = W + .5 * (free @ (Sm @ W - W))
    W[rigid] = keep
    return prune(W)


def prune(W, k=8):
    W = np.maximum(W, 0); o = np.argsort(-W, 1)[:, :k]; w = np.take_along_axis(W, o, 1); w[w < .004] = 0
    w /= w.sum(1, keepdims=True); R = np.zeros_like(W, dtype=np.float32); np.put_along_axis(R, o, w.astype(np.float32), 1)
    return R


def pack(W, k=8):
    """(n,bones) -> BI, BW arrays for dmesh"""
    o = np.argsort(-W, 1)[:, :k]; w = np.take_along_axis(W, o, 1); w = w / w.sum(1, keepdims=True); o = np.where(w > 0, o, 0)
    return o.astype(np.uint16), w.astype(np.float32)


# ---- posing -------------------------------------------------------------------------------------------------------
def rot(axis, deg):
    a = np.radians(deg); c, s = np.cos(a), np.sin(a)
    return {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]), "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]), "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]


def pose(P, W, rig, pose):
    """pose: {bone: [(axis, degrees), ...] or ("move",(x,y,z))}; axes = body axes, applied relative to the parent"""
    B = rig["bones"]; G = []; X = []
    for i, b in enumerate(B):
        p = np.array(b["pos"], float); Rl = np.eye(3); mv = np.zeros(3)
        for a, v in pose.get(b["name"], []):
            if a == "move": mv = np.array(v, float)
            else: Rl = rot(a, v) @ Rl
        if b["parent"] < 0: G.append(Rl); X.append(p + mv)
        else:
            q = b["parent"]; G.append(G[q] @ Rl); X.append(X[q] + G[q] @ (p - np.array(B[q]["pos"], float) + mv))
    out = np.zeros_like(P, dtype=float)
    for i, b in enumerate(B):
        w = W[:, i]; m = w > 0
        if m.any(): out[m] += w[m, None] * ((P[m] - b["pos"]) @ G[i].T + X[i])
    return out, np.array(X), G
