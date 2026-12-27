"""Verify the shipped game against the project's import lists and UnrealPak logs.

python Tools/asset_audit.py --save       # after packaging
python Tools/asset_audit.py --verify     # also compare with the saved checksums
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT/"DinoHunter/Content"
BIN = ROOT/"Build/Windows"
DEST = BIN/"DinoHunter/Content"
WORK = ROOT/"_scratch/uat"
EVIDENCE = ROOT/"Docs/tests/release.json"
PFX = "DinoHunter-Windows"
SPECIES = ("Triceratops", "Parasaurolophus", "TRex", "Deinonychus",
           "Pachycephalosaurus", "Ankylosaurus", "Gallimimus")
CALLS = "alarm attack breath chew contact death drink pain sniff threat young".split()


def need(test, message):
    if not test:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def expect():
    """Imported assets, implicit skeletal companions and the ground arrays."""
    runtime = {}
    linked = {"World/TA_Ground"+ch for ch in ("Color","Height","Normal")}
    models, shared = [], set()
    for f in sorted((ROOT/"Assets").rglob("import*.json")):
        if "build" in f.relative_to(ROOT).parts or "dev" in f.relative_to(ROOT).parts:
            continue
        for record in read(f)["assets"]:
            path = record["path"]
            if path.startswith("/Game/Dev/"):
                continue
            need(path.startswith("/Game/"), f"unexpected package {path}")
            name = path.removeprefix("/Game/")
            if name in runtime:
                need(runtime[name] == record["type"], f"conflicting declarations {name}")
                shared.add(name)
            kind = runtime[name] = record["type"]
            if kind == "skeletal":
                linked.update(name+suffix for suffix in ("_Skeleton","_Hit","_Phys"))
                if name.startswith("Dinos/"):
                    models.append(Path(name).name.removeprefix("SK_"))
            elif kind in ("tree", "treepart"):
                linked.add(record.get("skeleton",path+"_Skeleton").removeprefix("/Game/"))
    return runtime, linked, sorted(models), sorted(shared)


def archives():
    sizes = read(ROOT/"Build/package_report.json")["archives"]
    inventory = {p.name:p.stat().st_size for p in (DEST/"Paks").glob("*.pak")}
    need(inventory and inventory==sizes, "staged pak names or lengths differ from package report")
    paths, evidence = set(), {}
    for name in sorted(inventory):
        tag = name.removeprefix(PFX).removesuffix(".pak")
        response = WORK/("paklist"+tag+".txt")
        log = WORK/"log"/("test"+tag+".log")
        result = log.read_text(encoding="utf-8-sig",errors="replace")
        match = re.findall(re.escape(name)+r'" healthy, (\d+) files checked\.', result)
        lines = response.read_text(encoding="utf-8-sig").splitlines()
        need(match==[str(len(lines))], f"UnrealPak -Verify does not attest {len(lines)} entries in {name}")
        for line in lines:
            m = re.match(r'^"[^"]+"\s+"\.\./\.\./\.\./([^"]+)"',line)
            need(m, f"invalid UnrealPak mount entry in {name}")
            leaf = m.group(1)
            need(leaf not in paths, f"duplicate cooked mount {leaf}")
            paths.add(leaf)
        file = DEST/"Paks"/name
        need(file.stat().st_mtime < log.stat().st_mtime+2., f"pak newer than verification {name}")
        evidence[name] = dict(files=len(lines), bytes=inventory[name], sha256=digest(file))
    prefix = "DinoHunter/Content/"
    need("DinoHunter/AssetRegistry.bin" in paths, "asset registry missing")
    need(prefix+"Maps/Reserve.umap" in paths, "reserve map missing")
    assets = {s[len(prefix):-7] for s in paths if s.startswith(prefix) and s.endswith(".uasset")}
    need(not any(a.startswith("Dev/") for a in assets), "development content included")
    return assets, evidence


def loose():
    retained = {}
    for root in ("WorldData","RifleData","DinoData"):
        def files(base):
            return {f.relative_to(base).as_posix() for f in (base/root).rglob("*") if f.is_file()}
        wanted, present = files(SRC), files(DEST)
        need(wanted and wanted == present, f"loose file mismatch {root} {sorted(wanted^present)[:10]}")
        for path in sorted(present):
            value = digest(DEST/path)
            need(value==digest(SRC/path), f"stale loose data {path}")
            retained[path] = value
    return retained


def audio(names):
    bank = read(DEST/"DinoData/audio_bank.json")["sounds"]
    expected = {"Audio/"+key+f"_{i+1:02d}" for key,v in bank.items() for i in range(len(v["sec"]))}
    audio = {name for name in names if name.startswith("Audio/")}
    need(expected == audio, f"missing or extra sound files {sorted(expected^audio)[:12]}")
    for sp in SPECIES:
        for call in CALLS:
            key = "call_"+sp.lower()+"_"+call
            need(bank[key]["sec"] and min(bank[key]["sec"])>0, f"missing {key}")
    return dict(sound_keys=len(bank), samples=len(audio), voice_species=len(SPECIES), calls=CALLS)


def world(names):
    base = DEST/"WorldData"
    terrain, grove, far = (read(base/(n+".json")) for n in ("world","grove","far"))
    places = sorted(terrain["places"])
    need(places==sorted("Lake River OldForest AspenSlope Meadow Camp".split()),"missing named location")
    for f in ("grove","far"):
        for key in re.findall(r'"/Game/([^".]+)', (base/(f+".json")).read_text(encoding="utf-8-sig")):
            need(key in names, f"unresolved world object {key}")
    h,m = terrain["height_res"], terrain["mask_res"]
    need(h==2*m-1 and h>1, "invalid world dimensions")
    sizes = {"height.r16":h*h*2,"water.r16":m*m*2,"flow.rg8s":m*m*2}
    for key in ["canopy","surface","trail","under"]+["habitat_"+n for n in places]:
        sizes[key+".r8"] = m*m
    for name,length in sizes.items():
        need((base/name).stat().st_size==length, f"wrong map length {name}")
    counts = {}
    for key,n in (("grove",7),("trunks",7),("far_forest",4)):
        rows,rest = divmod((base/(key+".f32")).stat().st_size,n*4)
        need(rest==0 and rows>0, f"invalid scatter records {key}")
        counts[key] = rows
    with (base/"rock_surfaces.drb").open("rb") as f:
        need(f.read(4)==b"DRK1", "invalid rock collision data")
        rocks = int.from_bytes(f.read(4),"little")
        need(rocks==sum(g["kind"]==3 for g in grove["grove"]),"rock shape count mismatch")
    return dict(height=h, mask=m, places=places, rocks=rocks, understory=len(grove["plants"]),
                mountain_tiles=len(far["tiles"]), **counts)


def rifle(names):
    parts = read(DEST/"RifleData/assembly.json")["parts"]
    for part in parts.values():
        mesh = part["mesh"].removeprefix("/Game/").split(".")[0]
        need(mesh in names, f"unresolved rifle mesh {mesh}")
    meta = read(DEST/"RifleData/anims.json")
    frames = 0
    for clip in sorted(meta["clips"].values(),key=lambda c:c["first"]):
        need(clip["first"]==frames and clip["frames"]>0, "discontinuous rifle clip range")
        frames += clip["frames"]
    size = (DEST/"RifleData"/meta["bin"]).stat().st_size
    need(frames*meta["stride"]*4 == size, "animation data length mismatch")
    return dict(parts=len(parts), clips=len(meta["clips"]), frames=frames, fps=meta["fps"])


def audit(final):
    declared, added, models, shared = expect()
    names, paks = archives()
    wanted = set(declared)|added
    missing = wanted-names
    need(not missing, f"objects missing from packaged game {sorted(missing)[:20]}")
    absent = [name for name in sorted(wanted) if not (SRC/(name+".uasset")).is_file()]
    need(not absent, f"objects missing from project {absent[:20]}")
    need(not names-wanted, f"untracked game objects {sorted(names-wanted)[:12]}")
    first_archive = min((DEST/"Paks"/n).stat().st_mtime for n in paks)
    sources = [SRC/(name+".uasset") for name in sorted(wanted)]+[SRC/"Maps/Reserve.umap"]
    stale = [p.name for p in sources if p.stat().st_mtime > first_archive+2.]
    need(not stale, f"asset(s) newer than cook {stale[:10]}")
    data = loose()
    for key in models:
        profile = read(DEST/"DinoData"/(key+".json"))
        need(profile["mass"]>0 and profile["organs"] and profile["gaits"] and profile["body_radius"]>0, f"incomplete {key}")
        need({"Heart","Brain","Lungs","Spine","Gut"} <= {x["zone"] for x in profile["organs"]},
             f"missing vital zone in {key}")
    missing_species = sorted(set(SPECIES)-set(models))
    if final:
        need(not missing_species, f"missing adult models {missing_species}")
    exe = {s:digest(BIN/s) for s in ("DinoHunter.exe","DinoHunter/Binaries/Win64/DinoHunter.exe")}
    return dict(executables=exe, paks=paks, total_pak_entries=sum(v["files"] for v in paks.values()),
                reserve_map=True, imported=dict(sorted(Counter(declared.values()).items())),
                shared=shared, implicit_objects=len(added), packaged_assets=len(names),
                models=models, missing_species=missing_species, audio=audio(names),
                rifle=rifle(names), world=world(names), data=data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--save",action="store_true")
    mode.add_argument("--verify",action="store_true")
    parser.add_argument("--require-all",action="store_true")
    args = parser.parse_args()
    evidence = audit(args.require_all)
    if args.save:
        EVIDENCE.parent.mkdir(exist_ok=True,parents=True)
        EVIDENCE.write_text(json.dumps(evidence,indent=2,ensure_ascii=False)+"\n", encoding="utf-8")
    if args.verify:
        old = read(EVIDENCE)
        changed = sorted(k for k in set(evidence)|set(old) if old.get(k)!=evidence.get(k))
        need(not changed, f"release evidence changed {changed}")
    print(f"{len(evidence['paks'])} archives with {evidence['total_pak_entries']} verified entries, "
          f"{evidence['packaged_assets']} game assets and {len(evidence['data'])} matching loose files")
    print("Skeletal profiles", ", ".join(evidence["models"]))
    print("Samples", evidence["audio"]["samples"], "rifle", evidence["rifle"])
    if evidence["missing_species"]:
        print("Missing species",", ".join(evidence["missing_species"]))


if __name__=="__main__":
    try:
        main()
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(f"asset audit failed: {exc}")
