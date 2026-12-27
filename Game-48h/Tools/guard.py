"""Memory for our own jobs. The desk of both games (Tools/shared_mem.py) decides: a job books its expected peak, whoever fits may start.

    python Tools/guard.py 4 -- python x.py ...   # wait until a job of about 4 GB fits, then run it
    from guard import free_commit_gb, wait_room
"""
import ctypes
import json
import shutil
import os
import subprocess
import sys
import time
from pathlib import Path

import psutil

import shared_mem

ROOT = Path(__file__).resolve().parent.parent
KEY = ROOT.name.lower()
BUILD_FLAG = ROOT / "_scratch" / "locks" / "build_first"     # touched by a waiting or running build: everybody waits for it


class _M(ctypes.Structure):
    _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("tp", "ap", "tpf", "apf", "tv", "av", "aev")]


def free_commit_gb():
    m = _M()
    m.l = ctypes.sizeof(_M)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.apf / 2**30


class _PMC(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("pf", ctypes.c_ulong)] + [(n, ctypes.c_size_t) for n in ("pws", "ws", "a", "b", "c", "d", "pfu", "ppfu", "priv")]


def private_mb():
    """[(committed MB, pid)] of all readable processes, through the native API: cheap and it works when memory is almost gone."""
    k, ps = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
    k.OpenProcess.restype = ctypes.c_void_p
    ids, n = (ctypes.c_ulong * 4096)(), ctypes.c_ulong()
    ps.EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(n))
    out = []
    for pid in ids[:n.value // 4]:
        h = k.OpenProcess(0x1000, False, pid)
        if h:
            m = _PMC()
            m.cb = ctypes.sizeof(m)
            if ps.GetProcessMemoryInfo(ctypes.c_void_p(h), ctypes.byref(m), m.cb):
                out.append((m.priv / 2**20, pid))
            k.CloseHandle(ctypes.c_void_p(h))
    return out


def ours_gb():
    """Committed memory of all processes that belong to this game (by command line or working folder). Unknown counts as too much."""
    total = 0.0
    try:
        for mb, pid in private_mb():
            if mb < 60:
                continue
            try:
                p = psutil.Process(pid)
                if KEY in " ".join(p.cmdline()).lower() or KEY in p.cwd().lower():
                    total += mb
            except (psutil.Error, OSError):
                continue
    except MemoryError:
        return 999.0
    return total / 1024


def preflight(label):
    """Shows commit headroom, GPU and workspace volume just before launch; no start with a nearly full disk."""
    check = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=20)
    mb = int(check.stdout.strip().splitlines()[0])
    space = shutil.disk_usage(ROOT).free / 2**30
    head = free_commit_gb()
    total = ours_gb()
    print(f"[{label}] GPU {mb} MiB free, W {space:.2f} GiB free, {head:.2f} GiB commit free, own {total:.2f} GiB", flush=True)
    if space < 15:
        raise SystemExit(75)


def notice():
    """One line for every worker that uses our tools."""
    try:
        print(f"[lead, memory] the system can commit {free_commit_gb():.0f} GB more. Jobs above 1 GB only through 'python Tools/guard.py <peak GB> -- <command>'; "
              f"Tools/ue.py and Tools/build.py book by themselves. Close finished helpers by pid.", flush=True)
        board = ROOT / "Docs" / "NOTICE.txt"
        if board.exists():
            for line in board.read_text(encoding="utf-8").strip().splitlines()[-4:]:
                print("[lead, notice]", line, flush=True)
    except Exception:
        pass


def build_goes_first():
    try:
        return time.time() - BUILD_FLAG.stat().st_mtime < 45
    except OSError:
        return False


def wait_room(gb, what="", limit=2400, build=False):
    """Books the peak at the common desk and waits until it fits. The booking belongs to this process and its children and ends with it.
    Returns False when the time is over; the caller decides. A build has the right of way inside this game."""
    t0 = time.time()
    if build:
        BUILD_FLAG.parent.mkdir(parents=True, exist_ok=True)
        BUILD_FLAG.touch()
    else:
        while build_goes_first() and time.time() - t0 < limit:
            time.sleep(3)
    ok = shared_mem.wait(gb, what or "job", limit=max(1, limit - (time.time() - t0)))
    if not ok:
        print(f"guard: no room for {what} ({gb} GB) after {limit} s", flush=True)
    return ok


if __name__ == "__main__":
    if len(sys.argv) > 3 and sys.argv[2] == "--":
        if not wait_room(float(sys.argv[1]), " ".join(sys.argv[3:])[:70]):
            sys.exit(75)
        preflight("job")
        env = dict(os.environ)
        for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
            env.setdefault(k, "4")
        sys.exit(subprocess.run(sys.argv[3:], env=env).returncode)
    print(f"system can commit {free_commit_gb():.1f} GB, this game holds {ours_gb():.1f} GB")
