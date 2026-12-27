"""Build all sounds: python Scripts/audio/build.py [part ...]   (about 5 minutes, 3 processes)
parts: rifle, nature:beds|wind|water|rain|storm|irs, voices:tri|para|trex|dein|pachy|anky|galli, bodies:hunter|human|heavy, camp:camp|music
Then collects Source_Assets/audio/manifest.json. Logs in Work/audio/."""
import subprocess, sys, json, os, time
from pathlib import Path
from core import ROOT, OUT
H = Path(__file__).parent; W = ROOT / "Work" / "audio"; W.mkdir(parents=True, exist_ok=True)
JOBS = ["bodies:heavy", "bodies:hunter", "camp:music", "nature:beds", "nature:wind", "nature:water", "nature:rain", "nature:storm", "nature:irs", "rifle"] + ["voices:" + k for k in "tri para trex dein pachy anky galli".split()] + ["bodies:human", "camp:camp"]
def free_gb():
    """memory that can still be committed on this shared PC"""
    import ctypes as c
    class M(c.Structure): _fields_ = [("n", c.c_ulong), ("load", c.c_ulong)] + [(k, c.c_ulonglong) for k in ("tp", "ap", "tc", "ac", "tv", "av", "ax")]
    m = M(); m.n = c.sizeof(M); c.windll.kernel32.GlobalMemoryStatusEx(c.byref(m)); return m.ac / 2 ** 30
def run(jobs, par=6):
    left = list(jobs); live = {}; bad = []
    while left or live:
        while left and len(live) < par and free_gb() > 6:
            j = left.pop(0); m, _, a = j.partition(":"); log = open(W / f"{j.replace(':', '_')}.log", "w")
            live[j] = subprocess.Popen([sys.executable, str(H / f"{m}.py")] + ([a] if a else []), stdout=log, stderr=subprocess.STDOUT, cwd=H, env={**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"})
        for j, p in list(live.items()):
            if p.poll() is not None:
                print(("ok   " if p.returncode == 0 else "FAIL ") + j, flush=True); live.pop(j); bad += [j] if p.returncode else []
        time.sleep(2)
    return bad
def collect():
    rows = []
    for p in sorted((W / "meta").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf8"))
        if (OUT / d["file"]).exists(): rows.append(d)
    (OUT / "manifest.json").write_text(json.dumps(rows, indent=0), encoding="utf8"); print(len(rows), "files,", round(sum((OUT / d["file"]).stat().st_size for d in rows) / 1e6), "MB")
if __name__ == "__main__":
    a = sys.argv[1:]
    bad = [] if a == ["collect"] else run([j for j in JOBS if not a or j in a or j.split(":")[0] in a], 3)
    for _ in range(6):          # the shared PC sometimes runs out of memory: failed parts again, one at a time
        if bad: time.sleep(20); print("again:", bad, flush=True); bad = run(bad, 1)
    collect(); sys.exit(bool(bad))
