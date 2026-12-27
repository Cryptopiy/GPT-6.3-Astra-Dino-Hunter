"""Real game, one scene after the other, with the events that matter printed (Docs/EVENTS.md).

    python Scripts/ai/field.py jobs.json [--sb liv | --packaged] [--only name,name]
jobs.json: {"name": "-Scene=Hunt -Species=... -Seconds=90 [-ShotEvery=1]", ...}. Pictures and timeline go to Work/ai/field/<name>/.
    python Scripts/ai/field.py --read <name>      prints the events of a finished run again
"""
import argparse, json, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; F = ROOT / "Work/ai/field"
SKIP = {"rifle", "trail", "blood_seen", "lightning", "thunder", "step"}

def read(name, full=False):
    f = F / name / "s.timeline.json"
    if not f.exists(): print(name, "no timeline"); return
    d = json.loads(f.read_text(encoding="utf-8-sig")); n = 0
    for e in d.get("events", []):
        if e["type"] in SKIP and not full: continue
        x = json.dumps(e.get("data", {}), ensure_ascii=False).replace('"', ""); n += 1
        print(f"{e['t']:7.1f} {str(e.get('species') or e.get('who'))[:9]:9s} {e['type']:12s} {x[:150]}  ({e['pos'][0]/100:.0f},{e['pos'][1]/100:.0f})" if "pos" in e else f"{e['t']:7.1f} {e['type']} {x[:150]}")
    print(name, n, "events")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("jobs", nargs="?"); ap.add_argument("--sb", default="liv"); ap.add_argument("--packaged", action="store_true"); ap.add_argument("--only", default=""); ap.add_argument("--read"); ap.add_argument("--full", action="store_true"); a = ap.parse_args()
    if a.read: read(a.read, a.full); sys.exit()
    J = json.loads(Path(a.jobs).read_text(encoding="utf-8"))
    for k, v in J.items():
        if a.only and k not in a.only.split(","): continue
        o = F / k; o.mkdir(parents=True, exist_ok=True); [p.unlink() for p in o.glob("s*")]
        v = v.split(); low = [x.lower() for x in v]
        for key, dflt in (("-res=", "-Res=640x360"), ("-fps=", "-FPS=20"), ("-shotevery=", "-ShotEvery=2"), ("-warmup=", "-Warmup=1"), ("-hud=", "-HUD=0"), ("-camera=", "-Camera=Player")):
            if not any(x.startswith(key) for x in low): v.append(dflt)
        t = time.time(); r = subprocess.run([sys.executable, "Tools/game.py", *(["--packaged"] if a.packaged else ["--sb", a.sb]), "--show", "8", "--", *v, f"-Shot=Work/ai/field/{k}/s.png"], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        print("=====", k, "exit", r.returncode, f"{time.time()-t:.0f} s"); r.returncode and print(r.stdout.decode("utf-8", "replace")[-900:]); read(k); sys.stdout.flush()
