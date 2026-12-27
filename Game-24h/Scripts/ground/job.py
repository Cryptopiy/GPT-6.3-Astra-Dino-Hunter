"""Send a job to the running editor of sandbox `gro` without waiting for the editor start lock (falls back to Tools/ued.py when it is not running).
python Scripts/ground/job.py script.py ['{"json":"args"}'] [timeout]"""
import json, sys, time, uuid, subprocess
from pathlib import Path
R = Path(__file__).resolve().parents[2]; W = R / "Work/ued_gro"; s = sys.argv[1]; a = sys.argv[2] if len(sys.argv) > 2 else "{}"; to = float(sys.argv[3]) if len(sys.argv) > 3 else 1500
def alive():
  for _ in range(20):
    try: d = json.loads((W / "alive.json").read_text()); import psutil; return psutil.pid_exists(d["pid"]) and "UnrealEditor" in psutil.Process(d["pid"]).name()
    except Exception: time.sleep(.5)
  return False
if not alive(): sys.exit(subprocess.run([sys.executable, str(R / "Tools/ued.py"), "--sb", "gro", "run", s, "--args", a, "--timeout", str(to)]).returncode)
j = f"{time.time():.3f}-{uuid.uuid4().hex[:6]}"; t = W / "queue" / f"{j}.tmp"; t.write_text(json.dumps({"script": str(Path(s).resolve()).replace("\\", "/"), "args": json.loads(a)}), encoding="utf-8"); t.rename(t.with_suffix(".json")) if False else t.rename(W / "queue" / f"{j}.json")
f = W / "done" / f"{j}.json"; t0 = time.time()
while not f.exists():
    if not alive(): print("EDITOR DIED"); sys.exit(3)
    if time.time() - t0 > to: print("timeout"); sys.exit(4)
    time.sleep(.2)
time.sleep(.05); r = json.loads(f.read_text(encoding="utf-8")); f.unlink(); print(r["output"].rstrip()); print(r["error"] or "", f"[{'ok' if r['ok'] else 'FAILED'} {r['seconds']} s]"); sys.exit(0 if r["ok"] else 1)
