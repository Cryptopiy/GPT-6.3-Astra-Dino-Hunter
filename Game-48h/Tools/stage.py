"""Local Windows staging using the UE target receipt and the engine's UnrealPak.

The installed AutomationTool writes a StagedBuild marker under the engine's shared
Intermediate folder. This staging route creates it directly inside our own project.
"""
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

from guard import ROOT, preflight, wait_room

ENGINE = (Path(__import__('os').environ.get('UE_ROOT', 'C:/Program Files/Epic Games/UE_5.8')) / 'Engine')
WORK = ROOT / "_scratch/uat"
LOG = WORK / "log"
TMP = WORK / "tmp"


def run(label, args, cost):
    if not wait_room(cost, label):
        sys.exit(f"No memory for {label}")
    preflight(label)
    print(f"== {label}", flush=True)
    env = dict(os.environ, TEMP=str(TMP), TMP=str(TMP))
    env.update({"UE-LocalDataCachePath": str(ROOT / "DDC")})
    p = subprocess.run([str(s) for s in args], cwd=ROOT, stdin=subprocess.DEVNULL, env=env,
                       creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    if p.returncode:
        sys.exit(f"{label} exited with {p.returncode}")


def launcher(staged, config):
    TMP.mkdir(parents=True, exist_ok=True)
    # Reuse the same installed MSVC chosen in UBT's graph.
    graph = max((ROOT / "_scratch/tmp/build").glob("game_*.json"), key=lambda f: f.stat().st_mtime)
    acts = json.loads(graph.read_text(encoding="utf-8-sig"))["Actions"]
    compiler = next(Path(a["CommandPath"]) for a in acts if Path(a["CommandPath"]).name.lower() == "cl.exe")
    msvc = compiler.parents[3]
    kit = Path("C:/Program Files (x86)/Windows Kits/10")
    sdk = max((x for x in (kit / "Include").glob("10.*") if (x/"um/Windows.h").exists()),
              key=lambda s: tuple(int(n) for n in s.name.split("."))).name
    inc = [msvc / "include", *[kit / "Include" / sdk / t for t in ("um", "ucrt", "shared", "winrt")]]
    lib = [msvc / "lib/x64", kit / "Lib" / sdk / "um/x64", kit / "Lib" / sdk / "ucrt/x64"]
    run("launcher", [compiler, "/nologo", "/std:c++20", "/EHsc", "/MT", "/O1", "/Gy", "/utf-8",
                     *([ "/DDINO_SHIPPING" ] if config == "Shipping" else []), *[f"/I{d}" for d in inc],
                     ROOT / "Tools/Launcher.cpp", f"/Fo{TMP / 'Launcher.obj'}", f"/Fe{staged / 'DinoHunter.exe'}", "/link",
                     "user32.lib", "/incremental:no", "/subsystem:windows", "/opt:ref", *[f"/LIBPATH:{d}" for d in lib]], 0.6)


def stage(project, config, split=False):
    project = project.resolve()
    cooked = project / "Saved/Cooked/Windows"
    staged = project / "Saved/StagedBuilds/Windows"
    if not project.is_relative_to(ROOT) or not staged.resolve().is_relative_to(ROOT):
        sys.exit("Staging paths must be local to this game")
    if not (cooked / "DinoHunter/Content/Maps/Reserve.umap").is_file():
        sys.exit("Reserve is not cooked for Win64")
    if not (cooked / "DinoHunter/AssetRegistry.bin").is_file():
        sys.exit("Cooked registry is missing")
    if shutil.disk_usage(ROOT).free < (17 if split else 20)*2**30:
        sys.exit("Insufficient disk space to guarantee 15 GiB headroom")
    for d in (LOG, TMP, staged):
        d.mkdir(parents=True, exist_ok=True)
    name = "DinoHunter" if config == "Development" else "DinoHunter-Win64-Shipping"
    receipt = project / "Binaries/Win64" / (name + ".target")
    data = json.loads(receipt.read_text(encoding="utf-8-sig"))
    assert data["Platform"] == "Win64" and data["Configuration"] == config
    launcher(staged, config)
    files = {}

    def add(src, dst, loose=False):
        if not src.is_file():
            raise FileNotFoundError(src)
        if dst.is_absolute() or ".." in dst.parts:
            raise ValueError(f"Bad stage path {dst}")
        if loose:
            out = staged / dst
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, out)
        else:
            old = files.setdefault(dst, src)
            if old != src:
                raise ValueError(f"Conflicting UFS entries for {dst}: {src}, {old}")

    def directory(src, dst, pattern="*"):
        for f in src.rglob(pattern):
            if f.is_file():
                add(f, dst / f.relative_to(src))

    for item in data["BuildProducts"] + data["RuntimeDependencies"]:
        kind = item["Type"]
        if kind in ("SymbolFile", "DebugNonUFS", "BuildResource"):
            continue
        rel = Path(item["Path"].replace("$(ProjectDir)", "DinoHunter").replace("$(EngineDir)", "Engine"))
        base = {"Engine": ENGINE, "DinoHunter": project}[rel.parts[0]]
        src = base / Path(*rel.parts[1:])
        add(src, rel, kind != "UFS")
        if src.suffix == ".uplugin":
            directory(src.parent / "Config", rel.parent / "Config", "*.ini")

    # Project discovery happens before the first pak is mounted.
    marker = staged / "Engine/Config/StagedBuild_DinoHunter.ini"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_bytes(b"")
    for base, dest in [(ENGINE, "Engine"), (project, "DinoHunter")]:
        configs = base / "Config"
        dest = Path(dest) / "Config"
        for f in configs.glob("*.ini"):
            if f.name not in ("ConsoleVariables.ini", "DefaultEditor.ini") and "Editor" not in f.stem:
                add(f, dest / f.name)
        directory(configs / "Windows", dest / "Windows", "*.ini")
    icu = "icudt64l"
    directory(ENGINE / "Content/Internationalization/All" / icu, Path("Engine/Content/Internationalization") / icu)
    loc = ENGINE / "Content/Localization/Engine"
    for f in loc.glob("*.locmeta"):
        add(f, Path("Engine/Content/Localization/Engine") / f.name)
    for lang in ("en", "ru", "pl"):
        directory(loc / lang, Path("Engine/Content/Localization/Engine") / lang, "*.locres")
    for f in cooked.rglob("*"):
        rel = f.relative_to(cooked)
        if f.is_file() and "Metadata" not in rel.parts and f.suffix not in (".json", ".stinfo", ".tmp"):
            add(f, rel)
    make_paks(files, staged, cooked, split)


def blocks(files, split, limit=640*2**20):
    """Keep package headers, exports and optional bulk together. Only group game assets."""
    if not split:
        yield "", files
        return
    main, families = {}, {}
    for rel, src in sorted(files.items()):
        if (rel.parts[:2] == ("DinoHunter", "Content") and
                rel.suffix.lower() in {".uasset", ".uexp", ".ubulk", ".uptnl", ".umap"}):
            key = rel.parent / rel.name.partition(".")[0]
            families.setdefault(key, {})[rel] = src
        else:
            main[rel] = src
    current, used, index = {}, 0, 0
    for family in families.values():
        n = sum(p.stat().st_size for p in family.values())
        if current and used+n > limit:
            index += 1
            yield f"-Assets{index:02d}", current
            used, current = 0, {}
        current.update(family)
        used += n
    if current:
        yield f"-Assets{index+1:02d}", current
    yield "", main


def make_paks(files, staged, cooked, split):
    """Verify each independent archive before releasing any fresh cook intermediates."""
    marker = cooked / ".staging-in-progress"
    root = ROOT / "DinoHunter/Saved/Cooked/Windows"
    if marker.exists():
        sys.exit("Cook intermediates have been consumed. Run a fresh full cook.")
    if split:
        if cooked != root or root.resolve() != root or len(set(files.values())) != len(files):
            sys.exit("Streaming requires a fresh, private game cook")
        marker.write_text("A new full cook is required to stage again.\n", encoding="utf-8")
    print(f"{len(files)} UFS entries, {sum(f.stat().st_size for f in files.values()) / 2**30:.2f} GiB", flush=True)
    total = 0
    seen = set()
    for tag, items in blocks(files,split):
        assert not seen.intersection(items)
        seen.update(items)
        n = sum(f.stat().st_size for f in items.values())
        if shutil.disk_usage(ROOT).free < (15*2**30 + n + 384*2**20) and split:
            sys.exit("Insufficient volume space for the next archive, old build kept")
        response = WORK / f"paklist{tag}.txt"
        response.write_text("".join(f'"{src.as_posix()}" "../../../{dst.as_posix()}" -compress\n'
                                    for dst, src in sorted(items.items())), encoding="utf-8")
        pak = staged / f"DinoHunter/Content/Paks/DinoHunter-Windows{tag}.pak"
        pak.parent.mkdir(parents=True, exist_ok=True)
        cmd = [ENGINE / "Binaries/Win64/UnrealPak.exe", pak, "-Unattended", "-NoCrashDialog", "-WaitMutex", "-multiprocess",
               "-corelimit=5", f"-LocalDataCachePath={ROOT / 'DDC'}"]
        log = LOG / f"test{tag}.log"
        run("pak"+tag, [*cmd, f"-Create={response}", "-compressionformats=Oodle", "-compressmethod=Kraken",
                    "-compresslevel=3", f"-abslog={LOG / f'pack{tag}.log'}"], 5)
        if not pak.is_file() or pak.stat().st_size < 64:
            sys.exit(f"Empty archive: {pak}")
        started = time.time()
        run("verify archive"+tag, [*cmd, "-Verify", f"-abslog={log}"], 2)
        healthy = f'{pak.name}" healthy, {len(items)} files checked.'
        if log.stat().st_mtime < started-1 or healthy not in log.read_text(encoding="utf-8", errors="replace"):
            sys.exit(f"Unexpected verification result for {pak}, expected {len(items)} files")
        print(f"Verified {pak.stat().st_size/2**30:.2f} GiB, {len(items)} files in {pak.name}", flush=True)
        total += pak.stat().st_size
        if split and tag:
            for rel, src in items.items():
                if (src != root / rel or src.resolve() != src or not src.is_relative_to(root/"DinoHunter/Content")
                        or src.stat().st_nlink != 1 or not src.is_file()):
                    raise ValueError(f"Unexpected intermediate {src}")
                src.unlink()
    if seen != files.keys() or total < 1_000_000:
        sys.exit("Staged archives incomplete")
    print(f"Verified all {len(seen)} entries, {total / 2**30:.2f} GiB staged",flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default="DinoHunter")
    ap.add_argument("--config", default="Development", choices=["Development", "Shipping"])
    ap.add_argument("--stream-paks",action="store_true",help="release only intermediate asset copies into verified archives after a new local cook")
    a = ap.parse_args()
    start = time.time()
    stage(ROOT / a.project, a.config, a.stream_paks)
    print(f"Local stage complete in {time.time()-start:.1f} s")
