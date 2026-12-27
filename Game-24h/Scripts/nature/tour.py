"""One start of the game, many pictures: python Scripts/nature/tour.py <tour.json> <out folder> [--sb lit] [--step 2.5] [--res 1280x720] [--fps 30] [--cols 3] [--only text] [-- extra game args]
tour.json: {"args": ["-Scene=World", ...], "shots": [{"name", "place" or "pos" [m, m, m above the ground] + "rot" [pitch, yaw] + "fov", "hour", "season", "weather", "cmd": ["dino.Tune Bias 0.5", "r.X 1"]}]}
A step without a camera keeps the camera of the scene. State is kept from step to step. Prints GPU ms, mean brightness, share of crushed and blown pixels, shade percentile; writes <out>/sheet.png."""
import os, sys, time, json, subprocess, re, argparse, shutil
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # half a gigabyte less while it waits in the queue
from pathlib import Path
import numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parents[2]


def stats(f):
    a = np.asarray(Image.open(f).convert("RGB"), np.float32) / 255; l = a @ np.array([.2126, .7152, .0722], np.float32)
    p = np.percentile(l, [2, 10, 25, 50, 75, 90, 98]) * 255; d = a[(l > np.percentile(l, 10)) & (l < np.percentile(l, 40))].mean(0)
    return "mean %3d  p2-98 %s  black %4.1f%%  white %4.1f%%  shade rgb %3d %3d %3d" % (l.mean() * 255, " ".join("%3d" % x for x in p), (l < 6 / 255).mean() * 100, (a.min(2) > .975).mean() * 100, *(d * 255))


def main():
    argv = sys.argv[1:]; extra = []
    if "--" in argv: i = argv.index("--"); extra = argv[i + 1:]; argv = argv[:i]
    ap = argparse.ArgumentParser(); ap.add_argument("tour"); ap.add_argument("out"); ap.add_argument("--sb", default="lit"); ap.add_argument("--step", type=float, default=2.5); ap.add_argument("--res", default="1280x720"); ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--cols", type=int, default=3); ap.add_argument("--only"); ap.add_argument("--w", type=int, default=760); a = ap.parse_args(argv)
    T = json.load(open(a.tour, encoding="utf-8")); S = [x for x in T["shots"] if not a.only or a.only in x["name"]]; T["shots"] = S; out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("_s_*"): f.unlink()
    run = out / "_tour.json"; run.write_text(json.dumps(T), encoding="utf-8")
    base = ["-Seed=7", "-HUD=0"] + T.get("args", ["-Scene=World", "-Place=Lake"])
    cmd = [sys.executable, str(ROOT / "Tools/game.py")] + (["--packaged"] if a.sb == "packaged" else ["--packaged", "--exe", str(ROOT / os.environ.get("DINO_EXE", "Work/testbuild/Windows/DinoHunter.exe"))] if a.sb == "testbuild" else ["--sb", a.sb]) + ["--timeout", "900", "--show", "12", "--"] + base + [f"-Res={a.res}", f"-FPS={a.fps}", "-Warmup=4", f"-ShotEvery={a.step}", f"-Seconds={a.step * (len(S) - 1) + .1:.3f}", f"-Shot={out}/_s.png".replace("\\", "/"), f"-LookTour={run}".replace("\\", "/")] + extra
    for k in range(30):
        r = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        if "Not enough resources" not in r.stdout: break
        time.sleep(25)  # other people's jobs hold the memory
    if r.returncode: print(r.stdout[-2500:])
    m = re.search(r"^exit \S+ \d+ s, log (.+)$", r.stdout, re.M); log = Path(m[1].strip() if m else ROOT / "Work/logs" / f"game_{a.sb}.log").read_text(errors="replace")
    gpu = {int(m[1]): m[2] for m in re.finditer(r"\[Tour\] (\d+) gpu ([\d.]+) ms", log)}; info = {int(m[1]): m[2] for m in re.finditer(r"\[Tour\] (\d+) \S*: (canopy.*)", log)}
    files = []
    for i, s in enumerate(S):
        f = out / f"_s_{i:03d}.png"
        if not f.exists(): print("MISSING", s["name"]); continue
        g = out / (s["name"] + ".png"); shutil.move(f, g); files.append(str(g)); print(f"{s['name']:28s} gpu {gpu.get(i, '   -'):>6}  {stats(g)}  | {info.get(i, '')}")
    for m in re.finditer(r"(Error: .*(?:Shader|shader|Material).*)", log): print(m[1][:200]); break
    if files: subprocess.run([sys.executable, str(ROOT / "Tools/sheet.py"), str(out / "sheet.png"), "--w", str(a.w), "--cols", str(a.cols)] + files)


if __name__ == "__main__": main()
