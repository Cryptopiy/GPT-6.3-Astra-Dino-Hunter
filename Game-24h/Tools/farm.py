"""One shared compile for all sandboxes (called by Tools/build.sh --sb <name>).

Every compile on this PC goes one after another (engine-wide mutex, two projects), so agents used to wait 20 minutes. Now the first one in line compiles
the newest code of EVERYBODY who is waiting, in one project (Work/farm): main Source + the owned folders of each waiting sandbox. If somebody's files have
errors, that agent gets them and the others still get their DLLs. After success the ready DLLs are copied into the sandbox; its editor loads them as usual.
So your sandbox editor also contains the newest compiled code of the other areas. Only your OWN folders are taken from your sandbox (Work/farm/own.json).
"""
import json, os, re, shutil, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from slot import Slot, ROOT, LOCKS, commit_free_gb
import msvcrt

F = ROOT / "Work" / "farm"
SRC, GOOD, IN, RES = F / "Source", F / "good", F / "in", F / "res"
UBT = "C:/Program Files/Epic Games/UE_5.8/Engine/Binaries/DotNET/UnrealBuildTool/UnrealBuildTool.exe"
OWN_DEFAULT = {
    "imp": ["DinoHunterEditor/Import"], "fol": ["DinoHunterEditor/Foliage", "DinoHunter/Foliage"], "ter": ["DinoHunterEditor/World", "DinoHunter/World"],
    "anim": ["DinoHunter/Dino/Anim", "DinoHunter/Dino/Test"], "cap": ["DinoHunter/Capture"], "nat": ["DinoHunter/Nature"], "wat": ["DinoHunter/Water"],
    "hun": ["DinoHunter/Hunter"], "bod": ["DinoHunter/Dino"], "ai": ["DinoHunter/AI"], "gcv": ["DinoHunter/Ground"], "fx": ["DinoHunter/Fx"],
    "snd": ["DinoHunter/Sound"], "ui": ["DinoHunter/UI", "DinoHunter/Camp"], "fpa": ["DinoHunter/FP"], "gam": ["DinoHunter/Game"]}
EXCLUDE = {"DinoHunter/Dino": ["Anim", "Test"]}  # sub folders that belong to somebody else


def own(sb):
    p = F / "own.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    return d.get(sb, OWN_DEFAULT.get(sb, []))


def files(d, area=None):
    ex = EXCLUDE.get(area, [])
    return {p.relative_to(d): p for p in d.rglob("*") if p.is_file() and p.relative_to(d).parts[0] not in ex} if d.exists() else {}


def sync(src, dst, area=None):
    """Make dst equal to src, touching only files that differ. Returns True if anything changed."""
    a, b, ch = files(src, area), files(dst, area), False
    for r in set(b) - set(a): b[r].unlink(); ch = True
    for r, p in a.items():
        q = dst / r
        if q.exists() and q.stat().st_size == p.stat().st_size and q.read_bytes() == p.read_bytes(): continue
        q.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(p, q); ch = True
    return ch


def merged_build_cs(module, sandboxes):
    main = (ROOT / "Source" / module / f"{module}.Build.cs").read_text(encoding="utf-8")
    names = []
    for t in [main] + [p.read_text(encoding="utf-8") for sb in sandboxes for p in [IN / sb / f"{module}.Build.cs"] if p.exists()]:
        for m in re.finditer(r"AddRange\(new string\[\]\s*\{(.*?)\}", t, re.S): names += re.findall(r'"([A-Za-z0-9_]+)"', m.group(1))
        names += re.findall(r'DependencyModuleNames\.Add\("([A-Za-z0-9_]+)"\)', t)
    names = [n for i, n in enumerate(names) if n not in names[:i] and n != module]
    body = ", ".join(f'"{n}"' for n in names)
    return re.sub(r"PublicDependencyModuleNames\.AddRange\(new string\[\]\s*\{.*?\}\);", lambda _: "PublicDependencyModuleNames.AddRange(new string[] { " + body + " });", main, count=1, flags=re.S)


def base():
    """main project files that nobody owns in a sandbox"""
    owned = {a for v in OWN_DEFAULT.values() for a in v}
    for m in ("DinoHunter", "DinoHunterEditor"):
        for d in (ROOT / "Source" / m).iterdir():
            rel = f"{m}/{d.name}"
            if d.is_dir():
                if rel not in owned: sync(d, SRC / rel)
                elif not (GOOD / rel).exists(): sync(d, SRC / rel, rel); sync(d, GOOD / rel, rel)
            elif not d.name.endswith(".Build.cs"):
                q = SRC / rel
                if not q.exists() or q.read_bytes() != d.read_bytes(): q.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(d, q)
        for sub, area in (("Anim", "DinoHunter/Dino/Anim"), ("Test", "DinoHunter/Dino/Test")):
            s = ROOT / "Source" / area
            if s.exists() and not (GOOD / area).exists(): sync(s, SRC / area); sync(s, GOOD / area)
    for t in (ROOT / "Source").glob("*.Target.cs"):
        q = SRC / t.name
        if not q.exists() or q.read_bytes() != t.read_bytes(): shutil.copyfile(t, q)
    shutil.copyfile(ROOT / "DinoHunter.uproject", F / "DinoHunter.uproject")
    shutil.copytree(ROOT / "Config", F / "Config", dirs_exist_ok=True)


MEMFAIL = re.compile(r"C1001|C1060|C1076|C3859|C1002|C1083.*Permission|LNK1102|LNK1171|insufficient|not enough|out of memory|virtual memory|paging file|D8040|error MSB|UbaSession.*fail|ExitCode.*3221225", re.I)


def dependencies_stamp():
    return "\n".join((SRC / m / f"{m}.Build.cs").read_text(encoding="utf-8") for m in ("DinoHunter", "DinoHunterEditor")) + (ROOT / "DinoHunter.uproject").read_text(encoding="utf-8")


def compile_once():
    import minibuild
    st = F / "buildcs.stamp"
    if minibuild.ready() and st.exists() and st.read_text(encoding="utf-8") == dependencies_stamp():
        (LOCKS / "build_running").write_text(str(os.getpid()))
        stop = []
        import threading
        def beat():
            while not stop:
                try: os.utime(LOCKS / "build_running")
                except OSError: pass
                time.sleep(2)
        threading.Thread(target=beat, daemon=True).start()
        try: rc, err, out = minibuild.build(note)
        finally: stop.append(1); (LOCKS / "build_running").unlink(missing_ok=True)
        (ROOT / "Work" / "build_farm.log").write_text(out, encoding="utf-8")
        return rc, list(dict.fromkeys(err)), out.splitlines()
    note("module dependencies changed: this round needs UnrealBuildTool and its lock")
    r = compile_ubt()
    if r[0] == 0 or minibuild.ready(): st.write_text(dependencies_stamp(), encoding="utf-8")
    return r


def compile_ubt():
    r = str(F).replace("\\", "/")
    log = ROOT / "Work" / "build_farm.log"
    for attempt in range(6):
        t = time.time()
        while time.time() - t < 420:  # compilers need 1.5-2.5 GB each: start only with room for them
            if commit_free_gb() > 9: break
            time.sleep(3)
        (LOCKS / "build_running").write_text(str(os.getpid()))
        with open(log, "w", encoding="utf-8") as f:
            p = subprocess.Popen([UBT, "DinoHunterEditor", "Win64", "Development", f"-Project={r}/DinoHunter.uproject", "-WaitMutex", "-NoHotReload", f"-MaxParallelActions={3 if attempt < 2 else 2}"], stdout=f, stderr=subprocess.STDOUT)
            while p.poll() is None:
                time.sleep(1)
                try: os.utime(LOCKS / "build_running")
                except OSError: pass
            rc = p.returncode
        (LOCKS / "build_running").unlink(missing_ok=True)
        L = log.read_text(encoding="utf-8", errors="replace").splitlines()
        real = [x for x in L if re.search(r"(error C\d+|: error:|: Error:|fatal error C\d+|error LNK\d+)", x)]
        note(f"compile rc {rc}, {time.time()-t:.0f} s, attempt {attempt+1}, {len(real)} errors")
        if rc == 0: break
        mem = [x for x in L if MEMFAIL.search(x)]
        ours = [x for x in real if "farm" in x and "UE_5.8" not in x[:60] and not MEMFAIL.search(x)]
        if mem and not ours: note("compiler ran out of memory, again: " + mem[0][:160]); time.sleep(15); continue
        break
    err = [x for x in L if re.search(r"\berror\b|: Error:|fatal error|unresolved external|LNK\d+", x, re.I) and "UE_5.8\\Engine" not in x[:60] and "warning" not in x[:200] and not MEMFAIL.search(x)]
    return rc, list(dict.fromkeys(err)), L


def note(t):
    with open(F / "runs.log", "a", encoding="utf-8") as f: f.write(time.strftime("%H:%M:%S ") + t + "\n")


def area_of(line):
    m = re.search(r"Work[\\/]farm[\\/]Source[\\/](DinoHunter(?:Editor)?)[\\/]([^\\/(]+)(?:[\\/]([^\\/(]+))?", line)
    if not m: return None
    if m.group(2) == "Dino" and m.group(3) in ("Anim", "Test"): return f"{m.group(1)}/Dino/{m.group(3)}"
    return f"{m.group(1)}/{m.group(2)}"


def deliver(sb):
    b = F / "Binaries" / "Win64"; t = (ROOT if sb == "main" else ROOT / "Work" / "sb" / sb) / "Binaries" / "Win64"
    t.mkdir(parents=True, exist_ok=True)
    for p in b.iterdir():
        if p.is_file() and p.suffix in (".dll", ".modules", ".target"): shutil.copyfile(p, t / p.name)  # symbols stay in Work/farm (crash call stacks find them there)


def result(sb, ok, text):
    RES.mkdir(parents=True, exist_ok=True); t = RES / f"{sb}.tmp"
    t.write_text(json.dumps({"ok": ok, "text": text, "t": time.time()}, ensure_ascii=True), encoding="utf-8"); os.replace(t, RES / f"{sb}.json")


def serve():
    """Holding the build slot: compile everything that waits."""
    reqs = {p.stem: json.loads(p.read_text()) for p in F.glob("req/*.json")}
    base()
    for v in OWN_DEFAULT.values():  # nobody's half finished code from an earlier run
        for a in v: sync(GOOD / a, SRC / a, a)
    batch = dict(sorted(reqs.items(), key=lambda x: x[1]["t"]))
    note("compiling for: " + ", ".join(batch))
    failed, t0 = {}, time.time()
    solo = []
    rounds = 0
    while batch or solo:
        if not batch: batch = {solo[0]: reqs[solo[0]]}; solo = solo[1:]
        for sb in batch:
            for a in own(sb): sync(IN / sb / a, SRC / a, a)
        for m in ("DinoHunter", "DinoHunterEditor"):
            t = merged_build_cs(m, [p.name for p in IN.iterdir() if p.is_dir()]); q = SRC / m / f"{m}.Build.cs"
            if not q.exists() or q.read_text(encoding="utf-8") != t: q.parent.mkdir(parents=True, exist_ok=True); q.write_text(t, encoding="utf-8")
        rc, err, L = compile_once(); rounds += 1
        if rc == 0:
            for sb in batch:
                for a in own(sb): sync(SRC / a, GOOD / a, a)
                deliver(sb); (F / "req" / f"{sb}.json").unlink(missing_ok=True)
                result(sb, True, f"Result: Succeeded (shared compile with {', '.join(batch)}; {time.time()-t0:.0f} s)")
            batch = {}
            continue
        owner = {a: sb for sb in batch for a in own(sb)}
        bad = {}
        for x in err:
            o = owner.get(area_of(x) or "")
            if o: bad.setdefault(o, []).append(x)
        if not bad:
            if len(batch) > 1:  # somebody's change breaks a foreign area or the link: try them one by one
                solo += [s for s in batch if s not in solo]
                for sb in batch:
                    for a in own(sb): sync(GOOD / a, SRC / a, a)
                batch = {}
                continue
            bad = {sb: ((["(the error is in a folder of another area: your change of a shared header or class, or you use something of an area that has not compiled yet)"] + err) if err else L[-30:]) for sb in batch}
        for sb, e in bad.items():
            for a in own(sb): sync(GOOD / a, SRC / a, a)
            (F / "req" / f"{sb}.json").unlink(missing_ok=True)
            result(sb, False, "\n".join(x.replace(str(F), "...").strip()[:400] for x in e[:40])); batch.pop(sb, None)
        if rounds > 12:
            for sb in list(batch) + solo: result(sb, False, "farm gave up after 12 rounds; see Work/build_farm.log"); (F / "req" / f"{sb}.json").unlink(missing_ok=True)
            return


def daemon():
    f = open(F / "farm.lock", "a+")
    try: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError: return
    note(f"farm server up, pid {os.getpid()}"); idle = time.time()
    while time.time() - idle < 3600:
        if list(F.glob("req/*.json")):
            time.sleep(12)  # let others join
            with Slot("build", "compile farm", quiet=True):
                try: serve()
                except Exception:
                    import traceback
                    e = traceback.format_exc(); note(e)
                    for p in F.glob("req/*.json"): result(p.stem, False, "the farm itself failed, tell the coordinator: " + e[-600:]); p.unlink(missing_ok=True)
            idle = time.time()
        time.sleep(1.5)


def ensure():
    f = open(F / "farm.lock", "a+")
    try: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1); f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError: f.close(); return
    f.close()
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--server"], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
    time.sleep(1)


def build(sb):
    d = ROOT / "Source" if sb == "main" else ROOT / "Work" / "sb" / sb / "Source"
    if not d.exists(): sys.exit(f"no sandbox {sb}")
    mine = own(sb)
    if not mine: print(f"[farm] sandbox {sb} owns no folders in Work/farm/own.json: you get the newest compiled code of everybody. To compile code of your own add an entry there.")
    for a in mine:
        (IN / sb / a).mkdir(parents=True, exist_ok=True); sync(d / a, IN / sb / a, a)
    for m in ("DinoHunter", "DinoHunterEditor"):
        p = d / m / f"{m}.Build.cs"
        if p.exists() and mine: (IN / sb).mkdir(parents=True, exist_ok=True); shutil.copyfile(p, IN / sb / p.name)
    (F / "req").mkdir(parents=True, exist_ok=True); RES.mkdir(parents=True, exist_ok=True)
    t = told = time.time(); r = RES / f"{sb}.json"; r.unlink(missing_ok=True)
    (F / "req" / f"{sb}.json").write_text(json.dumps({"t": t}))
    while True:
        ensure()
        for _ in range(8):
            if r.exists():
                x = json.loads(r.read_text(encoding="utf-8")); print(x["text"]); print("exit", 0 if x["ok"] else 6, f"({time.time()-t:.0f} s, log Work/build_farm.log)"); return 0 if x["ok"] else 6
            time.sleep(1)
        if time.time() - told > 60:
            told = time.time()
            try: last = (F / "runs.log").read_text(encoding="utf-8", errors="replace").splitlines()[-1]
            except Exception: last = ""
            print(f"[farm] waiting {told-t:.0f} s; {last[:200]}", flush=True)
        if not (F / "req" / f"{sb}.json").exists() and not r.exists():
            time.sleep(2)
            if not r.exists(): (F / "req" / f"{sb}.json").write_text(json.dumps({"t": t}))


if __name__ == "__main__":
    F.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "--server": daemon()
    else: sys.exit(build(sys.argv[1]))
