"""Pixel-aligned enlargement of parts of the reference sheets by Astra ("super resolution").

A crop of a sheet is enlarged and sent back to Astra with the order to repaint exactly the same crop with real scale detail. The result
stays aligned within a few pixels and is registered afterwards by optical flow (project.py). Boxes come from the species file:
    HIRES = {"flank": ("side.png", (x0, y0, x1, y1), "what is visible")}
    python Assets/dinokit/hires.py triceratops        # writes the crops and References/jobs/hr_<species>.json, then run Tools/astra_q.py on it
"""
import importlib
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PROMPT = (
    "Image restoration and enlargement task, 16:9 horizontal, 2048 x 1152. The first attached picture is a blurry enlarged crop of {what}, "
    "photographed in flat shadowless light with a long telephoto lens. Reproduce exactly this same crop, with the same framing, the same position, "
    "size and shape of every scale, wrinkle, fold, dark crease, color patch and outline, pixel aligned with the input, but as a razor sharp "
    "100 megapixel photograph: every irregular polygonal scale gets crisp edges, thin dark grooves, a slightly domed matt surface with fine "
    "secondary cracks, pores and tiny granular scales between the big ones{extra}. Keep the same colors and the same brightness as the input. "
    "The second picture only shows how sharp the skin of the same animal looks close up; do not copy its content. Even diffuse light, no "
    "highlights, no cast shadows. Do not change the composition, do not zoom, do not move or add anything, no text, no borders. Where the input "
    "shows the plain grey background keep it plain grey.")


def box169(b):
    """Grow a box to 16:9 around its centre."""
    x0, y0, x1, y1 = b
    w, h = x1 - x0, y1 - y0
    if w * 9 < h * 16:
        g = h * 16 / 9 - w
        x0, x1 = x0 - g / 2, x1 + g / 2
    else:
        g = w * 9 / 16 - h
        y0, y1 = y0 - g / 2, y1 + g / 2
    return [int(round(v)) for v in (x0, y0, x1, y1)]


def boxes(species):
    sp = importlib.import_module(f"dinos.{species}.refs")
    return {k: (v[0], box169(v[1])) + tuple(v[2:]) for k, v in sp.HIRES.items()}, sp


def main(species):
    bx, sp = boxes(species)
    ref = ROOT / "References" / "dinos" / species
    cr = ROOT / "Assets" / "build" / "dinos" / species / "crops"
    cr.mkdir(parents=True, exist_ok=True)
    jobs = []
    for k, (sheet, b, what, *extra) in bx.items():
        im = Image.open(ref / sheet).convert("RGB")
        # outside of the sheet: background colour
        bg = Image.new("RGB", (b[2] - b[0], b[3] - b[1]), im.getpixel((5, 5)))
        bg.paste(im, (-b[0], -b[1]))
        bg.resize((2048, 1152), Image.LANCZOS).save(cr / f"{k}.png")
        jobs.append({"out": f"References/dinos/{species}/hr/{k}.png",
                     "refs": [str((cr / f"{k}.png").relative_to(ROOT)).replace("\\", "/"), f"References/dinos/{species}/{sp.SHARP}"],
                     "prompt": getattr(sp, "ENLARGEMENT", PROMPT).format(what=what, extra="".join(extra)), "after": []})
    p = ROOT / "References" / "jobs" / f"hr_{species}.json"
    p.write_text(json.dumps(jobs, indent=1), encoding="utf-8")
    print(p, len(jobs))


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "Assets"))
    main(sys.argv[1])
