"""GPU time per pass at the ground cameras, 2560x1440, the real game.   python Scripts/ground/gpu.py <label> [season] [--walk]
One run, 2 s (60 frames) per place, csv profiler; medians of the last 30 frames of each view -> Work/ground/gpu/<label>.json and a table. --walk: 4 m/s straight ahead at every place (worst frame times)."""
import sys, json, subprocess, glob, os, csv, statistics, shutil
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "Scripts/ground")); import campath as c
O = R / "Work/ground/gpu"; O.mkdir(parents=True, exist_ok=True)
label = sys.argv[1]; season = next((a for a in sys.argv[2:] if a[0] != "-"), "Summer"); NAMES = ["OldForest", "River", "Meadow", "AspenSlope", "Lake"]
K = []
for i, n in enumerate(NAMES):
    x, y, z, p, w, f = c.place(n)
    for t in ((0,) if i == 0 else (2 * i - .02, 2 * i - .01)) + (2 * i + .9, 2 * i + 1.97): K.append({"t": round(t, 3), "pos": [x * 100, y * 100, c.ground(x, y) * 100 + z], "rot": [p, w, 0], "fov": f})
WALK = "--walk" in sys.argv
if WALK:      # 5 m/s for 12 s straight ahead through the meadow, then through the old forest
    K = []
    import math
    for j, (n, x, y, w) in enumerate((("Meadow", 250, 900, 235), ("Forest", -60, -480, 160))):
        for t in range(0, 13, 1): X, Y = x + 5 * t * math.cos(math.radians(w)), y + 5 * t * math.sin(math.radians(w)); K.append({"t": 16 * j + t + (.0 if t or not j else -1.9), "pos": [X * 100, Y * 100, c.ground(X, Y) * 100 + 165], "rot": [-6, w, 0], "fov": 75})
path = O / "path.json"; json.dump({"handheld": 0, "fstop": 0, "keys": K}, open(path, "w"))
if "--std" in sys.argv:      # pictures and cost in one run: the views of views.py
    import views as V; NAMES = V.NAMES + ["TrailFern", "TrailMud", "Trail3", "GravelBar", "MeadowFloor", "Forest"]; path = R / "Work/ground/lk/std.json"; kk = json.load(open(path))["keys"][1::4]; c.PLACES.update({n: [k["pos"][0] / 100, k["pos"][1] / 100] + [0, 0, 0] for n, k in zip(NAMES, kk)})
prof = R / "Work/sb/gnd/Saved/Profiling/CSV"; before = set(glob.glob(str(prof / "*.csv")))
cmd = ["--sb", "gnd", "--", "-Scene=World", "-Place=OldForest", "-Hour=10", "-Season=" + season, "-Weather=Clear", "-Seed=7", "-HUD=0", "-Res=2560x1440", "-Warmup=4", "-Camera=Free", "-CamPath=" + str(path.relative_to(R)).replace("\\", "/"),
       "-FPS=30", "-ShotEvery=" + ("2.5" if "--std" in sys.argv else "2"), f"-Seconds={34 if WALK else (2.5 if "--std" in sys.argv else 2) * len(NAMES) + 4}", f"-Shot=Work/ground/gpu/{label}.png", "-csvCompression=0", "-ExecCmds=r.GPUStatsEnabled 1,r.GPUCsvStatsEnabled 1,csv.CompressionMode 0,csvprofile start"]
import game; "--parse" in sys.argv or game.run(cmd)
new = [str(O / f"{label}.csv")] if "--parse" in sys.argv else sorted(set(glob.glob(str(prof / "*.csv"))) - before, key=os.path.getmtime)
if not new: sys.exit("no csv")
rows = list(csv.reader(open(new[-1], newline="", encoding="utf-8", errors="replace"))); head = rows[0]; data = [q for q in rows[1:] if len(q) >= len(head) - 1 and q and q[0] != "EVENTS"]
def num(s):
    try: return float(s)
    except ValueError: return None
data = [q for q in data if num(q[1]) is not None]; N = 840 if WALK else 60 * len(NAMES); data = data if not WALK else data[-N - 2:]; res = {}
if WALK:
    for n, a, b in (("Meadow", 30, 360), ("Forest", 510, 840)):
        for h in ("GameThreadTime", "GPUTime", "RenderThreadTime"):
            v = sorted(num(q[head.index(h)]) or 0 for q in data[a:b]); print(f"walk {n:7s} {h:17s} median {v[len(v) // 2]:6.2f} 95% {v[int(len(v) * .95)]:6.2f} worst {v[-1]:6.2f} ms")
    shutil.move(new[-1], O / f"{label}.csv"); sys.exit()
for i, n in enumerate(NAMES):
    x, y = c.place(n)[:2]; ix, iy = head.index("View/PosX"), head.index("View/PosY"); seg = [q for q in data if abs(num(q[ix]) - x * 100) < 5 and abs(num(q[iy]) - y * 100) < 5]; seg = seg[len(seg) // 3:]; d = {}      # rows found by the camera place
    if not seg: print(n, "no frames"); continue
    for j, h in enumerate(head):
        v = [num(q[j]) for q in seg if j < len(q)]; v = [a for a in v if a is not None]
        if v: d[h] = round(statistics.median(v), 3)
    res[n] = d; cats = {k[4:]: v for k, v in d.items() if k.startswith("GPU/") and k.count("/") == 1 and v > .15}; top = sorted(cats.items(), key=lambda a: -a[1])[:13]
    print(f"{n:11s} GPU {d.get('GPUTime', 0):6.2f} GT {d.get('GameThreadTime', 0):5.2f} | " + " ".join(f"{k} {v:.2f}" for k, v in top))
json.dump(res, open(O / f"{label}.json", "w")); "--parse" in sys.argv or shutil.move(new[-1], O / f"{label}.csv")
