"""Compile the offline tool: python Scripts/dinoanim/build.py [sandbox]   -> Work/anim/dinotest.exe (a few seconds, no Unreal)"""
import os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
VC = Path("C:/Program Files/Microsoft Visual Studio/18/Community/VC/Tools/MSVC/14.51.36231"); KIT = Path("C:/Program Files (x86)/Windows Kits/10"); KV = "10.0.26100.0"


def build(sb="anim", dll=False):
    src = ROOT / "Work/sb" / sb / "Source/DinoHunter"
    if sb == "main" or not src.exists(): src = ROOT / "Source/DinoHunter"
    out = ROOT / "Work/anim"; (out / "obj").mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, INCLUDE=";".join(map(str, [VC / "include", KIT / "Include" / KV / "ucrt", KIT / "Include" / KV / "um", KIT / "Include" / KV / "shared"])), LIB=";".join(map(str, [VC / "lib/x64", KIT / "Lib" / KV / "ucrt/x64", KIT / "Lib" / KV / "um/x64"])))
    exe = out / (f"dll/dinotest_{int(time.time())}.dll" if dll else "dinotest.exe"); exe.parent.mkdir(exist_ok=True)
    core = [src / "Dino/Anim" / n for n in ("DinoSolver.cpp", "DinoParams.cpp", "DinoDeath.cpp")]
    cmd = [str(VC / "bin/Hostx64/x64/cl.exe"), "/nologo", "/std:c++20", "/O2", "/fp:fast", "/EHsc", "/MP", "/W4", "/wd4100", "/we4456", "/we4457", "/we4458", "/we4459", "/I", str(src), str(ROOT / "Scripts/dinoanim/dinotest.cpp")] + [str(p) for p in core] + [f"/Fo{out}/obj/", f"/Fe{exe}"] + (["/LD"] if dll else [])
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, errors="replace")
    print("\n".join(l[-260:] for l in (r.stdout + r.stderr).splitlines() if "error" in l or "warning" in l)[:6000]); print("build exit", r.returncode); return r.returncode, exe


if __name__ == "__main__": sys.exit(build(sys.argv[1] if len(sys.argv) > 1 else "anim")[0])
