"""Committed memory: how much Windows can still hand out and how much each game folder holds.

    python mem.py            totals
    python mem.py --list     plus the largest processes of each game (pid, GB, age, command)

Windows refuses new allocations when the commit limit (RAM + page file) is used up, even with free RAM.
A process belongs to a game when its command line or working folder is inside that game's folder.
"""
import argparse
import ctypes
import time

import psutil

GAMES = ("Game-24h", "Game-48h")


class PerfInfo(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong)] + [(n, ctypes.c_size_t) for n in (
        "commit", "limit", "peak", "phys_total", "phys_free", "cache", "k_total", "k_paged", "k_nonpaged", "page")] + [
        (n, ctypes.c_ulong) for n in ("handles", "processes", "threads")]


def system():
    """(committed, limit, free RAM) in GB"""
    p = PerfInfo()
    p.cb = ctypes.sizeof(p)
    if not ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(p), p.cb):
        raise ctypes.WinError()
    return tuple(v * p.page / 2**30 for v in (p.commit, p.limit, p.phys_free))


def by_game():
    out = {g: [] for g in GAMES}
    for pid in psutil.pids():
        try:
            proc = psutil.Process(pid)
            gb = proc.memory_info().private / 2**30
            cmd = " ".join(proc.cmdline())
            where = cmd if any(g in cmd for g in GAMES) else proc.cwd()
            game = next((g for g in GAMES if g in where), None)
            if game:
                out[game].append((gb, pid, (time.time() - proc.create_time()) / 60, cmd or proc.name()))
        except (psutil.Error, OSError, MemoryError):  # gone, protected, or Windows is out of memory right now
            continue
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    commit, limit, ram = system()
    print(f"system: {commit:.1f} of {limit:.1f} GB committed, {limit - commit:.1f} GB can still be allocated, free RAM {ram:.1f} GB")
    for game, procs in by_game().items():
        print(f"{game}: {sum(p[0] for p in procs):.1f} GB in {len(procs)} processes")
        if a.list:
            for gb, pid, age, cmd in sorted(procs, reverse=True)[:15]:
                print(f"  {pid:>6} {gb:5.2f} GB {age:4.0f} min  {cmd[:150]}")


if __name__ == "__main__":
    main()
