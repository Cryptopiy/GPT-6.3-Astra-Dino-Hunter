"""Make meshes one process at a time with retries (memory of the shared PC runs out now and then).  python Scripts/ground/gen.py [names]   default: everything"""
import subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]
ROCK = "Boulder_A Boulder_B Boulder_C Boulder_D Boulder_E Boulder_F Giant_A Giant_B Ledge_A Ledge_B Ledge_C Ledge_D Ledge_E Stone Cobbles".split(); WOOD = "FallenTrunk_A FallenTrunk_B FallenTrunk_C RotLog_A RotLog_B RotLog_C Drift_A Drift_B Drift_C Drift_D SnagFork Branch Stump MossMound".split()
for n in sys.argv[1:] or ROCK + WOOD:
    f = "rocks.py" if n in ROCK else "wood.py"
    for t in range(6):
        r = subprocess.run([sys.executable, "Tools/slot.py", "gpu", "--", sys.executable, "Scripts/ground/" + f, n], cwd=R, capture_output=True, text=True)
        if r.returncode == 0: print(r.stdout.strip().splitlines()[-1], flush=True); break
        print(n, "try", t, "failed:", (r.stderr.strip().splitlines() or ["?"])[-1][:160], flush=True); time.sleep(20)
