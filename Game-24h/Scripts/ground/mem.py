"""python Scripts/ground/mem.py -> free commit memory in GB; mem.py wait 14 [seconds] -> wait until that much is free. The PC has a tiny page file, so programs die long before RAM is full."""
import ctypes, sys, time
class M(ctypes.Structure): _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("tp", "ap", "tpf", "apf", "tv", "av", "ev")]
def free():
    m = M(); m.l = ctypes.sizeof(M); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); return m.apf / 1e9
def wait(gb, sec=1200):
    t = time.time(); ok = 0
    while time.time() - t < sec:
        ok = ok + 1 if free() > gb else 0
        if ok >= 3: return True
        time.sleep(3)
    return False
if __name__ == "__main__":
    if len(sys.argv) > 2: print("ok" if wait(float(sys.argv[2]), float(sys.argv[3]) if len(sys.argv) > 3 else 1200) else "still low")
    print(f"free commit {free():.1f} GB")
