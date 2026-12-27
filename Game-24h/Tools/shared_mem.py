"""One memory desk for both games: use the whole computer, never run it dry.

A heavy job books its expected PEAK before it starts. The desk counts what Windows can still commit minus what running jobs of BOTH games
have booked and not used yet, so two jobs can never be promised the same memory. No fixed limit per game: whoever has work gets the room.

    python Tools/shared_mem.py 12 -- <command ...>     wait for room, run it, give way in an emergency (exit code 75: stopped, run it again)
    python Tools/shared_mem.py --status                free memory and all bookings

    from shared_mem import ask, wait, victim
    wait(12, "import trees")            books for this process and its children; the booking ends with the process
    ask(12, "cook", pid=p.pid)          the same without waiting, for a process started elsewhere: True or False
    v = victim()                        for a watchdog: None, or the booking that must stop now. Stop it only if v["game"] is yours.
"""
import ctypes
import json
import msvcrt
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import psutil

HERE = Path(__file__).resolve()
BASE = HERE.parents[2]
GAME = next((g for g in ("Game-24h", "Game-48h") if g in HERE.parts), "tools")
DESK = BASE / "tools" / "mem_desk"
KEEP_GB = 5.0        # stays free for Windows, the author and small helpers
EMERGENCY_GB = 3.5   # below this one job has to stop, before Windows itself fails


class _Status(ctypes.Structure):
    _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in ("tp", "ap", "limit", "free", "tv", "av", "ae")]


def free():
    """GB that Windows can still commit"""
    m = _Status()
    m.n = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.free / 2**30


@contextmanager
def _lock():
    DESK.mkdir(parents=True, exist_ok=True)
    with open(DESK / "desk.lock", "a+") as f:
        while True:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(0.1)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def held(pid):
    """GB committed by a process and its children"""
    n = 0.0
    try:
        p = psutil.Process(pid)
        for q in [p, *p.children(recursive=True)]:
            try:
                n += q.memory_info().private / 2**30
            except (psutil.Error, OSError):
                pass
    except (psutil.Error, OSError, MemoryError):
        pass
    return n


def bookings():
    """Live bookings with what they hold now; those of ended processes are removed."""
    out = []
    for f in DESK.glob("*.json"):
        try:
            b = json.loads(f.read_text(encoding="utf-8"))
            if abs(psutil.Process(b["pid"]).create_time() - b["born"]) > 1:
                raise psutil.NoSuchProcess(b["pid"])
        except (psutil.Error, OSError, ValueError, KeyError):
            f.unlink(missing_ok=True)
            continue
        b["held"] = held(b["pid"])
        out.append(b)
    return out


def ask(peak, label="", pid=None):
    """Books `peak` GB when it fits right now."""
    pid = pid or os.getpid()
    with _lock():
        owed = sum(max(0.0, b["peak"] - b["held"]) for b in bookings() if b["pid"] != pid)
        if free() - owed - max(0.0, peak - held(pid)) < KEEP_GB:
            return False
        b = {"pid": pid, "born": psutil.Process(pid).create_time(), "peak": float(peak), "label": label[:120], "game": GAME, "at": time.time()}
        (DESK / f"{pid}.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
        return True


def wait(peak, label="", pid=None, limit=3600):
    """Waits for room; False when `limit` seconds have passed."""
    t0, told = time.time(), 0.0
    while not ask(peak, label, pid):
        if time.time() - t0 > limit:
            return False
        if time.time() - told > 120:
            print(f"memory desk: {label[:60]} ({peak:g} GB) waits, {free():.0f} GB free", flush=True)
            told = time.time()
        time.sleep(3)
    return True


def victim():
    """The one booking that has to stop now, or None: first the job most over its own booking, else the youngest."""
    if free() >= EMERGENCY_GB:
        return None
    heavy = [b for b in bookings() if b["held"] > 1.0]
    over = [b for b in heavy if b["held"] > b["peak"] + 1.0]
    return max(over, key=lambda b: b["held"] - b["peak"]) if over else max(heavy, key=lambda b: b["at"], default=None)


def stop(pid):
    try:
        p = psutil.Process(pid)
        for q in [*p.children(recursive=True), p]:
            try:
                q.kill()
            except psutil.Error:
                pass
    except psutil.Error:
        pass


def main():
    a = sys.argv[1:]
    if len(a) > 2 and a[1] == "--":
        label = " ".join(a[2:])
        if not wait(float(a[0]), label):
            sys.exit(75)
        child = subprocess.Popen(a[2:])
        while child.poll() is None:
            time.sleep(1)
            v = victim()
            if v and v["pid"] == os.getpid():
                print(f"memory desk: only {free():.1f} GB left, stopped at {v['held']:.1f} GB (booked {v['peak']:g}): {label[:120]}", flush=True)
                stop(child.pid)
                sys.exit(75)
        sys.exit(child.returncode)
    with _lock():
        now = bookings()
    print(f"free {free():.1f} GB, booked and not used yet {sum(max(0.0, b['peak'] - b['held']) for b in now):.1f} GB")
    for b in sorted(now, key=lambda b: -b["held"]):
        print(f"  {b['game']} pid {b['pid']}: {b['held']:.1f} of {b['peak']:g} GB  {b['label'][:100]}")


if __name__ == "__main__":
    main()
