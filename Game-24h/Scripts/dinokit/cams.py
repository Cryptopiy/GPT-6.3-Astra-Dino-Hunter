"""Orthographic picture cameras: those of the views agent (views.json) and our own painted ones (Work/dinos/<species>/paint/<name>.json).
A camera gives for body space points: pixel position, visibility, angle; and samples its maps (albedo, normal, height, mask).
`mirror`: the picture also serves the other side of the animal (points and normals are reflected at y = 0)."""
import os, json
import numpy as np, cv2, torch
import raster as R, mesh as _M
DEV = R.DEV
cv2.setNumThreads(4); RELIEF = 1.1


def t(a): return torch.as_tensor(np.asarray(a), dtype=torch.float32, device=DEV)


@_M.patient
def learned_slopes(im, m, ppm, want=620):
    """relief slopes (nx/nz, ny/nz) from the colour picture with the network of the views agent (trained on Astra pairs); None when it is not there"""
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Source_Assets", "dinos", "_net", "skin_normal.pt")
    if not os.path.exists(f): return None
    import views_net; k = float(np.clip(want / ppm, .5, 3)); H, W = im.shape[:2]; s = (int(W * k), int(H * k)); a = cv2.resize(im, s, interpolation=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA); r = views_net.infer(a, cv2.resize(m, s)); return cv2.resize(r, (W, H), interpolation=cv2.INTER_AREA if k > 1 else cv2.INTER_LINEAR)


class Cam:
    def __init__(self, name, spec, folder, prio=1.0, mirror=False, power=None):
        self.name, self.dir, self.prio, self.mirror = name, folder, prio, mirror
        self.W, self.H = spec["size"]; self.ppm = float(spec["px_per_m"]); self.o = t(spec["origin_px"]) + .5
        self.u, self.v, self.d = t(spec["axis_u"]), t(spec["axis_v"]), t(spec["view_dir"]); self.files = spec["files"]; self.spec = spec
        # A silhouette canvas may be several times larger than its source
        # photograph. Project the whole-animal views at up to double native
        # resolution. Preserve the full resolution of every close-up plate.
        self.raw_plate = "raw" in self.files and not set(self.files).intersection(("color","albedo","normal"))
        if self.raw_plate and max(self.W,self.H)>3320:
            s = 3320./max(self.W,self.H)
            self.W,self.H = round(s*self.W),round(s*self.H)
            self.ppm *= s
            self.o *= s
        self.z = None; self.pseudo = None; self.feet = None; self.hide = []; self.box = spec.get("use_box")

    def path(self, k): return os.path.join(self.dir, self.files[k]) if k in self.files else None

    def px(self, P, s=1.0): return torch.stack([(P @ self.u * self.ppm + self.o[0]) * s, (P @ self.v * self.ppm + self.o[1]) * s, P @ self.d], 1)

    def depth(self, P, T, max_ppm=330):
        """z buffer of the mesh; P torch"""
        for n_, o_ in self.spec.get("clip", []): T = T[((P @ t(n_)) < o_)[T].all(1)]                # parts cut away for this picture
        s = min(1.0, max_ppm / self.ppm); self.zs = s; w, h = int(self.W * s), int(self.H * s)
        tid, _, z = R.raster(self.px(P, s), T, w, h, need_bary=False)
        self.z = z; self.hit = tid >= 0
        # distance to depth jumps and to the outline (pixels of the picture): details close to them are not trusted
        zz = torch.where(self.hit, z, torch.full_like(z, 99.0)); lo = -torch.nn.functional.max_pool2d(-zz[None, None], 3, 1, 1)[0, 0]; hi = torch.nn.functional.max_pool2d(zz[None, None], 3, 1, 1)[0, 0]
        jump = ((hi - lo) > .10).cpu().numpy(); self.edge = t(cv2.distanceTransform((~jump).astype(np.uint8), cv2.DIST_L2, 5) / (s * self.ppm))       # metres

    def view(self, P, N, tol=.03):
        """x, y (pixels), cos (0 when hidden or outside), edge distance in metres"""
        q = self.px(P); c = -(N @ self.d); s = self.zs; x, y = q[:, 0], q[:, 1]
        z = R.sample(torch.where(self.hit, self.z, torch.full_like(self.z, 99.0))[..., None], x * s, y * s, "nearest")[:, 0]
        e = R.sample(self.edge[..., None], x * s, y * s)[:, 0]
        if self.box is not None: b = t(self.box); inb = ((P >= b[0]) & (P <= b[1])).all(1); c = torch.where(inb, c, torch.zeros_like(c))
        for n_, o_ in self.spec.get("clip", []): c = torch.where(P @ t(n_) < o_ - .02, c, torch.zeros_like(c))
        for ce, r0, r1 in self.hide: d = (torch.stack([P[:, 0], P[:, 1].abs(), P[:, 2]], 1) - t(ce)).norm(dim=1); c = c * (.001 + .999 * ((d - r0) / (r1 - r0)).clamp(0, 1))
        if self.feet: c = c * (.04 + .96 * ((P[:, 2] - self.feet[0]) / (self.feet[1] - self.feet[0])).clamp(0, 1))
        ok = (x > 2) & (y > 2) & (x < self.W - 2) & (y < self.H - 2) & (q[:, 2] < z + tol + .03 * (1 - c.clamp(0, 1)))
        if self.spec.get("close"): e = torch.minimum(e, torch.minimum(torch.minimum(x, self.W - x), torch.minimum(y, self.H - y)).clamp(min=0) / self.ppm * .30)          # close-ups fade out towards their frame
        # a point beside the picture outline (z = 99) is allowed only very near to it
        return x, y, torch.where(ok, c.clamp(min=0), torch.zeros_like(c)), e

    @_M.patient
    def make_pseudo(self, P, T, N):
        """no normal map yet: relief guessed from the picture (dark = deep, several scales) on top of the normals of the mesh"""
        k = next((k for k in ("color", "raw", "albedo") if self.path(k)), None)
        if k is None: return
        im = cv2.imread(self.path(k)); im = cv2.resize(im, (self.W, self.H), interpolation=cv2.INTER_CUBIC) if im.shape[1] != self.W else im
        m = cv2.imread(self.path("mask"), 0); m = (cv2.resize(m, (self.W, self.H)) > 200).astype(np.float32); sl = learned_slopes(im, m, self.ppm, min(620., self.ppm) if self.raw_plate else 620.)
        if sl is None:
            l = np.log(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255 + .03) * 2.0; g = lambda a, s: cv2.GaussianBlur(a, (0, 0), s); nb = lambda s: g(l * m, s) / np.maximum(g(m, s), 1e-3); sg = [q for q in (.0012, .003, .0075, .018, .045) if q * self.ppm > .6]; L = [nb(q * self.ppm) for q in sg]; h = np.zeros_like(l)
            for i in range(len(sg) - 1): h += np.tanh((L[i] - L[i + 1]) * 1.2) / 1.2 * RELIEF * np.sqrt(sg[i] * sg[i + 1])
            h *= m; gy, gx = np.gradient(h * self.ppm)
        else: gx, gy = -sl[..., 0] * m, sl[..., 1] * m
        q = self.px(P); tid, ba, _ = R.raster(q, T, self.W, self.H); n = R.interp(N, T, tid, ba); n = torch.stack([n @ self.u / self.u.norm(), -(n @ self.v) / self.v.norm(), -(n @ self.d)], 2); n[tid < 0] = t([0, 0, 1.0])
        d = torch.stack([t(-gx), t(gy), torch.ones_like(n[..., 0])], 2); d = d / d.norm(dim=2, keepdim=True); a = n + t([0, 0, 1.0]); b = d * t([-1, -1, 1.0]); r = a * (a * b).sum(2, keepdim=True) / a[..., 2:3].clamp(min=1e-3) - b
        self.pseudo = (r / r.norm(dim=2, keepdim=True).clamp(min=1e-6)).half().cpu(); self.files = dict(self.files); self.files["normal"] = "(pseudo)"

    @_M.patient
    def load(self, kind, blur_m=0.0, scale=1.0):
        """map as torch (h,w,c) float; normals in camera space unit vectors; colour linear 0..1; height metres"""
        if kind == "normal" and self.pseudo is not None:
            a = self.pseudo.float().numpy(); return t(cv2.GaussianBlur(a, (0, 0), blur_m * self.ppm) if blur_m else a)
        p = self.path(kind); im = cv2.imread(p, cv2.IMREAD_UNCHANGED)
        if im is None: raise FileNotFoundError(f"{self.name} {kind} {p}")
        if im.shape[1] != self.W: im = cv2.resize(im, (self.W, self.H), interpolation=cv2.INTER_CUBIC)
        if kind == "height":
            a = (im.astype(np.float32) / 65535 - .5) * self.spec.get("height_range_m", .06); a = a[..., None] if a.ndim == 2 else a[..., :1]
        elif kind == "mask": a = (im if im.ndim == 2 else im[..., 0]).astype(np.float32)[..., None] / 255
        else:
            m = 65535. if im.dtype == np.uint16 else 255.; a = im[..., 2::-1].astype(np.float32) / m
            if kind == "normal": a = a * 2 - 1; a /= np.maximum(np.linalg.norm(a, axis=2, keepdims=True), 1e-6)
            else: a = a ** 2.2
        if blur_m: 
            a = cv2.GaussianBlur(a, (0, 0), blur_m * self.ppm); a = a[..., None] if a.ndim == 2 else a
        return t(a)

    def to_body(self, n): return n[:, :1] * self.u / self.u.norm() - n[:, 1:2] * self.v / self.v.norm() - n[:, 2:3] * self.d


def load_cams(root, folder, table):
    """table: list of (name, source, prio, mirror[, options]); source 'views' or 'paint'; options: box ((x0,y0,z0),(x1,y1,z1)) = use only there, sv = scale of the picture's vertical axis, su"""
    r = []; vd = os.path.join(root, "Source_Assets", "dinos", folder, "views"); J = json.load(open(os.path.join(vd, "views.json")))["views"]; pd = os.path.join(root, "Work", "dinos", folder, "paint")
    for name, src, prio, mir, *op in table:
        op = op[0] if op else {}
        if src == "views":
            if name not in J: print("no view", name); continue
            s = dict(J[name]); r.append(Cam(name, s, vd, prio, mir)); c = r[-1]
            if "su" in op: c.u = c.u * op["su"]
            if "sv" in op: c.v = c.v * op["sv"]
        else:
            f = os.path.join(pd, name + ".json")
            if not os.path.exists(f): print("no painted view", name); continue
            if not json.load(open(f))["files"].get("color"): print("painted view without picture", name); continue
            r.append(Cam(name, json.load(open(f)), pd, prio, mir)); c = r[-1]
        c.box = op.get("box"); c.feet = op.get("feet"); c.hide = op.get("hide", []); c.key = src + ":" + name
    return r


MIR = t([1, -1, 1])


def each_side(cam, P, N):
    """yields (index or None, points, normals, flip) for the direct and, if the camera is mirrored, the reflected side"""
    if not cam.mirror: yield P, N, None
    else:
        yield P, N, P[:, 1] >= -1e9
        yield P * MIR, N * MIR, "mirror"
