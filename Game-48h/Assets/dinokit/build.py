"""Stages of an animal: python Assets/dinokit/build.py <species> mesh uv [bake final] [--variant adult] [--res 0.007]
Work files: Assets/build/dinos/<species>/work/<variant>/."""
import argparse
import importlib
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "Assets"))
import numpy as np

from dinokit import mesh as M
from dinokit import native, sdf, uv


class Job:
    def __init__(self, species, variant="adult"):
        self.species, self.variant = species, variant
        self.sculpt = importlib.import_module(f"dinos.{species}.sculpt")
        self.parts = importlib.import_module(f"dinos.{species}.parts")
        self.out = ROOT / "Assets" / "build" / "dinos" / species
        self.work = self.out / "work" / variant
        self.work.mkdir(parents=True, exist_ok=True)
        self._tr = None
        self.adult = self.out / "work" / "adult"        # variants use the meshes, UV and weights of the adult
        self.var = None
        self.tag = ""
        if variant != "adult":
            self.var = importlib.import_module(f"dinos.{species}.variants").VARIANTS[variant]
            self.tag = self.var["tag"]
            # The normalised bind pose can have a different topology at
            # different ages, e.g. before the crest has grown in.
            if self.var.get("sculpt"):
                self.adult = self.work

    def shape(self, v, skin=True):
        """adult points -> points of the variant"""
        if not self.var:
            return np.asarray(v, np.float32)
        return self.var["f"](v, self.parts.horn_masks(self.tr, v) if skin else None, self.tr if skin else None).astype(np.float32)

    @property
    def tr(self):
        if self._tr is None:
            factory = self.var.get("sculpt") if self.var else None
            self._tr = (factory or self.sculpt.build)()
        return self._tr


def stage_mesh(j, res=0.0075, coarse=1.0):
    t0 = time.time()
    cache = j.work / "sample.npz"
    deps = [Path(j.sculpt.__file__), Path(sdf.__file__), ROOT / "Assets/dinos/common/form.py"]
    deps += [p for p in [Path(j.sculpt.__file__).with_name("shields.py")] if p.exists()]
    if cache.exists() and all(cache.stat().st_mtime > p.stat().st_mtime for p in deps):
        with np.load(cache) as data:
            if float(data["res"]) == res:
                v,t = data["v"],data["t"]
            else:
                v = None
    else:
        v = None
    if v is None:
        v, t = sdf.mesh(j.tr, *j.sculpt.BOX, res)
        v, t = M.fill_holes(*M.largest(v, t))
        np.savez(cache,v=v,t=t,res=res)
    v, t = M.unpinch(v, t)
    dense = M.check(v, t)
    print("dense", dense, f"{time.time() - t0:.0f} s", flush=True)
    s = j.parts.sizing(j.tr, v, coarse)
    bv, bt = native.remesh(v, t, s, v, t, s, iters=9)
    print("remesh", M.check(bv,bt), flush=True)
    bv = sdf.project(j.tr, bv, 3)
    bv, bt = M.unpinch(bv, bt)
    c = M.check(bv, bt)
    print("base", c, f"{time.time() - t0:.0f} s", flush=True)
    e = np.linalg.norm(bv[bt[:, 0]] - bv[bt[:, 1]], axis=1)
    print(f"edges {e.min() * 100:.2f} .. {np.median(e) * 100:.2f} .. {e.max() * 100:.2f} cm")
    if c["area"] > dense["area"] * 1.10 or c["area"] < dense["area"] * .90 or not np.isfinite(bv).all():
        raise ValueError("Surface changed too much during remeshing. Inspect the dense sculpture.")
    np.savez(j.work / "base.npz", v=bv, t=bt)


def stage_uv(j):
    d = np.load(j.work / "base.npz")
    v, t = d["v"], d["t"]
    n = M.vertex_normals(v, t)
    lab, T = j.parts.charts(j.tr, v, t)
    lab = uv.smooth_labels(v, t, lab, 6)
    ch, info = uv.components_of(t, lab, len(v))
    # crumbs join the neighbour with the longest common border
    for _ in range(3):
        big = {}
        for k, (l, m) in enumerate(info):
            big[l] = max(big.get(l, 0), m)
        small = np.array([m < 0.25 * big[l] or m < 12 for l, m in info])
        if not small.any():
            break
        e = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1).astype(np.int64)
        f = np.tile(np.arange(len(t)), 3)
        o = np.lexsort((e[:, 1], e[:, 0]))
        e, f = e[o], f[o]
        s = (e[1:] == e[:-1]).all(1)
        a, b = f[:-1][s], f[1:][s]
        for k in np.where(small)[0]:
            nb = np.r_[lab[b[(ch[a] == k) & (ch[b] != k)]], lab[a[(ch[b] == k) & (ch[a] != k)]]]
            if len(nb):
                lab[ch == k] = np.bincount(nb).argmax()
        ch, info = uv.components_of(t, lab, len(v))
    paths, sets, scale = [], np.zeros(len(t), int), {}
    for k, (l, m) in enumerate(info):
        q = T[l]
        f = ch == k
        sets[f] = q["set"]
        scale[k] = q["scale"]
        if q["kind"]:
            p = uv.cut(v, n, t[f], q["kind"], q["cost"], q["apex"])
            paths.append(p)
            print(f"  {q['name']}: {m} triangles, loops {[len(x) for x in uv.loops(t[f])][:6]}, cut {len(p)}")
    w = uv.unwrap(j.work, v, t, ch, sets, paths)
    np.savez(j.work / "charts.npz", w=w, ch=ch, sets=sets, scale=np.array([scale[k] for k in range(len(info))]), lab=lab, names=np.array([T[l]["name"] for l, _ in info]))
    stage_pack(j)


def stage_pack(j):
    b, c = np.load(j.work / "base.npz"), np.load(j.work / "charts.npz")
    v, t, w, ch, sets, lab = b["v"], b["t"], c["w"], c["ch"], c["sets"], c["lab"]
    scale = dict(enumerate(c["scale"]))
    for s in np.unique(sets):
        m = sets == s
        w[m] = uv.pack(v, t[m], w[m], ch[m], scale)
        # Reptiles with individual teeth share one enamel strip. Leave a
        # gutter so the oral lining never samples ivory at distant mips.
        if s == 2 and getattr(j.parts,"enamel",None):
            w[m,:,1] = .16 + .84*w[m,:,1]
    q, a3, a2 = uv.stretch(v, t, w)
    for s in np.unique(sets):
        m = sets == s
        med = np.sqrt(a2[m].sum() / a3[m].sum())
        r = q[m] / med
        print(f"set {s}: {m.sum()} triangles, {a3[m].sum():.1f} m2, uv per metre {med:.4f} (4096 px: {1000 / med / 4096:.2f} mm per texel), density 1%..99%: {np.percentile(r, 1):.2f}..{np.percentile(r, 99):.2f}")
    np.savez(j.work / "uv.npz", v=v, t=t, uv=w, chart=ch, label=lab, sets=sets, names=c["names"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("species")
    ap.add_argument("stages", nargs="+")
    ap.add_argument("--variant", default="adult")
    ap.add_argument("--res", type=float, default=0.0075)
    ap.add_argument("--coarse", type=float, default=1.36)
    a = ap.parse_args()
    j = Job(a.species, a.variant)
    for s in a.stages:
        print("==", s, flush=True)
        if s == "mesh":
            stage_mesh(j, a.res, a.coarse)
        elif s == "uv":
            stage_uv(j)
        elif s == "pack":
            stage_pack(j)
        elif s == "maps":
            importlib.import_module("dinokit.bake").maps(j)
        elif s == "fine":
            importlib.import_module("dinokit.bake").fine(j)
        else:
            importlib.import_module(f"dinokit.{s}").run(j)
