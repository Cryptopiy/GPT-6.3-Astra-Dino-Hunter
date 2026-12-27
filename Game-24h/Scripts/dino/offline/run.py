"""Wound model without the engine (same C++ files), for tuning in seconds:
    python Scripts/dino/offline/run.py [table|fuzz|armour] [--sb bod] [species ...]     table is also written to Work/body/shot_table.md"""
import json, struct, subprocess, sys, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]; HERE = Path(__file__).parent; W = ROOT / "Work/body/offline"; W.mkdir(parents=True, exist_ok=True)
SP = ["triceratops", "parasaurolophus", "trex", "deinonychus", "pachycephalosaurus", "ankylosaurus", "gallimimus"]
ORG = dict(None_=0, Skin=1, Muscle=2, Bone=3, Armour=4, Brain=5, Spine=6, Heart=7, Lung=8, Liver=9, Gut=10, Artery=11, Leg=12)


def feed(sp):
    D = ROOT / "Content/Data/dinos"; f = open(D / f"{sp}_hit.bin", "rb"); assert f.read(8) == b"DHIT0001"; nb, nv, nt, _ = struct.unpack("<iiii", f.read(16)); L = []; names = []
    for _ in range(nb): p, n = struct.unpack("<ii", f.read(8)); nm = f.read(n).decode(); names.append(nm); x = struct.unpack("<fff", f.read(12)); L.append(f"bone {nm} {p} {x[0]} {x[1]} {x[2]}")
    raw = W / f"{sp}.raw"; raw.write_bytes(f.read()); S = json.load(open(D / f"{sp}.json")); O = json.load(open(D / f"{sp}_organs.json")); v = lambda p: f"{p[0]*100} {-p[1]*100} {p[2]*100}"
    L.insert(0, f"species {sp} {SP.index(sp)} {S['mass_kg']} {S['length_m']} {S['hip_m']} {S['top_speed']*100} {S['flee_seconds']} {S['hide_cm']} {S['hide_sigma']} {int(S['quadruped'])}")
    for k, p in O["markers"].items(): L.append(f"marker {k} {v(p)}")
    for o in O["organs"]:
        h = f"organ {o['name']} {ORG[o['organ']]} {names.index(o['bone'])} {o['shape']} "
        if o["shape"] == "capsule": L.append(h + f"{v(o['a'])} {v(o['b'])} {o['r']*100}")
        else: r = o.get("rot", [1, 0, 0, 0]); L.append(h + v(o["center"]) + " " + " ".join(str(a * 100) for a in o["axes"]) + f" {-r[1]} {r[2]} {-r[3]} {r[0]} " + " ".join(str(o.get(k, 0) * m) for k, m in (("thickness", 100), ("pitch", 100), ("width", 100), ("slant", 1))))
    bones = lambda x: [i for i, n in enumerate(names) if any(n.startswith(q[:-1]) if q.endswith("*") else n == q for q in x)]
    for x in S["fills"]: b = bones(x["bones"]); L.append(f"fill {ORG[x['organ']]} {x['density']} {x['sigma']} {len(b)} " + " ".join(map(str, b)))
    for x in S["armour"]: b = bones(x["bones"]); L.append(f"armour {x['min_normal_z']} {x.get('min_z', -1e4)*100} {x['thickness_cm']} {x['sigma']} {x['coverage']} {x['deflect_deg']} {x['cell_cm']} {len(b)} " + " ".join(map(str, b)))
    p = S["weapons"][0]["points"][0]; L.append("weapon0 " + v(p["at"] if isinstance(p, dict) else O["markers"].get(p, [0, 0, 0]))); L.append(f"skin {raw.relative_to(ROOT).as_posix()} {nv} {nt}")   # no blanks in the path
    t = W / f"{sp}.txt"; t.write_text("\n".join(L)); return t


def build(src):
    VC = Path("C:/Program Files/Microsoft Visual Studio/18/Community/VC/Tools/MSVC/14.51.36231"); KIT = Path("C:/Program Files (x86)/Windows Kits/10"); KV = "10.0.26100.0"
    env = dict(os.environ, INCLUDE=";".join(map(str, [VC / "include"] + [KIT / "Include" / KV / x for x in ("ucrt", "um", "shared")])), LIB=";".join(map(str, [VC / "lib/x64"] + [KIT / "Lib" / KV / x / "x64" for x in ("ucrt", "um")])))
    exe = W / "table.exe"; files = [HERE / "table.cpp"] + [src / f"Dino/{n}.cpp" for n in ("DinoBodyGeom", "DinoBallistics", "DinoPhysiology")]
    dep = files + list((src / "Dino").glob("Dino*.h")) + list((HERE / "shim").rglob("*.h"))
    if exe.exists() and exe.stat().st_mtime > max(x.stat().st_mtime for x in dep): return exe
    r = subprocess.run([str(VC / "bin/Hostx64/x64/cl.exe"), "/nologo", "/std:c++20", "/O2", "/EHsc", "/W3", "/wd4244", "/wd4267", "/wd4305", "/wd4996", "/I", str(HERE / "shim"), "/I", str(src), *map(str, files), f"/Fo{W}/", f"/Fe{exe}"], capture_output=True, text=True, errors="replace", env=env)
    if r.returncode: print("\n".join(l[-300:] for l in r.stdout.splitlines() if "error" in l)[:5000]); sys.exit(1)
    return exe


if __name__ == "__main__":
    a = sys.argv[1:]; sb = None
    if "--sb" in a: i = a.index("--sb"); sb = a[i + 1]; del a[i:i + 2]
    mode = a.pop(0) if a and a[0] in ("table", "fuzz", "armour") else "table"; src = (ROOT / "Work/sb" / sb if sb else ROOT) / "Source/DinoHunter"; exe = build(src)
    r = subprocess.run([str(exe), mode] + [str(feed(s)) for s in a or SP], capture_output=True, text=True, errors="replace", cwd=ROOT); print(r.stdout, r.stderr, "exit", r.returncode)
    if mode == "table" and not a: (ROOT / "Work/body/shot_table.md").write_text(r.stdout)
    if a or mode != "table":
        (W / (mode+"_"+"_".join(a or ["all"])+".txt")).write_text(r.stdout,encoding="utf-8")
    sys.exit(r.returncode)
