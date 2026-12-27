"""Dinosaur pictures -> data. One command per species, everything resumable (existing pictures are kept).

    python Scripts/dinokit/views.py triceratops --stage raw            orthographic views (Astra)
    python Scripts/dinokit/views.py triceratops --stage details        close-ups (Astra)
    python Scripts/dinokit/views.py triceratops --stage all
    ... --only front,top      limit to some views        --force   make the Astra pictures again (old ones are kept as _vN)

Species text: Scripts/dinokit/views_species/<species>.json. Formats and lessons: Docs/DINO_VIEWS.md
"""
import argparse, json, subprocess, sys, time
import cv2
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parents[2]


def load(species):
    cfg = json.loads((ROOT / f"Scripts/dinokit/views_species/{species}.json").read_text(encoding="utf-8"))
    cfg["ref_dir"] = f"References/dinos/{species}"
    cfg["out_dir"] = f"Source_Assets/dinos/{species}/views"
    cfg["work"] = f"Work/dino_views/{species}"
    for d in ("ref_dir", "out_dir", "work"):
        (ROOT / cfg[d]).mkdir(parents=True, exist_ok=True)
    return cfg


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("species"); ap.add_argument("--stage", default="all"); ap.add_argument("--only", default="")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--nowait", action="store_true", help="order the pictures and go on; run the stage again later to use them")
    a = ap.parse_args()
    import views_astra, views_frames, views_tiles, views_maps, views_parts, views_detail
    views_astra.NOWAIT = a.nowait
    cfg = load(a.species); only = [x for x in a.only.split(",") if x]
    stages = {"raw": views_astra.raw, "sheets": views_astra.sheets, "edits": views_astra.edits, "base": views_frames.base, "measure": views_frames.measure, "tiles": views_tiles.tiles, "backfill": views_tiles.backfill, "whole": views_maps.whole, "ids": views_parts.ids, "normals": views_maps.tile_normals, "maps": views_maps.maps, "albedo": views_maps.albedo_only, "detail": views_detail.detail, "details": views_astra.details}
    order = list(stages)
    for s in (order if a.stage == "all" else a.stage.split(",")):
        print(f"== {s}", flush=True)
        for t in range(12):
            try: stages[s](cfg, only, a.force); break
            except (MemoryError, SystemError, cv2.error): print("no memory on this shared PC, waiting 30 s", flush=True); time.sleep(30)


if __name__ == "__main__":
    main()
