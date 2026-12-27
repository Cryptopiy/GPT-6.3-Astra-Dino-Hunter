"""Prompts and Astra jobs for views.py."""
import json, re, subprocess, sys
from pathlib import Path
from PIL import Image
ROOT = Path(__file__).resolve().parents[2]

NOWAIT = False      # --nowait: only order the pictures
CANVAS = {"wide": "One wide 16:9 landscape image.", "square": "One square 1:1 image."}
DIRS = {"front": "exactly from the FRONT (camera on the body axis, looking straight at the snout)",
        "back": "exactly from BEHIND (camera on the body axis, looking straight at the tail and the hips)",
        "top": "exactly from ABOVE (plan view, camera looking straight down)",
        "bottom": "exactly from BELOW (plan view, camera looking straight up)"}
COMMON = ("Scientific reference plate for a 3D scan. {canvas} The SAME individual animal as in the attached picture(s): {animal}. "
          "Colours: {colours}. Do not redesign it: same horn length and curvature, same frill shape and number of rim scutes, same proportions, same scale pattern, same colours. ")
ORTHO = ("The whole animal seen {dir}, strict orthographic projection like a technical drawing, infinitely distant camera, no perspective at all, no tilt, no three-quarter turn. "
         "Neutral standing pose, left and right legs side by side, weight even, head and tail straight on the body axis, mouth closed. {extra} ")
STYLE = ("Photorealistic natural skin like a wildlife photograph in a museum light tent: perfectly even shadowless diffuse light from all sides, no cast shadow on the ground, no rim light, no gloss. "
         "Plain uniform mid grey background (#808080), no ground, no horizon, no text, no lines, no labels, no other objects. The whole animal is inside the frame with about 4 percent margin at the nearest edge, nothing cut off, sharp everywhere.")
ALIGNED = ("Pixel aligned edit of the attached picture. Keep the same frame, same size, same position and the same drawing of everything that is not mentioned: outlines, scales, wrinkles and colours must overlay the original exactly, no shift, no zoom, no restyling. {extra} "
           "Plain uniform mid grey background, no shadow, no text.")
DETAIL_STYLE = ("Photorealistic, true natural skin like a macro wildlife photograph, sharp everywhere, very rich fine real detail. Perfectly even shadowless diffuse light, no cast shadows, no gloss, no depth of field blur. "
                "Plain uniform mid grey background where the animal ends. No text, no lines, no other objects.")


def ref_path(cfg, name):
    return cfg["side_ref"] if name == "side" else f"{cfg['ref_dir']}/{name}.png"


def crop_ref(cfg, name, box, src="side", px=1254):
    """Enlarged piece of the side view as an extra reference."""
    out = f"{cfg['ref_dir']}/crops/{name}.png"
    p = ROOT / out; p.parent.mkdir(parents=True, exist_ok=True)
    im = Image.open(ROOT / ref_path(cfg, src)).convert("RGB").crop(box)
    s = px / max(im.size)
    im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS).save(p)
    return out


ORDER = [r"/sheet_|/(front|back|top|side_nearlegs)\w*\.png", r"whole/", r"tiles/side/c_", r"tiles/(front|head_side)/c_", r"tiles/side/n_", r"tiles/(top|back|head_front)/c_", r"tiles/(front|head_side)/n_", r"detail/", r"/(eye|mouth)\.", r"tiles/", r"."]


def run(jobs, tag):
    """Order the pictures at the project's broker (Tools/ref.py), the important ones of this animal first."""
    todo = [j | {"prio": round(next(i for i, p in enumerate(ORDER) if re.search(p, j["out"])) * .05, 2)} for j in jobs if j.get("force") or not (ROOT / j["out"]).exists()]
    if not todo: print("all pictures exist"); return
    f = ROOT / "Work" / "jobs" / f"{tag[:80]}.json"; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(todo, indent=1), encoding="utf-8")
    if NOWAIT:
        sys.path.insert(0, str(ROOT / "Tools")); import ref
        ref.ensure_broker(); [ref.order(j) for j in todo]; print(f"ordered {len(todo)}, not waiting"); return
    if subprocess.run([sys.executable, str(ROOT / "Tools/ref.py"), "--jobs", str(f)], cwd=ROOT).returncode: print("SOME PICTURES FAILED (run the stage again)", flush=True)


def raw(cfg, only, force):
    jobs = []
    for n, v in cfg["views"].items():
        if only and n not in only: continue
        if v.get("aligned"):
            t = ALIGNED.format(extra=v["extra"])
        else:
            t = (COMMON.format(canvas=CANVAS[v["canvas"]], animal=cfg["animal"], colours=cfg["colours"])
                 + ORTHO.format(dir=DIRS[n], extra=v["extra"]) + STYLE)
        jobs.append({"out": ref_path(cfg, n), "refs": [ref_path(cfg, r) for r in v["refs"]], "prompt": t, "force": force})
    run(jobs, f"{cfg['species']}_raw_{'_'.join(only) or 'all'}")


def details(cfg, only, force):
    jobs = []
    for n, v in cfg["details"].items():
        if only and n not in only: continue
        refs = [ref_path(cfg, r) for r in v["refs"]]
        t = COMMON.format(canvas=CANVAS[v["canvas"]], animal=cfg["animal"], colours=cfg["colours"])
        if "crop" in v:
            refs = [crop_ref(cfg, n, v["crop"])] + refs
            t += "The FIRST attached picture is an enlarged piece of the animal: show exactly this part, with the same shapes at the same places, but with real fine detail. "
        jobs.append({"out": ref_path(cfg, n), "refs": refs, "prompt": t + v["text"] + " " + DETAIL_STYLE, "force": force})
    run(jobs, f"{cfg['species']}_det_{'_'.join(only) or 'all'}")


# ---------------------------------------------------------------- turnaround sheets
# Left: part of the finished side view. Right: empty. Astra fills in the other view at the same scale and ground line,
# so all heights agree with the side view (far better than asking for a separate picture).
SHEET = ("Complete this orthographic turnaround sheet. The attached FIRST picture is a wide 16:9 sheet; its left part shows a piece of the left side view of the animal, its right part is empty grey. "
         "Return the same sheet, same size, with the left part unchanged, and in the empty right area draw the SAME individual animal {dir}, centred on x = {cx}, strict orthographic projection (no perspective: near and far parts have exactly the same scale), "
         "at exactly the same scale and standing on the same ground line as the side view. Like in an engineering drawing every feature must be at the same height in both views. In pixels of this {W} x {H} sheet: {heights}. "
         "Total width of the drawn animal {width} px. ALL FOUR feet stand on the same ground line y = {ground}. {extra} The second picture shows the design of this view, use its scales and colours but correct its heights and proportions to the sheet. ")


def sheets(cfg, only, force):
    import numpy as np
    jobs = []
    for n, v in cfg.get("sheets", {}).items():
        if only and n not in only: continue
        W, H, k = 1672, 941, v["scale"]
        g = cfg["ground_px"]; ground = H - 36
        im = Image.open(ROOT / ref_path(cfg, "side_nearlegs")).convert("RGB")
        x0, x1 = v["crop_x"]
        c = im.crop((x0, 0, x1, im.height)); c = c.resize((round(c.width * k), round(c.height * k)), Image.LANCZOS)
        bg = tuple(int(q) for q in np.median(np.asarray(im)[:60].reshape(-1, 3), 0))
        s = Image.new("RGB", (W, H), bg); s.paste(c, (20, round(ground - g * k)))
        out = f"{cfg['ref_dir']}/crops/sheet_{n}.png"; (ROOT / out).parent.mkdir(exist_ok=True, parents=True); s.save(ROOT / out)
        hs = ", ".join(f"{name} y = {round(ground + (y - g) * k)}" for name, y in v["heights"].items()) + f", ground y = {ground}"
        t = SHEET.format(dir=DIRS[n], cx=v["cx"], W=W, H=H, heights=hs, width=round(v["width_m"] * cfg["px_per_m"] * k), ground=ground, extra=cfg["views"][n]["extra"])
        t += "The animal: " + cfg["animal"] + ". " + STYLE.replace("The whole animal is inside the frame with about 4 percent margin at the nearest edge, nothing cut off, sharp everywhere.", "Sharp everywhere.")
        jobs.append({"out": f"{cfg['ref_dir']}/sheet_{n}.png", "refs": [out, f"{cfg['ref_dir']}/{n}.png"], "prompt": t, "force": force})
    run(jobs, f"{cfg['species']}_sheet_{'_'.join(only) or 'all'}")


def edits(cfg, only, force):
    """Aligned local corrections of a picture (json "edits": src, out, extra)."""
    jobs = [{"out": f"{cfg['ref_dir']}/{e['out']}.png", "refs": [ref_path(cfg, e["src"])], "prompt": ALIGNED.format(extra=e["extra"]), "force": force}
            for n, e in cfg.get("edits", {}).items() if not only or n in only]
    run(jobs, f"{cfg['species']}_edit_{'_'.join(only) or 'all'}")
