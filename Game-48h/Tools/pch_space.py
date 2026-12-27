"""Temporarily compress this session's two rebuildable MSVC header caches.

Run only between compilation and cooking. A verified, time-stamped archive
allows the following build to reuse each cache without an expensive recompile.
No worktree, engine, source, derived data or package paths are accepted.
"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import stat

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT/"_scratch/tmp/pch_archive"
BASE = ROOT/"DinoHunter/Intermediate/Build/Win64/x64"
TARGETS = {"editor": ("DinoHunterEditor","UnrealEd"), "game": ("DinoHunter","Engine")}


def paths(target):
    name, tag = TARGETS[target]
    p = BASE/name/"Development"/tag/f"SharedPCH.{tag}.Project.ValApi.ValExpApi.Cpp20.h.pch"
    z = CACHE/(target+".zst")
    meta = CACHE/(target+".json")
    for f in (p,z,meta):
        if f.resolve()!=f or not f.is_relative_to(ROOT):
            raise ValueError(f"Unexpected path {f}")
        if f.exists() and (f.stat().st_nlink!=1 or not stat.S_ISREG(f.lstat().st_mode)):
            raise ValueError(f"Unexpected link {f}")
    return p,z,meta


def digest(stream, out=None):
    sha = hashlib.sha256()
    n = 0
    while block := stream.read(1024*1024):
        sha.update(block)
        n += len(block)
        if out is not None:
            out.write(block)
    return dict(bytes=n,sha256=sha.hexdigest())


def store(target):
    p,z,meta = paths(target)
    if not p.exists() or z.exists() or meta.exists():
        return
    timer = ROOT/"ASTRA_STATUS.json"
    if not timer.exists():
        return
    start = datetime.fromisoformat(json.loads(timer.read_text(encoding="utf-8-sig"))["started"]).timestamp()
    info = p.stat()
    if info.st_mtime<start or info.st_size<1024**3:
        return
    import zstandard as zstd
    CACHE.mkdir(parents=True,exist_ok=True)
    with p.open("rb") as src, z.open("xb") as dst:
        with zstd.ZstdCompressor(level=1,write_checksum=True).stream_writer(dst) as sink:
            check = digest(src,sink)
    with z.open("rb") as f, zstd.ZstdDecompressor().stream_reader(f) as stream:
        if digest(stream)!=check:
            raise OSError("PCH compression mismatch")
    with meta.open("x",encoding="utf-8") as f:
        json.dump(dict(check=check,mtime_ns=info.st_mtime_ns,file=p.name),f)
    if paths(target)[0]!=p or p.stat().st_mtime_ns!=info.st_mtime_ns or p.stat().st_size!=check["bytes"]:
        raise OSError("Compiler cache was changed while archiving")
    p.unlink()
    print(f"Archived {target} PCH {info.st_size/2**20:.0f} -> {z.stat().st_size/2**20:.0f} MiB",flush=True)


def restore(target):
    p,z,meta = paths(target)
    if not z.exists() or not meta.exists():
        return
    import os
    import zstandard as zstd
    d = json.loads(meta.read_text(encoding="utf-8"))
    if d["file"]!=p.name:
        raise ValueError(p)
    if p.exists():
        # A newer build may have recompiled while an old archive remained.
        # In that case keep both and do not overwrite either one.
        return
    if shutil.disk_usage(ROOT).free<15*2**30+d["check"]["bytes"]:
        raise OSError("Insufficient room to restore the compiler cache")
    pending = CACHE/(target+".restoring")
    if pending.resolve()!=pending or pending.exists():
        raise FileExistsError(pending)
    with z.open("rb") as f, zstd.ZstdDecompressor().stream_reader(f) as stream, pending.open("xb") as dst:
        if digest(stream,dst)!=d["check"]:
            raise OSError("PCH decompression mismatch")
    with pending.open("rb") as f:
        if digest(f)!=d["check"]:
            raise OSError("PCH write mismatch")
    os.utime(pending,ns=(d["mtime_ns"],d["mtime_ns"]))
    if paths(target)[0]!=p or p.exists():
        raise FileExistsError(p)
    pending.rename(p)
    paths(target)
    meta.unlink()
    z.unlink()
    print(f"Restored {target} PCH, SHA-256 verified.",flush=True)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("op",choices=("store","restore"))
    cli.add_argument("targets",choices=tuple(TARGETS),nargs="+")
    args = cli.parse_args()
    for t in args.targets:
        (store if args.op=="store" else restore)(t)
