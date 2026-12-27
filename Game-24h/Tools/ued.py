"""One shared headless Unreal editor for the whole project. Agents send it Python jobs.

    python Tools/ued.py run Scripts/ue/import_x.py --args '{"a":1}' [--timeout 600]
    python Tools/ued.py exec "print(unreal.SystemLibrary.get_engine_version())"
    python Tools/ued.py start | stop | restart | status | log [N]
    add  --sb <name>  right after ued.py to use the editor of your own sandbox (Tools/sb.py)

The editor starts by itself on the first job (about 40 s), stays open, and quits after 4 idle minutes to free memory.
Jobs run one at a time in order. At most 2 editors of this project; memory is booked at the desk of both games (Tools/shared_mem.py); an idle editor closes after 6 s when somebody waits, after 90 s anyway.
Tools/build.sh stops it before compiling C++ (the DLL is locked) and the next job starts it again.
"""
import argparse, json, os, subprocess, sys, time, uuid
from pathlib import Path
import psutil
sys.path.insert(0, str(Path(__file__).parent))
from slot import Slot, ROOT, notice

PROJ, NAME = ROOT, "main"
if len(sys.argv) > 2 and sys.argv[1] == "--sb":
    NAME = sys.argv[2]; PROJ = ROOT / "Work" / "sb" / NAME; del sys.argv[1:3]
    if not (PROJ / "DinoHunter.uproject").exists(): sys.exit(f"no sandbox {NAME}: python Tools/sb.py create {NAME}")
W = ROOT / "Work" / ("ued" if NAME == "main" else f"ued_{NAME}")
MAX_EDITORS = 2
W.mkdir(parents=True, exist_ok=True)
ENGINE = "C:/Program Files/Epic Games/UE_5.8/Engine/Binaries/Win64/UnrealEditor.exe"
ALIVE, PIDF, LOG = W / "alive.json", W / "pid.txt", W / "editor.log"


def proc(pidf=None):
    try:
        p = psutil.Process(int((pidf or PIDF).read_text()))
        if p.is_running() and "UnrealEditor" in p.name() and str(ROOT).lower().replace("\\", "/") in " ".join(p.cmdline()).lower().replace("\\", "/"):
            return p
    except Exception:
        return None


def editors_open():
    return sum(1 for f in (ROOT / "Work").glob("ued*/pid.txt") if proc(f) is not None)


def start(wait=True):
    (W / "queue").mkdir(parents=True, exist_ok=True); (W / "done").mkdir(parents=True, exist_ok=True)
    if proc() is not None and ALIVE.exists(): return  # already open: no slot, no memory check
    with Slot("ued_start", f"sb:{NAME} editor start"):
        if proc() is None:
            t0 = time.time()
            while editors_open() >= MAX_EDITORS:
                (ROOT / "Work" / "ued_waiting").write_text(NAME)
                if time.time() - t0 > 1500: sys.exit("[ued] 3 editors of this project are already open; stop one of yours or try later")
                time.sleep(2)
            r = str(ROOT).replace("\\", "/")
            pr = str(PROJ).replace("\\", "/")
            w = str(W).replace("\\", "/")
            cmd = [ENGINE, f"{pr}/DinoHunter.uproject", f"-UedDir={w}", "-RenderOffscreen", "-WaitMutex", "-unattended", "-NoLiveCoding", "-NoRestoreOpenAssetTabs", "-NoCrashDialog", "-NoRider", "-NoZenAutoLaunch", "-corelimit=5", "-nosplash", "-NoSound", "-nop4", "-AutoDeclinePackageRecovery",
                   "-DDC=InstalledNoZenLocalFallback", f"-LocalDataCachePath={r}/DDC", "-UedServer",
                   "-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorPerformanceSettings]:bThrottleCPUWhenNotForeground=False",
                   f"-abslog={w}/editor.log", "-ResX=1920", "-ResY=1080"]
            ALIVE.unlink(missing_ok=True)
            from localbuild import resources, base_env
            for left in range(40, -1, -1):
                try: resources(8, 3650, free=24); break
                except SystemExit:
                    if not left: raise
                    time.sleep(8)
            p = subprocess.Popen(cmd, cwd=ROOT, env=base_env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS)
            PIDF.write_text(str(p.pid)); import shared_mem; shared_mem.ask(10, f"editor {NAME}", pid=p.pid)
            print(f"[ued] editor starting, pid {p.pid}", flush=True)
        if wait:
            t0 = time.time()
            while not ALIVE.exists():
                if proc() is None:
                    sys.exit("[ued] the editor died while starting; see " + str(LOG))
                if time.time() - t0 > 600:
                    sys.exit("[ued] the editor did not come up in 600 s")
                time.sleep(0.5)
            if time.time() - t0 > 2: print(f"[ued] ready after {time.time()-t0:.0f} s", flush=True)


def stop():
    p = proc()
    if not p:
        print("[ued] not running"); return
    for c in p.children(recursive=True):
        try: c.kill()
        except Exception: pass
    p.kill(); p.wait(30)
    ALIVE.unlink(missing_ok=True); PIDF.unlink(missing_ok=True)
    print("[ued] stopped")


def submit(script, args, timeout):
    for attempt in range(2):
        start()
        jid = f"{time.time():.3f}-{uuid.uuid4().hex[:6]}"
        tmp = W / "queue" / f"{jid}.tmp"
        tmp.write_text(json.dumps({"script": str(Path(script).resolve()).replace("\\", "/"), "args": args}), encoding="utf-8")
        tmp.rename(W / "queue" / f"{jid}.json")
        res = W / "done" / f"{jid}.json"
        t0 = time.time(); taken = None
        while not res.exists():
            if proc() is None:
                (W / "queue" / f"{jid}.json").unlink(missing_ok=True)
                if taken:
                    print(f"[ued] EDITOR CRASHED while running this job ({time.time()-taken:.0f} s in). Last log lines:")
                    tail(60, True); return 3
                break
            if taken is None and not (W / "queue" / f"{jid}.json").exists():
                taken = time.time()
            if taken and time.time() - taken > timeout:
                print(f"[ued] job timed out after {timeout} s (it may still be running)"); return 4
            time.sleep(0.15)
        else:
            time.sleep(0.05)
            r = json.loads(res.read_text(encoding="utf-8")); res.unlink(missing_ok=True)
            if r["output"]: print(r["output"].rstrip())
            if r["error"]: print("[ued] PYTHON ERROR\n" + r["error"].rstrip())
            print(f"[ued] {'ok' if r['ok'] else 'FAILED'} in {r['seconds']} s"); notice(NAME)
            return 0 if r["ok"] else 1
        print("[ued] editor went away before taking the job, retrying", flush=True)
    return 5


def tail(n, errors=False):
    try:
        L = LOG.read_text(encoding="utf-8", errors="replace").splitlines()
        if errors: L = [x for x in L[-600:] if any(k in x for k in ("Error", "Fatal", "Assert", "Critical", "Callstack", "UnrealEditor-"))]
        print("\n".join(x[:300] for x in L[-n:]))
    except OSError as e:
        print(e)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["run", "exec", "start", "stop", "restart", "status", "log"]); ap.add_argument("what", nargs="?")
    ap.add_argument("--args", default="{}"); ap.add_argument("--timeout", type=float, default=600)
    a = ap.parse_args()
    if a.cmd == "start": start()
    elif a.cmd == "stop": stop()
    elif a.cmd == "restart": stop(); start()
    elif a.cmd == "status":
        p = proc(); print("running pid %d, %.1f GB" % (p.pid, p.memory_info().rss / 1e9) if p else "not running", ALIVE.read_text() if ALIVE.exists() else "")
    elif a.cmd == "log": tail(int(a.what or 60))
    elif a.cmd == "exec":
        f = W / f"exec_{uuid.uuid4().hex[:8]}.py"; f.write_text(a.what, encoding="utf-8")
        rc = submit(f, json.loads(a.args), a.timeout); f.unlink(missing_ok=True); sys.exit(rc)
    else:
        sys.exit(submit(a.what, json.loads(a.args), a.timeout))
