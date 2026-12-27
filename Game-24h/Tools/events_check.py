"""The six unscripted events of TASK.md section 4 with the packaged game: records each command of Docs/EVENTS.md and prints what happened and when.
    python Tools/events_check.py [--exe path] [--only 1,3] [--seed 1=55]      -> Work/events/<n>.mp4 .events.json .jpg, Work/events/report.txt"""
import argparse, json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; OUT = ROOT / "Work" / "events"
E = {1: ("rex comes to the kill", "-Scene=Hunt -Species=Triceratops -Count=1 -Distance=35 -Place=Stream -Hour=19.3 -Season=Summer -Weather=Clear -Seed=318 -AutoPlay=Hunt -Seconds=130"),
     2: ("Triceratops charge, trunk saves", "-Scene=Hunt -Species=Triceratops -Count=3 -Distance=17 -Place=OldForest -Hour=17 -Season=Autumn -Weather=Clear -Seed=16 -Seconds=30"),
     3: ("flock runs past the man", "-Scene=Hunt -Species=Gallimimus -Count=11 -Distance=55 -Place=Meadow -Hour=9 -Season=Summer -Weather=Clear -Seed=7 -AutoPlay=Hunt -Seconds=16"),   # run it with --fps 60
     4: ("raptors follow", "-Scene=Hunt -Species=Deinonychus -Count=3 -Distance=45 -Place=AspenSlope -Hour=18.8 -Season=Summer -Weather=Clear -Seed=12 -Camera=Follow -AutoPlay=Walk -Seconds=80"),
     5: ("storm night silhouette", "-Scene=Hunt -Species=TRex -Count=1 -Distance=60 -Place=OldForest -Hour=22 -Season=Summer -Weather=Storm -Seed=7 -AutoPlay=Hunt -Seconds=30"),   # run it with --fps 60
     6: ("rex drives the herd", "-Scene=Hunt -Species=TRex -Count=1 -Distance=150 -Place=Lake -Hour=19.6 -Season=Summer -Weather=Clear -Seed=92 -Camera=Follow -Seconds=20")}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--exe"); ap.add_argument("--only"); ap.add_argument("--seed", action="append", default=[]); ap.add_argument("--res", default="1280x720"); ap.add_argument("--fps", default="30"); a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True); only = {int(x) for x in a.only.split(",")} if a.only else set(E); sd = dict(x.split("=") for x in a.seed); rep = []
    for n in sorted(only):
        name, args = E[n]; args = args.split()
        if str(n) in sd: args = [f"-Seed={sd[str(n)]}" if x.startswith("-Seed=") else x for x in args]
        clip = OUT / f"{n}"
        r = subprocess.run([sys.executable, str(ROOT / "Tools/game.py"), "--packaged"] + (["--exe", a.exe] if a.exe else []) + ["--timeout", "900", "--show", "3", "--"] + args + ["-HUD=0", f"-Res={a.res}", f"-FPS={a.fps}", f"-Record={clip}".replace("\\", "/")], cwd=ROOT, capture_output=True, text=True, errors="replace")
        ev = Path(str(clip) + ".events.json"); L = [f"== {n} {name}: exit {r.returncode}"]
        if ev.is_file():
            j = json.loads(ev.read_text(encoding="utf-8"))
            for e in j["events"]:
                if e["type"].startswith("mind_") or e["type"] in ("shot", "hit", "death", "attack", "attack_hit", "player_hurt", "player_death", "lightning", "trophy", "wake"):
                    d = e.get("data") or {}; L.append(f"  {e['t']:6.1f} s {e['type']:13s} {e.get('species', ''):15s} {json.dumps(d, ensure_ascii=False)[:170]}")
            s = j["seconds"]; subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{clip}.mp4", "-vf", f"fps={16 / s:.5f},scale=640:-1,tile=4x4", "-frames:v", "1", f"{clip}.jpg"])
        rep.append("\n".join(L)); print(rep[-1], flush=True); (OUT / "report.txt").write_text("\n\n".join(rep), encoding="utf-8")


if __name__ == "__main__": main()
