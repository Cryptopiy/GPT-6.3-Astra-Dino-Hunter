"""Reference pictures from GPT 6.3 Astra: one queue with priorities for the whole project (3 pictures at a time).

    python Tools/ref.py --out References/x/y.png --ref Style/07.png --prompt "..." [--prio 1]     one picture (same flags as astra.py)
    python Tools/ref.py --jobs Work/jobs/trees.json                                              many pictures
    python Tools/ref.py --queue                                                                  what is waiting, in order

jobs file: [{"out": "References/..png", "refs": ["Style/01.png", ...], "prompt": "...", "prio": 1 (optional)}, ...]
A job whose refs are produced by another job of the same file waits for it. Existing outputs are skipped unless "force": true.
A picture somebody already ordered is not ordered twice: you just wait for it. Prints one line per picture; failures at the end.
Priority (0 first): animals 0, things that block a model or material 1, tracks/camp/journal 2, moods and atmosphere 3; everything moves up
one step per 3 hours of waiting. A small background broker (started by itself) does the work, so killing your command does not lose the order.
Expect 1-2 minutes per picture plus the queue: order early, order only what you will use, do other work meanwhile.
"""
import argparse, hashlib, json, os, subprocess, sys, threading, time
from pathlib import Path
import msvcrt

ROOT = Path(__file__).resolve().parent.parent
ASTRA = BASE = ROOT / "Tools" / "astra.py"
Q = ROOT / "Work" / "astra_q"
WAIT, RUN, DONE = Q / "wait", Q / "run", Q / "done"
PRIO = Q / "prio.json"
CAP = 3
HARD_LIMIT = 700  # seconds: a hung picture job is ended with its children and tried again
for d in (WAIT, RUN, DONE): d.mkdir(parents=True, exist_ok=True)


def jid(out): return hashlib.md5(out.replace("\\", "/").lower().encode()).hexdigest()[:14]


def prio_of(out, given=None):
    if given is not None: return float(given)
    try: rules = json.loads(PRIO.read_text(encoding="utf-8"))
    except Exception: rules = []
    o = out.replace("\\", "/")
    for prefix, p in rules:
        if o.startswith(prefix): return float(p)
    return 2.0


def write(p, d):
    t = p.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp"); t.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    for _ in range(20):
        try: os.replace(t, p); return
        except PermissionError: time.sleep(0.05)


def read(p):
    for _ in range(10):
        try: return json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError: return None
        except Exception: time.sleep(0.05)
    return None


# ---------------------------------------------------------------- broker
def take_lock():
    """One of the project's three `astra` slot files (shared with scripts that use Tools/slot.py directly)."""
    L = ROOT / "Work" / "locks"; L.mkdir(parents=True, exist_ok=True)
    for i in range(CAP):
        f = open(L / f"astra{i}.lock", "a+")
        try: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1); return f
        except OSError: f.close()
    return None


def broker():
    f = open(Q / "broker.lock", "a+")
    try: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError: return
    import psutil
    log = open(Q / "broker.log", "a", encoding="utf-8")
    say = lambda s: (log.write(time.strftime("%H:%M:%S ") + s + "\n"), log.flush())
    (Q / "broker.pid").write_text(str(os.getpid()))
    say(f"broker {os.getpid()} up")

    def alive_outs():
        r = set()
        for p in psutil.process_iter(["name", "cmdline"]):
            try:
                c = p.info["cmdline"] or []
                if p.info["name"].lower().startswith("python") and any(x.endswith("astra.py") for x in c) and "--out" in c: r.add(c[c.index("--out") + 1].replace("\\", "/"))
            except Exception: pass
        return r
    adopted = {p.stem: read(p) for p in RUN.glob("*.json")}  # started by an earlier broker
    work, hold, idle, ta, start = {}, 0.0, time.time(), 0.0, time.time()
    while True:
        now = time.time()
        if adopted and now - ta > 5:
            ta = now; live = alive_outs()
            for i, j in list(adopted.items()):
                if j and j["out"] in live and now - start < HARD_LIMIT: continue
                del adopted[i]
                if j and (ROOT / j["out"]).exists(): write(DONE / f"{i}.json", {"ok": True, "out": j["out"], "text": f"OK {j['out']}", "t": now}); (RUN / f"{i}.json").unlink(missing_ok=True)
                else:
                    try: os.replace(RUN / f"{i}.json", WAIT / f"{i}.json")
                    except OSError: pass
        for i, w in list(work.items()):
            if w["p"].poll() is None:
                if now - w["t"] > HARD_LIMIT:
                    try:
                        h = psutil.Process(w["p"].pid)
                        for k in h.children(recursive=True) + [h]: k.kill()
                    except Exception: pass
                    say(f"hung for {now - w['t']:.0f} s, ended: {w['job']['out']}")
                    try: w["p"].wait(10)
                    except Exception: pass
                else: continue
            del work[i]
            j = w["job"]; w["log"].close()
            try: w["lock"].seek(0); msvcrt.locking(w["lock"].fileno(), msvcrt.LK_UNLCK, 1)
            except OSError: pass
            w["lock"].close()
            txt = Path(w["logp"]).read_text(encoding="utf-8", errors="replace").strip(); Path(w["logp"]).unlink(missing_ok=True)
            ok = w["p"].returncode == 0
            if not ok:
                low = txt.lower()
                if any(k in low for k in ("usage limit", "rate limit", "429", "quota", "too many requests", "try again later")):
                    hold = now + 420; say(f"LIMIT, pause 7 min: {txt[-200:]}"); os.replace(RUN / f"{i}.json", WAIT / f"{i}.json"); continue
                j["tries"] = j.get("tries", 0) + 1
                if j["tries"] < 2:
                    write(WAIT / f"{i}.json", j); (RUN / f"{i}.json").unlink(missing_ok=True); say(f"retry {j['out']}: {txt[-160:]}"); continue
            write(DONE / f"{i}.json", {"ok": ok, "out": j["out"], "text": txt[-700:], "t": now})
            (RUN / f"{i}.json").unlink(missing_ok=True)
            say(("ok   " if ok else "FAIL ") + j["out"] + f" {now - w['t']:.0f} s, waited {w['t'] - j['t']:.0f} s")
        if len(work) + len(adopted) < CAP and now > hold:
            L = []
            for p in WAIT.glob("*.json"):
                j = read(p)
                if j: L.append((prio_of(j["out"], j.get("prio")) - (now - j["t"]) / 10800.0, j["t"], p, j))
            L.sort(key=lambda x: (x[0], x[1]))
            if L:
                lk = take_lock()
                if lk:
                    _, _, p, j = L[0]; i = p.stem
                    try: os.replace(p, RUN / p.name)
                    except OSError: lk.close(); continue
                    lp = Q / f"log_{i}.txt"; lf = open(lp, "w", encoding="utf-8")
                    cmd = [sys.executable, str(ASTRA), "--out", j["out"], "--prompt-file", j["prompt_file"]] + (["--ref", *j["refs"]] if j.get("refs") else [])
                    work[i] = {"p": subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=lf, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW), "job": j, "t": now, "log": lf, "logp": lp, "lock": lk}
                idle = now
            if not L and not work and not adopted and now - idle > 900: say("idle, bye"); return
        time.sleep(0.7)


def ensure_broker():
    f = open(Q / "broker.lock", "a+")
    try:
        f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1); f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        f.close(); return
    f.close()
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--broker"], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
    time.sleep(1.5)


# ---------------------------------------------------------------- client
def order(j):
    out = j["out"].replace("\\", "/"); i = jid(out)
    if (WAIT / f"{i}.json").exists() or (RUN / f"{i}.json").exists(): return i
    (DONE / f"{i}.json").unlink(missing_ok=True)
    pf = ROOT / "Work" / "prompts"; pf.mkdir(parents=True, exist_ok=True)
    p = pf / (out.replace("/", "_") + ".txt"); p.write_text(j["prompt"], encoding="utf-8")
    write(WAIT / f"{i}.json", {"out": out, "refs": [str(r) for r in (j.get("refs") or [])], "prompt_file": str(p), "prio": j.get("prio"), "t": time.time()})
    return i


def run_one(job, tries=2):
    """For scripts that import this module: order one picture and wait for it. True if it exists afterwards."""
    o = job["out"].replace("\\", "/")
    if (ROOT / o).exists() and not job.get("force"): print(f"SKIP {o} (exists)", flush=True); return True
    ensure_broker(); i = order(job); t = time.time()
    while True:
        d = read(DONE / f"{i}.json")
        if d: print(d["text"].splitlines()[-1] if d["ok"] and d["text"] else ("OK " if d["ok"] else "FAIL ") + o + " " + d["text"][-300:], flush=True); return d["ok"]
        if not (WAIT / f"{i}.json").exists() and not (RUN / f"{i}.json").exists() and (ROOT / o).exists() and not job.get("force"): return True
        if time.time() - t > 20: t = time.time(); ensure_broker()
        time.sleep(1.5)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs"); ap.add_argument("--out"); ap.add_argument("--prompt"); ap.add_argument("--prompt-file"); ap.add_argument("--prio", type=float)
    ap.add_argument("--ref", nargs="*", default=[]); ap.add_argument("--force", action="store_true"); ap.add_argument("--broker", action="store_true"); ap.add_argument("--queue", action="store_true")
    a = ap.parse_args()
    if a.broker: return broker()
    if a.queue:
        now = time.time(); L = [(prio_of(j["out"], j.get("prio")) - (now - j["t"]) / 10800, j["out"], now - j["t"]) for j in map(read, WAIT.glob("*.json")) if j]
        for j in map(read, RUN.glob("*.json")):
            if j: print("RUNNING", j["out"])
        for p, o, w in sorted(L): print(f"{p:5.2f} {o}  (waits {w/60:.0f} min)")
        print(len(L), "waiting"); return
    if a.jobs: jobs = json.loads(Path(a.jobs).read_text(encoding="utf-8"))
    else: jobs = [{"out": a.out, "refs": a.ref, "prompt": a.prompt or Path(a.prompt_file).read_text(encoding="utf-8"), "force": a.force, "prio": a.prio}]
    for j in jobs: j["out"] = j["out"].replace("\\", "/")
    ensure_broker()
    outs = {j["out"] for j in jobs}; state = {}; t0 = time.time(); last_check = time.time()
    todo = list(jobs)
    while todo:
        for j in list(todo):
            o = j["out"]; s = state.get(o)
            if s is None:
                if (ROOT / o).exists() and not j.get("force"):
                    print(f"SKIP {o} (exists)", flush=True); state[o] = "ok"; todo.remove(j); continue
                need = [r for r in (j.get("refs") or []) if r.replace("\\", "/") in outs and r.replace("\\", "/") != o]
                if any(state.get(r) == "bad" for r in need):
                    print(f"FAIL {o}: its reference failed", flush=True); state[o] = "bad"; todo.remove(j); continue
                if all(state.get(r) == "ok" for r in need): state[o] = "ordered"; order(j)
                continue
            d = read(DONE / f"{jid(o)}.json")
            if d:
                if d["ok"]: print(d["text"].splitlines()[-1] if d["text"] else f"OK {o}", flush=True); state[o] = "ok"
                else: print(f"FAIL {o}: {d['text']}", flush=True); state[o] = "bad"
                todo.remove(j); continue
            if (ROOT / o).exists() and not j.get("force") and not (RUN / f"{jid(o)}.json").exists() and not (WAIT / f"{jid(o)}.json").exists():
                print(f"OK {o}", flush=True); state[o] = "ok"; todo.remove(j)
        if time.time() - last_check > 20: last_check = time.time(); ensure_broker()
        if todo: time.sleep(1.5)
    bad = [k for k, v in state.items() if v == "bad"]
    print(f"DONE {len(jobs)-len(bad)}/{len(jobs)} in {time.time()-t0:.0f} s" + (f"; failed: {bad}" if bad else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
