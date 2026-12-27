"""Tiny Direct3D 11 compute runner (ctypes): renders our .ush files without the editor.
    r = d3d.Runner(); r.tex("Prints", [mips], "R16"); img = r.run(hlsl_text, w, h, cb=np.float32 array, samplers)
Used by Scripts/fx/preview.py for quick look-dev of footprints, blood, sprites with the very shader code of the game.
"""
import ctypes as C, numpy as np, re
from ctypes import wintypes as W
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
d3d11, comp = C.WinDLL("d3d11"), C.WinDLL("d3dcompiler_47")
FMT = {"R16": (56, 2), "RGBA8": (28, 4), "RGBA8S": (29, 4), "F4": (2, 16)}   # DXGI_FORMAT, bytes

def com(p, idx, *args, res=C.c_long):
    v = C.cast(C.cast(p, C.POINTER(C.c_void_p))[0], C.POINTER(C.c_void_p)); f = C.WINFUNCTYPE(res, C.c_void_p, *[type(a) if not isinstance(a, C.Array) else C.c_void_p for a in args])(v[idx])
    r = f(p, *[C.cast(a, C.c_void_p) if isinstance(a, C.Array) else a for a in args])
    if res is C.c_long and r < 0: raise OSError(f"D3D call {idx} failed {r & 0xffffffff:#x}")
    return r

class T2D(C.Structure): _fields_ = [(n, C.c_uint) for n in "Width Height MipLevels ArraySize Format Count Quality Usage Bind CPU Misc".split()]
class SUB(C.Structure): _fields_ = [("p", C.c_void_p), ("row", C.c_uint), ("slice", C.c_uint)]
class BUF(C.Structure): _fields_ = [(n, C.c_uint) for n in "ByteWidth Usage Bind CPU Misc Stride".split()]
class SMP(C.Structure): _fields_ = [("Filter", C.c_uint), ("U", C.c_uint), ("V", C.c_uint), ("W", C.c_uint), ("Bias", C.c_float), ("Aniso", C.c_uint), ("Cmp", C.c_uint), ("Border", C.c_float * 4), ("Min", C.c_float), ("Max", C.c_float)]

class Runner:
    def __init__(s):
        s.dev, s.ctx = C.c_void_p(), C.c_void_p(); fl = (C.c_uint * 1)(0xb000)
        r = d3d11.D3D11CreateDevice(None, 1, None, 0, fl, 1, 7, C.byref(s.dev), None, C.byref(s.ctx))
        if r < 0: raise OSError(hex(r & 0xffffffff))
        s.srv, s.cache = {}, {}; s.smp = []
        for addr in (1, 3):
            d = SMP(0x15, addr, addr, addr, 0, 1, 1, (C.c_float * 4)(), 0, 1e9); p = C.c_void_p(); com(s.dev, 23, C.pointer(d), C.pointer(p)); s.smp.append(p)
    def tex(s, name, slices, fmt, mips=True):
        """slices: array (h,w[,4]) or list of them; float 0..1. Mips are made here."""
        import cv2
        L = slices if isinstance(slices, list) else [slices]; f, by = FMT[fmt]; subs, keep = [], []; h, w = L[0].shape[:2]; n = int(np.log2(max(h, w))) + 1 if mips else 1
        for a in L:
            m = a.astype(np.float32)
            for k in range(n):
                u = (np.clip(m, 0, 1) * (65535 if fmt == "R16" else 255) + .5).astype(np.uint16 if fmt == "R16" else np.uint8); u = np.ascontiguousarray(u); keep.append(u); subs.append(SUB(u.ctypes.data, u.shape[1] * by, 0))
                if k < n - 1: m = cv2.resize(m, (max(1, m.shape[1] // 2), max(1, m.shape[0] // 2)), interpolation=cv2.INTER_AREA)
        d = T2D(w, h, n, len(L), f, 1, 0, 0, 8, 0, 0); p, v = C.c_void_p(), C.c_void_p(); arr = (SUB * len(subs))(*subs); com(s.dev, 5, C.pointer(d), arr, C.pointer(p))
        if isinstance(slices, list): sd = (C.c_uint * 6)(f, 5, 0, n, 0, len(L)); com(s.dev, 7, p, sd, C.pointer(v))
        else: com(s.dev, 7, p, C.c_void_p(), C.pointer(v))
        s.srv[name] = (v, "Texture2DArray<float4>" if isinstance(slices, list) else "Texture2D")
    def shader(s, code):
        def inc(t, seen):
            def f(m):
                p = m.group(1)
                if p in seen: return ""
                seen.add(p); return inc((ROOT / "Shaders" / p.replace("/Dino/", "")).read_text(encoding="utf-8"), seen)
            return re.sub(r'#include\s+"([^"]+)"', f, t).replace("#pragma once", "")
        full = inc(code, set()).encode()
        if full in s.cache: return s.cache[full]
        b, e = C.c_void_p(), C.c_void_p(); r = comp.D3DCompile(full, C.c_size_t(len(full)), b"fx", None, None, b"main", b"cs_5_0", C.c_uint(1 << 12 | 1 << 14), 0, C.byref(b), C.byref(e))   # skip nothing, prefer flow control off
        def blob(x): return C.string_at(com(x, 3, res=C.c_void_p), com(x, 4, res=C.c_size_t))
        if r < 0: raise RuntimeError("\n".join(l for l in blob(e).decode(errors="replace").splitlines() if "error" in l)[:3000])
        c = blob(b); cb = C.create_string_buffer(c, len(c)); cs = C.c_void_p(); com(s.dev, 18, cb, C.c_size_t(len(c)), C.c_void_p(), C.pointer(cs)); s.cache[full] = cs; return cs
    def run(s, body, w, h, cb):
        """body: HLSL with [numthreads(8,8,1)] main writing to RWTexture2D<float4> Out (u0); float4 K[] in b0. Textures and samplers Wrap (s0), Clamp (s1) are declared here."""
        cb = np.ascontiguousarray(cb, np.float32).reshape(-1, 4); decl = "".join(f"{t} {n} : register(t{i});\n" for i, (n, (_, t)) in enumerate(s.srv.items())) + f"SamplerState Wrap : register(s0); SamplerState Clamp : register(s1); RWTexture2D<float4> Out : register(u0); cbuffer X : register(b0) {{ float4 K[{len(cb)}]; }};\n"
        cs = s.shader(decl + body); ctx = s.ctx
        def p1(p): return (C.c_void_p * 1)(p.value)
        bd = BUF(cb.nbytes, 0, 4, 0, 0, 0); sd = SUB(cb.ctypes.data, 0, 0); bp = C.c_void_p(); com(s.dev, 3, C.pointer(bd), C.pointer(sd), C.pointer(bp))
        d = T2D(w, h, 1, 1, 2, 1, 0, 0, 128, 0, 0); t, u, g = C.c_void_p(), C.c_void_p(), C.c_void_p(); com(s.dev, 5, C.pointer(d), C.c_void_p(), C.pointer(t)); com(s.dev, 8, t, C.c_void_p(), C.pointer(u))
        d2 = T2D(w, h, 1, 1, 2, 1, 0, 3, 0, 0x20000, 0); com(s.dev, 5, C.pointer(d2), C.c_void_p(), C.pointer(g))
        com(ctx, 69, cs, C.c_void_p(), C.c_uint(0), res=None); n = len(s.srv); com(ctx, 67, C.c_uint(0), C.c_uint(n), (C.c_void_p * n)(*[v.value for v, _ in s.srv.values()]), res=None)
        com(ctx, 70, C.c_uint(0), C.c_uint(2), (C.c_void_p * 2)(*[p.value for p in s.smp]), res=None); com(ctx, 71, C.c_uint(0), C.c_uint(1), p1(bp), res=None); com(ctx, 68, C.c_uint(0), C.c_uint(1), p1(u), C.c_void_p(), res=None)
        com(ctx, 41, C.c_uint((w + 7) // 8), C.c_uint((h + 7) // 8), C.c_uint(1), res=None); com(ctx, 47, g, t, res=None); m = SUB(); com(ctx, 14, g, C.c_uint(0), C.c_uint(1), C.c_uint(0), C.pointer(m))
        im = np.ctypeslib.as_array(C.cast(m.p, C.POINTER(C.c_float)), (h, m.row // 4)).copy()[:, :w * 4].reshape(h, w, 4); com(ctx, 15, g, C.c_uint(0), res=None)
        for x in (g, u, t, bp): com(x, 2, res=C.c_ulong)
        return im
