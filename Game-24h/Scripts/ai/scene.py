"""Command line scenes of the game in the fast simulation: how often does an event of TASK.md section 4 grow out of the given conditions?

    python Scripts/ai/fast.py build --sb liv
    python Scripts/ai/scene.py --name kill1 --place Stream --species Triceratops --count 1 --distance 35 --hour 19 --weather Clear --season Autumn --seeds 1-40 [--style 0] [--seconds 240] [--show 3]

style 0 = hunts (like -AutoPlay=Hunt), 2 = stands still, 3 = strolls (like -AutoPlay=Walk). --at x,y,yaw instead of --place.
Same places, wind, herds and characters as the game with the same seed; ways, shots and noises differ in detail, so read the rates, then prove a seed in the game.
"""
import argparse, json, subprocess, sys, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; W = ROOT / "Work/ai"
SEASON = {"Spring": .45, "Summer": 1.45, "Autumn": 2.5, "Winter": 3.5}

def dist(a, b): return ((a[0]-b[0])**2 + (a[1]-b[1])**2) ** .5

def events(d):
    """what of the six happened, with times and distances"""
    an = {a["i"]: a for a in d["animals"]}; L = d["log"]; T = d["tasks"]; out = {}; S = d["samples_t"]
    kill = next((l for l in L if l[2] == "shot" and "hits" in l[3]), None); dead = [l for l in L if l[2] == "dead"]
    rex = [i for i, a in an.items() if a["species"] == "TRex"]
    out["shot"] = next((l[0] for l in L if l[2] == "shot"), None); out["dead"] = min((l[0] for l in dead if an[l[1]]["group"] == d["group"]), default=None)
    man = lambda s: (s[2], s[3])
    if rex:
        r = rex[0]; tr = [(s[0], dist(man(s), q[1:3]), T[q[5]], q[4]) for s in S for q in s[7] if q[0] == r]
        out["rex0"] = round(tr[0][1]) if tr else None; k = min(tr, key=lambda x: x[1]) if tr else None
        if k: out["rexmin"] = (round(k[1]), round(k[0]))
        out["rex60"] = next((round(x[0]) for x in tr if x[1] < 60), None)
        e = next((l for l in L if l[1] == r and l[2] == "eat"), None); out["eats"] = round(e[0]) if e and "hunter" in e[3] else None
        t = next((l for l in L if l[1] == r and l[2] == "task" and "-> track" in l[3]), None); out["track"] = (round(t[0]), t[3].split(": ")[1]) if t else None
        c = [l for l in L if l[1] == r and l[2] == "rush"]; out["rush"] = [(round(l[0]), l[3]) for l in c][:3]
        pos = {s[0]: man(s) for s in S}; near = lambda l: round(dist(pos[min(pos, key=lambda t: abs(t - l[0]))], l[4:6]))
        q = [l for l in c if "man" not in l[3]]; out["drive"] = [(round(l[0]), l[3][3:], near(l)) for l in q][:3]
        k = [l for l in L if l[1] == r and "-> stalk" in l[3] and "man at" not in l[3]]; out["stalks"] = [(round(l[0]), l[3].split(": ")[1][:28], near(l)) for l in k][:3]
    out["warn"] = next((round(l[0]) for l in L if l[2] == "warn"), None)
    c = [l for l in L if l[2] == "charge"]; out["charge"] = [(round(l[0]), "bluff" if "bluff" in l[3] else "real") for l in c][:4]
    out["trunk"] = next((round(l[0]) for l in L if "trunk stops" in l[3]), None); out["hit"] = next((round(l[0]) for l in L if "hits the man" in l[3]), None)
    fl = [l for l in L if l[2] == "flee"]
    if fl and an[S[0][7][0][0]] and d["species"] == "Gallimimus":
        best = (1e9, 0)
        for s in S:
            for q in s[7]:
                if an[q[0]]["species"] == "Gallimimus" and T[q[5]] == "flee": best = min(best, (dist(man(s), q[1:3]), s[0]))
        out["flock"] = (round(best[0]), round(best[1]))
    dn = [i for i, a in an.items() if a["species"] == "Deinonychus"]
    sh = [(s[0], dist(man(s), q[1:3]), q[0]) for s in S for q in s[7] if q[0] in dn and T[q[5]] == "shadow"]
    if sh:
        out["shadow"] = dict(t0=round(sh[0][0]), secs=round(len(sh) * .5), near=round(min(x[1] for x in sh)), n=len({x[2] for x in sh}))
        trail = [(s[0], s[2], s[3]) for s in S]; on = 0
        for s in S:
            for q in s[7]:
                if q[0] in dn and T[q[5]] == "shadow" and any(t[0] < s[0] - 3 and dist(t[1:], q[1:3]) < 2.5 for t in trail[::3]): on += .5
        out["shadow"]["on_trail"] = round(on)
    dr = [l for l in L if l[2] == "outcome" and "strikes" in l[3]]
    if dr: out["strike"] = [(round(l[0]), an[l[1]]["species"], l[3][:40]) for l in dr][:3]
    out["dies"] = next((round(l[0]) for l in L if l[1] == -2 and "dies" in l[3]), None)
    return out

def run(a, lo, hi):
    P = json.loads((ROOT / "Content/Data/places.json").read_text())["spots"]; x, y, yaw = [float(v) for v in a.at.split(",")] if a.at else (P[a.place][0], P[a.place][1], P[a.place][3 - 1])
    if not a.at: yaw = P[a.place][2]
    out = W / "scene" / a.name; out.mkdir(parents=True, exist_ok=True); [f.unlink() for f in out.glob("*.json")]
    names = ["careful", "walker", "watcher", "stroller"]; run = []; step = max(1, (hi - lo + 1 + a.jobs - 1) // a.jobs)
    for f in range(lo, hi + 1, step):
        n = min(step, hi - f + 1); run.append(subprocess.Popen([str(W / "fast.exe"), str(ROOT).replace("\\", "/"), "-Mode=Scene", f"-X={x}", f"-Y={y}", f"-Yaw={yaw}", f"-Distance={a.distance}", f"-Count={a.count}", f"-Hour={a.hour}", f"-Weather={a.weather}", f"-Season={SEASON[a.season]}",
            f"-Species={a.species}", f"-Style={a.style}", f"-Seconds={a.seconds}", f"-First={f}", f"-Seeds={n}", f"-Out={out.as_posix()}"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT))
    for p in run: o = p.communicate()[0].decode("utf-8", "replace"); p.returncode and print("exit", p.returncode, o[-400:])
    return {s: json.loads((out / f"{a.species}_{names[a.style]}_{s:02d}.json").read_text(encoding="utf-8")) for s in range(lo, hi + 1) if (out / f"{a.species}_{names[a.style]}_{s:02d}.json").exists()}

def args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A = ap.add_argument
    A("--name", default="x"); A("--place", default="River"); A("--at", default=""); A("--species", default="Triceratops"); A("--count", type=int, default=0); A("--distance", type=float, default=60); A("--hour", type=float, default=9); A("--weather", default="Clear")
    A("--season", default="Summer"); A("--seeds", default="1-20"); A("--style", type=int, default=0); A("--seconds", type=float, default=240); A("--jobs", type=int, default=3); A("--show", type=int, default=0); A("--quiet", action="store_true"); A("--also", default="", help="species to list too"); return ap.parse_args(argv)

if __name__ == "__main__":
    a = args(); lo, hi = [int(v) for v in (a.seeds + "-" + a.seeds).split("-")[:2]]; R = run(a, lo, hi); n = max(1, len(R)); E = {s: events(d) for s, d in R.items()}
    if not a.quiet:
        for s, e in E.items(): print(s, " ".join(f"{k}={v}" for k, v in e.items() if v not in (None, [], {})))
    rate = lambda f: sum(bool(f(e)) for e in E.values()) / n
    print(f"rates of {n}: rex at the kill {rate(lambda e: e.get('eats')):.2f}, rex within 60 m {rate(lambda e: e.get('rex60')):.2f}, warn {rate(lambda e: e.get('warn')):.2f}, charge {rate(lambda e: e.get('charge')):.2f}, trunk {rate(lambda e: e.get('trunk')):.2f}, hit {rate(lambda e: e.get('hit')):.2f}, "
          f"flock < 25 m {rate(lambda e: e.get('flock') and e['flock'][0] < 25):.2f}, shadow > 20 s {rate(lambda e: e.get('shadow') and e['shadow']['secs'] > 20):.2f}, on the trail > 8 s {rate(lambda e: e.get('shadow') and e['shadow']['on_trail'] > 8):.2f}, strike {rate(lambda e: e.get('strike')):.2f}, rex drives a herd {rate(lambda e: e.get('drive')):.2f}, within 120 m {rate(lambda e: any(x[2] < 120 for x in e.get('drive') or [])):.2f}")
    if a.show and a.show in R:
        d = R[a.show]; an = {x["i"]: x["species"][:5] + str(x["id"]) for x in d["animals"]}; an[-2] = "HUNTER"
        for l in d["log"]:
            if l[1] == -2 or an[l[1]].startswith("TRex") or d["animals"][l[1]]["group"] == d["group"] or (a.also and d["animals"][l[1]]["species"].startswith(a.also)): print(f"{l[0]:7.1f} {an[l[1]]:9s} {l[2]:8s} {l[3]}  ({l[4]:.0f},{l[5]:.0f}) {l[6]:.2f}")
