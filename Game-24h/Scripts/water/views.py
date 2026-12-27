"""Many proof pictures of the water in ONE game run (the queue for the game is long). Needs Nature/NatureTour.cpp (-LookTour=) in the sandbox.
python Scripts/water/views.py <outdir> [--sb wat] [--res 1600x900] [--every 2.5] L8 L12 S8 R17 ...      names = VIEWS below x hour, season, weather
<view><hour>[season][weather]: L8 = Lake at 8 summer clear, R17.8a = River autumn, L17wS = Lake winter snow, L7F = fog, L12R = rain. Views: V. Writes <outdir>/<name>.png and prints ms of the GPU per view."""
import json, os, re, subprocess, sys, glob
V = {"L": dict(place="Lake"), "R": dict(place="River"), "C": dict(place="Camp"),
     "Ls": dict(pos=[-179.6, -265.0, 1.6], rot=[-13, 199], fov=70), "Lsun": dict(pos=[-179.6, -265.0, 1.6], rot=[-5, 150], fov=70), "Ld": dict(pos=[-182, -266, 1.3], rot=[-32, 215], fov=60),
     "Li": dict(pos=[-176.5, -264.0, 1.7], rot=[-9, 205], fov=62),      # ice at the shore
     "Rs": dict(pos=[739.5, 723.9, 1.6], rot=[-10, 230], fov=70), "Rr": dict(pos=[748, 722, 1.6], rot=[-12, 320], fov=70), "Rd": dict(pos=[738, 721, 1.4], rot=[-32, 245], fov=60)}
S = {"": "Summer", "a": "Autumn", "w": "Winter", "p": "Spring"}; WE = {"": "Clear", "F": "Fog", "R": "Rain", "T": "Storm", "S": "Snow"}
def main():
    a = sys.argv[1:]; o = dict(sb="wat", res="1600x900", every="2.5")
    for k in o:
        if "--" + k in a: i = a.index("--" + k); o[k] = a[i + 1]; del a[i:i + 2]
    out = a[0]; os.makedirs(out, exist_ok=True); shots = []
    for n in a[1:]:
        n, _, cm = n.partition("="); n, _, tag = n.partition("-")                    # L8-thick=r.X 1;r.Y 2 : console commands before this picture (they stay for the next ones)
        v, h, s, w = re.match(r"([A-Z][a-z]*)([\d.]+)([awp]?)([FRTS]?)$", n).groups(); shots.append(dict(name=n + ("-" + tag if tag else ""), cmd=[c for c in cm.split(";") if c], hour=float(h), season=S[s], weather=WE[w], **V[v]))
    t = os.path.abspath(f"{out}/_tour.json").replace("\\", "/"); json.dump({"shots": shots}, open(t, "w"))
    r = subprocess.run([sys.executable, "Tools/game.py", "--sb", o["sb"], "--log", "--", "-Scene=World", "-Place=Lake", "-Hour=8", "-Season=Summer", "-Weather=Clear", f"-LookTour={t}", "-Seed=7", "-HUD=0", "-FPS=30", f"-Res={o['res']}",
                        "-Warmup=4", f"-ShotEvery={o['every']}", f"-Seconds={float(o['every']) * (len(shots) - 1) + 0.1:.2f}", f"-Shot={out}/_s.png"], capture_output=True, text=True, errors="replace")
    for l in r.stdout.splitlines():
        if "[Tour]" in l or "rror" in l: print(l[:170])
    for i, s in enumerate(shots):
        f = f"{out}/_s_{i:03d}.png"
        if len(shots) == 1 and not os.path.exists(f): f = f"{out}/_s.png"
        if os.path.exists(f): os.replace(f, f"{out}/{s['name']}.png")
        else: print("missing", s["name"])
    print("rc", r.returncode, (r.stdout.strip().splitlines() or [""])[-1][:80])
main()
