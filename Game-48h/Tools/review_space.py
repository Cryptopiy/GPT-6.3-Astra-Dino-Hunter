"""Index and preview reproducible Astra test frames. Never touches finished pairs.
Only an explicit --release removes intermediate captures accounted for by the log.
"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import stat
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_scratch/review/archive"
FRAMES = ROOT / "_scratch/frames"
LOGS = ROOT / "DinoHunter/Saved/Logs"


def packaged_frame(raw, tag, log, path, i):
    # Launcher logs contain the command line, but do not always echo each
    # individual screenshot. Require the exact output path, timing and size.
    cmd = next((s for s in raw.splitlines() if s.startswith("LogInit: Command Line:")), "")
    opts = dict(re.findall(r'(?:^|\s)-(\w+)=([^\s"]+)', cmd))
    if (opts.get("Snap") != f"_scratch/frames/{tag}" or
        not {"ClipSeconds", "SnapEvery", "ResX", "ResY"}.issubset(opts) or
        not 0 <= log.stat().st_mtime - path.stat().st_mtime <= 900):
        return False
    index, sec = path.stem.split("_")
    # The first game tick on or after the requested instant is labelled
    # to one decimal place. A .33 s cadence can reach +.060 s at 60 Hz.
    delay = float(sec) - i * float(opts["SnapEvery"])
    if (int(index) != i or not -.050001 <= delay <= .050001 + 1./60. or
        float(sec) > float(opts["ClipSeconds"]) + .059):
        return False
    with Image.open(path) as png:
        return png.format == "PNG" and png.size == (int(opts["ResX"]), int(opts["ResY"]))


def audit(tag, started, preserve, release):
    if not re.fullmatch(r"[a-z0-9_]+", tag):
        raise ValueError(tag)
    log = LOGS / f"astra_{tag}.log"
    raw = log.read_text(encoding="utf-8", errors="replace")
    if "scene end after" not in raw or "Fatal error:" in raw:
        raise ValueError(f"{tag}: no successful scene end")
    folder = FRAMES / tag
    if folder.resolve() != folder or not folder.is_dir():
        raise ValueError(folder)
    images = sorted(p for p in folder.iterdir() if re.fullmatch(r"\d{3,5}_\d+\.\d+\.png",p.name))
    if not images:
        raise ValueError(f"{tag}: no regular frames")
    history = OUT / (tag+".json")
    if history.exists() and len(json.loads(history.read_text())["pictures"]) != len(images):
        raise ValueError(f"Refusing to overwrite the previous index of {tag}")
    records = {}
    removable = []
    for i,p in enumerate(images):
        st = p.lstat()
        if (st.st_mtime<started or st.st_nlink!=1 or p.resolve()!=p or
            not stat.S_ISREG(st.st_mode) or
            (p.stem not in raw and not packaged_frame(raw,tag,log,p,i))):
            raise ValueError(f"Unverified or unrelated file {p}")
        keep = i in (0,len(images)-1) or p.relative_to(ROOT).as_posix() in preserve
        if not keep:
            removable.append(p)
        with p.open("rb") as f:
            records[p.name]=dict(sha256=hashlib.file_digest(f,"sha256").hexdigest(),
                                 bytes=st.st_size, retained=keep)
    mb=sum(p.stat().st_size for p in removable)/2**20
    print(tag, len(images), "frames,", len(removable), "intermediate,", round(mb),"MiB",flush=True)
    if not release:
        return
    OUT.mkdir(parents=True,exist_ok=True)
    if OUT.resolve()!=OUT:
        raise ValueError(OUT)
    # Keep a time-ordered inspection sheet of every discarded test frame.
    for page,i in enumerate(range(0,len(images),40)):
        sub=images[i:i+40]
        preview=Image.new("RGB",(4*480,((len(sub)+3)//4)*289),(25,25,25))
        labels=ImageDraw.Draw(preview)
        for k,p in enumerate(sub):
            with Image.open(p) as image:
                image.thumbnail((480,270),Image.Resampling.LANCZOS)
                x,y=k%4*480,k//4*289
                preview.paste(image,(x,y+18))
                labels.text((x+4,y+2),p.stem,fill="white")
        sheet=OUT/f"{tag}_{page:02d}.jpg"
        preview.save(sheet,quality=92)
        with Image.open(sheet) as check:
            check.load()
            assert check.size==preview.size
    history.write_text(json.dumps({"log":log.name,"pictures":records},indent=1)+"\n")
    for p in removable:
        if p.resolve()!=p or p.parent!=folder or p.lstat().st_nlink!=1:
            raise ValueError(p)
        with p.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=records[p.name]["sha256"]:
                raise ValueError(p)
        p.unlink()


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tags",nargs="+")
    cli.add_argument("--release",action="store_true")
    args=cli.parse_args()
    state=json.loads((ROOT/"ASTRA_STATUS.json").read_text(encoding="utf-8-sig"))
    start=datetime.fromisoformat(state["started"]).timestamp()
    pairs=json.loads((ROOT/"Pairs/index.json").read_text(encoding="utf-8-sig"))
    for name in args.tags:
        audit(name,start,{x["game"]["source"] for x in pairs.values()},args.release)
