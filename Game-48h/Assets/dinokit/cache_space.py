"""Drop only rebuildable render caches of a successfully imported species.
Without --release just print the inventory. No trees are removed.
Run 'maps bake' (or bakehalf) to reconstruct the intermediate arrays.
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import stat

ROOT = Path(__file__).resolve().parents[2]
FILES = ("dt", "h1", "h2", "img", "low", "mask", "pig")
VARIANTS = {"adult": "", "juvenile": "_Juvenile", "oldbull": "_OldBull"}


def inventory(species, after_final=False):
    if not re.fullmatch("[a-zA-Z]+", species):
        raise ValueError(species)
    build = ROOT / "Assets/build/dinos" / species.lower()
    content = ROOT / "DinoHunter/Content/Dinos" / species
    if not build.is_dir() or not content.is_dir():
        raise FileNotFoundError(species)
    engine = ROOT / "DinoHunter/Content/DinoData"
    for variant, tag in VARIANTS.items():
        w = build / "work" / variant
        if not w.is_dir():
            continue
        name = species+tag
        # The source mesh, textures, rig, UV, projected surface and final
        # displacement are retained, independently of the cooked version.
        required = [content/f"SK_{name}.uasset", build/f"{name}.json",
                    engine/f"{name}.json", w/"final.npz"]
        required += [build/f"SK_{name}_{lod}.dmesh" for lod in ("Hit", "LOD0", "LOD1", "LOD2")]
        required += [build/f"T_{name}_{part}_{kind}.png" for part in ("Body","Head","Mouth") for kind in "DMNR"]
        if after_final:
            required += [w/f for f in ("uv.npz","fine.npz","marks.npz","base.npz") if variant=="adult" or (w/"uv.npz").exists()]
            required += [content/f"T_{name}_{part}_{kind}.uasset" for part in ("Body","Head","Mouth") for kind in "DMNR"]
        else:
            required += [w/f"height_{k}.npy" for k in range(3)]
        missing = [p.name for p in required if not p.is_file() or not p.stat().st_size]
        if missing:
            raise RuntimeError(f"No release for unfinished {name}: {missing}")
        for i in range(3):
            yield w/f"bake_{i}.npz"
        if after_final:
            # Everything needed for UV, painting and final assembly stays.
            # Recreate with maps, bake (or bakehalf) and final, in that order.
            for i in range(3):
                yield w/f"height_{i}.npy"
            for label in ("sample","dec_in","dec_out","vert","weights","uv_in","uv_out","charts"):
                yield w/(label+".npz")
            for s in w.glob("warp_*.npz"):
                if re.fullmatch(r"warp_[A-Za-z0-9_]+\.npz",s.name):
                    yield s
    for sheet in (build / "sheets/maps").glob("*"):
        if (sheet / "meta.json").is_file() and re.fullmatch("[a-zA-Z0-9_]+",sheet.name):
            for k in FILES:
                yield sheet / f"{k}.npy"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("species")
    cli.add_argument("--release", action="store_true")
    cli.add_argument("--after-final", action="store_true",help="also release transient projection, meshing, displacement and Blender inputs")
    args = cli.parse_args()
    status = json.loads((ROOT/"ASTRA_STATUS.json").read_text(encoding="utf-8-sig"))
    start = datetime.fromisoformat(status["started"]).timestamp()
    base = ROOT / "Assets/build/dinos" / args.species.lower()
    candidates = []
    for path in inventory(args.species,args.after_final):
        if not path.exists() or path.lstat().st_mtime<start:
            continue
        if path.resolve() != path or not path.is_relative_to(base) or path.stat().st_nlink != 1 or not stat.S_ISREG(path.stat().st_mode):
            raise RuntimeError(f"Unexpected link or reparse point: {path}")
        candidates.append((path,path.stat().st_size))
    if args.release:
        for path, size in candidates:
            info = path.lstat()
            if path.resolve()!=path or info.st_size!=size or info.st_nlink!=1 or info.st_mtime<start or not stat.S_ISREG(info.st_mode):
                raise ValueError(f'Cache changed since inspection: {path}')
            path.unlink()
    print("Released" if args.release else "Possible saving", len(candidates),
          "intermediate arrays,", round(sum(n for _, n in candidates)/2**20), "MiB")

