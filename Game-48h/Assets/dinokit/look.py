"""Quick orthographic pictures of a mesh on the CPU rasteriser, in the frames of the reference sheets, with outline overlay."""
import cv2
import numpy as np

from . import mesh as M
from . import native

DIRS = {  # name: (right, up, toward camera) in the dinokit frame
    "side": ((-1, 0, 0), (0, 0, 1), (0, 1, 0)), "right": ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
    "front": ((0, 1, 0), (0, 0, 1), (1, 0, 0)), "back": ((0, -1, 0), (0, 0, 1), (-1, 0, 0)),
    "top": ((-1, 0, 0), (0, -1, 0), (0, 0, 1)), "bottom": ((-1, 0, 0), (0, 1, 0), (0, 0, -1))}


def camera(name):
    if isinstance(name, str):
        return np.array(DIRS[name], float)
    yaw, pitch = np.radians(name)           # yaw 0 = front, +90 = left side
    b = np.array([np.cos(yaw) * np.cos(pitch), np.sin(yaw) * np.cos(pitch), np.sin(pitch)])
    r = np.cross([0, 0, 1], b)
    r /= np.linalg.norm(r)
    return np.array([r, np.cross(b, r), b])


def project(v, cam, scale, origin):
    """scale: metres per pixel; origin: pixel of the world origin"""
    q = v @ cam.T
    return np.c_[q[:, 0] / scale + origin[0], -q[:, 1] / scale + origin[1], -q[:, 2]]


def fit(v, cam, w, h, margin=0.05):
    q = v @ cam.T
    lo, hi = q.min(0), q.max(0)
    s = max((hi[0] - lo[0]) / (w * (1 - 2 * margin)), (hi[1] - lo[1]) / (h * (1 - 2 * margin)))
    return s, (w / 2 - (lo[0] + hi[0]) / 2 / s, h / 2 + (lo[1] + hi[1]) / 2 / s)


def shade(v, t, cam, w, h, scale=None, origin=None, color=None, normals=None, ss=2, bg=0.52, tri_color=None):
    """grey sky-dome light; color: per vertex (N,3) 0..1 sRGB or None. Returns float image and mask"""
    cam = camera(cam) if not isinstance(cam, np.ndarray) else cam
    if scale is None:
        scale, origin = fit(v, cam, w, h)
    n = M.vertex_normals(v, t) if normals is None else normals
    pv = project(v, cam, scale / ss, (origin[0] * ss, origin[1] * ss))
    tri, b, z = native.raster(pv, t, w * ss, h * ss)
    m = tri >= 0
    f = t[tri[m]]
    bb = b[m]
    N = (n[f] * bb[..., None]).sum(1)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
    key = cam.T @ np.array([-0.45, 0.65, 0.61])
    L = 0.50 + 0.22 * N[:, 2] + 0.34 * np.clip(N @ key, 0, 1) - 0.12 * (1 - np.clip(N @ cam[2], 0, 1)) ** 2
    alb = np.full((len(f), 3), 0.62) if color is None else (np.asarray(color)[f] * bb[..., None]).sum(1)
    out = np.full((h * ss, w * ss, 3), bg)
    out[m] = alb * (L * (1.35 if color is not None else 1))[:, None]
    out = cv2.resize(np.clip(out, 0, 1).astype(np.float32), (w, h), interpolation=cv2.INTER_AREA)
    mk = cv2.resize(m.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA) > 0.5
    return out, mk


def overlay(ref, ref_mask, img, mk):
    """model picture with the outline of the reference (red) and of the model (cyan); IoU"""
    o = (img * 0.75 + ref * 0.25).copy()
    k = np.ones((3, 3), np.uint8)
    for m, c in ((ref_mask, (1, 0.05, 0.05)), (mk, (0, 1, 1))):
        e = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_GRADIENT, k) > 0
        o[e] = c
    return o, (ref_mask & mk).sum() / (ref_mask | mk).sum()


def save(path, img):
    cv2.imwrite(str(path), (np.clip(img, 0, 1)[..., ::-1] * 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 90])


class Animal:
    """textured pictures of a finished .dmesh"""

    def __init__(self, out, species, tag="", lod=0, variant_tex=None, half=True, pose=None):
        import sys
        from .export import ROOT
        sys.path.insert(0, str(ROOT / "Tools"))
        import dmesh
        h, a = dmesh.load(out / f"SK_{species}{tag}_LOD{lod}.dmesh")
        self.v = (a["pos"] / 100 * np.array([1, -1, 1])).astype(np.float32)
        self.n = (a["nrm"] * np.array([1, -1, 1])).astype(np.float32)
        self.t, self.mat, self.uv = a["tri"].astype(np.int32), a["mat"], a["uv0"]
        self.idx, self.w = a["bone_idx"], a["bone_w"]
        self.tex = {}
        vt = tag if variant_tex is None else variant_tex
        for i, s in enumerate(("Head", "Body", "Mouth")):
            q = []
            for k in "DNM":
                p = out / f"T_{species}{vt}_{s}_{k}.png"
                im = cv2.imread(str(p), cv2.IMREAD_UNCHANGED if k == "D" else cv2.IMREAD_COLOR)
                if half and im is not None and len(im) > 4096:
                    im = cv2.resize(im, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
                q.append(im)
            self.tex[i] = q
        self.masked = None
        if np.any(self.mat == 4):
            self.flow = a["uv1"]
            self.under = a["uv2"] if "uv2" in a else None
            self.prepare_mask(ROOT,species.lower())
        self.rest = (self.v, self.n)

    def prepare_mask(self,root,sp):
        folder = root/"References"/"dinos"/sp
        strands = root/"Assets"/"build"/"dinos"/sp/f"T_{sp.capitalize()}_Tufts.png"
        self.soft = {}
        if strands.exists():                # down: strand map, the colour comes from the hide below (uv2)
            self.vanes = cv2.imread(str(strands),cv2.IMREAD_UNCHANGED)
            self.vane_uv = self.uv
            self.masked = (self.vane_uv,self.mat,self.vanes[...,3])
            return
        def read(name):
            return cv2.imread(str(folder/(sp+"_"+name+".png")),cv2.IMREAD_UNCHANGED)
        self.vanes = read("vanes")
        self.vane_uv = self.uv.copy()
        if np.any(self.mat==5):
            cards = read("coverts")
            assert self.vanes.shape==cards.shape
            self.vanes = np.vstack([self.vanes,cards])
            second = np.unique(self.t[self.mat==5])
            self.vane_uv[second,1] += 1.
            self.vane_uv[:,1] *= .5
        self.masked = (self.vane_uv,self.mat,self.vanes[...,3])

    def pose(self, G):
        from . import rig
        self.v = rig.skin(self.rest[0], self.idx, self.w, G)
        G0 = G.copy()
        G0[:, :, 3] = 0
        n = rig.skin(self.rest[1], self.idx, self.w, G0)
        self.n = n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-9)

    def shot(self, cam, w, h, scale=None, origin=None, center=None, width=None, ss=1.5, light="sheet", bg=0.52):
        cam = camera(cam) if not isinstance(cam, np.ndarray) else cam
        if center is not None:
            scale = width / w
            c = cam @ np.array(center, float)
            origin = (w / 2 - c[0] / scale, h / 2 + c[1] / scale)
        elif scale is None:
            scale, origin = fit(self.v, cam, w, h)
        W, H = int(w * ss), int(h * ss)
        pv = project(self.v, cam, scale / ss, (origin[0] * ss, origin[1] * ss))
        tri, b, z = native.raster(pv, self.t, W, H, masked=self.masked)
        m = tri >= 0
        k = tri[m]
        f, b = self.t[k], b[m][..., None]
        N = (self.n[f] * b).sum(1)
        N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
        uv = (self.uv[f] * b).sum(1)
        e1, e2 = self.v[f[:, 1]] - self.v[f[:, 0]], self.v[f[:, 2]] - self.v[f[:, 0]]
        d1, d2 = self.uv[f[:, 1]] - self.uv[f[:, 0]], self.uv[f[:, 2]] - self.uv[f[:, 0]]
        det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
        det = np.where(np.abs(det) < 1e-14, 1e-14, det)[:, None]
        T = (e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det
        B = (e2 * d1[:, :1] - e1 * d2[:, :1]) / det
        T -= N * (T * N).sum(1, keepdims=True)
        T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-9
        B -= N * (B * N).sum(1, keepdims=True) + T * (B * T).sum(1, keepdims=True)
        B /= np.linalg.norm(B, axis=1, keepdims=True) + 1e-9
        col, rough, occ = np.zeros((len(k), 3)), np.full(len(k), 0.3), np.ones(len(k))
        mt = self.mat[k]
        from .bake import sample
        for i, (D, Nm, Mm) in self.tex.items():
            g = np.where(mt == i)[0]
            if not len(g) or D is None:
                continue
            q = uv[g] * [D.shape[1], D.shape[0]]
            col[g] = sample(D, q)[:, 2::-1].astype(float) / 255
            nm = sample(Nm, uv[g] * [Nm.shape[1], Nm.shape[0]])[:, ::-1].astype(float) / 127.5 - 1.0039
            x = T[g] * nm[:, :1] + B[g] * nm[:, 1:2] + N[g] * nm[:, 2:]
            N[g] = x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-9)
            mm = sample(Mm, uv[g] * [Mm.shape[1], Mm.shape[0]]).astype(float) / 255
            rough[g], occ[g] = mm[:, 1], mm[:, 2]           # BGR: cavity, roughness, occlusion
        g = np.where(mt == 3)[0]
        r = np.hypot(uv[g, 0] - 0.5, uv[g, 1] - 0.5)
        col[g] = np.where((r < 0.095)[:, None], 0.02, np.where((r < 0.255)[:, None], [0.42, 0.20, 0.06], [0.10, 0.07, 0.05]))
        if self.masked is not None and np.any(mt>=4):
            g = np.where(mt >= 4)[0]
            xy = (self.vane_uv[f[g]] * b[g]).sum(1) * [self.vanes.shape[1], self.vanes.shape[0]]
            flow = (self.flow[f[g]] * b[g]).sum(1)
            col[g] = sample(self.vanes,xy)[:,2::-1].astype(float) / 255
            if self.under is not None:
                strand = col[g].copy()
                at = (self.under[f[g]] * b[g]).sum(1)
                for slot,i in ((4,1),(5,0)):
                    own = mt[g] == slot
                    D = self.tex[i][0]
                    if own.any():
                        if i not in self.soft:
                            small = lambda q: cv2.resize(D,None,fx=1/q,fy=1/q,interpolation=cv2.INTER_AREA).astype(np.float32)/255
                            self.soft[i] = small(4),small(64)
                        near,wide = (sample(L,at[own]*[L.shape[1],L.shape[0]])[:,2::-1].astype(float) for L in self.soft[i])
                        # the locks keep the contrast that the blur takes away (Pattern in DinoDown.ush)
                        col[g[own]] = np.clip(near*((near.mean(1)+.01)/(wide.mean(1)+.01))[:,None]**.75,0,1)
                tone = (2*strand[:,0])**1.5*(.80+.40*strand[:,2])*flow[:,1]*(.74+.40*flow[:,0]**.8)
                col[g] = np.clip(col[g]*tone[:,None]**(1/2.2)**1,0,1)
            else:
                col[g] *= np.sqrt(flow[:,1:] * (.58+.42*flow[:,:1]))
            rough[g] = .66
            N[g] *= np.where(N[g] @ cam[2] > 0.,1.,-1.)[:,None]
        lin = col ** 2.2
        V = cam[2]
        if light == "sheet":
            E = 0.80 + 0.30 * N[:, 2] + 0.22 * (N @ V)
            L = None
        else:
            L = cam.T @ (np.array(light, float) / np.linalg.norm(light))
            E = 0.42 + 0.25 * N[:, 2] + 1.25 * np.clip(N @ L, 0, 1)
        out = lin * (E * (0.35 + 0.65 * occ))[:, None]
        Hh = V + (L if L is not None else np.array([0, 0, 1.0]))
        Hh = Hh / np.linalg.norm(Hh)
        a2 = np.clip(rough, 0.1, 1) ** 4
        nh = np.clip(N @ Hh, 0, 1)
        spec = 0.04 * a2 / (3.14 * (nh * nh * (a2 - 1) + 1) ** 2) * 0.8 * (0.5 if L is None else 1.6) * occ
        out += np.minimum(spec, 2)[:, None]
        im = np.full((H, W, 3), bg ** 2.2)
        im[m] = out
        im = cv2.resize(im.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA)
        return np.clip(im, 0, 1) ** (1 / 2.2), cv2.resize(m.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA) > 0.5
