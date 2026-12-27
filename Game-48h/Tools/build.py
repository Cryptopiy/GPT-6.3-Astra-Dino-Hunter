"""Build the game's C++ with the installed engine.

    python Tools/build.py --project _wt/sky/DinoHunter   # compile the private working copy of the worker "sky"
    python Tools/build.py                                # the main project itself (only the lead)
    python Tools/build.py game                           # the packaged game target of the main project

Prints only errors and the result. The exit code is 0 when the code is fine.

Working copies are not compiled one by one: that took 20-45 minutes each and blocked the compiler for everybody. All of them share
one build folder (_wt/tools). The first worker in the queue takes the newest sources of everybody who waits, merges them over main and over
the last good state of the others, compiles only what changed and publishes ready binaries to _run/b<N>. Tools/ue.py always starts the
newest published build, so every worker runs with the finished work of all others. If somebody's code has errors, only he gets them; the rest
is built again without his changes. Files changed by two workers are merged line by line.
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import uuid
import time
from pathlib import Path

import psutil

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
UE = (Path(__import__('os').environ.get('UE_ROOT', 'C:/Program Files/Epic Games/UE_5.8')))
sys.path.insert(0, str(ROOT / "Tools"))
from guard import BUILD_FLAG, free_commit_gb, notice, wait_room, preflight  # noqa: E402
from fastbuild import try_fast  # noqa: E402

CI = ROOT / "_wt" / "_ci"
QUEUE, RESULT, GOOD = CI / "queue", CI / "result", CI / "good"
SHARED = ROOT / "_wt" / "tools" / "DinoHunter"
RUN = ROOT / "_run"
LOCK = ROOT / "_scratch" / "locks" / "build0"
PARTS = ("DinoHunter/Source", "DinoHunter/Config", "DinoHunter/DinoHunter.uproject")
TMPB = ROOT / "_scratch/tmp/build"
for d in (QUEUE, RESULT, GOOD, RUN, LOCK.parent, TMPB):
    d.mkdir(parents=True, exist_ok=True)
ENV = dict(os.environ, **{"UE-LocalDataCachePath": str(ROOT / "DDC"), "UBA_ROOT": str(ROOT / "_scratch/uba"), "TMP": str(TMPB), "TEMP": str(TMPB),
                          "MSYS_NO_PATHCONV": "1"})
ERR = re.compile(r"(: (?:fatal )?error [A-Z]+\d+|: error|error LNK\d+|\berror:|unresolved external)", re.I)


# ---------------------------------------------------------------- compiler
def kill_tree(pid):
    try:
        p = psutil.Process(pid)
        for c in p.children(recursive=True):
            try:
                c.kill()
            except psutil.Error:
                pass
        p.kill()
    except psutil.Error:
        pass


def watch(pid, stop, flag):
    """A compiler that lives for minutes without using the processor has died from lack of memory."""
    while not stop.wait(10):
        BUILD_FLAG.touch()
        try:
            for c in psutil.Process(pid).children(recursive=True):
                if c.name().lower() in ("cl.exe", "link.exe", "lib.exe", "rc.exe") and time.time() - c.create_time() > 150 and sum(c.cpu_times()[:2]) < 2:
                    flag.append(c.pid)
                    kill_tree(pid)
                    return
        except psutil.Error:
            return


def compile_project(proj, target, config="Development", extra=(), jobs=8):
    """Runs UnrealBuildTool; repeats when a compiler dies from lack of memory. Returns (exit code, output)."""
    name = "DinoHunterEditor" if target == "editor" else "DinoHunter"
    log = proj / "Saved" / "Logs" / f"ubt_{target}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    out = ""
    for attempt in range(4):
        if not wait_room(min(10, 1.6 * jobs), "compiler", limit=1200, build=True) and not wait_room(4, "compiler", limit=600, build=True):
            return 75, "error: no memory for the compiler for 20 minutes, try again later"
        n = max(2, min(jobs, int((free_commit_gb() - 4) / 1.7)))
        graph = TMPB / f"{target}_{os.getpid()}.json"
        graph.unlink(missing_ok=True)
        cmd = [str(UE / "Engine/Build/BatchFiles/Build.bat"), name, "Win64", config, f"-Project={proj / 'DinoHunter.uproject'}",
               "-WaitMutex", f"-Session={uuid.uuid4()}", "-NoHotReloadFromIDE", "-DisableUnity", f"-MaxParallelActions={n}", f"-Log={log}", f"-WriteOutdatedActions={graph}", *extra]
        preflight(name)
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=ENV)
        stop, flag = threading.Event(), []
        threading.Thread(target=watch, args=(p.pid, stop, flag), daemon=True).start()
        out = p.communicate()[0]
        stop.set()
        # Build.bat redirects some .NET exceptions to descriptor 9 (the local lock).
        if p.returncode:
            for err in TMPB.glob("*Build.bat.lock"):
                try:
                    out += "\n" + err.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    pass
            (log.parent / f"last_{target}_failure.txt").write_text(out, encoding="utf-8")
            if "UnauthorizedAccessException" in out or "Access is denied" in out:
                return p.returncode, out
        # UE 5.8 creates UBA even when exporting only. -Session skips the shared
        # Trace.uba. The specific UBA disposal exception occurs after export.
        if (graph.exists() and f"Exported build actions to {graph}" in out and
                (p.returncode == 0 or ("UBA executor is not expected to be invoked from a recursive UBT call" in out
                 and "Unhandled 1 aggregate exceptions" in out and not errors_of(out)))):
            from local_actions import execute
            return execute(graph, log.parent / f"msvc_{target}.log", ENV, n)
        low = out.lower()
        # Exit codes like 0xE0434352 or 0xC0000142 mean that dotnet itself died, which happens only without memory.
        starved = flag or p.returncode > 2**31 or p.returncode < 0 or (p.returncode and any(s in low for s in (
            "c1060", "c1076", "c1002", "c3859", "out of memory", "0xc000012d", "0xc0000142", "insufficient system resources", "lnk1102",
            "cl.exe: +0x", "paging file is too small", "c1090", "lnk1171", "c1001", "-1073741819", "0xc0000005", "internal compiler error", "lnk1000")))
        if not starved:
            return p.returncode, out
        print(f"attempt {attempt + 1}: the compiler {'hung' if flag else 'ran out of memory'}, trying again", flush=True)
        time.sleep(8)
    return 76, out + "\nerror: the compiler ran out of memory four times"


# ---------------------------------------------------------------- sources
def git(*a, cwd=ROOT):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True)


def tree(commit):
    """{path: bytes} of the project's text files in a commit."""
    raw = git("archive", "--format=tar", commit, *PARTS).stdout
    out = {}
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        for m in t:
            if m.isfile():
                out[m.name] = t.extractfile(m).read()
    return out


def disk(base):
    out = {}
    for part in PARTS:
        p = base / part
        files = [p] if p.is_file() else [f for f in p.rglob("*") if f.is_file()]
        for f in files:
            try:
                out[f.relative_to(base).as_posix()] = f.read_bytes()
            except OSError:
                pass
    return out


def overlay_of(worker):
    """{path: (content before, content now)} of everything the worker has changed against his branch point. None = no such file."""
    wt = ROOT / "_wt" / worker
    base = git("merge-base", "HEAD", "main", cwd=wt).stdout.decode().strip()
    b, d = tree(base), disk(wt)
    return {p: (b.get(p), d.get(p)) for p in set(b) | set(d) if b.get(p) != d.get(p)}


def merge3(cur, base, new):
    """Line merge. Returns (bytes, conflict)."""
    with tempfile.TemporaryDirectory(dir=TMPB) as t:
        f = [Path(t) / n for n in "abc"]
        for q, c in zip(f, (cur, base or b"", new)):
            q.write_bytes(c)
        r = git("merge-file", "-p", *map(str, f))
        if r.returncode == 0:
            return r.stdout, False
        return git("merge-file", "-p", "--union", *map(str, f)).stdout, True


def combine(base, overlays):
    """main plus the overlays [(worker, overlay)] in order. Returns files, {path: set of workers}, notes."""
    files, owners, notes = dict(base), {}, []
    for w, ov in overlays:
        for p, (old, new) in ov.items():
            owners.setdefault(p, set()).add(w)
            cur = files.get(p)
            if cur == new:
                continue
            if cur == old:
                if new is None:
                    files.pop(p, None)
                else:
                    files[p] = new
            elif new is None:
                notes.append(f"{p}: {w} deletes a file that others have changed, kept")
            elif cur is None:
                files[p] = new
            else:
                files[p], clash = merge3(cur, old, new)
                if clash:
                    notes.append(f"{p}: the same lines were changed by {', '.join(sorted(owners[p]))}: both versions kept, check the result")
    return files, owners, notes


def put(files):
    """Writes into the shared build folder only what is different, so that only that is compiled."""
    base = SHARED.parent
    have = disk(base)
    n = 0
    for p, c in files.items():
        if have.get(p) != c:
            f = base / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(c)
            n += 1
    for p in set(have) - set(files):
        (base / p).unlink(missing_ok=True)
        n += 1
    return n


BUILT = CI / "built.tar"
DIRTY = CI / "dirty.json"      # files whose objects come from an attempt that failed


def compile_shared():
    """The sources are in place: compile them the quick way if that is possible, otherwise with UnrealBuildTool."""
    now = disk(SHARED.parent)
    code = None
    if BUILT.exists():
        before = {}
        with tarfile.open(BUILT) as t:
            for m in t:
                before[m.name] = t.extractfile(m).read()
        changed = {p: (before.get(p), now.get(p)) for p in set(before) | set(now) if before.get(p) != now.get(p)}
        dirty = set(json.loads(DIRTY.read_text(encoding="utf-8"))) if DIRTY.exists() else set()
        for p in dirty:
            changed.setdefault(p, (before.get(p), now.get(p)))
        if not changed:
            return 0, "nothing changed"
        DIRTY.write_text(json.dumps(sorted(dirty | set(changed))), encoding="utf-8")
        try:
            r = None if any(p not in now for p in dirty) else try_fast(SHARED, changed, ENV)
        except (OSError, ValueError, KeyError, StopIteration) as e:
            print(f"quick build not possible: {type(e).__name__} {e}", flush=True)
            r = None
        if r is not None:
            code, out = r
            if code and not errors_of(out):
                code = None          # the compiler died without a message: let UnrealBuildTool try
    if code is None:
        code, out = compile_project(SHARED, "editor")
    if code == 0:
        tmp = BUILT.with_suffix(".tmp")
        with tarfile.open(tmp, "w") as t:
            for p, c in now.items():
                i = tarfile.TarInfo(p)
                i.size = len(c)
                t.addfile(i, io.BytesIO(c))
        tmp.replace(BUILT)
        DIRTY.unlink(missing_ok=True)
    return code, out


# ---------------------------------------------------------------- good states
def save_good(worker, ov):
    d = GOOD / worker
    tmp = GOOD / f"{worker}.new"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    index = {}
    for i, (p, (old, new)) in enumerate(sorted(ov.items())):
        for tag, c in (("old", old), ("new", new)):
            if c is not None:
                (tmp / f"{i}.{tag}").write_bytes(c)
        index[p] = [i, old is not None, new is not None]
    (tmp / "index.json").write_text(json.dumps(index), encoding="utf-8")
    shutil.rmtree(d, ignore_errors=True)
    tmp.rename(d)


def load_good(worker):
    d = GOOD / worker
    if not (d / "index.json").exists():
        return None
    ix = json.loads((d / "index.json").read_text(encoding="utf-8"))
    return {p: ((d / f"{i}.old").read_bytes() if a else None, (d / f"{i}.new").read_bytes() if b else None) for p, (i, a, b) in ix.items()}


# ---------------------------------------------------------------- publishing
def link(src, dst):
    if not dst.exists():
        subprocess.run(["cmd", "/c", "mklink", "/J", str(dst), str(src)], check=True, capture_output=True)


def publish(source=None):
    """Copies the fresh binaries to _run/b<N>, from where Tools/ue.py starts them: a running game never blocks the linker."""
    src = source or SHARED
    n = 1 + max([int(p.name[1:]) for p in RUN.glob("b*") if p.name[1:].isdigit()] or [0])
    d = RUN / f"b{n}" / "DinoHunter"
    b = d / "Binaries" / "Win64"
    b.mkdir(parents=True)
    for f in (src / "Binaries/Win64").iterdir():
        if not f.name.startswith(("UnrealEditor", "DinoHunterEditor")):
            continue
        if f.suffix in (".dll", ".modules", ".target"):
            shutil.copy2(f, b / f.name)
    shutil.copytree(src / "Config", d / "Config")
    shutil.copy2(src / "DinoHunter.uproject", d / "DinoHunter.uproject")
    link(ROOT / "DinoHunter/Content", d / "Content")
    link(ROOT / "DinoHunter/Shaders", d / "Shaders")
    (d / "Saved" / "Logs").mkdir(parents=True, exist_ok=True)
    (RUN / "latest.txt").write_text(f"b{n}", encoding="utf-8")
    # Old builds go away once nobody runs them: a folder with a loaded DLL cannot be renamed.
    for old in sorted((p for p in RUN.glob("b*") if p.name[1:].isdigit()), key=lambda p: int(p.name[1:]))[:-4]:
        try:
            dead = old.rename(old.with_name("x" + old.name))
            for j in ("Content", "Shaders"):
                (dead / "DinoHunter" / j).rmdir()          # removes the link only, never the shared folder behind it
            shutil.rmtree(dead, ignore_errors=True)
        except OSError:
            pass
    return n


# ---------------------------------------------------------------- queue
def alive(pid):
    try:
        return psutil.pid_exists(int(pid))
    except ValueError:
        return False


def try_lock():
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return True
    except (FileExistsError, PermissionError):
        try:
            if not alive(LOCK.read_text()):
                LOCK.unlink()
        except OSError:
            pass
        return False


def pending():
    out = {}
    for f in QUEUE.glob("*.json"):
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if alive(r["pid"]):
            out[r["worker"]] = r["id"]
        else:
            f.unlink(missing_ok=True)
    return out


def answer(worker, rid, ok, text):
    (RESULT / f"{rid}.json").write_text(json.dumps({"ok": ok, "text": text}), encoding="utf-8")
    (QUEUE / f"{worker}.json").unlink(missing_ok=True)


def errors_of(out):
    seen, res = set(), []
    for line in out.splitlines():
        if ERR.search(line) and "warning" not in line.lower()[:200].split("error")[0] and line.strip() not in seen:
            seen.add(line.strip())
            res.append(line.strip())
    return res


def lead():
    """Serve everybody who waits now."""
    asked = pending()
    if not asked:
        return
    base = tree("main")
    fresh = {w: overlay_of(w) for w in asked}
    good = {d.name: load_good(d.name) for d in GOOD.iterdir() if d.is_dir() and not d.name.endswith(".new")}
    left = dict(asked)
    blameless = 0
    while left:
        overlays = [(w, ov) for w, ov in sorted(good.items()) if w not in left and ov and (ROOT / "_wt" / w).exists()] + [(w, fresh[w]) for w in sorted(left)]
        files, owners, notes = combine(base, overlays)
        put(files)
        t = time.time()
        code, out = compile_shared()
        took = time.time() - t
        if code == 0:
            n = publish()
            for w in left:
                save_good(w, fresh[w])
                mine = [x for x in notes if w in x]
                answer(w, left[w], True, "\n".join(mine + [f"OK build b{n}, compiled together with: {', '.join(x for x in left if x != w) or 'nobody'}, {took:.0f}s"]))
            return
        errs = errors_of(out) or out.splitlines()[-25:]
        blamed = {}
        # No compiler message with a file or a module of ours: the machine failed, not somebody's code. Repeat instead of refusing everybody.
        if not any(re.search(r"DinoHunter[\\/]Source[\\/]|UnrealEditor-Dino\w+|\.Build\.cs|\.Target\.cs|RulesError", e) for e in errs) and blameless < 3:
            blameless += 1
            print(f"build failed without a message about our code (exit {code}), repeating", flush=True)
            time.sleep(10)
            continue
        for e in errs:
            m = re.search(r"DinoHunter[\\/](?:Source|Config)[\\/][^(:]+", e)
            path = m.group(0).replace("\\", "/") if m else ""
            path = path if path.startswith("DinoHunter/DinoHunter") or path in owners else path
            who = owners.get(path, set()) & set(left)
            if not who:
                mod = re.search(r"UnrealEditor-(Dino\w+)|[\\/](Dino\w+)[\\/]", e)
                name = next((g for g in (mod.groups() if mod else ()) if g), "")
                who = {w for w in left if any(f"/Source/{name}/" in p for p in fresh[w])} if name else set()
            if not who:
                who = {w for w in left if any(p.endswith((".h", ".cs", ".uproject", ".ini")) for p in fresh[w])}
            for w in who or set(left):
                blamed.setdefault(w, []).append(e)
        for w, es in blamed.items():
            text = "\n".join(x.replace("\\_wt\\tools\\", f"\\_wt\\{w}\\").replace("/_wt/tools/", f"/_wt/{w}/") for x in es[:60])
            answer(w, left[w], False, text + f"\nFAILED exit={code} {took:.0f}s (full log: _wt/tools/DinoHunter/Saved/Logs/ubt_editor.log)")
            left.pop(w)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", nargs="?", default="editor", choices=["editor", "game"])
    ap.add_argument("--project", default="DinoHunter")
    ap.add_argument("--config", default="Development")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("extra", nargs="*")
    a = ap.parse_args()
    t0 = time.time()
    m = re.match(r"(?:.*[\\/])?_wt[\\/]([^\\/]+)", a.project)
    if m and a.target == "editor" and m.group(1) not in ("_ci", "tools"):
        worker = m.group(1)
        rid = f"{worker}-{os.getpid()}-{int(t0)}"
        (QUEUE / f"{worker}.json").write_text(json.dumps({"worker": worker, "id": rid, "pid": os.getpid()}), encoding="utf-8")
        res, told = RESULT / f"{rid}.json", False
        while not res.exists():
            if try_lock():
                try:
                    if not res.exists():
                        lead()
                finally:
                    LOCK.unlink(missing_ok=True)
            else:
                if not told and time.time() - t0 > 20:
                    print("waiting for the shared build...", flush=True)
                    told = True
                time.sleep(1)
        r = json.loads(res.read_text(encoding="utf-8"))
        res.unlink(missing_ok=True)
        notice()
        print(r["text"], flush=True)
        print(f"{'OK' if r['ok'] else 'FAILED'} total {time.time() - t0:.0f}s")
        sys.exit(0 if r["ok"] else 6)
    while not try_lock():
        time.sleep(1)
    try:
        proj = (ROOT / a.project).resolve()
        if proj == ROOT/"DinoHunter" and a.config=="Development":
            from pch_space import restore
            restore(a.target)
        code, out = compile_project(proj, a.target, a.config, a.extra, a.jobs)
        if code == 0 and a.target == "editor":
            print(f"published b{publish(proj)}")
    finally:
        BUILD_FLAG.unlink(missing_ok=True)
        LOCK.unlink(missing_ok=True)
    if code:
        print("\n".join((errors_of(out) or out.splitlines()[-25:])[:60]))
    notice()
    print(f"{'OK' if code == 0 else 'FAILED'} {a.target} exit={code} {time.time() - t0:.0f}s")
    sys.exit(code)


if __name__ == "__main__":
    main()
