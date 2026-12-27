"""python Scripts/plants/run.py <script.py> [args]   waits for free commit memory (the PC runs out of it when many editors are open), one numpy thread, retries twice"""
import ctypes, os, subprocess, sys, time
class M(ctypes.Structure): _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("tp", "ap", "tpf", "apf", "tv", "av", "x")]
def free():
    m = M(); m.l = ctypes.sizeof(M); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); return m.apf / 1e9
env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1"); rc = 1
for k in range(4):
    t = time.time()
    while free() < 4 and time.time() - t < 1200: time.sleep(5)
    rc = subprocess.run([sys.executable, *sys.argv[1:]], env=env).returncode
    if rc == 0: break
    print(f"[run] rc {rc}, free commit {free():.1f} GB", flush=True); time.sleep(8)
sys.exit(rc)
