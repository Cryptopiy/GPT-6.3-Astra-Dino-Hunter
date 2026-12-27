"""Local MSVC executor of UE 5.8 -WriteOutdatedActions graphs.

Use only when the installed engine cannot create its per-user UBA trace.
The graph is private to this build. UBT still runs with -WaitMutex, runs UHT,
generates response files, performs incremental invalidation and writes receipts.
"""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import hashlib
import json
import os
import re
import shutil
from pathlib import Path
import subprocess
import time

from guard import BUILD_FLAG, ROOT, free_commit_gb


def stamp(act):
    """Fingerprint a successful MSVC compile, including its PCH. Never skip a link or UHT."""
    if act["Type"] != "Compile" or not act.get("DependencyListFile"):
        return None
    try:
        deps = Path(act["DependencyListFile"])
        if not deps.resolve().is_relative_to(ROOT):
            return None
        data = json.loads(deps.read_text(encoding="utf-8-sig"))["Data"]
        files = [data["Source"], *data["Includes"]]
        if data.get("PCH"):
            files.append(data["PCH"])
        # MSVC may finish writing auxiliary metadata after the object.
        built = min(os.stat(path).st_mtime_ns for path in act["ProducedItems"] if not path.endswith(".sarif"))
        for path in files:
            if os.stat(path).st_mtime_ns > built:
                return None
        keys = ("WorkingDirectory", "CommandPath", "CommandArguments", "ResponseFileContents", "CommandVersion", "ProducedItems")
        contents = [act[k] for k in keys] + [[os.stat(x).st_mtime_ns for x in act["ProducedItems"]]]
        return deps.with_suffix(".msvc"), hashlib.sha256(json.dumps(contents).encode("utf-8")).hexdigest()
    except (OSError, ValueError, TypeError, KeyError):
        return None


def current(act):
    entry = stamp(act)
    try:
        return bool(entry and entry[0].read_text(encoding="ascii") == entry[1])
    except OSError:
        return False


def remember(act):
    entry = stamp(act)
    if entry:
        entry[0].write_text(entry[1], encoding="ascii")


def execute(graph, log, env, jobs):
    doc = json.loads(graph.read_text(encoding="utf-8-sig"))
    actions = {a["Id"]: a for a in doc["Actions"]}
    wanted = len(actions)
    for act in actions.values():
        for path in act["ProducedItems"]:
            if not Path(path).resolve().is_relative_to(ROOT):
                raise ValueError(f"Outside the project: {path}")
        if Path(act["CommandPath"]).name.lower() == "cmd.exe" and act["Type"] == "BuildProject":
            # UBT stages its runtime DLLs and default .rc2 using copy. Never run a shell here.
            copy = re.fullmatch(r'/C "copy /Y "([^"]+)" "([^"]+)" 1>nul"', act["CommandArguments"], re.I)
            if (not copy or act["ProducedItems"] != [copy[2]]
                    or not Path(copy[1]).resolve().is_relative_to((Path(__import__('os').environ.get('UE_ROOT', 'C:/Program Files/Epic Games/UE_5.8')) / 'Engine').resolve())):
                raise ValueError(f"Unknown staging action: {act['StatusDescription']}")
            act["_copy"] = copy.groups()
            continue
        if Path(act["CommandPath"]).name.lower() not in ("cl.exe", "link.exe", "lib.exe", "rc.exe", "dotnet.exe"):
            raise ValueError(f"Unexpected build tool: {act['CommandPath']}")
    environment = dict(env)
    environment.update(doc["Environment"])

    def invoke(act):
        if "_copy" in act:
            source, out = map(Path, act["_copy"])
            try:
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, out)
                return 0, f"Staged {out.name}"
            except OSError as exc:
                return 1, str(exc)
        # The installed toolchain's include paths are relative to Engine/Source.
        line = f'"{act["CommandPath"]}" {act["CommandArguments"]}'
        if act["Type"] == "WriteMetadata":
            line += f' -WaitMutex -Log="{log.parent / "metadata.log"}"'
        p = subprocess.run(line, cwd=act["WorkingDirectory"], env=environment, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        try:
            txt = p.stdout.decode("utf-8")
        except UnicodeDecodeError:
            txt = p.stdout.decode("cp866", "replace")
        return p.returncode, txt

    completed, running, messages = set(), {}, []
    # Invalidating a PCH invalidates every translation unit that uses it.
    for k, a in list(actions.items()):
        if set(a["PrerequisiteActions"]) <= completed and current(a):
            completed.add(k)
            del actions[k]
    cached = len(completed)
    t0 = time.time()
    code = 0
    with log.open("a", encoding="utf-8") as f, ThreadPoolExecutor(max_workers=jobs) as pool:
        def report(line):
            messages.append(line)
            print(line, file=f, flush=True)
        report(f"Local MSVC: {wanted} actions, {cached} up to date, concurrency {jobs}")
        while actions or running:
            BUILD_FLAG.touch()
            if len(running) < jobs and actions:
                for k, a in list(actions.items()):
                    if set(a["PrerequisiteActions"]) <= completed:
                        if free_commit_gb() < 5:
                            if running:
                                break
                            if time.time() - t0 > 1800:
                                return 75, "Stopped for memory limit"
                            time.sleep(2)
                            break
                        running[pool.submit(invoke, a)] = actions.pop(k)
                        if len(running) == jobs:
                            break
                else:
                    if not running:
                        if not code and actions:
                            raise ValueError(f"Unsatisfied prerequisites: {list(actions)}")
                        break
            if not running:
                continue
            for future in wait(running, return_when=FIRST_COMPLETED, timeout=5).done:
                a = running.pop(future)
                rc, txt = future.result()
                if rc == 0:
                    remember(a)
                    completed.add(a["Id"])
                else:
                    code = code or rc
                report(f'[{len(completed)}/{wanted}] {a["StatusDescription"]} exit={rc}\n{txt.rstrip()}')
    if not code and len(completed) != wanted:
        code = 1
    print(f"Local MSVC: {len(completed)}/{wanted} succeeded. Exit {code}. See {log.name}.")
    return code, "\n".join(messages)
