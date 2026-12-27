"""Queue in front of Tools/astra.py: never more than 3 Astra calls at a time on this machine, for all agents.

    python Tools/astra_q.py References/jobs/world.json            # run a list of jobs
    python Tools/astra_q.py --out References/x.png --ref a.png --prompt "..."   # one job

A job file is a JSON list of {"out": "...png", "refs": ["..."], "prompt": "...", "after": ["other out"]}.
Jobs whose picture already exists are skipped (use --force to redo). "after" waits until those pictures
exist (they are usually the refs). Failures are retried once; the reason is written to References/queue.log.
Run it from the game folder, in the background for long lists.
"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
LOCKS = ROOT / "References" / "_locks"
SLOTS = 3
LOG = ROOT / "References" / "queue.log"
log_lock = threading.Lock()


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    with log_lock:
        print(line, flush=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")


import re
QUOTA = re.compile(r"usage limit|limit reached|hit your .*limit|quota|rate.?limit|too many requests|\b429\b|try again (at|in)", re.I)
STOP = False       # the plan is used up: nothing more is sent
LOW = False        # low priority: only the last slot, and only when it has been free for a while


class Slot:
    """A cross-process semaphore made of lock files that carry the owner's pid."""

    def __enter__(self):
        LOCKS.mkdir(parents=True, exist_ok=True)
        me = f"{os.getpid()} {threading.get_ident()}"
        free_since = None
        while True:
            if LOW:
                busy = sum((LOCKS / f"slot{i}").exists() for i in range(SLOTS))
                if busy >= SLOTS:
                    free_since = None
                elif free_since is None:
                    free_since = time.time()
                if free_since is None or time.time() - free_since < 9:
                    time.sleep(1)
                    continue
            for i in range(SLOTS):
                p = LOCKS / f"slot{i}"
                try:
                    fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                    os.write(fd, me.encode())
                    os.close(fd)
                    self.path = p
                    return self
                except FileExistsError:
                    try:
                        pid = int(p.read_text().split()[0])
                        if not psutil.pid_exists(pid) or time.time() - p.stat().st_mtime > 1500:
                            p.unlink()
                    except (OSError, ValueError, IndexError):
                        pass
                except PermissionError:
                    pass
            time.sleep(2)

    def __exit__(self, *a):
        try:
            self.path.unlink()
        except OSError:
            pass


def run(job, force, results):
    out = job["out"]
    target = ROOT / out
    if target.exists() and not force:
        results[out] = "exists"
        return
    for dep in job.get("after", []):
        waited = 0
        while not (ROOT / dep).exists():
            if results.get(dep, "").startswith("FAIL") or waited > 5400:
                results[out] = f"FAIL dependency {dep}"
                log(f"{out}: {results[out]}")
                return
            time.sleep(3)
            waited += 3
    global STOP
    for attempt in range(2):
        if STOP:
            results[out] = "FAIL not sent, the limit is used up"
            return
        with Slot():
            if STOP:
                results[out] = "FAIL not sent, the limit is used up"
                return
            cmd = [sys.executable, "Tools/astra.py", "--out", out, "--prompt-file", "-tmp-"]
            pf = LOCKS / f"p{os.getpid()}_{threading.get_ident()}.txt"
            pf.write_text(job["prompt"], encoding="utf-8")
            cmd[-1] = str(pf)
            if job.get("refs"):
                cmd += ["--ref", *[str(ROOT / r) for r in job["refs"]]]
            p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
            pf.unlink(missing_ok=True)
        text = (p.stdout + p.stderr).strip()
        if p.returncode == 0:
            results[out] = "OK"
            log(text.splitlines()[-1] if text else f"OK {out}")
            return
        log(f"{out}: attempt {attempt + 1} failed: {text[-600:]}")
        if QUOTA.search(text):
            STOP = True
            log("the limit is used up: the queue stops here")
            results[out] = "FAIL limit"
            return
        time.sleep(5)
    results[out] = "FAIL"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("jobs", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("--ref", nargs="*", default=[])
    ap.add_argument("--prompt")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--one", action="store_true", help="strictly one after another in the order of the file")
    ap.add_argument("--low", action="store_true", help="low priority: take a slot only when nobody else wants it")
    a = ap.parse_args()
    global LOW
    LOW = a.low
    os.chdir(ROOT)
    jobs = []
    for f in a.jobs:
        jobs += json.loads(Path(f).read_text(encoding="utf-8"))
    if a.out:
        jobs.append({"out": a.out, "refs": a.ref, "prompt": a.prompt})
    results = {}
    pending = list(jobs)
    threads = []

    def worker():
        while True:
            with log_lock:
                if not pending:
                    return
                # take the first job whose dependencies are ready, otherwise the first one
                k = next((i for i, j in enumerate(pending)
                          if all((ROOT / d).exists() for d in j.get("after", []))), 0)
                job = pending.pop(k)
            run(job, a.force, results)

    for _ in range(1 if a.one else min(SLOTS, len(jobs))):
        t = threading.Thread(target=worker)
        t.start()
        threads.append(t)
    for t in threads:
        t.join()
    bad = {k: v for k, v in results.items() if v.startswith("FAIL")}
    print(f"done: {len(results) - len(bad)} fine, {len(bad)} failed")
    for k, v in bad.items():
        print("  ", k, v)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
