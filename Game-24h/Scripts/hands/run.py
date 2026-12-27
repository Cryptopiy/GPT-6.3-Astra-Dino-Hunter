"""python Scripts/hands/run.py cpu|gpu script.py args   holds a slot (waits for free memory) and repeats the job when the PC runs out of memory."""
import os, subprocess, sys, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "Tools"))
from slot import Slot
kind = sys.argv[1]; env = dict(os.environ, OMP_NUM_THREADS="6"); 
if kind == "cpu": env["CUDA_VISIBLE_DEVICES"] = ""
else: env.pop("CUDA_VISIBLE_DEVICES", None)
for k in range(12):
    with Slot(kind, " ".join(sys.argv[2:]), quiet=True):
        if kind == "gpu":
            for _ in range(8):
                if int(subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.split()[0]) > 2500: break
                time.sleep(5)
        r = subprocess.run([sys.executable, *sys.argv[2:]], capture_output=True, text=True, env=env, errors="replace")
    if r.returncode == 0 or not any(x in r.stderr for x in ("out of memory", "1455", "MemoryError", "ArrayMemoryError", "not enough memory", "Unable to allocate")): break
    print("out of memory, again", flush=True); time.sleep(15 + 5 * k)
print(r.stdout, r.stderr[-2500:]); sys.exit(r.returncode)
