"""python Scripts/plants/say.py script.py '{"args":1}' [script2.py '{..}' ...]
All steps go as ONE job into an editor that is already open (main project, else my sandbox); only when none is open a new one is started, which can wait long for memory."""
import json, subprocess, sys, time, uuid, psutil
from pathlib import Path
R = Path(__file__).resolve().parents[2]; A = sys.argv[1:]; steps = [[A[i], json.loads(A[i + 1])] for i in range(0, len(A), 2)]
def proc(w):
    try: p = psutil.Process(int((R / "Work" / w / "pid.txt").read_text())); return p if "UnrealEditor" in p.name() else None
    except Exception: return None
start = None
for k in range(6):
    w = None
    while w is None:
        for c in ("ued", "ued_pla"):
            if proc(c) and (R / "Work" / c / "alive.json").exists(): w = c
        if w is None:
            if start is None or start.poll() is not None: start = subprocess.Popen([sys.executable, "Tools/ued.py", "start"], cwd=R)
            time.sleep(3)
    W = R / "Work" / w; j = f"{time.time():.3f}-{uuid.uuid4().hex[:6]}"; (W / "queue" / f"{j}.tmp").write_text(json.dumps({"script": str(R / "Scripts/ue/plants_multi.py").replace("\\", "/"), "args": {"steps": steps}}), encoding="utf-8"); (W / "queue" / f"{j}.tmp").rename(W / "queue" / f"{j}.json"); print("sent to", w, flush=True); f = W / "done" / f"{j}.json"
    while not f.exists() and proc(w): time.sleep(1)
    time.sleep(.3)
    if f.exists(): r = json.loads(f.read_text(encoding="utf-8")); print(r["output"], r["error"] or ""); break
    print("editor went away, again", flush=True); (W / "queue" / f"{j}.json").unlink(missing_ok=True)
print("SAID", flush=True)
