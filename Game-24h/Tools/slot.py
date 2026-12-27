"""Named semaphores shared by every agent of this project.

    python Tools/slot.py <name> -- <command ...>      run the command while holding a slot
    python Tools/slot.py --status                     who holds what

Slots (how many may run at once):
    ue       1   Unreal editor / game / commandlet / packaged game: one at a time together with the shared editors, and only while Windows can commit 24 GB
    build    1   UnrealBuildTool compile or packaging
    gpu      2   Blender Cycles GPU render, torch jobs on CUDA
    blender  3   Blender CPU jobs (modelling, baking, Workbench previews)
    cpu      3   heavy numpy/scipy work
    astra    3   GPT 6.3 Astra pictures (Tools/ref.py takes this one itself)
A slot is a lock file kept open by the holder, so it frees itself when the process dies.
"""
import json, os, subprocess, sys, time, msvcrt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import shared_mem   # the memory desk of both games (TASK.md, 25.12): a job books its peak and starts when it fits

ROOT = Path(__file__).resolve().parent.parent
LOCKS = ROOT / "Work" / "locks"
CAP = {"ue": 2, "build": 1, "gpu": 2, "blender": 3, "astra": 3, "ued_start": 1, "cpu": 3}
# EST_GB = the PEAK a job of that slot books at the memory desk of both games (Tools/shared_mem.py, rule of TASK.md)
EST_GB = {"ue": 12, "ued_start": 10, "gpu": 4, "blender": 2, "build": 4, "cpu": 2}
VRAM_SECOND = 6000   # MB of free video memory for a second Unreal process: a full card killed a game at 15:42
UE = ("ue", "ued_start")


def our_gb(fresh=False):
    """Pollers may reuse the sample for four seconds. Launches require a current reading."""
    c = LOCKS / "our_gb.txt"
    try:
        if not fresh and time.time() - c.stat().st_mtime < 4: return float(c.read_text())
    except (OSError, ValueError): pass
    try:
        import psutil
        n = 0.0; key = ROOT.name
        for pid in psutil.pids():
            try:
                q = psutil.Process(pid); m = q.memory_info().private / 2**30
                if m < 0.03: continue
                cmd = " ".join(q.cmdline())
                if key in cmd or ("Game-48h" not in cmd and key in q.cwd()): n += m
            except (psutil.Error, OSError, MemoryError): pass
        t = c.with_suffix(f".{os.getpid()}"); t.write_text(f"{n:.2f}"); os.replace(t, c)
        return n
    except Exception: return 0.0


def heavy():
    """Our running Unreal processes: [(pid, name, start time)]."""
    import psutil
    out = []
    for q in psutil.process_iter(["pid", "name", "create_time"]):
        if (q.info["name"] or "").lower() not in ("unrealeditor.exe", "unrealeditor-cmd.exe", "dinohunter.exe", "dinohunter-win64-shipping.exe"): continue
        try:
            if ROOT.name in " ".join(q.cmdline()) or ROOT.name in q.exe(): out.append((q.info["pid"], q.info["name"], q.info["create_time"]))
        except (psutil.Error, OSError): pass
    return out


def commit_free_gb():
    import ctypes
    class M(ctypes.Structure):
        _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong), ("tpf", ctypes.c_ulonglong),
                    ("apf", ctypes.c_ulonglong), ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong)]
    m = M(); m.n = ctypes.sizeof(m); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.apf / 2**30


def vram_free_mb():
    try: return int(subprocess.check_output(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], creationflags=subprocess.CREATE_NO_WINDOW).split()[0])
    except (OSError, ValueError, subprocess.SubprocessError, IndexError): return 0


def taken(lane):
    """is somebody holding this lock file"""
    try: f = open(LOCKS / f"{lane}.lock", "a+")
    except OSError: return True
    try: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1); f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1); return False
    except OSError: return True
    finally: f.close()


def rank(name, note):
    """Who gets memory first: Work/locks/prio.json = [[text in the command or sandbox name, number], ...], smaller first; then first come, first served."""
    if name == "build": return 0.0
    try:
        for key, v in json.loads((LOCKS / "prio.json").read_text(encoding="utf-8")):
            if key in note: return float(v)
    except (OSError, ValueError): pass
    return 3.0


def ahead(name, r, t0, light=False):
    """Somebody more important, or as important and earlier, waits for memory. light = the packaged game: it only queues behind other packaged games,
    so it can use a gap that is too small for the others."""
    d = LOCKS / "want"; d.mkdir(parents=True, exist_ok=True); me = str(os.getpid()); n = 0
    try: (d / f"{me}.json").write_text(json.dumps([r - (time.time() - t0) / 1800.0, t0] + (["light"] if light else [])))   # one step up per half hour of waiting
    except OSError: pass
    mine = (r - (time.time() - t0) / 1800.0, t0)
    for f in d.glob("*.json"):
        try:
            if time.time() - f.stat().st_mtime > 14: f.unlink(); continue
            v = json.loads(f.read_text())
            if f.stem != me and tuple(v[:2]) < mine and (len(v) > 2) == light: n += 1
        except (OSError, ValueError): pass
    return n


def reserved_gb():
    """What others have been promised in the last seconds and have not used yet."""
    n = 0.0
    for f in (LOCKS / "mem").glob("*.txt"):
        try:
            if time.time() - f.stat().st_mtime > 35: f.unlink()
            elif f.stem != str(os.getpid()): n += float(f.read_text() or 0)
        except (OSError, ValueError): pass
    return n


def promise(gb):
    (LOCKS / "mem").mkdir(parents=True, exist_ok=True)
    try: (LOCKS / "mem" / f"{os.getpid()}.txt").write_text(str(gb))
    except OSError: pass


def notice(name):
    """Messages of the coordinator for a sandbox: Work/notice/<name>.txt and all.txt, printed after every game or editor job."""
    for f in (ROOT / "Work" / "notice" / f"{name}.txt", ROOT / "Work" / "notice" / "all.txt"):
        try:
            t = f.read_text(encoding="utf-8").strip()
            if t: print("[coordinator] " + t.encode("ascii", "replace").decode(), flush=True)
        except OSError: pass


class Slot:
    def __init__(self, name, note="", poll=1.0, quiet=False):
        self.name, self.note, self.poll, self.quiet = name, note, poll, quiet
        self.f = None

    def __enter__(self):
        LOCKS.mkdir(parents=True, exist_ok=True)
        t0, told = time.time(), 0
        need = 9 if self.note.startswith("sb:packaged") else EST_GB.get(self.name, 0)
        while True:
            if need:
                want = LOCKS / "build_wants"   # a waiting compile goes first: the teams wait for it
                try: build_first = self.name != "build" and time.time() - want.stat().st_mtime < 12
                except OSError: build_first = False
                queue = 0 if self.name == "build" else ahead(self.name, rank(self.name, self.note), t0)   # a compile never waits behind games: they wait for it (build_wants)
                mine = heavy() if self.name in UE and not self.note.startswith("Cook") else []   # a full graphics card makes everybody ten times slower: a second engine only beside a settled one with room left
                card = bool(mine) and (len(mine) >= 1 or min(time.time() - age for _, _, age in mine) < 32 or vram_free_mb() < VRAM_SECOND)
                if card:   # an idle shared editor closes by itself when it sees that somebody waits
                    try: (ROOT / "Work" / "ued_waiting").write_text(self.note[:80])
                    except OSError: pass
                if build_first or queue or card:
                    if time.time() - told > 60 and not self.quiet:
                        print(f"[slot] waiting for {self.name} ({time.time()-t0:.0f} s): {queue} more urgent jobs, video memory free {vram_free_mb() if card else 0} MB, Windows can give {commit_free_gb():.0f} GB", flush=True)
                        told = time.time()
                    time.sleep(2 + (os.getpid() % 7) * 0.4)
                    continue
            for i in range(CAP.get(self.name, 1)):
                lane = f"{self.name}{i}"
                p = LOCKS / f"{lane}.lock"
                f = open(p, "a+")
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    f.close()
                    continue
                if need and not shared_mem.ask(need, f"{self.name} {self.note}"):   # no room now: give the lane back
                    try: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                    except OSError: pass
                    f.close()
                    if self.name == "build": (LOCKS / "build_wants").write_text(str(os.getpid()))
                    if time.time() - told > 60 and not self.quiet:
                        print(f"[slot] waiting for memory for {self.name} ({time.time()-t0:.0f} s): needs {need} GB, Windows can give {commit_free_gb():.0f} GB (python Tools/shared_mem.py --status)", flush=True); told = time.time()
                    break
                info = LOCKS / f"{lane}.json"
                info.write_text(json.dumps({"pid": os.getpid(), "since": time.strftime("%H:%M:%S"), "note": self.note[:300]}))
                self.f, self.info = f, info
                if need:
                    (LOCKS / "want" / f"{os.getpid()}.json").unlink(missing_ok=True)
                w = time.time() - t0
                if w > 2 and not self.quiet:
                    print(f"[slot] got {self.name}{i} after {w:.0f} s", flush=True)
                return self
            if time.time() - told > 60 and not self.quiet:
                print(f"[slot] waiting for {self.name} ({time.time()-t0:.0f} s)", flush=True)
                told = time.time()
            time.sleep(self.poll)

    def __exit__(self, *a):
        (shared_mem.DESK / f"{os.getpid()}.json").unlink(missing_ok=True)   # the booking ends with the job
        try:
            self.info.unlink(missing_ok=True)
        except OSError:
            pass
        try:
            self.f.seek(0)
            msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        self.f.close()


def status():
    print(f"Windows can give {commit_free_gb():.1f} GB, our processes hold {our_gb():.1f} GB, free video memory {vram_free_mb()} MB; booked peak per slot {EST_GB}")
    for n, c in CAP.items():
        for i in range(c):
            p = LOCKS / f"{n}{i}.lock"
            busy = False
            if p.exists():
                f = open(p, "a+")
                try:
                    f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    busy = True
                f.close()
            info = LOCKS / f"{n}{i}.json"
            txt = ""
            if busy and info.exists():
                try: txt = info.read_text()
                except OSError: pass
            print(f"{n}{i}: {'BUSY ' + txt if busy else 'free'}")


if __name__ == "__main__":
    if "--status" in sys.argv:
        status(); sys.exit(0)
    if len(sys.argv) < 4 or sys.argv[2] != "--":
        sys.exit(__doc__)
    cmd = sys.argv[3:]
    with Slot(sys.argv[1], " ".join(cmd)):
        sys.exit(subprocess.run(cmd).returncode)
