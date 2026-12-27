"""Several steps in one process (one torch import, one slot): python Scripts/hands/run.py cpu Scripts/hands/pipe.py "correct.py" "bake_glove.py displace" ..."""
import gc, os, runpy, sys, time, traceback
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); bad = 0
if os.environ.get("HANDS_LIGHT"): import litetorch; litetorch.install()
log = open("Work/hands/pipe.log", "a", encoding="utf-8")
class Tee:
    def write(s, x): log.write(x); log.flush(); sys.__stdout__.write(x)
    def flush(s): log.flush()
sys.stdout = Tee()
for step in sys.argv[1:]:
    a = step.split(); t = time.time(); sys.argv = [os.path.join(H, a[0]) if not os.path.exists(a[0]) else a[0], *a[1:]]; print("==", step, time.strftime("%H:%M:%S"))
    try: runpy.run_path(sys.argv[0], run_name="__main__")
    except SystemExit as e: bad |= bool(e.code)
    except Exception:
        bad = 1; e = traceback.format_exc(); print(e[-1800:])
        if any(x in e for x in ("1455", "not enough memory", "Unable to allocate")): sys.stderr.write("MemoryError\n")
    gc.collect(); import psutil; m = psutil.Process().memory_info(); print(f"== {step}: {time.time()-t:.0f} s, memory {m.private/2**30:.2f} GB, peak {m.peak_pagefile/2**30:.2f} GB")
sys.exit(bad)
