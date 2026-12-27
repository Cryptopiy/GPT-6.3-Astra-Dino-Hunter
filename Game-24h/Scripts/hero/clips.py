"""python Scripts/hero/clips.py <out folder> [style01 style02 ...] [--sb hra]: records the staged scenes of Content/Data/sets.json in one start, 2560x1440 at 60, and cuts one 6 s clip out of it for each (3 s of every scene are for settling).
Frames for the eye: <out>/<name>_0..5.png and frames.png; pictures: <out>/<name>.png taken from the running game with --shots"""
import sys, json, subprocess, shutil; from pathlib import Path
R = Path(__file__).resolve().parents[2]; a = sys.argv[1:]; sb = a.pop(a.index("--sb") + 1) if "--sb" in a else None; shots = "--shots" in a; a = [x for x in a if x[:2] != "--"]
out = (R / a[0]).resolve(); out.mkdir(parents=True, exist_ok=True); N = a[1:] or ["style01", "style10", "style04", "style03", "style02", "style07", "style06", "style05"]   # the hunter's scenes first, the night last
S = json.loads((R / "Content/Data/sets.json").read_text(encoding="utf-8")); p = lambda n: str(out / n).replace("\\", "/"); STEP = 9
for i, n in enumerate(N):
    S[n]["forest"] = str(R / "Content" / S[n]["forest"]).replace("\\", "/")
    if "camera" in S[n]:
        if shots: S[n]["camera"]["keys"] = S[n]["camera"]["keys"][:1]
        for k in S[n]["camera"]["keys"]: k["t"] += i * STEP + 3
(out / "_sets.json").write_text(json.dumps(S), encoding="utf-8"); T = N if shots else N[:1] + N   # step 1 of a tour is the warm-up: a recording goes on to step 2 with its first frame
(out / "_tour.json").write_text(json.dumps(dict(shots=[dict(name=n, cmd=["dino.Set " + n]) for n in T])))
who = ["--sb", sb] if sb else ["--packaged", "--exe", str(R / "Work/autbuild/Windows/DinoHunter.exe")]
cmd = [sys.executable, "Tools/game.py", *who, "--timeout", "1500", "--show", "12", "--", "-Scene=Showcase", "-Set=" + N[0], "-SetFile=" + p("_sets.json"), "-LookTour=" + p("_tour.json"), "-Seed=7", "-HUD=0", "-Res=2560x1440"]
cmd += ["-FPS=30", "-Warmup=6", "-ShotEvery=6", f"-Seconds={6 * (len(N) - 1) + .1:.1f}", "-Shot=" + p("_s.png")] if shots else ["-FPS=60", "-Warmup=3", f"-ShotEvery={STEP}", f"-Seconds={STEP * len(N)}", "-Record=" + p("all")]
r = subprocess.run(cmd, cwd=R, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace"); print(r.stdout[-1500:])
if shots:
    for i, n in enumerate(N):
        if (out / f"_s_{i:03d}.png").exists(): shutil.move(out / f"_s_{i:03d}.png", out / f"{n}.png")
    sys.exit()
sys.path.insert(0, str(R / "Tools")); ff = next((str(q) for q in [R / "Tools/ffmpeg.exe"] if q.exists()), "ffmpeg"); F = []
for i, n in enumerate(N):
    subprocess.run([ff, "-v", "error", "-y", "-ss", str(i * STEP + 3), "-t", "6", "-i", p("all.mp4"), "-c", "copy", p(n + ".mp4")])
    for k in range(6): subprocess.run([ff, "-v", "error", "-y", "-ss", f"{i * STEP + 3 + k * 1.15:.2f}", "-i", p("all.mp4"), "-frames:v", "1", "-vf", "scale=1280:-1", p(f"{n}_{k}.png")]); F.append(p(f"{n}_{k}.png"))
subprocess.run([sys.executable, "Tools/sheet.py", p("frames.png"), "--w", "420", "--cols", "6"] + F, cwd=R)
