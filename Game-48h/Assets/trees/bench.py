"""Forest speed measurement: many configurations in one run of the game, GPU time per pass from the csv profiler.

    python Assets/trees/bench.py runs.json out_name [--project _wt/trees/DinoHunter] [--res 2560x1440]

runs.json: {"meshes": "...", "base": ["r.X 1"], "runs": [{"name", "count", "perha", "exec": [...], "pos", "look", "fov", "keep": true}]}
Prints a table (median of the last 90 frames, ms) and writes _scratch/trees/<out_name>_result.json.
"""
import argparse
import csv
import json
import re
import time
import statistics as st
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument("runs")
ap.add_argument("out")
ap.add_argument("--project", default="_wt/trees/DinoHunter")
ap.add_argument("--res", default="2560x1440")
ap.add_argument("--warm", type=int, default=300)
ap.add_argument("--map", default="/Engine/Maps/Entry")
a = ap.parse_args()
R = json.loads(Path(a.runs).read_text())
PLAY = ["sg.ViewDistanceQuality 3", "sg.AntiAliasingQuality 2", "sg.ShadowQuality 2", "sg.GlobalIlluminationQuality 2", "sg.ReflectionQuality 2", "sg.PostProcessQuality 2",
        "sg.TextureQuality 3", "sg.EffectsQuality 2", "sg.FoliageQuality 3", "sg.ShadingQuality 2", "r.ScreenPercentage 67", "r.GPUCsvStatsEnabled 1",
        "r.VSync 0", "t.MaxFPS 0", "r.Shadow.Virtual.MaxPhysicalPages 4096", "r.Lumen.ScreenProbeGather.TwoSidedFoliageBackfaceDiffuse 1"]
shots = []
for r in R["runs"]:
    s = {"name": r["name"], "warm": a.warm, "pos": r.get("pos", [0, 0, 170]), "look": r.get("look", [3000, 400, 500]), "fov": r.get("fov", 75),
         "exec": PLAY + R.get("base", []) + r.get("exec", []) + ["csvprofile frames=%d" % (a.warm - 8)]}
    if r.get("keep"):
        s["keep"] = True
    else:
        props = {"Meshes": r.get("meshes", R["meshes"]), "Count": str(r["count"]), "PerHa": str(r.get("perha", 800)), **R.get("props", {}), **r.get("props", {})}
        s["spawn"] = [{"class": "/Script/DinoWorld.DinoForestBench", "props": props}]
    shots.append(s)
work = ROOT / "_scratch/trees"
sj = work / f"{a.out}_shots.json"
sj.write_text(json.dumps({"out": f"_scratch/trees/{a.out}", "shots": shots}, indent=1))
t0 = time.time()
p = subprocess.run([sys.executable, str(ROOT / "Tools/ue.py"), "--project", a.project, "--res", a.res, "--timeout", "1700", "game", a.map, f"-Shots={sj}", "-csvGpuStats", "-Multiprocess", "-ini:Engine:[DevOptions.Shaders]:NumUnusedShaderCompilingThreads=12,[DevOptions.Shaders]:NumUnusedShaderCompilingThreadsDuringGame=12"],
                   cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
print(p.stdout[-4000:])
log = re.search(r"log=(\S+.*\.log)", p.stdout)
csvdir = (ROOT / log.group(1)).parents[1] / "Profiling/CSV" if log else ROOT
new = sorted([f for f in csvdir.glob("*.csv") if f.stat().st_mtime > t0], key=lambda f: f.stat().st_mtime)[-len(R["runs"]):]
res = []
for r, f in zip(R["runs"], new):
    rows = list(csv.reader(open(f, encoding="utf-8", errors="replace")))
    head = next(x for x in rows if x and x[0] == "EVENTS")
    data = []
    for x in rows[1:]:
        try:
            data.append([float(v) if v else 0.0 for v in x[1:len(head)]])
        except ValueError:
            continue
    data = data[-90:]
    med = {h: st.median(c) for h, c in zip(head[1:], zip(*data))} if data else {}
    res.append({"name": r["name"], "stats": med})
(work / f"{a.out}_result.json").write_text(json.dumps(res, indent=1))
print(len(new), "csv files")
keys = ["FrameTime", "GameThreadTime", "RenderThreadTime", "GPUTime"]
gpu = sorted({k for x in res for k, v in x["stats"].items() if k.startswith("GPU/") and v > 0.12}, key=lambda k: -max(x["stats"].get(k, 0) for x in res))
print("%-34s" % "", *["%9s" % x["name"][:9] for x in res])
for k in keys + gpu[:34]:
    print("%-34s" % k[-34:], *["%9.2f" % x["stats"].get(k, 0) for x in res])
