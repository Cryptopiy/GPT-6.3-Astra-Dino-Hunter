"""Runs the hunter's test range without a window and prints what matters.
  python Scripts/hunter/run.py [--sb hun] [--map /Engine/Maps/Entry] [--res 1600x900] [--fps 60] [--name x] [--timeout 300] -- <extra game args>
Pictures of a script ("shot name", "series name 0.05") land in Work/hunter/<name>/. Log: Work/hunter/<name>/log.txt"""
import argparse, subprocess, sys, time, os, re
from pathlib import Path
R = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(); ap.add_argument("--sb", default="hun"); ap.add_argument("--map", default="/Engine/Maps/Entry"); ap.add_argument("--res", default="1600x900"); ap.add_argument("--fps", default="60")
ap.add_argument("--name", default="t"); ap.add_argument("--timeout", type=float, default=420); ap.add_argument("--grep", default="TABLE|ZERO|FUZZ|autopilot\\]|hunter event|TRACE"); ap.add_argument("--script"); ap.add_argument("--nullrhi", action="store_true"); ap.add_argument("rest", nargs="*")
a = ap.parse_args()
proj = (R / "Work/sb" / a.sb if a.sb else R) / "DinoHunter.uproject"; out = R / "Work/hunter" / a.name; out.mkdir(parents=True, exist_ok=True)
for f in out.glob("*.png"): f.unlink()
x, y = a.res.split("x"); p = lambda q: str(q).replace("\\", "/")
cmd = [sys.executable, str(R / "Tools/slot.py"), "ue", "--", "C:/Program Files/Epic Games/UE_5.8/Engine/Binaries/Win64/UnrealEditor.exe", p(proj), a.map + "?game=/Script/DinoHunter.HunterTestMode", "-game",
       "-nullrhi" if a.nullrhi else "-RenderOffscreen", f"-ResX={x}", f"-ResY={y}", "-ForceRes", "-unattended", "-nosplash", "-NoSound", "-DDC=InstalledNoZenLocalFallback", f"-LocalDataCachePath={p(R)}/DDC", "-UseFixedTimeStep", f"-FPS={a.fps}", "-benchmark",
       f"-HunOut={p(out)}", f"-abslog={p(out)}/log.txt"] + ([f"-HunScript={p(Path(a.script).resolve())}"] if a.script else []) + a.rest
t = time.time(); pr = subprocess.Popen(cmd, cwd=R)
try: rc = pr.wait(a.timeout)
except subprocess.TimeoutExpired:
    import psutil
    for c in psutil.Process(pr.pid).children(recursive=True): c.kill()
    pr.kill(); rc = "timeout"
log = (out / "log.txt").read_text(encoding="utf-8", errors="replace").splitlines() if (out / "log.txt").exists() else []
n = 0
for l in log:
    if re.search(a.grep, l) or re.search(r"Error:|Fatal|Assert|error:", l) and "LogAudio" not in l:
        print(re.sub(r"^\[[^\]]*\]\[ *\d+\]", "", l)[:260]); n += 1
        if n > 400: break
print(f"exit {rc}, {time.time()-t:.0f} s, pictures: {len(list(out.glob('*.png')))} in {out}")
