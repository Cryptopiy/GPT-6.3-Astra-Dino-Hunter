"""The machine is shared and its commit limit is often reached: wait for free commit memory before a heavy step."""
import ctypes as C
import os
import time

for k in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(k, "4")
os.environ.setdefault("OMP_NUM_THREADS", "8")


class PI(C.Structure):
    _fields_ = [("cb", C.c_uint32)] + [(n, C.c_size_t) for n in ("total", "limit", "peak", "pt", "pa", "sc", "kt", "kp", "kn", "page")] + [(n, C.c_uint32) for n in ("h", "p", "t")]


def free_gb():
    p = PI()
    p.cb = C.sizeof(p)
    C.windll.psapi.GetPerformanceInfo(C.byref(p), p.cb)
    return (p.limit - p.total) * p.page / 2 ** 30


def wait(gb=6.0, timeout=1200):
    t = time.time()
    said = False
    while free_gb() < gb and time.time() - t < timeout:
        if not said:
            print(f"waiting for memory ({free_gb():.1f} of {gb} GB free)", flush=True)
            said = True
        time.sleep(3)
