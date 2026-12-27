"""Sends a list of jobs at once to the editor of sandbox nat, so that it does not close between them.
python Scripts/nature/ue_jobs.py jobs.json      jobs.json = [["Scripts/ue/x.py", {args}], ...]   results are printed as they come"""
import json, sys, time, subprocess
from pathlib import Path
R = Path(__file__).resolve().parents[2]; W = R / "Work/ued_nat"; jobs = json.loads(Path(sys.argv[1]).read_text())
import psutil
def alive():
    try:
        p = psutil.Process(int((W / "pid.txt").read_text())); return "UnrealEditor" in p.name() and (W / "alive.json").exists() and time.time() - (W / "alive.json").stat().st_mtime < 120
    except Exception: return False
ids = []
(W / "queue").mkdir(parents=True, exist_ok=True); (W / "done").mkdir(parents=True, exist_ok=True)
for i, (s, a) in enumerate(jobs):
    j = f"{time.time():.3f}-{i:03d}nat"; t = W / "queue" / (j + ".tmp"); t.write_text(json.dumps({"script": str((R / s).resolve()).replace("\\", "/"), "args": a})); t.rename(W / "queue" / (j + ".json")); ids.append((j, s))
if not alive():
    r = subprocess.run([sys.executable, "Tools/ued.py", "--sb", "nat", "start"], cwd=R); print("start", r.returncode, flush=True)
t0 = time.time()
for j, s in ids:
    f = W / "done" / (j + ".json"); dead = 0
    while not f.exists():
        time.sleep(1); dead = 0 if alive() else dead + 1
        if dead > 60: print("[jobs] EDITOR GONE at", s, flush=True); [x.unlink(missing_ok=True) for x in (W / "queue").glob("*nat.json")]; sys.exit(3)
    time.sleep(.1); r = json.loads(f.read_text(encoding="utf-8")); f.unlink(); print(f"=== {s} {'ok' if r['ok'] else 'FAILED'} {r['seconds']} s\n{r['output']}{r['error'] or ''}", flush=True)
print("[jobs] all done")
