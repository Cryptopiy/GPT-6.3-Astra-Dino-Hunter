"""Copy a raw UE frame and its original visual reference, with an auditable index.

python Tools/pair.py lake_morning_clear References/world/lake_morning_clear.png _scratch/frames/look_02/lake02.png --log astra_look_02
python Tools/pair.py --verify
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Pairs"
INDEX = OUT / "index.json"
PNG = b"\x89PNG\r\n\x1a\n"


def fingerprint(p):
    with p.open("rb") as f:
        header = f.read(24)
        if header[:8] != PNG or header[12:16] != b"IHDR":
            sys.exit(f"Expected original PNG {p}")
        f.seek(0)
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    return dict(sha256=sha, size=list(struct.unpack(">II", header[16:24])))


def publish(name, src, tag):
    p = Path(src).resolve(strict=True)
    under = p.relative_to(ROOT)
    allowed = ("Style", "References") if tag == "ref" else ("_scratch", "DinoHunter", "Build", "Clips")
    if under.parts[0] not in allowed or p.suffix.lower() != ".png":
        sys.exit(f"Source for {tag} must be a PNG in {allowed}")
    dst = OUT / f"{name}_{tag}.png"
    info = fingerprint(p)
    tmp = dst.with_suffix(".tmp")
    shutil.copyfile(p, tmp)
    assert info == fingerprint(tmp)
    tmp.replace(dst)
    return dict(file=dst.name, source=under.as_posix(), **info)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--log", default="")
    args = parser.parse_args()
    pairs = json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {}
    if not args.verify:
        if len(args.files) != 3 or not re.fullmatch(r"[a-z0-9_]+", args.files[0]):
            parser.error("Expected short_name original_reference.png game.png")
        name, ref, shot = args.files
        OUT.mkdir(exist_ok=True)
        record = {"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "log": args.log}
        if args.log:
            log = ROOT / "DinoHunter/Saved/Logs" / f"{args.log}.log"
            if not log.is_file():
                sys.exit(f"Log missing {log}")
        if not Path(shot).is_file():
            sys.exit(f"Shot missing {shot}")
        record["ref"] = publish(name, ref, "ref")
        record["game"] = publish(name, shot, "game")
        pairs[name] = record
        tmp = INDEX.with_suffix(".tmp")
        tmp.write_text(json.dumps(pairs, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(INDEX)
        print(f"{name} {record['ref']['size']} / {record['game']['size']}")
    if not pairs:
        sys.exit("No pairs recorded")
    for name, row in pairs.items():
        for tag in ("ref", "game"):
            assert row[tag]["file"] == f"{name}_{tag}.png", name
            current = fingerprint(OUT / row[tag]["file"])
            if current["sha256"] != row[tag]["sha256"] or current["size"] != row[tag]["size"]:
                sys.exit(f"{name} {tag} differs from copied PNG")
    print(f"{len(pairs)} verified pairs")


if __name__ == "__main__":
    main()
