"""Run the game without a window and get a clip or a picture. Waits for the free `ue` slot, prints errors, files and times.

    python Tools/game.py [--sb name] [--packaged] [--timeout 1800] [--log] [--show N] -- [/Game/Map/Name] <game args>

    python Tools/game.py --sb cap -- /Game/CapTest/CapTest -Record=Clips/test -Seconds=10
    python Tools/game.py --sb nature -- /Game/World/Reserve -Shot=Work/nature/x.png -Hour=6 -Weather=Fog -Res=1600x900
    python Tools/game.py --packaged -- -Scene=Hunt -Species=TRex -Record=Clips/trex_night

--sb        sandbox with your own DLLs (default: the main project)      --packaged   Build/Windows/DinoHunter.exe
--log       print every LogDino line                                     --show N     how many error lines to print (30)
Relative paths in -Record, -Shot, -CamPath are taken from the main game folder. All parameters: Docs/CAPTURE.md.
Exit code: that of the game (0 = files are written), 98 = timeout.
"""
import argparse, os, re, subprocess, sys, time, gzip, json, datetime, shutil
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from slot import Slot, ROOT, notice
from localbuild import resources, base_env

EDITOR = "C:/Program Files/Epic Games/UE_5.8/Engine/Binaries/Win64/UnrealEditor-Cmd.exe"


def main():
    argv = sys.argv[1:]
    cut = argv.index("--") if "--" in argv else len(argv)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sb"); ap.add_argument("--packaged", action="store_true"); ap.add_argument("--exe")
    ap.add_argument("--timeout", type=float, default=1800); ap.add_argument("--log", action="store_true"); ap.add_argument("--show", type=int, default=30)
    a = ap.parse_args(argv[:cut])
    root = str(ROOT).replace("\\", "/")
    args = []
    # PowerShell can tokenize -Hour=7.6 and -Shot=foo.png as two argv elements.
    game_args = []
    for token in argv[cut+1:]:
        if token.startswith(".") and game_args and game_args[-1].startswith("-") and "=" in game_args[-1]:
            game_args[-1] += token
        else: game_args.append(token)
    for x in game_args:
        m = re.match(r"^-(record|shot|campath|setfile)=(.+)$", x, re.I)
        if m and not os.path.isabs(m[2].strip('"')):
            x = f"-{m[1]}={root}/{m[2].strip(chr(34))}"
        args.append(x)
    name = a.sb or ("packaged" if a.packaged else "main")
    logdir = ROOT / "Work" / "logs"; logdir.mkdir(parents=True, exist_ok=True)
    log = logdir / (f"game_exe_{os.getpid()}.log" if a.exe else f"game_{name}.log")   # two packaged games may run side by side
    for old in sorted(logdir.glob("game_exe_*.log"), key=lambda f: f.stat().st_mtime)[:-8]: old.unlink(missing_ok=True)
    if a.packaged or a.exe:
        exe = str((ROOT / a.exe).resolve()) if a.exe else f"{root}/Build/Windows/DinoHunter.exe"
        if not Path(exe).exists(): sys.exit(f"no build: {exe}")
        cmd = [exe] + args + [f"-abslog={log}", "-unattended"]
    else:
        proj = f"{root}/Work/sb/{a.sb}" if a.sb else root
        if not Path(proj, "DinoHunter.uproject").exists(): sys.exit(f"no project {proj}")
        if not any(x.lower().startswith(("-record", "-shot")) for x in args) and not any(x.lower() == "-showwindow" for x in args):
            args += ["-RenderOffscreen", "-ResX=1280", "-ResY=720", "-ForceRes"]
        maps = [x for x in args if x.startswith("/Game/") or x.startswith("/Engine/")]
        rest = [x for x in args if x not in maps]
        cmd = [EDITOR, f"{proj}/DinoHunter.uproject"] + maps + ["-game"] + rest + [
            "-unattended", "-nosplash", "-nop4", "-DDC=InstalledNoZenLocalFallback", f"-LocalDataCachePath={root}/DDC", f"-abslog={log}"]

    env = base_env()
    # -Shot and -Record are always offscreen. Restrict resource use on the shared machine.
    cmd.extend(["-WaitMutex","-NoZenAutoLaunch","-NoLiveCoding","-NoSplash","-corelimit=6","-NoCrashDialog"])
    if "-RenderOffscreen" not in cmd and "-showwindow" not in [s.lower() for s in cmd]:
        cmd += ["-RenderOffscreen"]
    if a.packaged or a.exe:
        cmd.extend(["-DDC=InstalledNoZenLocalFallback",f"-LocalDataCachePath={root}/DDC"])
    env["UE-LocalDataCachePath"]=f"{root}/DDC"
    with Slot("ue", f"sb:{name} game {' '.join(args)}"):
        for left in range(40, -1, -1):   # keeps its place in the queue while somebody else's job still holds the memory
            try: resources(required=6 if (a.packaged or a.exe) else 10, vram=3700, free=24); break
            except SystemExit:
                if not left: raise
                time.sleep(9)
        archive=logdir/"runs"
        archive.mkdir(exist_ok=True)
        if log.exists():
            stamp=datetime.datetime.fromtimestamp(log.stat().st_mtime).strftime("%Y%m%d-%H%M%S-%f")
            with log.open('rb') as src, gzip.open(archive/(stamp+'_'+name+'.log.gz'),'wb',compresslevel=2) as dst:
                shutil.copyfileobj(src,dst)
            log.unlink()
        t0 = time.time()
        p = subprocess.Popen(cmd, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            rc = p.wait(a.timeout)
        except subprocess.TimeoutExpired:
            import psutil
            for c in psutil.Process(p.pid).children(recursive=True) + [psutil.Process(p.pid)]:  # only our own tree
                try: c.kill()
                except psutil.Error: pass
            rc = 98
        dt = time.time() - t0
        if log.exists():
            capture_log=log.read_text(encoding="utf-8",errors="replace")
            if rc==0 and ('[Record] FAILED:' in capture_log or
                          (any(x.lower().startswith(('-record=','-shot=')) for x in args)
                           and '[Record] DONE ' not in capture_log)):
                print("Capture did not complete successfully. See",log)
                rc=97
            try:
                from field_report import parse, dump
                eventlog=dump(parse(log))
                if eventlog: print("Field report:",eventlog)
            except Exception as err: print("Could not save field report:",err)
        with (logdir/"runs.jsonl").open('a',encoding='utf-8') as journal:
            journal.write(json.dumps(dict(start=datetime.datetime.fromtimestamp(t0).isoformat(),kind=name,args=args,rc=rc,elapsed=round(dt,2)),ensure_ascii=False)+'\n')
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines() if log.exists() else []
    seen, shown = set(), 0
    for x in lines:
        y = re.sub(r"^(\[[^\]]*\]){1,2}", "", x)
        if "UE::UnifiedErrorTest::" in y: continue
        if "LogDino" in y:
            if a.log or "[Record]" in y or "[Scene]" in y or "Error" in y or "Warning" in y: print(y[:600])
        elif re.search(r"\b(Error|Fatal error|Assertion failed|Unhandled Exception|Ensure condition)\b", y) and not y.startswith("LogHttp") and y not in seen:
            seen.add(y); shown += 1
            if shown <= a.show: print("  !", y[:400])
    if shown > a.show: print(f"  ! ... {shown - a.show} more kinds of errors")
    print(f"exit {rc}, {dt:.0f} s, log {log}")
    notice(name)
    sys.exit(rc if rc < 256 else 1)


if __name__ == "__main__":
    main()
