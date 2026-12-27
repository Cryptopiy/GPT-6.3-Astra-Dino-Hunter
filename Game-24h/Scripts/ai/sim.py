"""Fast simulation of the animals' minds without rendering (Docs/AI.md).

    python Scripts/ai/sim.py --out Work/ai/hunt [--sb ai] [--ued] -- -Mode=Hunt -Species=TRex+Gallimimus -Seeds=10 [-Style=0|1] [-Weather=Rain] [-Season=2.5] [-Hour=7] [-Seconds=720]
    python Scripts/ai/sim.py --out Work/ai/day -- -Mode=Day -Seeds=1 -Seconds=7200 -Dt=0.1

Default: an own process with -nullrhi in the `ue` slot. --ued: inside the headless editor of the sandbox (no waiting for the slot).
Then: python Scripts/ai/timeline.py Work/ai/hunt ; python Scripts/ai/daymap.py Work/ai/day/day_01.json
"""
import argparse, json, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--out", default="Work/ai/hunt"); ap.add_argument("--sb", default=""); ap.add_argument("--ued", action="store_true"); 
argv = sys.argv[1:]; k = argv.index("--") if "--" in argv else len(argv); a = ap.parse_args(argv[:k]); rest = argv[k + 1:]
out = (ROOT / a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
params = " ".join(rest) + f' -Out="{out.as_posix()}"'
t0 = time.time()
if a.ued:
    job = out / "_job.py"; job.write_text("print(unreal.DinoAISimLibrary.run_ai_sim(ARGS['p']))\n")
    rc = subprocess.run([sys.executable, "Tools/ued.py", *(["--sb", a.sb] if a.sb else []), "run", str(job), "--timeout", "3000", "--args", json.dumps({"p": params})], cwd=ROOT).returncode
else:
    proj = ROOT / "Work" / "sb" / a.sb if a.sb else ROOT
    log = out / "_log.txt"
    cmd = ["C:/Program Files/Epic Games/UE_5.8/Engine/Binaries/Win64/UnrealEditor-Cmd.exe", f"{proj.as_posix()}/DinoHunter.uproject", "-run=DinoAISim", *rest, f"-Out={out.as_posix()}", "-nullrhi", "-unattended", "-nosplash", "-NoSound", "-nop4",
           "-DDC=InstalledNoZenLocalFallback", f"-LocalDataCachePath={ROOT.as_posix()}/DDC", f"-abslog={log.as_posix()}"]
    rc = subprocess.run([sys.executable, "Tools/slot.py", "ue", "--", *cmd], cwd=ROOT, stdout=subprocess.DEVNULL).returncode
    L = log.read_text(encoding="utf-8", errors="replace").splitlines() if log.exists() else []
    on = False
    for x in L:
        if "AI simulation:" in x: on = True; continue
        if on and x.startswith("["): on = False
        if on or "AI:" in x or "Fatal" in x or "Assertion" in x or "Error: " in x and "LogDino" in x: print(x[:260])
    if rc: print("\n".join(L[-25:]))
print(f"exit {rc}, {time.time()-t0:.0f} s, files in {out}"); sys.exit(rc)
