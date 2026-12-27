"""python Scripts/nature/s.py script.py '{"args":1}' [wait seconds] : one job in the open session (Scripts/ue/nature_session.py); opens the editor + session when there is none"""
import json, sys, time, subprocess, uuid
from pathlib import Path
import psutil
R = Path(__file__).resolve().parents[2]; W = R / "Work/ued_nat"; C = R / "Work/nature/cmd"; C.mkdir(parents=True, exist_ok=True)
def up():
    try: return "UnrealEditor" in psutil.Process(int((W / "pid.txt").read_text())).name()
    except Exception: return False
def session():
    try: return up() and "nature_session" in json.loads((W / "alive.json").read_text()).get("job", "")
    except Exception: return False
n = f"{time.time():.2f}"; (C / (n + ".tmp")).write_text(json.dumps({"script": str((R / sys.argv[1]).resolve()).replace("\\", "/"), "args": json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}})); (C / (n + ".tmp")).rename(C / (n + ".json"))
if not session():
    subprocess.Popen([sys.executable, "Tools/ued.py", "--sb", "nat", "run", "Scripts/ue/nature_session.py", "--timeout", "14400"], cwd=R, stdout=open(R / "Work/nature/session.out", "w"), stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW)
t0 = time.time(); T = float(sys.argv[3]) if len(sys.argv) > 3 else 560; o = C / (n + ".out"); was = False
while time.time() - t0 < T:
    if o.exists() and "\nDONE " in (s := o.read_text(encoding="utf-8")): print(s); sys.exit(0)
    was |= up()
    if was and not up(): print("EDITOR GONE", o.read_text() if o.exists() else ""); sys.exit(3)
    time.sleep(1)
print("still waiting, output will be in", o); print((R / "Work/nature/session.out").read_text()[-400:])
