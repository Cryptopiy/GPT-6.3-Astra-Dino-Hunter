"""A light process that stays open (imports are slow on this busy PC): executes the lines of Work/hands/q/*.job, output in Work/hands/q/<name>.log, ends after 20 idle minutes.
start:  python -u Scripts/hands/worker.py &        order:  bash Scripts/hands/do.sh name "pose.py l_foreend" "assemble.py mesh" """
import gc, io, os, runpy, sys, time, traceback, glob
os.environ.setdefault("OMP_NUM_THREADS", "2"); H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, "Tools"]
import litetorch; litetorch.install()
import numpy, scipy.spatial, scipy.optimize, scipy.ndimage, scipy.sparse.linalg, scipy.sparse.csgraph, scipy.interpolate, cv2, PIL.Image, psutil
Q = "Work/hands/q"; os.makedirs(Q, exist_ok=True); mine = {f[:-3] for f in os.listdir(H) if f.endswith(".py")} - {"litetorch", "worker"}; idle = time.time(); print("worker ready", os.getpid(), flush=True)
while time.time() - idle < 1200:
    J = sorted(glob.glob(Q + "/*.job"), key=os.path.getmtime)
    if not J: time.sleep(1); continue
    j = J[0]; steps = [l.strip() for l in open(j, encoding="utf-8") if l.strip()]; os.remove(j); log = open(j[:-4] + ".log", "w", encoding="utf-8", buffering=1); so = sys.stdout
    for step in steps:
        for m in list(sys.modules):
            if m in mine: del sys.modules[m]
        a = step.split(); t = time.time(); sys.argv = [a[0] if os.path.exists(a[0]) else os.path.join(H, a[0]), *a[1:]]; log.write(f"== {step} {time.strftime('%H:%M:%S')}\n"); sys.stdout = log
        for k in range(6):
            try: runpy.run_path(sys.argv[0], run_name="__main__"); break
            except SystemExit: break
            except MemoryError: log.write("no memory, again\n"); time.sleep(12)
            except BaseException: log.write(traceback.format_exc()[-2500:]); break
        sys.stdout = so; gc.collect(); m = psutil.Process().memory_info(); log.write(f"== done in {time.time()-t:.0f} s, memory {m.private/2**30:.2f} GB, peak {m.peak_pagefile/2**30:.2f} GB\n")
    log.write("FINISHED\n"); log.close(); idle = time.time()
