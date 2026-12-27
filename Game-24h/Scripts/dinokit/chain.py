"""Several torch stages in one process (one wait for the GPU):  python Scripts/dinokit/chain.py triceratops refine vertex retopo parts uvin | tex small mesh"""
import sys, os, runpy, time, gc
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE]
import torch
sp, st = sys.argv[1], sys.argv[2:]
M = {"base": ("base.py", []), "fit": ("fit.py", []), "refine": ("refine.py", []), "vertex": ("bake.py", ["--stage", "vertex"]), "tex": ("bake.py", ["--stage", "tex"]), "small": ("bake.py", ["--stage", "small"]), "mesh": ("bake.py", ["--stage", "mesh"]),
     "retopo": ("game.py", ["--stage", "retopo"]), "parts": ("game.py", ["--stage", "parts"]), "uvin": ("game.py", ["--stage", "uvin"]), "uvout": ("game.py", ["--stage", "uvout"]), "guide": ("paint.py", ["--stage", "guide"])}
ST = os.path.join(HERE, "..", "..", "Work", "dinos", sp, "chain_" + "_".join(st) + ".done"); done = open(ST).read().split() if os.path.exists(ST) and time.time() - os.path.getmtime(ST) < 3600 else []      # a repeated run (out of memory) goes on where it stopped
for s in st:
    if s in done: print("== done before:", s, flush=True); continue
    t = time.time(); f, a = M[s]; sys.argv = [f, sp] + a; print("==", s, flush=True); runpy.run_path(os.path.join(HERE, f), run_name="__main__"); gc.collect()
    if torch.cuda.is_available(): torch.cuda.empty_cache()
    print(f"== {s} {time.time()-t:.0f} s", flush=True); done.append(s); open(ST, "w").write(" ".join(done))
os.remove(ST)
