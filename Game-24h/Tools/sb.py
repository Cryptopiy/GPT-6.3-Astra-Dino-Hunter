"""Sandboxes: a private copy of the C++ project per agent, so nobody breaks anybody's build or editor.

    python Tools/sb.py create <name>          Work/sb/<name>: own Source, Config, Binaries; Content/Shaders/Scripts are shared (junctions)
    python Tools/sb.py pull <name> [--own A,B]   refresh every Source folder from the main project except the ones you own
    python Tools/sb.py push <name> --own A,B     copy your own Source folders (e.g. DinoHunter/Rifle) into the main project
    python Tools/sb.py remove <name>
    python Tools/sb.py bins <name>               take the ready DLLs of the main project if your sources are the same (Tools/build.sh does it by itself)

Then use:  Tools/build.sh --sb <name>      python Tools/ued.py --sb <name> run ...      python Tools/game.py --sb <name> ...
Content is shared on disk: write only inside your own /Game/<Area>/ folder.
"""
import argparse, os, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent


def sb(name): return ROOT / "Work" / "sb" / name


def junction(link, target):
    if not link.exists():
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, stdout=subprocess.DEVNULL)


def copytree(src, dst):
    if dst.exists():
        # keep timestamps of unchanged files so nothing is rebuilt for free
        want = {p.relative_to(src) for p in src.rglob("*") if p.is_file()}
        for p in [p for p in dst.rglob("*") if p.is_file()]:
            if p.relative_to(dst) not in want: p.unlink()
    for p in src.rglob("*"):
        if p.is_file():
            q = dst / p.relative_to(src)
            if q.exists() and q.read_bytes() == p.read_bytes(): continue
            q.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(p, q)


def create(name):
    d = sb(name); d.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "DinoHunter.uproject", d / "DinoHunter.uproject")
    shutil.copytree(ROOT / "Config", d / "Config", dirs_exist_ok=True)
    copytree(ROOT / "Source", d / "Source")
    for x in ("Content", "Shaders", "Scripts"):
        (ROOT / x).mkdir(exist_ok=True); junction(d / x, ROOT / x)
    print(f"sandbox ready: {d}")


def pull(name, own):
    d = sb(name)
    shutil.copyfile(ROOT / "DinoHunter.uproject", d / "DinoHunter.uproject")
    shutil.copytree(ROOT / "Config", d / "Config", dirs_exist_ok=True)
    for m in (ROOT / "Source").iterdir():
        if m.is_file(): shutil.copyfile(m, d / "Source" / m.name); continue
        for a in m.iterdir():
            rel = f"{m.name}/{a.name}"
            if rel in own: continue
            if a.is_file():
                q = d / "Source" / m.name / a.name; q.parent.mkdir(parents=True, exist_ok=True)
                if not q.exists() or q.read_bytes() != a.read_bytes(): shutil.copyfile(a, q)
            else: copytree(a, d / "Source" / m.name / a.name)
    print("pulled main Source, kept:", own or "nothing")


def push(name, own):
    d = sb(name)
    for rel in own:
        s, t = d / "Source" / rel, ROOT / "Source" / rel
        if s.is_dir(): copytree(s, t)
        elif s.is_file(): shutil.copyfile(s, t)
        else: sys.exit(f"no such folder in the sandbox: {rel}")
        print("pushed", rel)


def bins(name, quiet=False):
    """If the sandbox has exactly the sources of the main project and the main project is freshly built, take its DLLs instead of compiling."""
    d, src, b = sb(name), ROOT / "Source", ROOT / "Binaries" / "Win64"
    if not (b / "UnrealEditor.modules").exists(): return False
    a = {p.relative_to(src): p for p in src.rglob("*") if p.is_file()}
    c = {p.relative_to(d / "Source"): p for p in (d / "Source").rglob("*") if p.is_file()}
    if set(a) != set(c) or any(a[k].read_bytes() != c[k].read_bytes() for k in a): return False
    dll = min(p.stat().st_mtime for p in b.glob("UnrealEditor-DinoHunter*.dll") if "-0" not in p.name) if list(b.glob("UnrealEditor-DinoHunter*.dll")) else 0
    if any(p.stat().st_mtime > dll + 1 for p in a.values() if p.suffix in (".cpp", ".h", ".cs")): return False
    t = d / "Binaries" / "Win64"; t.mkdir(parents=True, exist_ok=True)
    for p in b.iterdir():
        if p.is_file() and p.suffix in (".dll", ".modules", ".target", ".pdb"): shutil.copyfile(p, t / p.name)
    print("sources equal to the main project: took its ready DLLs, nothing to compile")
    return True


def remove(name):
    d = sb(name)
    for x in ("Content", "Shaders", "Scripts"):
        if (d / x).exists(): os.rmdir(d / x)  # removes the junction only
    shutil.rmtree(d, ignore_errors=True); print("removed", d)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["create", "pull", "push", "remove", "bins"]); ap.add_argument("name"); ap.add_argument("--own", default="")
    a = ap.parse_args(); own = [x.strip().strip("/") for x in a.own.split(",") if x.strip()]
    {"create": lambda: create(a.name), "pull": lambda: pull(a.name, own), "push": lambda: push(a.name, own), "remove": lambda: remove(a.name),
     "bins": lambda: sys.exit(0 if bins(a.name) else 9)}[a.cmd]()
