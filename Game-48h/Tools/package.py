"""Makes the finished game: Build/Windows/DinoHunter.exe (double click starts it).

    python Tools/package.py                          # everything: compile, cook, stage, swap into Build/Windows (run it in the background)
    python Tools/package.py --quick                  # only C++ or loose data changed: compile and swap the exe, 1-3 minutes
    python Tools/package.py --skip-cook              # compile and stage again from the last cook (needs --keep-cooked before)
    python Tools/package.py --smoke                  # after any mode, or alone with --only-smoke: record a short clip with the packaged game and check it
    options: --project _wt/tools/DinoHunter (the newest shared build of all workers instead of the main project)   --map /Game/Maps/X (instead of MapsToCook)   --config Development|Shipping
             --gpu-cook (cook with a graphics device)   --iterate (cook only changed assets; never for the final build)   --keep-cooked

New or changed assets and shaders always need a cook: --quick does not bring them in.
A new package replaces the old one only when everything succeeded; saved games and settings of the old one are kept.
Report: Build/package_report.json and the text printed at the end. Logs: <project>/Saved/Logs/cook.log, ubt_*.log, <game>/_scratch/uat/stage_console.txt.
"""
import argparse
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
ENGINE = (Path(__import__('os').environ.get('UE_ROOT', 'C:/Program Files/Epic Games/UE_5.8')) / 'Engine')
OUT, OLD = ROOT / "Build/Windows", ROOT / "Build/_old"
LOOSE = ("WorldData", "DinoData", "RifleData")          # read as plain files at run time
LOW = subprocess.BELOW_NORMAL_PRIORITY_CLASS
TIMES = {}
sys.path.insert(0, str(ROOT / "Tools"))
from guard import preflight, wait_room  # noqa: E402


def step(name, cmd, env=None, log=None):
    print(f"== {name}", flush=True)
    t = time.time()
    if log:
        with open(log, "w", encoding="utf-8", errors="replace") as f:
            code = subprocess.run([str(c) for c in cmd], cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=LOW).returncode
    else:
        code = subprocess.run([str(c) for c in cmd], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, creationflags=LOW).returncode
    TIMES[name] = round(time.time() - t)
    print(f"   {name}: {TIMES[name]} s, exit {code}", flush=True)
    return code


def size(p):
    return sum(f.stat().st_size for f in Path(p).rglob("*") if f.is_file()) if Path(p).exists() else 0


def gb(n):
    return f"{n / 1e9:.2f} GB" if n > 1e9 else f"{n / 1e6:.1f} MB"


def drop(p):
    """Deletes a folder of ours. Junctions are unlinked, never followed."""
    p = Path(p)
    if not p.resolve().is_relative_to(ROOT.resolve()) or p.resolve() == ROOT.resolve():
        sys.exit(f"refusing to delete {p}")
    if p.is_junction():
        p.rmdir()
    elif p.exists():
        shutil.rmtree(p, ignore_errors=True)


def problems(log, limit=25):
    """Errors, and warnings about things that will be missing in the game, grouped."""
    want = re.compile(r"(Error:|Fatal|Warning:.*(find|found|missing|failed|does not exist|unable|could not|can't|cannot))", re.I)
    skip = re.compile(r"(LogDerivedDataCache|LogZen|LogTurnkey|LogHttp|LogAudioCapture|LogConfig|DisplayClusterer)")
    c = collections.Counter()
    if Path(log).exists():
        for line in open(log, encoding="utf-8", errors="replace"):
            if want.search(line) and not skip.search(line):
                c[re.sub(r"^(\[[^\]]*\])+", "", line.strip())[:300]] += 1
    return [f"{n}x {t}" if n > 1 else t for t, n in c.most_common(limit)], sum(c.values())


def copy_loose(game):
    for d in LOOSE:
        src = ROOT / "DinoHunter/Content" / d
        if not src.exists():
            print(f"   note: Content/{d} does not exist yet")
            continue
        dst = game / "Content" / d
        drop(dst)
        shutil.copytree(src, dst)
        print(f"   Content/{d}: {sum(1 for f in dst.rglob('*') if f.is_file())} files, {gb(size(dst))}")


def quick_release(project, exe, config):
    """Prepare a complete patch first. Restore all previous files if the game is in use."""
    from stage import launcher
    parent = ROOT / "_scratch/uat"
    parent.mkdir(parents=True, exist_ok=True)
    patch = parent / ("release-" + uuid.uuid4().hex[:12])
    patch.mkdir()
    binary = Path("DinoHunter/Binaries/Win64") / exe
    (patch / binary.parent).mkdir(parents=True)
    shutil.copy2(project / "Binaries/Win64" / exe, patch / binary)
    launcher(patch, config)
    copy_loose(patch / "DinoHunter")
    files = [Path("DinoHunter.exe"), binary, *[Path("DinoHunter/Content") / d for d in LOOSE]]
    saved = []
    installed = []
    for rel in files:
        if not (patch / rel).exists():
            sys.exit(f"Missing patch entry {rel}")
        for folder in (OUT, patch):
            if not (folder / rel).resolve().is_relative_to(ROOT.resolve()):
                sys.exit(f"Out of tree patch entry {folder / rel}")
    try:
        for rel in files:
            dst = OUT / rel
            old = patch / "previous" / rel
            if dst.exists():
                old.parent.mkdir(parents=True, exist_ok=True)
                dst.rename(old)
                saved.append((dst, old))
        for rel in files:
            dst = OUT / rel
            (patch / rel).rename(dst)
            installed.append((dst, patch / rel))
    except OSError as exc:
        for dst, src in reversed(installed):
            dst.rename(src)
        for dst, old in reversed(saved):
            old.rename(dst)
        sys.exit(f"Patch deferred, previous release restored: {exc}")
    drop(patch)


def smoke(a):
    clip = "_scratch/clips/package_smoke"
    log = ROOT / "DinoHunter/Saved/Logs/package_smoke.log"
    # Share the recording validation, off-screen window, cache and budget checks with every other UE run.
    cmd = [sys.executable, "Tools/ue.py", "--timeout", "900", "--res", "1280x720", "--log", "package_smoke",
           "exe", *([a.map] if a.map else []), "-Scene=World", "-Place=Lake", "-Season=Summer", "-Weather=Clear",
           "-Hour=9", "-Seed=1", "-Seconds=3", f"-Record={clip}"]
    code = step("smoke clip", cmd)
    bad, n = problems(log)
    print(f"   game log: {n} suspicious lines")
    for b in bad:
        print("    ", b)
    if code:
        return False
    chk = step("smoke check", [sys.executable, "Tools/check_clip.py", clip, "--seconds", "3", "--size", "1280x720", "--frames", "6"])
    return code == 0 and chk == 0


def cooked_sizes(cooked):
    sizes = {}
    base = cooked / "DinoHunter/Content"
    if base.exists():
        for d in sorted(base.iterdir()):
            n = size(d) if d.is_dir() else d.stat().st_size
            if n > 100000:
                sizes[d.name] = n
        sizes["(engine)"] = size(cooked / "Engine")
    return sizes


def report(sizes):
    r = {"time": time.strftime("%Y-%m-%d %H:%M"), "seconds": TIMES, "package_bytes": size(OUT), "files": {}, "content": {}}
    r["archives"] = {f.name:f.stat().st_size for f in sorted((OUT/"DinoHunter/Content/Paks").glob("DinoHunter-Windows*.pak"))}
    print(f"== {OUT}: {gb(r['package_bytes'])}")
    for f in sorted((f for f in OUT.rglob("*") if f.is_file()), key=lambda f: -f.stat().st_size)[:8]:
        r["files"][str(f.relative_to(OUT))] = f.stat().st_size
        print(f"   {gb(f.stat().st_size):>10}  {f.relative_to(OUT)}")
    r["content"] = sizes
    if sizes:
        print("   cooked, before compression: " + ", ".join(f"{k} {gb(v)}" for k, v in sorted(r["content"].items(), key=lambda x: -x[1])))
    (ROOT / "Build/package_report.json").write_text(json.dumps(r, indent=1), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default="DinoHunter")
    ap.add_argument("--config", default="Development", choices=["Development", "Shipping"])
    ap.add_argument("--map", default="")
    ap.add_argument("--jobs", default=4, type=int)
    ap.add_argument("--stage-only", action="store_true", help="use a compiled target and completed cook")
    ap.add_argument("--compact", action="store_true", help="compress local PCH caches and stream a clean cook into independently verified paks")
    for o in ("quick", "skip-cook", "smoke", "only-smoke", "gpu-cook", "iterate", "keep-cooked"):
        ap.add_argument(f"--{o}", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    if a.only_smoke:
        sys.exit(0 if smoke(a) else 1)
    proj = (ROOT / a.project).resolve()
    up = proj / "DinoHunter.uproject"
    cooked = proj / "Saved/Cooked/Windows"
    staged = proj / "Saved/StagedBuilds/Windows"
    exe = "DinoHunter.exe" if a.config == "Development" else "DinoHunter-Win64-Shipping.exe"
    py = [sys.executable]

    if a.stage_only:
        a.skip_cook = True
    elif step("compile game", [*py, "Tools/build.py", "game", "--project", a.project, "--config", a.config, "--jobs", str(a.jobs)]):
        sys.exit("FAILED: compile")

    content = {}
    if a.quick:
        if not (OUT / "DinoHunter.exe").exists():
            sys.exit("no package in Build/Windows yet: run without --quick first")
        quick_release(proj, exe, a.config)
    else:
        env = dict(os.environ)
        uat = ROOT / "_scratch/uat"
        for d in (ROOT / "DDC", ROOT / "_scratch/uba", uat / "tmp", uat / "log", uat / "saved"):
            d.mkdir(parents=True, exist_ok=True)
        env.update({"UE-LocalDataCachePath": str(ROOT / "DDC"), "UBA_ROOT": str(ROOT / "_scratch/uba"), "uebp_LogFolder": str(uat / "log"),
                    "uebp_EngineSavedFolder": str(uat / "saved"), "TMP": str(uat / "tmp"), "TEMP": str(uat / "tmp"), "MSYS_NO_PATHCONV": "1"})
        if not a.skip_cook:
            # The shared build folder already has a finished editor build in _run/b<N>; the main project compiles its own.
            runner, latest = a.project, ROOT / "_run/latest.txt"
            if "_wt" in Path(a.project).parts and latest.exists():
                runner = f"_run/{latest.read_text(encoding='utf-8').strip()}/DinoHunter"
            elif step("compile editor", [*py, "Tools/build.py", "--project", a.project, "--jobs", str(a.jobs)]):
                sys.exit("FAILED: compile editor")
            elif latest.exists():
                runner = f"_run/{latest.read_text(encoding='utf-8').strip()}/DinoHunter"      # Tools/build.py published it there
            if a.compact and proj == ROOT/"DinoHunter" and a.config=="Development":
                from pch_space import store
                for target in ("game","editor"):
                    store(target)
            made, cook_log = ROOT / runner / "Saved/Cooked/Windows", ROOT / runner / "Saved/Logs/cook.log"
            print(f"   cooking with {runner}")
            if not a.iterate:
                drop(cooked)
                drop(made)
            cook = [*py, "Tools/ue.py", "--project", runner, "--timeout", "21600", "--slot-wait", "21600", "--log", "cook", *(["--gpu"] if a.gpu_cook else []),
                    "cmdlet", "Cook", "-TargetPlatform=Windows", "-skipeditorcontent", "-SkipZenStore", "-corelimit=7", "-WaitMutex",
                    *([f"-map={a.map}"] if a.map else []), *(["-iterate"] if a.iterate else ["-unversioned"])]
            code = step("cook", cook, env, log=ROOT / "_scratch/uat/cook_console.txt")
            bad, n = problems(cook_log)
            print(f"   cook log: {n} errors and warnings about missing things")
            for b in bad:
                print("    ", b)
            # Keep the last working package on disk if any asset or map failed.
            if code or not list(made.rglob("*.umap")):
                sys.exit(f"FAILED: cook, see {cook_log}")
            if made.resolve() != cooked.resolve():
                drop(cooked)
                cooked.parent.mkdir(parents=True, exist_ok=True)
                made.rename(cooked)
        stream = (a.compact and not (a.iterate or a.skip_cook or a.keep_cooked)
                  and proj == ROOT/"DinoHunter" and a.config == "Development")
        content = cooked_sizes(cooked)
        drop(staged)
        if not wait_room(4, "packaging"):
            sys.exit("FAILED: no memory for the staging step, try --skip-cook later")
        preflight("stage")
        # UE 5.8 UAT writes Engine/Intermediate/Build/BuildCookRun/StagedBuild_DinoHunter.ini.
        # The installed engine is shared and read-only. Write the marker inside the staged game.
        code = step("stage", [*py, "-u", "Tools/stage.py", "--project", a.project, "--config", a.config,
                              *(["--stream-paks"] if stream else [])],
                    env, log=ROOT / "_scratch/uat/stage_console.txt")
        if code or not (staged / "DinoHunter.exe").exists():
            lines = open(ROOT / "_scratch/uat/stage_console.txt", encoding="utf-8", errors="replace").read().splitlines()
            print("\n".join(x for x in lines if re.search(r"error|exception|fail", x, re.I))[-4000:] or "\n".join(lines[-30:]))
            sys.exit("FAILED: stage, see _scratch/uat/stage_console.txt")
        copy_loose(staged / "DinoHunter")
        drop(OLD)
        OUT.parent.mkdir(exist_ok=True)
        if OUT.exists():
            try:
                OUT.rename(OLD)
            except PermissionError:
                sys.exit(f"the old package is in use (game running?). The new one waits in {staged}")
        try:
            if (OLD / "DinoHunter/Saved").exists():
                shutil.copytree(OLD / "DinoHunter/Saved", staged / "DinoHunter/Saved", dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("Logs", "Crashes"))
            staged.rename(OUT)
        except OSError:
            if OLD.exists() and not OUT.exists():
                OLD.rename(OUT)
            raise
        drop(OLD)
        for d in (uat / "saved", uat / "tmp"):            # _scratch/tmp belongs to everybody: not touched
            drop(d)
    report(content)
    if not a.quick and not a.keep_cooked:
        drop(cooked)
    ok = smoke(a) if a.smoke else True
    print(f"{'PACKAGE OK' if ok else 'PACKAGE MADE, SMOKE TEST FAILED'} in {time.time() - t0:.0f} s: {OUT / 'DinoHunter.exe'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
