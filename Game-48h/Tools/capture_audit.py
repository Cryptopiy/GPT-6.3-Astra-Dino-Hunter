"""Build the command coverage list from inspected packaged runs.

Use --reviewed after looking at the frames. A log alone does not demonstrate
composition, species behaviour, sound or a correct capture. Reports retain
the original output and log hashes even after intermediate frames are archived.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Docs/tests/captures.json"
VALUES = {
    "Scene": "Hunt World Showcase Camp Timelapse",
    "Species": "Triceratops Parasaurolophus TRex Deinonychus Pachycephalosaurus Ankylosaurus Gallimimus Rifle",
    "Place": "Lake River OldForest AspenSlope Meadow Camp",
    "Weather": "Clear Fog Rain Storm Snow",
    "Season": "Spring Summer Autumn Winter",
    "Camera": "Player Free Follow Orbit Scope Bullet",
    "AutoPlay": "Walk Stalk Hunt Shoot Reload",
    "HUD": "0 1",
    "Timelapse": "Day Seasons",
}
SIMPLE = ["Count","Distance","Hour","Seed","Seconds","CameraPath","Record"]
KEEP = list(VALUES)+SIMPLE+["Event","Variant","Snap","TestBody","ColorVariant","SnapEvery","ResX","ResY"]


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file,"sha256").hexdigest()


def proof(path):
    if not path.resolve().is_relative_to(ROOT) or not path.is_file() or path.stat().st_size==0:
        raise ValueError(f"Missing evidence {path}")
    return {"file":path.relative_to(ROOT).as_posix(), "sha256":sha(path)}


def run(tag):
    if not re.fullmatch(r"[a-z0-9_]+", tag):
        raise ValueError(tag)
    log = ROOT / "DinoHunter/Saved/Logs" / f"astra_{tag}.log"
    raw = log.read_text(encoding="utf-8",errors="replace")
    if ("LogInit: ExecutableName: DinoHunter.exe" not in raw or
        "Build/Windows/DinoHunter/Binaries/Win64/" not in raw or
        not re.search(r'(Log file closed|LogExit: Exiting)', raw)):
        raise ValueError(f"{tag}: expected a finished packaged game log")
    bad = [x for x in raw.splitlines() if re.search(r"Unknown value|Fatal error|LogDino\w*: Error:|Assertion failed|Ensure condition failed",x)]
    if bad:
        raise ValueError(f"{tag}: {bad[:3]}")
    line = next(s for s in raw.splitlines() if s.startswith("LogInit: Command Line:"))
    opts = dict(re.findall(r'(?:^|\s)-(\w+)=([^\s"]+)', line))
    if "ClipSeconds" in opts:
        opts["Seconds"] = opts.pop("ClipSeconds")
    args = {k:opts[k] for k in KEEP if k in opts}
    secs = float(args.get("Seconds",0))
    info = dict(args=args,log=proof(log))
    scene = re.search(r"LogDino: Display: scene (\w+) species (\w+) count (-?\d+) distance ([\d.]+) m place (\w+) hour ([\d.]+) weather (\w+) season (\w+) seed (-?\d+)",raw)
    if scene:
        params = dict(zip("Scene Species Count Distance Place Hour Weather Season Seed".split(),scene.groups()))
        for key in ("Scene","Species","Place","Weather","Season"):
            if key in args and args[key].casefold()!=params[key].casefold():
                raise ValueError(f"{tag}: different {key} {params[key]} from {args[key]}")
        info["start"] = params
    elif "Scene" in args:
        raise ValueError(f"{tag}: no scene header")
    info["events"] = list(dict.fromkeys(re.findall(r"\[event [\d.]+\] ([^ \n\r]+)",raw)))
    if "Snap" in args:
        folder = ROOT/args["Snap"]
        if not folder.resolve().is_relative_to(ROOT/"_scratch/frames"):
            raise ValueError(folder)
        images = sorted(p for p in folder.iterdir() if re.fullmatch(r"\d{3,5}_\d+\.\d+\.png",p.name))
        if not images:
            raise ValueError(f"{tag}: no images")
        keep = [images[0],images[-1]] if len(images)>1 else images
        for p in keep:
            with Image.open(p) as png:
                assert png.size==(int(opts["ResX"]),int(opts["ResY"])),p
                png.verify()
        info["frames"] = [proof(f) for f in keep]
        info["last_s"] = float(images[-1].stem.split("_")[1])
    if "Record" in args:
        clip = ROOT / args["Record"]
        if not clip.resolve().is_relative_to(ROOT):
            raise ValueError(clip)
        m = re.search(r'RECORD OK .+ticks=(\d+) engine=(\d+) captured=(\d+) written=(\d+) audio=(\d+) bad ticks=0 ffmpeg=0 mux=0',raw)
        if not m or len(set(m.groups()))!=1 or int(m.group(1))!=round(60*secs):
            raise ValueError(f"{tag}: incomplete recording")
        info["frame_count"] = int(m.group(1))
        info["movie"] = proof(clip.with_suffix(".mp4"))
        info["timeline"] = proof(clip.with_suffix(".events.json"))
    else:
        end = re.search(r'scene end after ([\d.]+) s',raw)
        if not end or abs(float(end.group(1))-secs)>.1 or "frames" not in info:
            raise ValueError(f"{tag}: no completed preview")
    return info


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--reviewed", nargs="+", help="add previews that were opened and reviewed")
    cli.add_argument("--verify",action="store_true",help="verify the retained logs, clips and endpoint images")
    cli.add_argument("--require-all",action="store_true")
    args = cli.parse_args()
    data = json.loads(OUT.read_text(encoding="utf-8"))["runs"] if OUT.is_file() else {}
    for tag in args.reviewed or []:
        data[tag] = run(tag)
    if args.verify:
        for tag,item in data.items():
            items = item.get("frames",[])+[item[k] for k in ("log","movie","timeline") if k in item]
            for evidence in items:
                if proof(ROOT/evidence["file"])!=evidence:
                    raise ValueError(f"{tag}: changed file {evidence['file']}")
    todo = {}
    for key,expected in VALUES.items():
        seen = {e["args"].get(key) for e in data.values()}
        missing = [v for v in expected.split() if v not in seen]
        if missing:
            todo[key] = missing
    missing = [k for k in SIMPLE if not any(k in e["args"] for e in data.values())]
    if missing:
        todo["Options"] = missing
    if args.reviewed:
        OUT.parent.mkdir(exist_ok=True,parents=True)
        OUT.write_text(json.dumps({"missing":todo,"runs":data},indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    print(len(data),"packaged runs with inspected images.")
    for key,missing in todo.items():
        print(key,"missing",", ".join(missing))
    if args.require_all and todo:
        raise SystemExit(1)
