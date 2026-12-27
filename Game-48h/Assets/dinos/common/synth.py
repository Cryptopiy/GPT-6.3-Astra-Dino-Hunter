"""Synthetic test animals (not for the game): a quadruped with triceratops proportions and a biped with tyrannosaur proportions.
Same bone names, axes and file format as the real animals, so importer, body solver and ragdoll can be tested without them.

    python Assets/dinos/common/synth.py        # writes Assets/build/dinos/synth/*.dmesh and Assets/dinos/common/synth_import.json
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Tools"))
from dmesh import save  # noqa: E402

OUT = ROOT / "Assets/build/dinos/synth"


def quat_from_axes(x, y, z):
    m = np.array([x, y, z]).T
    t = np.trace(m)
    if t > 0:
        s = np.sqrt(t + 1) * 2
        q = [(m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, s / 4]
    else:
        i = int(np.argmax(np.diag(m)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = np.sqrt(max(1 + m[i, i] - m[j, j] - m[k, k], 1e-12)) * 2
        q = [0, 0, 0, (m[k, j] - m[j, k]) / s]
        q[i], q[j], q[k] = s / 4, (m[j, i] + m[i, j]) / s, (m[k, i] + m[i, k]) / s
    q = np.array(q)
    return q / np.linalg.norm(q)


class Rig:
    def __init__(self):
        self.b = []

    def add(self, name, parent, pos, to, up=None):
        x = np.array(to, float) - np.array(pos, float)
        x /= np.linalg.norm(x)
        if up is None:
            up = np.array([0, 0, 1.0]) if abs(x[2]) < 0.75 else np.array([1.0, 0, 0])
        z = up - x * np.dot(up, x)
        z /= np.linalg.norm(z)
        y = np.cross(z, x)
        self.b.append({"name": name, "parent": parent, "pos": [float(v) for v in pos], "quat": [float(v) for v in quat_from_axes(x, y, z)], "to": to})

    def idx(self, n):
        return [b["name"] for b in self.b].index(n)

    def chain(self, prefix, parent, pts, last_to=None):
        pts = [np.array(p, float) for p in pts]
        for i in range(len(pts) - 1):
            self.add(f"{prefix}_{i + 1:02d}", parent if i == 0 else f"{prefix}_{i:02d}", pts[i], pts[i + 1])


class Mesh:
    def __init__(self):
        self.p, self.n, self.uv, self.t, self.m, self.bi, self.bw, self.c = [], [], [], [], [], [], [], 0

    def tube(self, pts, rad, bones, slot=0, nu=40, nv=96, cap=True):
        """pts (K,3), rad (K,2) half width / half height; bones: list of (index, pos along 0..1 of its origin)."""
        pts, rad = np.array(pts, float), np.array(rad, float)
        K = len(pts)
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        d /= d[-1]
        from scipy.interpolate import PchipInterpolator
        s = np.linspace(0, 1, nv)
        P = PchipInterpolator(d, pts)(s)
        R = np.maximum(PchipInterpolator(d, rad)(s), 0.3)
        if cap:
            e = np.minimum(np.minimum(s, 1 - s) / 0.03, 1)
            R = R * np.sqrt(1 - (1 - e[:, None]) ** 2 + 1e-4)
        T = np.gradient(P, axis=0)
        T /= np.linalg.norm(T, axis=1, keepdims=True)
        ref = np.array([0, 0, 1.0]) if abs(T[nv // 2, 2]) < 0.75 else np.array([1.0, 0, 0])
        S = np.cross(ref, T)
        S /= np.linalg.norm(S, axis=1, keepdims=True)
        U = np.cross(T, S)
        a = np.linspace(0, 2 * np.pi, nu + 1)
        ca, sa = np.cos(a), np.sin(a)
        V = P[:, None] + S[:, None] * (R[:, 0, None] * ca)[..., None] + U[:, None] * (R[:, 1, None] * sa)[..., None]
        N = S[:, None] * (R[:, 1, None] * ca)[..., None] + U[:, None] * (R[:, 0, None] * sa)[..., None]
        N /= np.linalg.norm(N, axis=2, keepdims=True)
        V[:, -1], N[:, -1] = V[:, 0], N[:, 0]
        uv = np.stack(np.broadcast_arrays(a[None] / (2 * np.pi) * 2, s[:, None] * 6), -1)
        n0 = self.c
        i, j = np.meshgrid(np.arange(nv - 1), np.arange(nu), indexing="ij")
        q = n0 + i * (nu + 1) + j
        t1 = np.stack([q, q + 1, q + nu + 1], -1).reshape(-1, 3)
        t2 = np.stack([q + 1, q + nu + 2, q + nu + 1], -1).reshape(-1, 3)
        tri = np.r_[t1, t2]
        f = tri[0] - n0
        vv, nn = V.reshape(-1, 3), N.reshape(-1, 3)
        k = tri[len(tri) // 2] - n0
        if np.dot(np.cross(vv[k[2]] - vv[k[0]], vv[k[1]] - vv[k[0]]), nn[k[0]]) < 0:    # Unreal: (V2-V0) x (V1-V0) is the outside
            tri = tri[:, [0, 2, 1]]
        # Weights: blend between neighbouring bones around their joints.
        org = np.array([b[1] for b in bones])
        bi = np.zeros((nv, 4), np.uint16)
        bw = np.zeros((nv, 4), np.float32)
        for r, x in enumerate(s):
            w = np.zeros(len(bones))
            k = max(0, int(np.searchsorted(org, x, side="right")) - 1)
            w[k] = 1
            for e in (k, k + 1):
                if 0 < e < len(bones):
                    h = 0.45 * min(org[e] - org[e - 1], (org[e + 1] if e + 1 < len(bones) else 1.0) - org[e])
                    q_ = np.clip((x - org[e]) / max(h, 1e-4) * 0.5 + 0.5, 0, 1)
                    if 0 < q_ < 1:
                        q_ = q_ * q_ * (3 - 2 * q_)
                        w[:] = 0
                        w[e - 1], w[e] = 1 - q_, q_
            o = np.argsort(-w)[:4]
            for c, v in enumerate(o):
                bi[r, c], bw[r, c] = bones[v][0], w[v]
        self.p.append(vv); self.n.append(nn); self.uv.append(uv.reshape(-1, 2)); self.t.append(tri)
        self.m.append(np.full(len(tri), slot, np.uint16))
        self.bi.append(np.repeat(bi, nu + 1, 0)); self.bw.append(np.repeat(bw, nu + 1, 0))
        self.c += len(vv)

    def ball(self, c, r, bone, slot):
        c = np.array(c, float)
        ax = np.array([r, 0, 0])
        self.tube([c - ax, c - ax * 0.5, c, c + ax * 0.5, c + ax], [[r * .05, r * .05], [r * .86, r * .86], [r, r], [r * .86, r * .86], [r * .05, r * .05]], [(bone, 0)], slot, 24, 24, False)

    def write(self, path, rig, slots):
        bones = [{k: v for k, v in b.items() if k != "to"} for b in rig.b]
        # float32 positions are welded exactly by the importer, so the seam columns are exact copies.
        save(path, slots=slots, header={"bones": bones}, pos=np.concatenate(self.p), nrm=np.concatenate(self.n), uv0=np.concatenate(self.uv),
             tri=np.concatenate(self.t), mat=np.concatenate(self.m), bone_idx=np.concatenate(self.bi), bone_w=np.concatenate(self.bw))
        print(path.name, sum(len(t) for t in self.t), "triangles", len(bones), "bones")


def frac(chain):
    """Origins of a chain of points as fractions of its length."""
    p = np.array(chain, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    return d / d[-1]


def head_bones(r, neck, head, snout, eye, jaw, jaw_to):
    r.add("head", neck, head, snout)
    r.add("jaw", "head", jaw, jaw_to)
    for s, y in (("l", -1), ("r", 1)):
        e = [eye[0], eye[1] * y, eye[2]]
        r.add(f"eye_{s}", "head", e, [e[0] + 2, e[1] + 10 * y, e[2]])
        r.add(f"lid_up_{s}", "head", e, [e[0] + 2, e[1] + 10 * y, e[2]])
        r.add(f"lid_lo_{s}", "head", e, [e[0] + 2, e[1] + 10 * y, e[2]])


def quad(res):
    r = Rig()
    r.add("root", -1, [0, 0, 0], [10, 0, 0])
    pel = [0, 0, 235]
    spine = [[35, 0, 240], [95, 0, 238], [155, 0, 226], [210, 0, 208], [258, 0, 192]]
    neck = [[258, 0, 192], [288, 0, 182], [316, 0, 174], [342, 0, 168]]
    tail = [[-40, 0, 226], [-95, 0, 205], [-150, 0, 180], [-205, 0, 158], [-258, 0, 140], [-310, 0, 125], [-360, 0, 114], [-405, 0, 106]]
    r.add("pelvis", "root", pel, spine[0])
    r.chain("spine", "pelvis", spine)
    r.chain("neck", "spine_04", neck)
    head = [342, 0, 168]
    head_bones(r, "neck_03", head, [470, 0, 118], [402, 27, 164], [372, 0, 128], [462, 0, 98])
    r.add("throat", "neck_02", [330, 0, 135], [360, 0, 122])
    r.add("belly", "spine_02", [110, 0, 120], [160, 0, 118])
    r.chain("tail", "pelvis", tail)
    leg = {}
    for s, y in (("l", -1), ("r", 1)):
        hp = [[-5, 52 * y, 205], [30, 60 * y, 122], [-12, 60 * y, 46], [2, 60 * y, 14], [30, 61 * y, 6], [44, 61 * y, 5]]
        for n, p, a, b in (("thigh", "pelvis", 0, 1), ("shin", "thigh", 1, 2), ("meta", "shin", 2, 3), ("foot", "meta", 3, 4), ("toe", "foot", 4, 5)):
            r.add(f"{n}_{s}", p if p == "pelvis" else f"{p}_{s}", hp[a], hp[b])
        fp = [[205, 34 * y, 196], [238, 50 * y, 142], [212, 56 * y, 92], [222, 54 * y, 34], [230, 54 * y, 10], [252, 54 * y, 5]]
        for n, p, a, b in (("scapula", "spine_04", 0, 1), ("humerus", "scapula", 1, 2), ("forearm", "humerus", 2, 3), ("hand", "forearm", 3, 4), ("finger", "hand", 4, 5)):
            r.add(f"{n}_{s}", p if p == "spine_04" else f"{p}_{s}", fp[a], fp[b])
        leg[s] = (hp, fp)
    m = Mesh()
    nu, nv = 40 * res, 90 * res
    line = tail[::-1] + [pel] + spine + neck[1:]
    names = [f"tail_{i:02d}" for i in range(len(tail), 0, -1)]
    # tail bones point backward: the part between point i+1 and i belongs to tail i
    f = frac(line)
    bones = [(r.idx(f"tail_{7 - i:02d}"), f[i]) for i in range(7)]
    bones.append((r.idx("pelvis"), f[7]))
    bones += [(r.idx(f"spine_{i + 1:02d}"), f[9 + i]) for i in range(4)] + [(r.idx(f"neck_{i + 1:02d}"), f[13 + i]) for i in range(3)]
    rad = [[4, 4], [8, 9], [13, 15], [19, 22], [26, 30], [35, 40], [46, 52], [58, 66], [72, 78], [78, 84], [86, 92], [86, 88], [72, 74], [54, 58], [44, 48], [38, 42], [34, 38]]
    cen = [np.array(p, float) for p in line]
    for i, d in zip(range(6, 17), [-14, -22, -30, -42, -46, -40, -32, -22, -16, -10, -6]):
        cen[i] = cen[i] + [0, 0, d]
    m.tube(cen, rad, bones, 0, nu, nv * 2)
    H = r.idx("head")
    m.tube([[335, 0, 158], [372, 0, 160], [410, 0, 146], [445, 0, 128], [470, 0, 104], [474, 0, 84]], [[30, 34], [32, 34], [27, 27], [18, 21], [11, 16], [3, 5]], [(H, 0)], 0, nu, nv)
    m.tube([[368, 0, 124], [410, 0, 112], [445, 0, 100], [460, 0, 96]], [[20, 11], [16, 10], [11, 8], [5, 4]], [(r.idx("jaw"), 0)], 0, nu // 2, nv // 2)
    m.tube([[372, 0, 165], [335, 0, 205], [312, 0, 245], [303, 0, 272]], [[30, 12], [62, 7], [66, 6], [34, 4]], [(H, 0)], 0, nu, nv // 2)
    for s, y in (("l", -1), ("r", 1)):
        m.tube([[392, 18 * y, 178], [420, 24 * y, 205], [462, 30 * y, 222], [510, 28 * y, 226]], [[8, 8], [7, 7], [4.5, 4.5], [1, 1]], [(H, 0)], 1, 20, nv // 2)
        m.ball([402, 26 * y, 164], 4.2, r.idx(f"eye_{s}"), 2)
        hp, fp = leg[s]
        c = [np.array(p, float) for p in ([hp[0][0], 48 * y, 235], hp[0], hp[1], hp[2], hp[3])] + [np.array([hp[3][0] + 4, hp[3][1], 0.4])]
        f = frac(c)
        m.tube(c, [[28, 48], [36, 58], [27, 36], [18, 20], [21, 24], [22, 27]], [(r.idx(f"thigh_{s}"), 0), (r.idx(f"shin_{s}"), f[2]), (r.idx(f"meta_{s}"), f[3]), (r.idx(f"foot_{s}"), f[4])], 0, nu, nv)
        for k, dy in enumerate((-13, 0, 13)):
            m.tube([[hp[3][0] + 14, hp[3][1] + dy, 9], [hp[4][0], hp[4][1] + dy * 1.2, 7], [hp[4][0] + 12, hp[4][1] + dy * 1.3, 4]], [[8, 8], [7, 7], [3, 4]], [(r.idx(f"foot_{s}"), 0), (r.idx(f"toe_{s}"), .45)], 1 if k > 5 else 0, 20, 24)
        c = [np.array(p, float) for p in (fp[0], fp[1], fp[2], fp[3], fp[4])] + [np.array([fp[4][0] + 2, fp[4][1], 0.4])]
        f = frac(c)
        m.tube(c, [[18, 34], [24, 36], [19, 25], [14, 15], [17, 19], [18, 21]], [(r.idx(f"scapula_{s}"), 0), (r.idx(f"humerus_{s}"), f[1]), (r.idx(f"forearm_{s}"), f[2]), (r.idx(f"hand_{s}"), f[3]), (r.idx(f"finger_{s}"), f[4])], 0, nu, nv)
        for dy in (-10, 0, 10):
            m.tube([[fp[4][0] + 8, fp[4][1] + dy, 9], [fp[4][0] + 20, fp[4][1] + dy * 1.2, 6], [fp[4][0] + 27, fp[4][1] + dy * 1.2, 4]], [[6.5, 7], [6, 6], [2.5, 3]], [(r.idx(f"finger_{s}"), 0)], 0, 20, 20)
    return m, r


def biped(res):
    r = Rig()
    r.add("root", -1, [0, 0, 0], [10, 0, 0])
    pel = [0, 0, 330]
    spine = [[45, 0, 335], [105, 0, 338], [165, 0, 336], [220, 0, 335], [268, 0, 345]]
    neck = [[268, 0, 345], [300, 0, 366], [330, 0, 388], [358, 0, 402], [385, 0, 408]]
    tail = [[-50, 0, 330], [-120, 0, 325], [-190, 0, 320], [-260, 0, 316], [-330, 0, 313], [-400, 0, 311], [-470, 0, 311], [-540, 0, 312], [-600, 0, 314], [-655, 0, 317]]
    r.add("pelvis", "root", pel, spine[0])
    r.chain("spine", "pelvis", spine)
    r.chain("neck", "spine_04", neck)
    head_bones(r, "neck_04", [385, 0, 408], [505, 0, 378], [440, 22, 412], [398, 0, 380], [495, 0, 352])
    r.add("throat", "neck_03", [375, 0, 368], [400, 0, 360])
    r.add("belly", "spine_02", [100, 0, 262], [160, 0, 262])
    r.chain("tail", "pelvis", tail)
    leg = {}
    for s, y in (("l", -1), ("r", 1)):
        hp = [[8, 42 * y, 318], [84, 50 * y, 212], [-8, 50 * y, 108], [26, 50 * y, 20], [72, 50 * y, 9], [100, 50 * y, 7]]
        for n, p, a, b in (("thigh", "pelvis", 0, 1), ("shin", "thigh", 1, 2), ("meta", "shin", 2, 3), ("foot", "meta", 3, 4), ("toe", "foot", 4, 5)):
            r.add(f"{n}_{s}", p if p == "pelvis" else f"{p}_{s}", hp[a], hp[b])
        fp = [[205, 26 * y, 310], [240, 34 * y, 272], [226, 38 * y, 238], [250, 36 * y, 218], [264, 34 * y, 212], [276, 34 * y, 208]]
        for n, p, a, b in (("scapula", "spine_04", 0, 1), ("humerus", "scapula", 1, 2), ("forearm", "humerus", 2, 3), ("hand", "forearm", 3, 4), ("finger", "hand", 4, 5)):
            r.add(f"{n}_{s}", p if p == "spine_04" else f"{p}_{s}", fp[a], fp[b])
        leg[s] = (hp, fp)
    m = Mesh()
    nu, nv = 40 * res, 90 * res
    line = tail[::-1] + [pel] + spine + neck[1:]
    f = frac(line)
    nt = len(tail)
    bones = [(r.idx(f"tail_{nt - 1 - i:02d}"), f[i]) for i in range(nt - 1)] + [(r.idx("pelvis"), f[nt - 1])]
    bones += [(r.idx(f"spine_{i + 1:02d}"), f[nt + 1 + i]) for i in range(4)] + [(r.idx(f"neck_{i + 1:02d}"), f[nt + 5 + i]) for i in range(4)]
    rad = [[2, 2], [6, 7], [10, 12], [14, 17], [18, 23], [23, 29], [28, 36], [34, 45], [41, 54], [48, 62], [54, 72], [58, 76], [62, 80], [62, 78], [54, 68], [44, 56], [36, 48], [32, 42], [28, 36], [24, 32]]
    cen = [np.array(p, float) for p in line]
    for i, d in zip(range(8, 20), [-6, -10, -16, -24, -32, -34, -28, -22, -16, -10, -6, 0]):
        cen[i] = cen[i] + [0, 0, d]
    m.tube(cen, rad, bones, 0, nu, nv * 2)
    H = r.idx("head")
    m.tube([[372, 0, 405], [405, 0, 412], [445, 0, 404], [485, 0, 392], [508, 0, 380]], [[24, 28], [28, 28], [22, 21], [15, 16], [6, 8]], [(H, 0)], 0, nu, nv)
    m.tube([[392, 0, 378], [430, 0, 376], [470, 0, 366], [500, 0, 360]], [[20, 13], [18, 11], [13, 9], [6, 5]], [(r.idx("jaw"), 0)], 0, nu // 2, nv // 2)
    for s, y in (("l", -1), ("r", 1)):
        m.ball([440, 20 * y, 414], 3.6, r.idx(f"eye_{s}"), 2)
        hp, fp = leg[s]
        c = [np.array([hp[0][0], 36 * y, 345]), *[np.array(hp[i], float) for i in (0, 1, 2, 3)]]
        f = frac(c)
        m.tube(c, [[20, 46], [30, 62], [22, 34], [12, 15], [14, 14]], [(r.idx(f"thigh_{s}"), 0), (r.idx(f"shin_{s}"), f[2]), (r.idx(f"meta_{s}"), f[3])], 0, nu, nv)
        for a in (-0.45, 0, 0.45):
            d = np.array([np.cos(a), np.sin(a), 0])
            b = np.array(hp[3], float)
            m.tube([b - d * 14, b + d * 22 + [0, 0, -8], b + d * 52 + [0, 0, -10], b + d * 78 + [0, 0, -15]], [[10, 12], [10, 11], [9, 9.5], [2, 3]], [(r.idx(f"foot_{s}"), 0), (r.idx(f"toe_{s}"), .62)], 0, 24, 40)
        c = [np.array(p, float) for p in fp]
        f = frac(c)
        m.tube(c, [[8, 14], [9, 12], [6, 7], [4, 5], [3.5, 4], [1, 1]], [(r.idx(f"{n}_{s}"), f[i]) for i, n in enumerate(("scapula", "humerus", "forearm", "hand", "finger"))], 0, 24, 48)
    return m, r


if __name__ == "__main__":
    ents = []
    for name, fn, mass in (("Quad", quad, 7500), ("Biped", biped, 7500)):
        for lod, res in enumerate((3, 1)):
            m, r = fn(res)
            m.write(OUT / f"{name.lower()}_lod{lod}.dmesh", r, ["skin", "horn", "eye"])
        ents.append({"type": "skeletal", "src": f"Assets/build/dinos/synth/{name.lower()}_lod0.dmesh", "lods": [f"Assets/build/dinos/synth/{name.lower()}_lod1.dmesh"],
                     "path": f"/Game/Dev/body/SK_{name}", "mass": mass, "materials": {"*": "/Game/Dev/body/M_DinoTest"}})
    ents.insert(0, {"type": "material", "path": "/Game/Dev/body/M_DinoTest", "model": "MSM_DefaultLit", "usage": ["SkeletalMesh", "Nanite"],
                    "nodes": {"uv": {"class": "TextureCoordinate"}, "c": {"vector": "Color", "default": [0.2, 0.15, 0.1]},
                              "k": {"custom": "float2 q = frac(UV * 4); float g = step(0.04, q.x) * step(0.04, q.y); return C * lerp(0.35, 1.0, g);", "in": {"UV": "uv", "C": "c"}},
                              "r": {"scalar": "Rough", "default": 0.6}},
                    "pins": {"BaseColor": "k", "Roughness": "r"}})
    (ROOT / "Assets/dinos/common/synth_import.json").write_text(json.dumps({"assets": ents}, indent=1))
