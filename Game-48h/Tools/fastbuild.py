"""Compile small changes without UnrealBuildTool, so that neither we nor the neighbouring project wait for its engine-wide mutex.

UnrealBuildTool leaves a response file for every source file and library. When a change touches only ordinary code (function bodies, new
.cpp files, headers whose reflection part did not move) the same compiler commands can be repeated directly. Anything else, that is
new or moved UCLASS / UPROPERTY / GENERATED_BODY, Build.cs, .uproject, deleted files, returns None and goes the normal way.
"""
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from guard import free_commit_gb, wait_room

ORDER = ["DinoCore", "DinoWorld", "DinoAudio", "DinoCreature", "DinoWeapon", "DinoHunter", "DinoHunterEd"]
ENGINE = (Path(__import__('os').environ.get('UE_ROOT', 'C:/Program Files/Epic Games/UE_5.8')) / 'Engine/Source')
REFL = re.compile(rb"\b(UCLASS|USTRUCT|UENUM|UINTERFACE|UFUNCTION|UPROPERTY|UDELEGATE|GENERATED_BODY|GENERATED_UCLASS_BODY|GENERATED_USTRUCT_BODY|UMETA|DECLARE_DYNAMIC\w*)\b")


def reflection(text):
    """What UnrealHeaderTool sees: every reflected line with its number, the line after it, enum bodies."""
    lines = text.splitlines()
    out, enum = [], False
    for i, l in enumerate(lines):
        if REFL.search(l):
            nxt = next((x.strip() for x in lines[i + 1:i + 4] if x.strip()), b"")
            out.append((i if b"GENERATED" in l or b"UCLASS" in l or b"USTRUCT" in l or b"UENUM" in l or b"UINTERFACE" in l else 0, l.split(b"//")[0].strip(), nxt.split(b"//")[0].strip()))
            enum = enum or b"UENUM" in l
        elif enum:
            out.append((0, l.split(b"//")[0].strip(), b""))
            enum = b"};" not in l
    return out


def try_fast(shared, changed, env):
    """changed: {path below the project's parent: (bytes before or None, bytes now or None)}. Returns None or (exit code, output)."""
    proj = shared / "Intermediate/Build/Win64/x64/UnrealEditor/Development"
    cpps, headers = [], []
    for p, (old, new) in changed.items():
        if "/Config/" in p:
            continue
        if new is None or p.endswith((".cs", ".uproject")) or "/Source/" not in p:
            return None
        if p.endswith((".h", ".inl", ".hpp")):
            if reflection(new) != reflection(old or b"") or (old is None and b".generated.h" in new):
                return None
            headers.append(p)
        elif p.endswith(".cpp"):
            if b"UCLASS(" in new or b"USTRUCT(" in new or b".generated.h" in new.split(b"\n\n")[0] and old is None:
                return None
            cpps.append((p, old is None))
        else:
            return None
    if not cpps and not headers:
        return 0, "configuration only"
    base = shared.parent
    jobs, mods, extra = {}, set(), {}
    for p, isnew in cpps:
        mod = p.split("/Source/")[1].split("/")[0]
        d = proj / mod
        rsp = d / (Path(p).name + ".obj.rsp")
        if isnew or not rsp.exists():
            sib = next((r for r in sorted(d.glob("*.cpp.obj.rsp")) if not r.name.startswith(("Module.", "PerModule"))), None)
            if sib is None:
                return None
            t = sib.read_text(encoding="utf-8-sig")
            oldname = sib.name[:-len(".obj.rsp")]
            first, rest = t.split("\n", 1)
            rsp.write_text(f'"{(base / p).as_posix()}"\n' + rest.replace(oldname, Path(p).name), encoding="utf-8")
            extra.setdefault(mod, []).append((d / (Path(p).name + ".obj")).as_posix())
        jobs[rsp] = mod
        mods.add(mod)
    if headers:
        want = {str(base / h).replace("/", "\\").lower() for h in headers}
        for mod in ORDER:
            for dep in (proj / mod).glob("*.dep.json"):
                try:
                    inc = json.loads(dep.read_text(encoding="utf-8-sig"))["Data"]["Includes"]
                except (OSError, ValueError, KeyError):
                    return None
                if want & {i.lower() for i in inc}:
                    jobs[dep.with_name(dep.name.replace(".dep.json", ".obj.rsp"))] = mod
                    mods.add(mod)
    if any(not r.exists() for r in jobs):
        return None
    some = next(iter((proj / "DinoCore").glob("UnrealEditor-DinoCore.dll.rsp")), None)
    m = re.search(r'/LIBPATH:"([^"]+/MSVC/[^"/]+)/lib/x64"', some.read_text(encoding="utf-8-sig")) if some else None
    if not m:
        return None
    vc = Path(m.group(1)) / "bin/Hostx64/x64"

    def tool(exe, rsp):
        # An access violation or a "no memory" message means that the compiler itself died: once more, a little later.
        for attempt in range(4):
            code, text = once(exe, rsp)
            low = text.lower()
            if code == 0 or not (code < 0 or code > 2**31 or any(x in low for x in ("c1001", "c1060", "c1076", "c3859", "c1002", "lnk1102", "lnk1171", "cl.exe: +0x"))):
                break
            time.sleep(6 + 6 * attempt)
        return code, text

    def once(exe, rsp):
        r = subprocess.run([str(vc / exe), f"@{rsp}"], cwd=ENGINE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           creationflags=subprocess.ABOVE_NORMAL_PRIORITY_CLASS)   # short jobs; otherwise every script on this full machine goes first
        return r.returncode, r.stdout.decode("utf-8", "replace") if r.stdout.isascii() else r.stdout.decode("cp866", "replace")

    if not wait_room(2, "compiler", limit=1200, build=True):
        return 75, "error: no memory for the compiler for 20 minutes, try again later"
    n = max(1, min(6, len(jobs), int((free_commit_gb() - 4) / 1.6)))
    t0, out, bad = time.time(), [f"fast build: {len(jobs)} files, {n} at a time, modules {', '.join(sorted(mods))}"], 0
    with cf.ThreadPoolExecutor(n) as pool:
        for code, text in pool.map(lambda r: tool("cl.exe", r), jobs):
            out.append(text)
            bad = bad or code
    if bad:
        return bad, "\n".join(out)
    todo = [x for x in ORDER if x in mods]
    for mod in todo:
        d = proj / mod
        for kind in ("lib", "dll"):
            rsp = d / f"UnrealEditor-{mod}.{kind}.rsp"
            t = rsp.read_text(encoding="utf-8-sig")
            for obj in extra.get(mod, []):
                if obj not in t:
                    t = t.replace("/OUT:", f'"{obj}"\n/OUT:', 1)
            rsp.write_text(t, encoding="utf-8")
        code, text = tool("lib.exe", d / f"UnrealEditor-{mod}.lib.rsp")
        out.append(text)
        if code:
            return code, "\n".join(out)
    for mod in todo:
        code, text = tool("link.exe", proj / mod / f"UnrealEditor-{mod}.dll.rsp")
        out.append(text)
        if code:
            return code, "\n".join(out)
    out.append(f"fast build done in {time.time() - t0:.0f}s")
    return 0, "\n".join(out)
