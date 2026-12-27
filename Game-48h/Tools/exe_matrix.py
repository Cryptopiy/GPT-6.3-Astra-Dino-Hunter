"""Every command-line parameter of the packaged game in real runs, with contact sheets to look at.

    python Tools/exe_matrix.py                      all runs (about an hour)
    python Tools/exe_matrix.py hunt_rex free_river  only these (a trailing * matches a group)
    python Tools/exe_matrix.py --failed             those that did not pass last time
    python Tools/exe_matrix.py --report             table and coverage from the saved results
Frames go to _scratch/exe/<run>, sheets to _scratch/exe/<run>.jpg, results to Docs/tests/exe_matrix.json.
A run passes when the game ended by itself with code 0, wrote the expected frames and no error line. How the picture looks is judged by eye:
write the verdict with --seen <run> "text".
"""
import argparse
import fnmatch
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_scratch/exe"
DB = ROOT / "Docs/tests/exe_matrix.json"
# name: (arguments, seconds, seconds between frames)
R = {
    "menu": ("", 0, 0),
    "hunt_trike": ("-Scene=Hunt -Species=Triceratops -Count=3 -Distance=55 -Place=River -Hour=17.6 -Weather=Clear -Season=Autumn -Seed=4 -Camera=Player -AutoPlay=Hunt -HUD=0", 45, 3),
    "hunt_para": ("-Scene=Hunt -Species=Parasaurolophus -Count=5 -Distance=60 -Place=Meadow -Hour=8.5 -Weather=Clear -Season=Spring -Seed=1 -Camera=Player -AutoPlay=Stalk -HUD=1", 40, 3),
    "hunt_rex": ("-Scene=Hunt -Species=TRex -Count=1 -Distance=60 -Place=River -Hour=13 -Weather=Storm -Season=Summer -Seed=7 -Camera=Player -AutoPlay=Hunt -HUD=0", 40, 3),
    "hunt_deino": ("-Scene=Hunt -Species=Deinonychus -Count=3 -Distance=45 -Place=OldForest -Hour=19.4 -Weather=Rain -Season=Summer -Seed=5 -Camera=Player -AutoPlay=Shoot -HUD=0", 30, 3),
    "hunt_pachy": ("-Scene=Hunt -Species=Pachycephalosaurus -Count=4 -Distance=60 -Place=AspenSlope -Hour=8.2 -Weather=Clear -Season=Autumn -Seed=3 -Camera=Scope -HUD=0", 16, 2),
    "hunt_anky": ("-Scene=Hunt -Species=Ankylosaurus -Count=1 -Distance=40 -Place=AspenSlope -Hour=12 -Weather=Clear -Season=Summer -Seed=2 -Camera=Player -AutoPlay=Hunt -HUD=0", 40, 3),
    "hunt_galli": ("-Scene=Hunt -Species=Gallimimus -Count=10 -Distance=60 -Place=Meadow -Hour=10 -Weather=Clear -Season=Summer -Seed=9 -Camera=Player -AutoPlay=Hunt -HUD=0", 40, 3),
    "follow_galli": ("-Scene=Hunt -Species=Gallimimus -Count=12 -Distance=60 -Place=Meadow -Hour=16.5 -Weather=Clear -Season=Spring -Seed=9 -Camera=Follow -AutoPlay=Shoot -HUD=0", 24, 2),
    "bullet": ("-Scene=Hunt -Species=Triceratops -Count=2 -Distance=190 -Place=Meadow -Hour=11 -Weather=Clear -Season=Summer -Seed=8 -Camera=Bullet -AutoPlay=Shoot -HUD=0", 16, 1),
    "reload": ("-Scene=Hunt -Species=Parasaurolophus -Count=2 -Distance=150 -Place=River -Hour=9 -Weather=Clear -Season=Summer -Seed=1 -Camera=Player -AutoPlay=Reload -HUD=1", 22, 1.5),
    # the commands promised in COMMANDS.md, word for word
    "event_carcass": ("-Scene=Hunt -Event=RexCarcass -Seed=10 -Camera=Player -AutoPlay=Hunt -HUD=0", 130, 6),
    "event_carcass7": ("-Scene=Hunt -Event=RexCarcass -Seed=7 -Camera=Player -AutoPlay=Hunt -HUD=0", 130, 6),
    "event_charge": ("-Scene=Hunt -Event=TrikeCharge -Seed=3 -Camera=Player -AutoPlay=Hunt -HUD=0", 45, 3),
    "event_rush": ("-Scene=Hunt -Event=GalliRush -Seed=9 -Camera=Player -AutoPlay=Hunt -HUD=0", 22, 1.5),
    "event_rush3": ("-Scene=Hunt -Event=GalliRush -Seed=3 -Camera=Player -AutoPlay=Hunt -HUD=0", 50, 3),
    "event_trail": ("-Scene=Hunt -Event=RaptorTrail -Seed=1 -Camera=Player -AutoPlay=Walk -HUD=0", 75, 4),
    "event_trail8": ("-Scene=Hunt -Event=RaptorTrail -Seed=8 -Camera=Player -AutoPlay=Walk -HUD=0", 30, 2),
    "event_storm": ("-Scene=Hunt -Event=StormShadow -Seed=9 -Camera=Player -AutoPlay=Hunt -HUD=0", 48, 3),
    "event_storm12": ("-Scene=Hunt -Event=StormShadow -Seed=12 -Camera=Player -AutoPlay=Hunt -HUD=0", 40, 3),
    "event_chase": ("-Scene=Hunt -Event=RexChase -Seed=1 -Camera=Player -AutoPlay=Hunt -HUD=0", 45, 3),
    "event_chase_follow": ("-Scene=Hunt -Event=RexChase -Seed=4 -Camera=Follow -HUD=0", 45, 3),
    **{f"show_{n.lower()}": (f"-Scene=Showcase -Species={n} -Place={p} -Hour={h} -Weather=Clear -Season=Summer -Camera={c} -HUD=0", 20, 2) for n, p, h, c in (
        ("Triceratops", "River", 9, "Orbit"), ("Parasaurolophus", "Lake", 7.5, "Orbit"), ("TRex", "Meadow", 17.5, "Follow"), ("Deinonychus", "OldForest", 17.5, "Orbit"),
        ("Pachycephalosaurus", "AspenSlope", 9, "Follow"), ("Ankylosaurus", "Meadow", 11, "Orbit"), ("Gallimimus", "Meadow", 9, "Orbit"))},
    "show_rifle": ("-Scene=Showcase -Species=Rifle -Place=Lake -Hour=9 -Weather=Clear -Season=Summer -HUD=0", 60, 3),
    **{f"var_{s.lower()}_{v.lower()}": (f"-Scene=Showcase -Species={s} -Variant={v} -Place={'Meadow' if s == 'Gallimimus' else 'River'} -Hour=10 -Weather=Clear -Season=Summer -Camera=Orbit -ColorVariant={k} -HUD=0", 8, 2) for s, v, k in (
        ("Triceratops", "Juvenile", 1), ("Triceratops", "OldBull", 0), ("Parasaurolophus", "Juvenile", 2), ("TRex", "OldBull", 0), ("Pachycephalosaurus", "Female", 3), ("Ankylosaurus", "OldBull", 0), ("Gallimimus", "Juvenile", 1))},
    **{f"act_{n}": (f"-Scene=Showcase -Species={s} -Event={e} -Place={p} -Hour={h} -Weather=Clear -Season={y} -Camera=Orbit -HUD=0", 11, 1) for n, s, e, p, h, y in (
        ("look", "Pachycephalosaurus", "LookAround", "River", 16.9, "Summer"), ("drink", "Deinonychus", "Drink", "River", 16.18, "Summer"),
        ("rearup", "Parasaurolophus", "RearUp", "Lake", 8, "Spring"), ("call", "Parasaurolophus", "Call", "Meadow", 9, "Summer"),
        ("threat", "Ankylosaurus", "Threat", "AspenSlope", 10, "Autumn"), ("attack", "Ankylosaurus", "Attack", "AspenSlope", 10, "Autumn"))},
    "world_para": ("-Scene=World -Species=Parasaurolophus -Place=Lake -Hour=7.5 -Weather=Fog -Season=Spring -Camera=Follow -HUD=0", 20, 2),
    "path_file": ("-Scene=World -Place=Lake -Hour=18.5 -Weather=Clear -Season=Autumn -Camera=Free -CameraPath=Docs/tests/own_path.json -HUD=0", 10, 2),
    "walk_lake_winter": ("-Scene=World -Place=Lake -Hour=16.2 -Weather=Snow -Season=Winter -Seed=2 -Camera=Player -AutoPlay=Walk -HUD=0", 24, 2),
    "walk_river_spring": ("-Scene=World -Place=River -Hour=12 -Weather=Rain -Season=Spring -Seed=3 -Camera=Player -AutoPlay=Walk -HUD=0", 24, 2),
    "walk_forest_fog": ("-Scene=World -Place=OldForest -Hour=8 -Weather=Fog -Season=Autumn -Seed=4 -Camera=Player -AutoPlay=Walk -HUD=0", 24, 2),
    "walk_forest_day": ("-Scene=World -Place=OldForest -Hour=11 -Weather=Clear -Season=Summer -Seed=5 -Camera=Player -AutoPlay=Walk -HUD=0", 24, 2),
    "walk_aspen": ("-Scene=World -Place=AspenSlope -Hour=9 -Weather=Clear -Season=Summer -Seed=6 -Camera=Player -AutoPlay=Walk -HUD=0", 24, 2),
    "walk_meadow": ("-Scene=World -Place=Meadow -Hour=14 -Weather=Clear -Season=Spring -Seed=7 -Camera=Player -AutoPlay=Walk -HUD=0", 24, 2),
    "walk_camp": ("-Scene=World -Place=Camp -Hour=20 -Weather=Clear -Season=Summer -Seed=8 -Camera=Player -AutoPlay=Walk -HUD=0", 20, 2),
    **{f"free_{p.lower()}": (f"-Scene=World -Place={p} -Hour={h} -Weather=Clear -Season={s} -Camera=Free -CameraPath={p} -HUD=0", 30, 3) for p, h, s in (
        ("Lake", 6.6, "Spring"), ("River", 13, "Summer"), ("OldForest", 10, "Summer"), ("AspenSlope", 16.5, "Autumn"), ("Meadow", 9, "Summer"), ("Camp", 7.6, "Summer"))},
    "camp_table": ("-Scene=Camp -Event=Table -Hour=7.6 -Weather=Clear -Season=Summer -HUD=0", 6, 2),
    "camp_night": ("-Scene=Camp -Event=Table -Hour=23 -Weather=Clear -Season=Summer -HUD=0", 8, 2),
    "camp_standing": ("-Scene=Camp -Event=Standing -Hour=20.4 -Weather=Clear -Season=Autumn -HUD=1", 6, 2),
    "camp_rest": ("-Scene=Camp -Event=Rest -Hour=21 -RestHour=8 -RestWeather=Snow -RestSeason=Winter -HUD=0", 26, 2),
    "camp_restmenu": ("-Scene=Camp -Event=RestMenu -Hour=5.5 -HUD=1", 5, 2),
    "camp_journal": ("-Scene=Camp -Event=Journal -Species=TRex -Hour=10 -HUD=1", 5, 2),
    "lapse_day": ("-Scene=Timelapse -Timelapse=Day -Season=Summer -HUD=0", 24, 1.5),
    "lapse_seasons": ("-Scene=Timelapse -Timelapse=Seasons -HUD=0", 24, 1.5),
    "lapse_meadow": ("-Scene=Timelapse -Timelapse=Day -Place=Meadow -Season=Autumn -HUD=0", 16, 1.5),
}
RECORD = {   # clips with sound at full size
    "rec_hunt": ("-Scene=Hunt -Event=TrikeCharge -Seed=3 -Camera=Player -AutoPlay=Hunt -HUD=0", 20),
    "rec_lake": ("-Scene=World -Place=Lake -Hour=6.6 -Weather=Clear -Season=Spring -Camera=Free -HUD=0", 8),
    "rec_cuts": ("-Scene=Showcase -Species=TRex -Place=Meadow -Hour=17.5 -Weather=Clear -Season=Summer -HUD=0", 14),
}
BAD = re.compile(r"Unknown value|Fatal error|LogDino\w*: Error:|Assertion failed|Ensure condition failed|Unhandled Exception")


def sheet(name):
    files = sorted((OUT / name).glob("*.png"))
    if not files:
        return 0
    cols = min(5, len(files))
    w = 1900 // cols
    h = w * 9 // 16
    s = Image.new("RGB", (cols * (w + 2), (len(files) + cols - 1) // cols * (h + 2)))
    d = ImageDraw.Draw(s)
    for i, f in enumerate(files):
        im = Image.open(f).convert("RGB").resize((w, h), Image.LANCZOS)
        x, y = i % cols * (w + 2), i // cols * (h + 2)
        s.paste(im, (x, y))
        d.text((x + 4, y + 3), f.stem.split("_")[-1], fill=(255, 255, 0))
    s.save(OUT / f"{name}.jpg", quality=86)
    return len(files)


def start(name, extra, res, timeout):
    t = time.time()
    cmd = [sys.executable, "Tools/ue.py", "--log", f"exe_{name}", "--res", res, "--timeout", str(timeout), "exe", *extra]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    log = ROOT / f"DinoHunter/Saved/Logs/exe_{name}.log"
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines() if log.is_file() and log.stat().st_mtime > t - 2 else []
    return dict(code=p.returncode, wall=round(time.time() - t), errors=[x[-220:] for x in lines if BAD.search(x)][:6], log=log.relative_to(ROOT).as_posix(),
                events=[m.group(1) for m in (re.search(r"\[event ([^\]]+\][^\r\n]{0,60})", x) for x in lines) if m][:40])


def run(name, res):
    if name in RECORD:
        args, sec = RECORD[name]
        clip = f"_scratch/exe/clips/{name}"
        r = start(name, args.split() + [f"-Seconds={sec}", f"-Record={clip}"], "2560x1440", 2400)
        f = ROOT / f"{clip}.mp4"
        r["frames"] = int(f.is_file() and f.stat().st_mtime > time.time() - 3600)
        if f.is_file():
            q = subprocess.run([sys.executable, "Tools/check_clip.py", str(f)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
            r["clip"] = (q.stdout + q.stderr).strip()[-900:]
            r["code"] = r["code"] or q.returncode
        want = 1
    else:
        args, sec, every = R[name]
        shutil.rmtree(OUT / name, ignore_errors=True)
        if name == "menu":
            r = start(name, ["-Snap=_scratch/exe/menu", "-SnapEvery=2", "-Seconds=8"], res, 400)
            want = 3
        else:
            r = start(name, args.split() + [f"-Seconds={sec}", f"-Snap=_scratch/exe/{name}", f"-SnapEvery={every}"], res, 900)
            want = int(sec / every)
        r["frames"] = sheet(name)
    r["args"] = args
    r["ok"] = r["code"] == 0 and not r["errors"] and r["frames"] >= want
    return r


def load():
    return json.loads(DB.read_text(encoding="utf-8")) if DB.is_file() else {}


def save(db):
    DB.write_text(json.dumps(db, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")


def report(db):
    seen = {}
    for n, r in db.items():
        if r.get("ok"):
            for k, v in re.findall(r"-(\w+)=(\S+)", r["args"]):
                seen.setdefault(k, set()).add(v)
    for n in [*R, *RECORD]:
        r = db.get(n)
        print(f"{n:28}", "not run" if not r else f"{'ok  ' if r['ok'] else 'FAIL'} {r['frames']:3} frames {r['wall']:4} s  {r.get('seen', '')} {' | '.join(r['errors'])[:160]}")
    want = dict(Scene="Hunt World Showcase Camp Timelapse", Species="Triceratops Parasaurolophus TRex Deinonychus Pachycephalosaurus Ankylosaurus Gallimimus Rifle",
                Place="Lake River OldForest AspenSlope Meadow Camp", Weather="Clear Fog Rain Storm Snow", Season="Spring Summer Autumn Winter",
                Camera="Player Free Follow Orbit Scope Bullet", AutoPlay="Walk Stalk Hunt Shoot Reload", HUD="0 1", Timelapse="Day Seasons",
                Event="RexCarcass TrikeCharge GalliRush RaptorTrail StormShadow RexChase Table Standing Rest RestMenu Journal LookAround Drink RearUp Call Threat Attack",
                Variant="Juvenile OldBull Female", ColorVariant="0 1 2 3", CameraPath="Lake River OldForest AspenSlope Meadow Camp")
    for k, v in want.items():
        miss = [x for x in v.split() if x not in seen.get(k, set())]
        print(f"-{k:10}", "all values seen" if not miss else f"missing: {' '.join(miss)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*")
    ap.add_argument("--failed", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--seen", nargs=2, metavar=("RUN", "TEXT"))
    ap.add_argument("--res", default="1280x720")
    a = ap.parse_args()
    db = load()
    if a.seen:
        db[a.seen[0]]["seen"] = a.seen[1]
        save(db)
    elif not a.report:
        every = [*R, *RECORD]
        todo = [n for n in every if not db.get(n, {}).get("ok")] if a.failed else [n for n in every if any(fnmatch.fnmatch(n, p) for p in a.names)] if a.names else every
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "clips").mkdir(exist_ok=True)
        for n in todo:
            r = run(n, a.res)
            db = load()   # after the run: a verdict may have been written meanwhile
            db[n] = r
            save(db)
            print(n, "ok" if db[n]["ok"] else "FAIL", db[n]["frames"], "frames", db[n]["wall"], "s", *db[n]["errors"][:2], flush=True)
    if a.report:
        report(db)
