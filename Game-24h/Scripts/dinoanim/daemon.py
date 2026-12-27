"""Warm worker for the offline tools: on a loaded machine a Python start costs 15 s, a job here well under one.

    python Scripts/dinoanim/daemon.py &          (stays until idle for an hour)
    bash Scripts/dinoanim/d.sh build             compile the solver as a DLL and load it
    bash Scripts/dinoanim/d.sh run trex walk --view side      same arguments as run.py
    bash Scripts/dinoanim/d.sh py file.py        run a Python file inside the worker
"""
import contextlib, ctypes, importlib, io, os, sys, time, traceback
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(Path(__file__).parent)); J = ROOT / "Work/anim/queue"; J.mkdir(parents=True, exist_ok=True)
import numpy, cv2, build, sheet, measure, run
os.chdir(ROOT); cv2.setNumThreads(2)
last = time.time(); stamp = {}
def load(p): run.DLL[:] = [ctypes.CDLL(str(p))]; run.DLL[0].dino_run.argtypes = [ctypes.c_char_p]
old = sorted((ROOT / "Work/anim/dll").glob("*.dll")) if (ROOT / "Work/anim/dll").exists() else []
if old: load(old[-1])
print("ready", flush=True)
while time.time() - last < 3600:
    fs = sorted(J.glob("*.job"))
    if not fs: time.sleep(.05); continue
    f = fs[0]; time.sleep(.02)
    a = f.read_text(encoding="utf-8").split()
    if not a: continue
    f.unlink(); out = io.StringIO(); t0 = time.time()
    for m in (sheet, measure, run, build):
        t = os.path.getmtime(m.__file__)
        if stamp.get(m, t) != t: dl = run.DLL[:]; importlib.reload(m); run.DLL[:] = dl
        stamp[m] = t
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            if a[0] == "build":
                rc, dll = build.build(dll=True)
                if rc == 0: load(dll)
            elif a[0] == "run": run.main(a[1:])
            elif a[0] == "py": exec(compile(open(" ".join(a[1:]), encoding="utf-8").read(), a[1], "exec"), {"__name__": "__main__", "run": run, "sheet": sheet, "measure": measure, "np": numpy, "cv2": cv2, "ROOT": ROOT})
            elif a[0] == "quit": break
        except BaseException: traceback.print_exc()
    (J / (f.stem + ".tmp")).write_text(out.getvalue() + f"[{time.time()-t0:.1f} s]\n", encoding="utf-8"); (J / (f.stem + ".tmp")).rename(J / (f.stem + ".out")); last = time.time()
