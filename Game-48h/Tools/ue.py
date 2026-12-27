"""Run Unreal for this project without a window, politely on a shared machine.

    python Tools/ue.py cmdlet DinoImport -Manifest=...        # own or engine commandlet, no GPU (-nullrhi)
    python Tools/ue.py cmdlet DinoImport --gpu -- -Foo=1      # commandlet that needs rendering
    python Tools/ue.py py script.py [args]                    # editor Python, no GPU (add --gpu if needed)
    python Tools/ue.py game /Game/Maps/Reserve -Shots=x.json  # uncooked game, offscreen
    python Tools/ue.py exe -Scene=Hunt ...                    # packaged game from Build/Windows

Common options (before the mode): --project _wt/x/DinoHunter, --timeout 900, --res 1280x720, --slot-wait 3600.
Every run books its expected peak of memory at the desk of both games (Tools/shared_mem.py, --mem <GB> overrides the guess) and starts when it
fits. One picture-making game at a time (the card has 12 GB), one import with rendering, two jobs without a graphics card.
Only errors, our own log lines and the exit code are printed; the full log is <project>/Saved/Logs/<name>.log.
The process is stopped by its own pid on timeout, never by name.
"""
import argparse
import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import psutil

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "Tools"))
import shared_mem  # noqa: E402
from guard import build_goes_first, free_commit_gb, notice, preflight  # noqa: E402
UE = (Path(__import__('os').environ.get('UE_ROOT', 'C:/Program Files/Epic Games/UE_5.8')) / 'Engine/Binaries/Win64')
LOCKS = ROOT / "_scratch" / "locks"
MIN_FREE_MB = 4500


def free_vram():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20).stdout
        return int(out.strip().splitlines()[0])
    except Exception:
        return 0


class Slot:
    def __init__(self, kind, n, wait, need_vram, peak=0.0, label=""):
        self.kind, self.n, self.wait, self.need, self.peak, self.label = kind, n, wait, need_vram, peak, label
        self.path = None

    def __enter__(self):
        LOCKS.mkdir(parents=True, exist_ok=True)
        t0, told = time.time(), False
        # First come, first served; UE_PRIO=0 in the environment goes before the others (default 5).
        ticket = LOCKS / f"q_{self.kind}_{os.environ.get('UE_PRIO', '5')}_{int(t0 * 10)}_{os.getpid()}"
        ticket.touch()
        atexit.register(lambda: ticket.unlink(missing_ok=True))
        while True:
            queue = []
            for q in sorted(LOCKS.glob(f"q_{self.kind}_*")):
                if psutil.pid_exists(int(q.name.rsplit("_", 1)[1])):
                    queue.append(q)
                else:
                    q.unlink(missing_ok=True)
            for i in range(self.n if ticket in queue[:self.n] else 0):
                p = LOCKS / f"{self.kind}{i}"
                try:
                    fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                    os.write(fd, str(os.getpid()).encode())
                    os.close(fd)
                except (FileExistsError, PermissionError):
                    try:
                        if not psutil.pid_exists(int(p.read_text())):
                            p.unlink()
                    except (OSError, ValueError):
                        pass
                    continue
                if self.need and free_vram() < self.need:
                    p.unlink(missing_ok=True)
                    break
                if build_goes_first() or (self.peak and not shared_mem.ask(self.peak, self.label)):
                    p.unlink(missing_ok=True)
                    break
                self.path = p
                ticket.unlink(missing_ok=True)
                return self
            if time.time() - t0 > self.wait:
                sys.exit(f"no free {self.kind} slot after {self.wait} s (video memory free: {free_vram()} MB)")
            if not told and time.time() - t0 > 20:
                print(f"waiting for a {self.kind} slot (free commit memory {free_commit_gb():.0f} GB)...", flush=True)
                told = True
            time.sleep(3)

    def __exit__(self, *a):
        if self.path:
            self.path.unlink(missing_ok=True)


def watch(p, timeout, log):
    """Waits for the process. Stops it (our own process, by pid) after the timeout, when it has hung (no log and no CPU for 6 minutes),
    or when the common desk names it because the whole system is about to run out of memory."""
    t0 = mark = time.time()
    last = None
    watch.peak = 0.0
    while True:
        try:
            return p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass
        code = None
        try:
            tree = [psutil.Process(p.pid)]
            tree += tree[0].children(recursive=True)
            cpu = big = 0.0
            for q in tree:
                try:
                    cpu += sum(q.cpu_times()[:2])
                    big = max(big, q.memory_info().private / 2**30)
                except psutil.Error:
                    pass
            watch.peak = max(watch.peak, big)
            state = (log.stat().st_size if log.exists() else 0, int(cpu / 2))
        except (psutil.Error, OSError):
            continue
        if state != last:
            last, mark = state, time.time()
        v = shared_mem.victim()
        if v and v["pid"] == os.getpid():
            code = -996
        elif time.time() - mark > 360:
            code = -998
        elif time.time() - t0 > timeout:
            code = -999
        if code:
            for q in reversed(tree):
                try:
                    q.kill()
                except psutil.Error:
                    pass
            return code


def package_issues(log):
    """Audit the archives and sound entries actually opened by the packaged run."""
    root = ROOT/"Build/Windows/DinoHunter/Content"
    installed = {p.name:p.stat().st_size for p in (root/"Paks").glob("DinoHunter-Windows*.pak")}
    report = ROOT/"Build/package_report.json"
    if report.is_file():
        expected = json.loads(report.read_text(encoding="utf-8")).get("archives")
        if expected and expected != installed:
            yield "Packaged archives differ from the last successful staging report"
    text = log.read_text(encoding="utf-8",errors="replace")
    mounted = set(re.findall(r"Mounted Pak file '[^']*/(DinoHunter-Windows[^']*\.pak)'",text))
    if not installed or set(installed)!=mounted:
        yield f"Archive mismatch. Missing {set(installed)-mounted}, unexpected {mounted-set(installed)}"
    sound = re.search(r"LogDino: Display: Audio: (\d+) sounds, (\d+) files,",text)
    bank = root/"DinoData/audio_bank.json"
    if sound and bank.is_file():
        data = json.loads(bank.read_text(encoding="utf-8-sig"))["sounds"]
        counts = len(data),sum(len(d["sec"]) for d in data.values())
        if tuple(map(int,sound.groups()))!=counts:
            yield f"Incomplete packaged audio: {sound[0]}, expected {counts}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default="DinoHunter")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--res", default="1280x720")
    ap.add_argument("--slot-wait", type=int, default=3600)
    ap.add_argument("--log", default="")
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--vram", type=int, default=MIN_FREE_MB)
    ap.add_argument("--mem", type=float, default=0, help="expected peak of memory in GB, booked before the start")
    ap.add_argument("--show", default="", help="extra regex of log lines to print")
    ap.add_argument("--full", action="store_true", help="print every warning too")
    ap.add_argument("mode", choices=["cmdlet", "py", "game", "exe"])
    ap.add_argument("rest", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    # Git Bash rewrites "/Game/..." into "<git root>/Game/...": undo it.
    GITROOT = re.compile(r"^(-\w+=)?[A-Za-z]:/.*?/?(/(?:Game|Engine|Script|DynamicWind|ProceduralVegetationEditor)/)")
    rest = [GITROOT.sub(lambda m: (m.group(1) or "") + m.group(2), r) if not Path(r).exists() else r for r in a.rest if r != "--"]
    if "--gpu" in rest:
        rest.remove("--gpu")
        a.gpu = True
    os.environ["MSYS_NO_PATHCONV"] = "1"
    # Working copies run the newest shared build (Tools/build.py): everybody's finished code, never locked by a compiler.
    latest = ROOT / "_run" / "latest.txt"
    main_proj = (ROOT / a.project).resolve()
    if a.mode != "exe" and a.project in ("DinoHunter", "DinoHunter/") and latest.exists():
        run = ROOT / "_run" / latest.read_text(encoding="utf-8").strip() / "DinoHunter"
        if (run / "DinoHunter.uproject").exists():
            a.project = str(run.relative_to(ROOT))
            a.follow = True
            # Settings may change without a build.
            for f in (main_proj / "Config").glob("*.ini"):
                if (run / "Config" / f.name).read_bytes() != f.read_bytes() if (run / "Config" / f.name).exists() else True:
                    shutil.copy2(f, run / "Config" / f.name)
    proj = (ROOT / a.project).resolve()
    # Build.bat (which the editor calls at start) queues on a lock file in TMP: a private folder keeps our builds from blocking our runs.
    TMP = ROOT / "_scratch" / "tmp" / f"ue_{os.getpid()}"
    TMP.mkdir(parents=True, exist_ok=True)
    ENV = dict(os.environ, **{"UE-LocalDataCachePath": str(ROOT / "DDC"), "UBA_ROOT": str(ROOT / "_scratch/uba"), "TMP": str(TMP), "TEMP": str(TMP), "MSYS_NO_PATHCONV": "1"})
    up = proj / "DinoHunter.uproject"
    name = a.log or f"{a.mode}_{time.strftime('%H%M%S')}_{os.getpid()}"
    log = main_proj / "Saved" / "Logs" / f"{name}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    common = [f"-abslog={log}", f"-GameRoot={ROOT}", "-unattended", "-nosplash", "-nop4", "-NoCrashDialog", f"-LocalDataCachePath={ROOT / 'DDC'}", "-stdout", "-FullStdOutLogOutput", "-Multiprocess"]
    gpu = (a.gpu or a.mode in ("game", "exe")) and "-nullrhi" not in rest       # sound tests need no graphics card
    if a.mode == "cmdlet":
        cmd = [str(UE / "UnrealEditor-Cmd.exe"), str(up), f"-run={rest[0]}", *rest[1:], *common]
        cmd += ["-AllowCommandletRendering"] if gpu else ["-nullrhi"]
    elif a.mode == "py":
        script = Path(rest[0]).resolve()
        args = " ".join(rest[1:])
        cmd = [str(UE / "UnrealEditor-Cmd.exe"), str(up), "-run=pythonscript", f"-script={script} {args}".strip(), *common]
        cmd += ["-AllowCommandletRendering"] if gpu else ["-nullrhi"]
    elif a.mode == "game":
        w, h = a.res.lower().split("x")
        cmd = [str(UE / "UnrealEditor-Cmd.exe"), str(up), rest[0], "-game", "-RenderOffscreen", f"-ResX={w}", f"-ResY={h}", "-ForceRes", "-windowed", *rest[1:], *common]
    else:
        w, h = a.res.lower().split("x")
        exe = ROOT / "Build/Windows/DinoHunter.exe"
        cmd = [str(exe), "-RenderOffscreen", f"-ResX={w}", f"-ResY={h}", "-ForceRes", "-windowed", *rest, f"-abslog={log}", f"-GameRoot={ROOT}", "-unattended", "-NoCrashDialog"]
    pat = re.compile(r"(Error:|Fatal|Assertion failed|LogDino|appError|Unhandled Exception|Traceback|LogPython: Error" + (f"|{a.show}" if a.show else "") + ("|Warning:" if a.full else "") + ")")
    skip = re.compile(r"(LogDerivedDataCache|LogZen|LogHttp|LogEOS|LogAudioCapture|LogTurnkey)")
    t0 = time.time()
    playing = gpu and a.mode in ("game", "exe")
    w = int(a.res.lower().split("x")[0])
    guess = 9.0 if a.mode == "exe" else 13.0 if rest and rest[0] == "Cook" else (16.0 if w >= 2000 else 12.0) if playing else 9.0
    # A short check of the lead (UE_PRIO=0) may run beside a long one when the card has room for a second game.
    urgent = playing and os.environ.get("UE_PRIO") == "0"
    with Slot("gpu" if playing else "gpuimport" if gpu else "cpu", 2 if urgent or not gpu else 1, a.slot_wait, 5300 if urgent else a.vram if gpu else 0, a.mem or guess, name):
        # The queue can take long and Tools/build.py keeps only the last builds: start the newest one now, not the one of the time of asking.
        if getattr(a, "follow", False) and latest.exists():
            now = f"_run/{latest.read_text(encoding='utf-8').strip()}"
            was = "/".join(a.project.replace("\\", "/").split("/")[:2])
            if now != was and (ROOT / now / "DinoHunter" / "DinoHunter.uproject").exists():
                for x, y in ((was, now), (was.replace("/", "\\"), now.replace("/", "\\"))):
                    cmd = [c.replace(x + "/", y + "/").replace(x + "\\", y + "\\") for c in cmd]
        if not any(x.lower().startswith("-corelimit=") for x in cmd):
            cmd.append("-corelimit=8")
        if gpu and "-RenderOffscreen" not in cmd:
            cmd.append("-RenderOffscreen")
        if not any(x.lower().startswith("-localdatacachepath=") for x in cmd):
            cmd.append(f"-LocalDataCachePath={ROOT / 'DDC'}")
        preflight(name)
        p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=ENV, creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        code = watch(p, a.timeout, log)
    if TMP.resolve().parent == (ROOT / "_scratch/tmp").resolve() and TMP.name == f"ue_{os.getpid()}":
        shutil.rmtree(TMP, ignore_errors=True)
    shown = 0
    if log.exists():
        for line in open(log, encoding="utf-8", errors="replace"):
            if pat.search(line) and not skip.search(line):
                print(line.rstrip()[:600])
                shown += 1
                if shown > 150:
                    print("... more in the log")
                    break
    # The Development executable can log an ensure, keep rendering and
    # return success. Inspect the complete log even when the console limit
    # was reached by population and streaming diagnostics.
    if not code and a.mode in ("game", "exe"):
        if not log.is_file() or log.stat().st_mtime < t0-2:
            print("No fresh runtime log")
            code = 73
        else:
            issue = re.compile(r"Ensure condition failed|Assertion failed|Fatal error:|Unhandled Exception|LogDino\w*: Error:")
            with log.open(encoding="utf-8",errors="replace") as source:
                findings = [s.rstrip()[:420] for s in source if issue.search(s)]
            if a.mode=="exe":
                findings.extend(package_issues(log))
            if findings:
                print(f"{len(findings)} runtime issue(s), including errors recovered by Unreal:")
                for row in findings[:6]:
                    print(row)
                code = 74
    clip = next((v.split("=", 1)[1] for v in rest if v.lower().startswith("-record=")), "")
    if clip and not code and a.mode in ("game", "exe"):
        dest = ROOT / clip.strip('"')
        if dest.suffix.lower() == ".mp4":
            dest = dest.with_suffix("")
        files = [Path(str(dest)+ext) for ext in (".mp4", ".events.json")]
        ok = log.exists() and "LogDinoRec: Display: RECORD OK " in log.read_text(encoding="utf-8", errors="replace")
        if not ok or not all(f.is_file() and f.stat().st_size>0 and f.stat().st_mtime>=t0-2 for f in files):
            print(f"Recorder failed to produce a fresh validated clip and events at {dest}")
            code = 72
    notice()
    why = {-999: " TIMEOUT", -998: " HUNG (no log, no CPU for 6 minutes, stopped)", -996: " STOPPED: the whole system was running out of memory, run it again"}.get(code, "")
    print(f"exit={code}{why} {time.time() - t0:.0f}s peak {watch.peak:.1f} GB log={log.relative_to(ROOT)}")
    sys.exit(0 if code == 0 else 1)


if __name__ == "__main__":
    main()
