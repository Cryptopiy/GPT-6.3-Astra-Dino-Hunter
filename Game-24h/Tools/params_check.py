"""Every command line parameter of TASK.md section 5, proven with the real packaged game.

    python Tools/params_check.py [--exe Work/testbuild/Windows/DinoHunter.exe] [--only 3,5] [--seconds 6] [--out Work/params]

A handful of short clips covers every value of every parameter (scene, species, place, weather, season, camera, autopilot, count, distance, hour, HUD, seed, seconds, record).
For each clip: exit code, size, frame count, sound level, events; then a sheet of frames per clip to look at. Summary: <out>/report.json and <out>/report.txt
"""
import argparse, json, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = [  # scene, species, count, distance, place, hour, weather, season, camera, autoplay, hud, extra
    ("Hunt", "TRex", 1, 60, "OldForest", "22", "Storm", "Summer", "Player", "Hunt", 0, ["-Seconds=20"]),
    ("Hunt", "Triceratops", 3, 50, "River", "7:30", "Fog", "Spring", "Scope", "Shoot", 1, []),
    ("Hunt", "Parasaurolophus", 4, 55, "Lake", "17.5", "Clear", "Autumn", "Follow", "Stalk", 0, []),
    ("Hunt", "Deinonychus", 3, 30, "AspenSlope", "10", "Rain", "Autumn", "Bullet", "Hunt", 0, ["-Seconds=16"]),
    ("Hunt", "Gallimimus", 8, 60, "Meadow", "9", "Clear", "Summer", "Player", "Hunt", 1, ["-Seconds=12"]),
    ("Showcase", "Pachycephalosaurus", 1, 0, "Meadow", "15", "Clear", "Summer", "Orbit", "", 0, []),
    ("Showcase", "Rifle", 1, 0, "Meadow", "9", "Clear", "Summer", "Player", "Reload", 0, ["-Seconds=10"]),
    ("Showcase", "Ankylosaurus", 1, 0, "Lake", "12", "Snow", "Winter", "Free", "", 0, ["-CamPath=Paths/club.json"]),
    ("World", "", 0, 0, "Lake", "8", "Clear", "Summer", "Player", "Walk", 1, []),
    ("Camp", "", 0, 0, "Camp", "20.5", "Clear", "Summer", "Player", "", 0, []),
    ("Timelapse", "", 0, 0, "Lake", "5", "Clear", "Summer", "Player", "", 0, ["-Seconds=12"]),
]


def probe(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,nb_frames,r_frame_rate,duration", "-of", "json", str(f)], capture_output=True, text=True)
    s = json.loads(r.stdout or "{}").get("streams", [])
    v = next((x for x in s if x["codec_type"] == "video"), {}); a = next((x for x in s if x["codec_type"] == "audio"), {})
    vol = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(f), "-vn", "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.search(r"max_volume: (\S+) dB", vol)
    return dict(size=f"{v.get('width')}x{v.get('height')}", frames=v.get("nb_frames"), rate=v.get("r_frame_rate"), video=v.get("duration"), sound=a.get("duration"), peak_db=m and m[1])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exe"); ap.add_argument("--only"); ap.add_argument("--seconds", type=float, default=6); ap.add_argument("--out", default="Work/params"); ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(); out = ROOT / a.out; out.mkdir(parents=True, exist_ok=True)
    only = {int(x) for x in a.only.split(",")} if a.only else None
    rep = out / "report.json"; done = json.loads(rep.read_text(encoding="utf-8")) if rep.is_file() else {}
    for i, (scene, sp, n, dist, place, hour, wea, sea, cam, auto, hud, extra) in enumerate(RUNS, 1):
        if only and i not in only: continue
        name = f"{i:02d}_{scene}_{sp or place}".lower(); clip = out / name
        args = [f"-Scene={scene}", f"-Place={place}", f"-Hour={hour}", f"-Weather={wea}", f"-Season={sea}", f"-Seed={a.seed}", f"-Camera={cam}", f"-HUD={hud}"]
        if sp: args.append(f"-Species={sp}")
        if n: args.append(f"-Count={n}")
        if dist: args.append(f"-Distance={dist}")
        if auto: args.append(f"-AutoPlay={auto}")
        if not any(x.startswith("-Seconds") for x in extra): args.append(f"-Seconds={a.seconds:g}")
        args += extra + [f"-Record={clip}".replace("\\", "/")]
        t0 = time.time()
        r = subprocess.run([sys.executable, str(ROOT / "Tools/game.py"), "--packaged"] + (["--exe", str((ROOT / a.exe).resolve())] if a.exe else []) + ["--timeout", "400", "--show", "6", "--"] + args, cwd=ROOT, capture_output=True, text=True, errors="replace")
        d = dict(command="DinoHunter.exe " + " ".join(x for x in args).replace(str(ROOT).replace("\\", "/") + "/", ""), rc=r.returncode, seconds=round(time.time() - t0))
        mp4 = clip.with_suffix(".mp4"); ev = Path(str(clip) + ".events.json")
        if mp4.is_file():
            d.update(probe(mp4))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp4), "-vf", f"fps={9 / float(d['video'] or 9):.4f},scale=853:-1,tile=3x3", "-frames:v", "1", str(clip) + ".png"])
        if ev.is_file():
            j = json.loads(ev.read_text(encoding="utf-8")); kinds = {}
            for e in j["events"]: kinds[e["type"]] = kinds.get(e["type"], 0) + 1
            d["events"] = kinds
        bad = [x.strip()[:200] for x in r.stdout.splitlines() if "  !" in x or "Error" in x or "not valid" in x]
        d["log_errors"] = bad[:6]; done[name] = d; rep.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
        print(name, {k: v for k, v in d.items() if k not in ("command",)}, flush=True)
    (out / "report.txt").write_text("\n\n".join(f"{k}\n  {v['command']}\n  " + ", ".join(f"{a}={b}" for a, b in v.items() if a != "command") for k, v in done.items()), encoding="utf-8")


if __name__ == "__main__":
    main()
