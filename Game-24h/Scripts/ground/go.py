"""python Scripts/ground/go.py steps.json : runs ue_run.py, starts the editor again when it was closed in between (3 tries)"""
import subprocess, sys, json
from pathlib import Path
R = Path(__file__).resolve().parents[2]; a = json.dumps({"file": sys.argv[1]})     # read when the job starts, so it can still be edited while the editor waits for memory
for t in range(3):
    r = subprocess.run([sys.executable, "Tools/ued.py", "--sb", "gro", "run", "Scripts/ground/ue_run.py", "--args", a, "--timeout", "2400"] if t or True else [], cwd=R); 
    if r.returncode in (0, 1, 4): break
sys.exit(r.returncode)
