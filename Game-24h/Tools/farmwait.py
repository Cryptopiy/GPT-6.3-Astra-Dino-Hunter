"""Wait until the farm has answered everybody in the queue (or N minutes), then print a short table. For the coordinator."""
import json, sys, time
from pathlib import Path
F = Path(__file__).resolve().parent.parent / "Work" / "farm"
end = time.time() + 60 * float(sys.argv[1] if len(sys.argv) > 1 else 25); t0 = time.time()
want = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else None
while time.time() < end:
    q = {p.stem for p in F.glob("req/*.json")}
    if (want and not (want & q)) or (not want and not q): break
    time.sleep(4)
out = []
for p in sorted(F.glob("res/*.json"), key=lambda p: p.stat().st_mtime):
    if p.stat().st_mtime < t0 - 600: continue
    try: j = json.loads(p.read_text(encoding="utf-8"))
    except Exception: continue
    out.append(time.strftime("%H:%M ", time.localtime(p.stat().st_mtime)) + p.stem + (" OK " if j["ok"] else " FAILED ") + ("" if j["ok"] else j["text"][:500].replace("\n", " | ")))
sys.stdout.buffer.write(("\n".join(out) + "\nstill waiting: " + " ".join(p.stem for p in F.glob("req/*.json")) + "\n" + "\n".join((F / "runs.log").read_text(encoding="utf-8", errors="replace").splitlines()[-6:]) + "\n").encode("utf-8"))
