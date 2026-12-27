"""One-file syntax check with the flags of the last build (no UBT, no output). python Scripts/hunter/chk.py HunterPawn HunterEnv"""
import re, subprocess, sys
from pathlib import Path
SB = Path(__file__).resolve().parents[2] / "Work/sb/hun"; D = SB / "Intermediate/Build/Win64/x64/UnrealEditor/Development/DinoHunter"
base = (D / "HunterPawn.cpp.obj.rsp").read_text(encoding="utf-8-sig")
CL = next(Path("C:/Program Files/Microsoft Visual Studio/18/Community/VC/Tools/MSVC").glob("*/bin/Hostx64/x64/cl.exe"))
for n in sys.argv[1:]:
    L = [x.strip() for x in base.replace("HunterPawn.cpp", n + ".cpp").splitlines()]
    L = [x for x in L if x and not re.match(r'^"?[/-](Fo|sourceDependencies|experimental:log|Fd|analyze)', x)] + ["/Zs", '/I"%s"' % str(Path(__file__).resolve().parents[2] / "Work/hunter/stub").replace("\\", "/")]
    r = Path(__file__).resolve().parents[2] / f"Work/hunter/chk_{n}.rsp"; r.write_text("\n".join(L), encoding="utf-8")
    p = subprocess.run([str(CL), f"@{r}"], cwd="C:/Program Files/Epic Games/UE_5.8/Engine/Source", capture_output=True, text=True, encoding="cp866", errors="replace")
    e = sorted({x for x in p.stdout.splitlines() + p.stderr.splitlines() if "error" in x or "warning" in x})
    print(n, "exit", p.returncode); [print("  ", x.split("Hunter\\")[-1][:330]) for x in e[:25]]
