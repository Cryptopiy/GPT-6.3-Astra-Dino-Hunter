"""Many scenes in one start of the real game (one place in the queue instead of ten). Docs/EVENTS.md

    python Scripts/ai/probe.py jobs.json --out p1 [--sb liv] [--res 640x360] [--every 2] [--fps 20]
    python Scripts/ai/probe.py --read p1 [--scene rex33] [--full]        events again;   --sheet p1 --scene rex33 [--t 40-90]   pictures as one sheet
jobs.json: {"rex33": [200, "-Scene=Hunt -Species=... -Seed=33"], ...}; seconds, command line of the scene. Pictures: Work/ai/probe/<out>/s_NNN.png, number x every = time.
Close to a fresh start with the same line, not the same: wind and textures are already running. Prove a found seed once more with the plain command.
"""
import argparse, json, re, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; F = ROOT / "Work/ai/probe"
SKIP = {"rifle", "trail", "blood_seen", "step", "thunder"}

def scenes(o):
    """from the log: it is there even when a run was cut off; the name of the species comes with the first event that knows it"""
    out = {}; cur = None; fps = json.loads((F / o / "every.json").read_text())[1]; who = {}
    for l in (F / o / "log.txt").read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.search(r"LogDino: event (\S+) (.*?) at frame (-?\d+) \((-?[\d.]+), (-?[\d.]+), (-?[\d.]+)\) ?(\{.*\})?", l)
        if not m: continue
        try: d = json.loads(m[7] or "{}")
        except ValueError: d = {"raw": m[7]}
        e = {"type": m[1], "who": m[2], "t": int(m[3]) / fps, "pos": [float(m[4]), float(m[5])], "data": d}
        if m[1] == "probe": cur = d["scene"]; out[cur] = [e["t"], []]
        elif cur: out[cur][1].append(e)
    return out

def read(o, scene="", full=False):
    for k, (t0, E) in scenes(o).items():
        if scene and k != scene: continue
        print(f"===== {k} (from {t0:.1f} s)")
        for e in E:
            if e["type"] in SKIP and not full: continue
            x = json.dumps(e.get("data", {}), ensure_ascii=False).replace('"', "")
            print(f"{e['t']-t0:7.1f} {str(e.get('species') or e.get('who'))[:9]:9s} {e['type']:12s} {x[:140]}  ({e['pos'][0]/100:.0f},{e['pos'][1]/100:.0f})")

def sheet(o, scene, t, cols):
    S = scenes(o); every = json.loads((F / o / "every.json").read_text())[0]; t0 = S[scene][0]; lo, hi = [float(v) for v in t.split("-")]; P = []
    n = int((t0 + lo) / every)
    if (F / o / "s.mp4").exists():
        k = min(40, int((hi - lo) / every) + 1); out = F / o / f"sheet_{scene}.png"; rows = -(-k // cols)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(t0 + lo), "-t", str(k * every), "-i", str(F / o / "s.mp4"), "-vf", f"fps=1/{every},scale=480:-1,tile={cols}x{rows}", "-frames:v", "1", str(out)]); print(out); return
    while n * every <= t0 + hi:
        p = F / o / f"s_{n:03d}.png"; n += 1
        if p.exists() and (n - 1) * every >= t0 + lo: P.append(str(p))
    out = F / o / f"sheet_{scene}.png"; subprocess.run([sys.executable, "Tools/sheet.py", str(out), "--w", "480", "--cols", str(cols), *P], cwd=ROOT); print(out)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A = ap.add_argument
    A("jobs", nargs="?"); A("--out", default="p"); A("--sb", default="liv"); A("--res", default="640x360"); A("--every", type=float, default=2); A("--fps", type=int, default=20); A("--read"); A("--sheet"); A("--scene", default=""); A("--full", action="store_true"); A("--t", default="0-999"); A("--cols", type=int, default=5); A("--record", action="store_true", help="a clip with sound instead of pictures; --sheet and --sound read it"); a = ap.parse_args()
    if a.read: read(a.read, a.scene, a.full); sys.exit()
    if a.sheet: sheet(a.sheet, a.scene, a.t, a.cols); sys.exit()
    J = json.loads(Path(a.jobs).read_text(encoding="utf-8")); o = F / a.out; o.mkdir(parents=True, exist_ok=True); [p.unlink() for p in o.glob("s*")]
    (o / "jobs.txt").write_text("\n".join(f"{v[0]}|{k}|{v[1]}" for k, v in J.items()), encoding="utf-8"); (o / "every.json").write_text(json.dumps([a.every, a.fps])); first = next(iter(J.values()))[1]; total = sum(v[0] for v in J.values())
    cut = lambda s: " ".join(x for x in s.split() if not x.lower().startswith(("-seconds", "-shot", "-fps", "-res")))
    t = time.time(); r = subprocess.run([sys.executable, "Tools/game.py", *(["--sb", a.sb] if a.sb else []), "--show", "12", "--", *cut(first).split(), "-HUD=0", "-Warmup=1", f"-Res={a.res}", f"-FPS={a.fps}", *([] if a.record else [f"-ShotEvery={a.every}"]), f"-Seconds={total + 5:.0f}",
        "-AIProbe", "-dpcvars=r.Streaming.PoolSize=900,r.Shadow.Virtual.MaxPhysicalPages=1536,r.Nanite.Streaming.StreamingPoolSize=300", f"-Record=Work/ai/probe/{a.out}/s.mp4" if a.record else f"-Shot=Work/ai/probe/{a.out}/s.png"], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    shutil.copy(ROOT / "Work/logs" / f"game_{a.sb or 'main'}.log", o / "log.txt")
    print("exit", r.returncode, f"{time.time()-t:.0f} s"); print(r.stdout.decode("utf-8", "replace")[-1200:]); read(a.out)
