"""Reclaim only obsolete, reproducible DDC builds of our imported dinosaurs.

By default, audit only. Match large DDC records to successful DinoImport logs
and require a later record and a current uasset of that exact name. Never
consider a source mesh, an Unreal asset, an old project cache or a worktree.
Use --release offline between Unreal runs.
"""
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict
import argparse
import json
import re
import stat
import time
import psutil

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT/"DDC"
MESHES = CACHE/"Buckets/LegacySKELETALMESH"
CONTENT = CACHE/"Content"
DINO = ROOT/"DinoHunter"
OK = re.compile(r"LogDino: Display: import: \d+ built, \d+ unchanged, 0 errors")
BUILT = re.compile(r"\[([\d.:-]+)\]\[ *0\]LogDino: Display: built skeletal /Game/Dinos/(\w+/SK_\w+) ")


def stamp(raw):
    return datetime.strptime(raw, "%Y.%m.%d-%H.%M.%S:%f").replace(tzinfo=timezone.utc).timestamp()


def private(p, parent, start):
    if p.resolve() != p or not p.is_relative_to(parent):
        return False
    s = p.lstat()
    return s.st_nlink == 1 and stat.S_ISREG(s.st_mode) and min(s.st_ctime, s.st_mtime) >= start


def quiet():
    for proc in psutil.process_iter(["name"]):
        try:
            if proc.name().lower() not in ("unrealeditor-cmd.exe", "unrealeditor.exe", "dinohunter.exe"):
                continue
            if str(ROOT).lower() in (" ".join(proc.cmdline())+" "+proc.cwd()).lower():
                raise RuntimeError("Wait for the local engine to exit")
        except (psutil.Error, OSError):
            continue


def scan(start):
    logs = []
    for p in (DINO/"Saved/Logs").glob("astra_*.log"):
        if p.stat().st_mtime < start:
            continue
        # The import's success line is near the end. Most capture logs are unrelated.
        with p.open("rb") as f:
            f.seek(max(p.stat().st_size - 32768, 0))
            if b"import: " not in f.read():
                continue
        body = p.read_text(encoding="utf-8",errors="replace")
        if OK.search(body) and "Fatal error:" not in body:
            logs.extend((stamp(t),name,p.name) for t,name in BUILT.findall(body))
    records = defaultdict(list)
    for p in MESHES.glob("*/*/*.udd"):
        if not private(p,MESHES,start) or p.stat().st_size != 99:
            continue
        m = re.search(rb"\x07RawHash(.{20})\x88\x07RawSize",p.read_bytes(),re.S)
        if m:
            records[m[1].hex()].append(p)
    versions = defaultdict(list)
    for key,paths in records.items():
        if len(paths) != 1:
            continue
        p = paths[0]
        blob = CONTENT/key[:2]/key[2:4]/(key[4:]+".udd")
        if not blob.is_file() or not private(blob,CONTENT,start) or blob.stat().st_size < 35*2**20:
            continue
        when = blob.stat().st_mtime
        if abs(when-p.stat().st_mtime) > 0.2:
            continue
        matches = [(name,log) for t,name,log in logs if abs(t-when)<1.5]
        if len(matches) == 1:
            name,log = matches[0]
            versions[name].append((when,log,key,p,blob))
    for name,all_files in sorted(versions.items()):
        asset = DINO/"Content/Dinos"/(name+".uasset")
        if not asset.is_file() or asset.resolve()!=asset or asset.stat().st_size<10*2**20:
            continue
        new = max(all_files)
        if asset.stat().st_mtime < new[0]-5:
            continue
        for when,log,key,p,blob in sorted(all_files):
            if new[0]-when > 30 and new[1] != log:
                yield name,log,new[1],key,p,blob


def run(release):
    state = json.loads((ROOT/"ASTRA_STATUS.json").read_text(encoding="utf-8-sig"))
    start = datetime.fromisoformat(state["started"]).timestamp()
    archive = ROOT/"_scratch/tmp/retired_mesh_caches.jsonl"
    if release:
        quiet()
        if archive.resolve()!=archive or (archive.exists() and archive.stat().st_nlink != 1):
            raise ValueError(archive)
        archive.parent.mkdir(parents=True,exist_ok=True)
    total = 0
    for name,old,new,key,p,blob in scan(start):
        n = blob.stat().st_size
        print(name,old,"->",new,key[:12],round(n/2**20),"MiB")
        if release:
            quiet()
            if (not private(p,MESHES,start) or not private(blob,CONTENT,start) or
                    blob.stat().st_size != n or b"\x07RawHash"+bytes.fromhex(key) not in p.read_bytes()):
                raise ValueError("Cache changed during audit")
            with archive.open("a", encoding="utf-8") as f:
                f.write(json.dumps(dict(asset=name,old=old,new=new,key=key,record=p.relative_to(ROOT).as_posix(),
                                        size=n,time=time.time()))+"\n")
            p.unlink()
            blob.unlink()
        total += n
    print("Released" if release else "Candidates",round(total/2**20),"MiB")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--release", action="store_true")
    run(cli.parse_args().release)
