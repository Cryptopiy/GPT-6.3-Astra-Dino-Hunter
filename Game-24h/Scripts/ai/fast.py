"""The minds of the animals without Unreal: compiles Source/DinoHunter/AI with a small shim in seconds and runs the fast simulation.

    python Scripts/ai/fast.py build [--sb ai]                         -> Work/ai/fast.exe
    python Scripts/ai/fast.py run --out Work/ai/hunt [--sb ai] [--jobs 5] -- -Mode=Hunt -Seeds=10 [-Species=TRex+Gallimimus] [-Weather=Rain] [-Season=2.5]
    python Scripts/ai/fast.py run --out Work/ai/day -- -Mode=Day -Seeds=1 -Seconds=7200 -Dt=0.1

Same code, same json, same parameters as the commandlet (Scripts/ai/sim.py); random numbers of the noise differ, so single runs are not identical to it.
"""
import argparse, json, os, re, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; W = ROOT / "Work/ai"; SH = ROOT / "Scripts/ai/fast"
VC = Path("C:/Program Files/Microsoft Visual Studio/18/Community/VC/Tools/MSVC/14.51.36231"); KIT = Path("C:/Program Files (x86)/Windows Kits/10"); KV = "10.0.26100.0"
STUBS = ["Subsystems/WorldSubsystem.h", "Engine/World.h", "Engine/Engine.h", "Async/ParallelFor.h", "Algo/Reverse.h", "Tasks/Task.h", "HAL/IConsoleManager.h", "HAL/FileManager.h", "Misc/FileHelper.h", "Misc/Parse.h", "Misc/Paths.h", "Commandlets/Commandlet.h",
         "Kismet/BlueprintFunctionLibrary.h", "GameFramework/Actor.h", "GameFramework/PlayerController.h", "JsonObjectConverter.h", "Components/SkeletalMeshComponent.h", "DinoTypes.generated.h", "DinoStimulus.generated.h", "DinoSceneParams.generated.h", "Dinosaur.generated.h", "DinoAIParams.generated.h", "DinoEcosystem.generated.h", "DinoAISim.generated.h"]

def gen(src):
    """Field readers for the json files, from the UPROPERTY lines."""
    t = (src / "AI/DinoAIParams.h").read_text(encoding="utf-8"); out = ['#include "AI/DinoAIParams.h"']; order = []
    for m in re.finditer(r"struct (F\w+)\s*\{(.*?)\n\};", t, re.S):
        names = re.findall(r"UPROPERTY\(\)\s+[\w<>, ]+?\s+(\w+)\s*(?:=|;)", m.group(2)); order.append((m.group(1), names))
    for s, names in order:
        out.append(f"inline void ShimRead(const FJsonValue& V, {s}& O);")
    for s, names in order:
        out.append(f"template<> inline void ShimField<{s}>({s}& O, const FString& K, const FJsonValue& V) {{ " + " ".join(f'if (K == "{n}") {{ ShimRead(V, O.{n}); return; }}' for n in names) + f' if (!K.StartsWith("_")) std::printf("Error: unknown name %s in {s}\\n", *K); }}')
        out.append(f"inline void ShimRead(const FJsonValue& V, {s}& O) {{ ShimStruct(V, O); }}")
    return "\n".join(out) + "\n"

def build(sb):
    src = ROOT / "Work/sb" / sb / "Source/DinoHunter" if sb else ROOT / "Source/DinoHunter"; obj = W / "obj"; obj.mkdir(parents=True, exist_ok=True); inc = W / "inc"; inc.mkdir(exist_ok=True)
    for s in STUBS: (inc / s).parent.mkdir(parents=True, exist_ok=True); (inc / s).write_text('#pragma once\n#include "CoreMinimal.h"\n')
    # Only the standalone harness must skip the UE animation component.
    # The fallback action description comes from the same header as the game.
    animal=inc/"Dino/Dinosaur.h"; animal.parent.mkdir(exist_ok=True,parents=True)
    label=(src/"Dino/Dinosaur.h").read_text(encoding="utf-8").replace('#if __has_include("Dino/Anim/DinoMotion.h")','#if 0')
    if not animal.exists() or animal.read_text(encoding="utf-8")!=label: animal.write_text(label,encoding="utf-8")
    p = inc / "params_gen.h"; g = gen(src)
    if not p.exists() or p.read_text() != g: p.write_text(g)
    order = ["triceratops", "parasaurolophus", "trex", "deinonychus", "pachycephalosaurus", "ankylosaurus", "gallimimus"]; rows = []   # as EDinoSpecies
    for n in order:
        d = json.loads((ROOT / f"Content/Data/dinos/{n}.json").read_text(encoding="utf-8-sig")); v = [d.get(k, z) for k, z in (("mass_kg", 1000), ("length_m", 5), ("male_size", 1.03), ("female_size", .97), ("size_spread", .05), ("calf_size", .35), ("rare_coat", .03), ("adult_min_kg", 0), ("adult_max_kg", 0), ("adult_min_m", 0), ("adult_max_m", 0))]
        rows.append("{" + ",".join(f"float({x})" for x in v) + ",{" + ",".join(f"float({x})" for x in d.get("age_mix", [.2, .2, .45, .15])) + "}}")
    b = "struct FFastBody { float MassKg, LengthM, MaleSize, FemaleSize, SizeSpread, CalfSize, RareCoat, MinAdultKg, MaxAdultKg, MinAdultM, MaxAdultM, AgeMix[4]; };\nstatic const FFastBody GFastBody[7] = {" + ",".join(rows) + "};\n"; q = inc / "body_gen.h"
    if not q.exists() or q.read_text() != b: q.write_text(b)
    env = dict(os.environ, VSLANG="1033", INCLUDE=";".join(map(str, [VC / "include", KIT / "Include" / KV / "ucrt", KIT / "Include" / KV / "um", KIT / "Include" / KV / "shared"])), LIB=";".join(map(str, [VC / "lib/x64", KIT / "Lib" / KV / "ucrt/x64", KIT / "Lib" / KV / "um/x64"])))
    files = [src / "AI" / f"{n}.cpp" for n in ("DinoAIParams", "DinoAIMap", "DinoNav", "DinoAIBody", "DinoMind", "DinoMindSenses", "DinoMindMove", "DinoMindEveryday", "DinoMindDanger", "DinoMindHunt", "DinoEcosystem", "DinoAISim")] + [src / "Core/DinoCore.cpp", SH / "fast_main.cpp"]
    exe = W / "fast.exe"; t0 = time.time()
    # only what changed; a changed header rebuilds everything
    heads = [q for d in (SH, src / "AI", src / "Core", src / "Dino") for q in d.rglob("*.h")] + [p, q]; newest = max(q.stat().st_mtime for q in heads)
    todo = [f for f in files if not (obj / f"{f.stem}.obj").exists() or (obj / f"{f.stem}.obj").stat().st_mtime < max(newest, f.stat().st_mtime)]
    cl = [str(VC / "bin/Hostx64/x64/cl.exe"), "/nologo", "/utf-8", "/std:c++20", "/O2", "/fp:fast", "/EHsc", "/MP2", "/Zi", "/FS", f"/Fd{obj}/fast.pdb", "/W4", "/D_CRT_SECURE_NO_WARNINGS", "/wd4100", "/wd4127", "/wd4505", "/wd4324", "/wd4244", "/wd4305", "/wd4458", "/we4456", "/we4457", "/we4459", "/we4715", "/I", str(SH / "shim"), "/I", str(inc), "/I", str(src), "/FI", str(SH / "force.h")]
    if True:  # two compilers of ~0.3 GB: below the 1 GB limit of the slot rule
        r = subprocess.run(cl + ["/c", *map(str, todo), f"/Fo{obj}/"], env=env, capture_output=True) if todo else None; out = r.stdout + r.stderr if r else b""; rc = r.returncode if r else 0
        if rc == 0: r = subprocess.run([str(VC / "bin/Hostx64/x64/link.exe"), "/nologo", "/DEBUG", "/OPT:REF", "/STACK:8000000", f"/OUT:{exe}", *[str(obj / f"{f.stem}.obj") for f in files]], env=env, capture_output=True); out += r.stdout + r.stderr; rc = r.returncode
    L = [l for l in out.decode("utf-8", "replace").splitlines() if re.search(r"error|warning", l)]; print("\n".join(l[-300:] for l in L[:14]).encode("ascii", "replace").decode()); print(f"build exit {rc}, {len(todo)} files, {time.time()-t0:.0f} s"); return rc

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("cmd", choices=["build", "run"]); ap.add_argument("--sb", default=""); ap.add_argument("--out", default="Work/ai/hunt"); ap.add_argument("--jobs", type=int, default=2); argv = sys.argv[1:]; k = argv.index("--") if "--" in argv else len(argv); a = ap.parse_args(argv[:k]); a.rest = argv[k + 1:]
    if a.cmd == "build": sys.exit(build(a.sb))
    rest = [x for x in a.rest if x != "--"]; out = (ROOT / a.out).resolve(); out.mkdir(parents=True, exist_ok=True); t0 = time.time()
    sp = next((x.split("=", 1)[1].split("+") for x in rest if x.lower().startswith("-species=")), ["Triceratops", "Parasaurolophus", "TRex", "Deinonychus", "Pachycephalosaurus", "Ankylosaurus", "Gallimimus"]); hunt = not any(x.lower() == "-mode=day" for x in rest); rest = [x for x in rest if not x.lower().startswith("-species=")]
    todo = [[f"-Species={s}"] for s in sp] if hunt else [[]]; run = []; bad = 0
    while todo or run:
        while todo and len(run) < a.jobs: x = todo.pop(0); run.append((x, subprocess.Popen([str(W / "fast.exe"), str(ROOT).replace("\\", "/"), *rest, *x, f'-Out={out.as_posix()}'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")))
        x, p = run.pop(0); o, _ = p.communicate(); print("\n".join(l for l in o.splitlines() if not l.startswith(("Log:", "Display: AI")))[-5000:]); bad |= p.returncode != 0
        if p.returncode: print(x, "exit", p.returncode)
    print(f"{time.time()-t0:.0f} s, files in {out}"); sys.exit(bad)
