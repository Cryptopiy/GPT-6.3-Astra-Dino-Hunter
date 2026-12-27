"""ctypes front of native.cpp. The DLL is compiled on first use (one small file, 5 s)."""
import ctypes as C
import subprocess
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
VCVARS = r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat"
OUT = HERE.parent / "build" / "dinokit"
_lib = None


def lib():
    global _lib
    if _lib is None:
        src = HERE / "native.cpp"
        dll = OUT / f"native_{int(src.stat().st_mtime)}.dll"
        if not dll.exists():
            OUT.mkdir(parents=True, exist_ok=True)
            bat = OUT / "build.bat"
            bat.write_text(f'@call "{VCVARS}" >nul\r\ncl /nologo /O2 /fp:fast /arch:AVX2 /openmp /std:c++17 /EHsc /LD "{src}" /Fe:"{dll}" /Fo:"{OUT}\\native.obj"\r\n')
            r = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True, errors="replace", cwd=OUT)
            if not dll.exists():
                raise RuntimeError(r.stdout + r.stderr)
        _lib = C.CDLL(str(dll))
        _lib.dk_bvh.restype = C.c_void_p
    return _lib


def _p(a):
    return None if a is None else a.ctypes.data_as(C.c_void_p)


def f32(a):
    return np.ascontiguousarray(a, np.float32)


def i32(a):
    return np.ascontiguousarray(a, np.int32)


def raster(v, t, w, h, conservative=False, masked=None):
    """v (N,3): pixel x, y, depth (small = near). Returns tri (h,w) or -1, bary (h,w,3), depth."""
    v, t = f32(v), i32(t)
    tri = np.empty((h, w), np.int32)
    b = np.zeros((h, w, 2), np.float32)
    z = np.empty((h, w), np.float32)
    uv = mat = alpha = None
    aw = ah = 0
    if masked is not None:
        uv, mat, alpha = masked
        uv = f32(uv)
        mat = np.ascontiguousarray(mat, np.uint8)
        alpha = np.ascontiguousarray(alpha, np.uint8)
        ah,aw = alpha.shape
        assert uv.shape == (len(v),2) and len(mat) == len(t)
    lib().dk_raster(_p(v), _p(t), len(t), w, h, int(conservative), _p(tri), _p(b), _p(z),
                    _p(uv), _p(mat), _p(alpha), aw, ah)
    return tri, np.dstack([b, 1 - b.sum(2, keepdims=True)]), z


class BVH:
    def __init__(self, v, t):
        v, t = f32(v), i32(t)
        self.h = lib().dk_bvh(_p(v), len(v), _p(t), len(t))

    def __del__(self):
        if getattr(self, "h", None):
            lib().dk_bvh_free(C.c_void_p(self.h))

    def closest(self, p, normals=None):
        p = f32(p)
        n = None if normals is None else f32(normals)
        q, tri, b = np.empty_like(p), np.empty(len(p), np.int32), np.empty((len(p), 2), np.float32)
        lib().dk_closest(C.c_void_p(self.h), _p(p), _p(n), C.c_int64(len(p)), _p(q), _p(tri), _p(b))
        return q, tri, np.column_stack([b, 1 - b.sum(1)])

    def ray(self, o, d, tmax=1e9):
        o, d = f32(o), f32(np.broadcast_to(d, np.shape(o)))
        th, tri = np.empty(len(o), np.float32), np.empty(len(o), np.int32)
        lib().dk_ray(C.c_void_p(self.h), _p(o), _p(d), C.c_int64(len(o)), C.c_float(tmax), _p(th), _p(tri))
        return th, tri


def remesh(v, t, vsize, sv, st, size, iters=6):
    """Isotropic remeshing of (v,t) with target edge lengths, projected onto the dense surface (sv,st)."""
    v, t, sv, st, size, vsize = f32(v), i32(t), f32(sv), i32(st), f32(size), f32(vsize)
    mv, mt = 4_000_000, 8_000_000
    ov, ot, c = np.empty((mv, 3), np.float32), np.empty((mt, 3), np.int32), np.zeros(2, np.int32)
    r = lib().dk_remesh(_p(v), len(v), _p(t), len(t), _p(sv), len(sv), _p(st), len(st), _p(size), _p(vsize), iters, mv, mt, _p(ov), _p(ot), _p(c))
    if r:
        raise RuntimeError(f"remesh overflow {r}")
    return ov[:c[0]].copy(), ot[:c[1]].copy()
