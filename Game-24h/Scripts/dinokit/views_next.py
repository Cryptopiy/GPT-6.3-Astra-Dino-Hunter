"""First pictures of a new species, before the stages of views.py (base, measure, tiles, ...).

    python Scripts/dinokit/views_next.py trex,gallimimus --stage guide,side --nowait      our own silhouette in true proportions -> the side view (Astra)
    ... --stage nearlegs,sheet,plan,plan2,details,feathers [--only a,b] [--force] [--nowait]

Everything comes from Scripts/dinokit/views_species/<species>.json:
 guide    tubes [[x, z, r], ...] in metres (body frame of DINO_RIG.md), drawn as a mannequin of 1672 x 941 px: the proportions of the animal are decided here
 pictures {name: {stage, refs, crop?, prompt, canvas}}; "{same}" "{light}" "{ortho}" "{aligned}" in a prompt are the shared texts below
 body     {hip_x, res, trunk: [x0, x1] metres right of the hips, height_back, ...}: stage "frames" measures scale and agreement of all views and writes "frames"
 plan     {x: {landmark: px in the side view}, trunk_px, head_px}: the top view is ordered at the same scale and x positions
 sheet    front and back beside the head end of the side view, same scale and ground line (heights are read off the side picture)
"""
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parents[2]
W, H = 1672, 941
LIGHT = ("Photorealistic, real living animal skin and feathers like a wildlife photograph taken in a museum light tent: perfectly even shadowless diffuse light from all sides, no cast shadow, no contact shadow on the ground, no rim light, no gloss, sharp everywhere. "
         "Plain uniform mid grey background (#808080), no ground, no horizon, no text, no lines, no labels, no scale bar, no other objects.")
WHITE = ("Even shadowless flatbed scanner light, no drop shadow, sharp everywhere, plain pure white background (#FFFFFF), no text, no labels, no lines, no other objects.")
SAME = ("The SAME individual animal as in the attached picture: {animal}. Colours: {colours}. Do not redesign it: same proportions, same head, same skin pattern, same colours. ")
ORTHO = "Strict orthographic projection like a technical drawing, infinitely distant camera, no perspective at all, no tilt, no three-quarter turn. "
ALIGNED = ("Pixel aligned edit of the attached picture. Keep the same frame, same size, same position and the same drawing of everything that is not mentioned: outlines, skin and colours must overlay the original exactly, no shift, no zoom, no restyling. ")


def load(sp):
    c = json.loads((ROOT / f"Scripts/dinokit/views_species/{sp}.json").read_text(encoding="utf-8"))
    c["dir"] = f"References/dinos/{sp}"; (ROOT / c["dir"] / "crops").mkdir(parents=True, exist_ok=True); return c


def path(c, r): return r if r.endswith(".png") else f"{c['dir']}/{r}.png"


def tube(d, pts, col, f, k):
    """Smooth tapering tube through [x, z, r] points."""
    p = np.array(pts, float); s = np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]; t = np.linspace(0, s[-1], 260)
    m = np.gradient(p, s, axis=0); i = np.clip(np.searchsorted(s, t, "right") - 1, 0, len(s) - 2); h = (s[i + 1] - s[i])[:, None]; u = (t[:, None] - s[i][:, None]) / h      # cubic Hermite
    q = (2*u**3 - 3*u**2 + 1) * p[i] + (u**3 - 2*u**2 + u) * h * m[i] + (3*u**2 - 2*u**3) * p[i + 1] + (u**3 - u**2) * h * m[i + 1]; q[:, 2] = np.clip(q[:, 2], p[:, 2].min(), None)
    for x, z, r in q:
        a, b = f(x, z); r = r * k; d.ellipse([a - r, b - r, a + r, b + r], fill=col)


def guide(c):
    g = c["guide"]; k = g["px_per_m"] * 2; ox, oy = [v * 2 for v in g["origin"]]
    im = Image.new("RGB", (W * 2, H * 2), (128, 128, 128)); d = ImageDraw.Draw(im); f = lambda x, z: (ox - x * k, oy - z * k)
    for key, col in (("far", (92, 92, 92)), ("body", (188, 184, 176)), ("near", (214, 208, 196))):
        for t in g[key]: tube(d, t, col, f, k)
    for x, z in g.get("joints", []): a, b = f(x, z); d.ellipse([a - 9, b - 9, a + 9, b + 9], fill=(200, 60, 40))
    im.resize((W, H), Image.LANCZOS).save(ROOT / c["dir"] / "crops/guide_side.png")


def text(c, t):
    s = SAME.replace("{animal}", c["animal"]).replace("{colours}", c["colours"])
    pl = c.get("plan")
    if pl: t = t.replace("{xs}", ", ".join(f"{n} x = {x}" for n, x in pl["x"].items())).replace("{tw}", str(pl["trunk_px"])).replace("{hw}", str(pl["head_px"]))
    elif "{xs}" in t: raise SystemExit("read the landmarks off the side view first (json: plan)")
    for a, b in (("{same}", s), ("{light}", LIGHT), ("{white}", WHITE), ("{ortho}", ORTHO), ("{aligned}", ALIGNED), ("{animal}", c["animal"]), ("{colours}", c["colours"])): t = t.replace(a, b)
    return t


def crop(c, name, box, src="side", px=1254):
    im = Image.open(ROOT / path(c, src)).convert("RGB").crop(box); s = px / max(im.size)
    o = f"{c['dir']}/crops/{name}.png"; im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS).save(ROOT / o); return o


def sheet_canvas(c, v):
    """Left: head end of the near-legs side view, right: empty places for front and back, common ground line."""
    im = Image.open(ROOT / path(c, "side_nearlegs")).convert("RGB"); k = v["scale"]; g = c["ground_px"]; x0, x1 = v["crop_x"]; gy = v.get("ground", H - 36)
    p = im.crop((x0, 0, x1, im.height)); p = p.resize((round(p.width * k), round(p.height * k)), Image.LANCZOS)
    s = Image.new("RGB", (W, H), tuple(int(q) for q in np.median(np.asarray(im)[:60].reshape(-1, 3), 0))); s.paste(p, (14, round(gy - g * k)))
    o = f"{c['dir']}/crops/sheet.png"; s.save(ROOT / o)
    return o, ", ".join(f"{n} y = {round(gy + (y - g) * k)}" for n, y in v["heights"].items()) + f", ground y = {gy}"


def sheet_prompt(c, v):
    o, hs = sheet_canvas(c, v); w = round(v["width_m"] * c["px_per_m"] * v["scale"])
    t = (f"Complete this orthographic turnaround sheet of one animal. The FIRST attached picture is a wide 16:9 sheet: its left part shows a piece of the left side view, the rest is empty grey. Return the same sheet, same size, with the left part unchanged, and draw in the empty area two more views of the SAME individual animal: "
         f"the view exactly from the FRONT (camera on the body axis, looking straight at the snout) centred on x = {v['cx_front']}, and the view exactly from BEHIND (camera on the body axis, looking straight at the tail and the hips) centred on x = {v['cx_back']}. {ORTHO}"
         f"Near and far parts have exactly the same scale. All views have exactly the same scale and stand on the same ground line, every feature is at the same height in every view, like in an engineering drawing. In pixels of this {W} x {H} sheet: {hs}. "
         f"Total width of the animal in the front view and in the back view {w} px each. The two new drawings do not touch each other or the left part. Both are perfectly mirror symmetric about their vertical centre line, legs side by side, weight even. {v['extra']} "
         "The SECOND attached picture is the whole side view: take skin, colours and pattern from it. The animal: {animal}. {light}")
    return o, text(c, t)


def half_width(a):
    """Centre column and half width of the widest rows of a mirror symmetric alpha: the axis where the mirrored picture fits best."""
    xs = np.where((a > .5).any(0))[0]; c0 = (xs[0] + xs[-1]) / 2; p = (a > .5).astype(np.float32); best = (-1, c0)
    for d in np.arange(-24, 24.5, .5):
        c = c0 + d; r = np.arange(a.shape[1]); q = np.round(2 * c - r).astype(int); ok = (q >= 0) & (q < a.shape[1]); m = p[:, q.clip(0, a.shape[1] - 1)] * ok
        best = max(best, (float((m * p).sum() / np.maximum(m, p).sum()), c))
    return best[1], best[0], max(best[1] - xs[0], xs[-1] - best[1]) + .5


def frames(c):
    """Scale and origin of every picture -> json "frames" (used by views.py --stage base,measure), and a table: do the views agree?
    json "body": {hip_x: px of the hip joint in the side picture, res: output px per metre, widths (optional): fixed trunk width}"""
    import views_img as V
    sp, b = c["species"], c["body"]; F, L = {}, c["length_m"]
    al = lambda n, box=None: V.mask(V.read(path(c, n)) if box is None else V.read(path(c, n))[:, box[0]:box[1]])
    a = al("side_nearlegs"); x0, y0, x1, y1 = V.bbox(a); full = V.bbox(al("side")); ppm = (x1 - x0) / L; ground = y1
    hx = b["hip_x"]; X0, X1 = (x0 - hx) / ppm, (x1 - hx) / ppm; hgt = (y1 - y0) / ppm; m = .03 * L; res = b["res"]
    F["side"] = {"src": path(c, "side_nearlegs"), "ppm": [ppm, ppm], "origin": [hx, ground], "window": [X0 - m, X1 + m, -hgt - m, m], "px_per_m": res}
    print(f"{sp} side: {ppm:.1f} px/m, length {L}, height {hgt:.2f}, snout +{-X0:.2f}, tail -{X1:.2f}, box near-legs {V.bbox(a)} full {full}"); wid = {}
    for n in ("top", "bottom"):
        if not (ROOT / path(c, n)).exists(): continue
        t = al(n); q = V.bbox(t); cy, sym, hw = half_width(t.T); k = (q[2] - q[0]) / L
        trunk = [np.ptp(np.where(t[:, int(q[0] + (hx - x0 + i * ppm) * k / ppm)] > .5)[0]) / k for i in np.linspace(b["trunk"][0], b["trunk"][1], 12)]
        wid[n] = 2 * hw / k; F[n] = {"src": path(c, n), "ppm": [k, k], "origin": [q[0] - X0 * k, cy], "window": [X0 - m, X1 + m, -hw / k - m, hw / k + m], "px_per_m": res}
        if n == "bottom": F[n]["weight"] = .5
        print(f"  {n}: {k:.1f} px/m (side {ppm / k - 1:+.1%}), box {q}, symmetry {sym:.3f}, full width {wid[n]:.3f} m, widest trunk {max(trunk):.3f} m")
    for sn, v in c.get("sheet", {}).items():
        if not (ROOT / path(c, sn)).exists(): continue
        k = c["px_per_m"] * v["scale"]
        for n in ("front", "back"):
            r = v.get("box_" + n) or [round(v["cx_" + n] - v["width_m"] * k * .62), min(W, round(v["cx_" + n] + v["width_m"] * k * .62))]
            t = al(sn, r); q = V.bbox(t); cx, sym, hw = half_width(t); h = q[3] - q[1]; hm = b.get("height_" + n, hgt); ky = h / hm
            kx = ky; w = 2 * hw / k; note = ""
            tw = b.get("width_" + n)
            if tw: kx = 2 * hw / tw; note = f"widths x{k / kx:.2f} to agree with the top view"
            F[n] = {"src": path(c, sn), "keep": [r[0], 0, r[1], H], "ppm": [kx, ky], "origin": [r[0] + cx, q[3]], "window": [-hw / kx - m, hw / kx + m, -hm - m, m], "px_per_m": res}
            if note: F[n]["note"] = note
            print(f"  {n}: sheet {k:.1f} px/m, height {h / k:.3f} m (should be {hm:.2f}: {h / k / hm - 1:+.1%}), symmetry {sym:.3f}, full width {w:.3f} m, box x {r[0] + q[0]}..{r[0] + q[2]} y {q[1]}..{q[3]}")
    f = ROOT / f"Scripts/dinokit/views_species/{sp}.json"; d = json.loads(f.read_text(encoding="utf-8"))
    d["frames"] = json.loads(json.dumps(F, default=lambda n: n.item()), parse_float=lambda x: round(float(x), 3)) | {k: v for k, v in d.get("frames", {}).items() if k.startswith("head_")}
    f.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("species"); ap.add_argument("--stage", required=True); ap.add_argument("--only", default=""); ap.add_argument("--force", action="store_true"); ap.add_argument("--nowait", action="store_true")
    a = ap.parse_args()
    for sp in a.species.split(","): one(a, sp)


def one(a, sp):
    c = load(sp); only = [x for x in a.only.split(",") if x]; jobs = []
    for st in a.stage.split(","):
        if st == "guide": guide(c); print("guide", c["dir"] + "/crops/guide_side.png"); continue
        if st == "frames": frames(c); continue
        if st == "sheet":
            for n, v in c.get("sheet", {}).items():
                if (only and n not in only) or not (ROOT / path(c, "side_nearlegs")).exists(): continue
                o, t = sheet_prompt(c, v); jobs.append({"out": path(c, n), "refs": [o, path(c, "side")], "prompt": t, "force": a.force})
            continue
        for n, v in c["pictures"].items():
            if v["stage"] != st or (only and n not in only): continue
            refs = [path(c, r) for r in v["refs"]]; miss = [r for r in refs + [path(c, v.get("crop_from", "side"))] if not (ROOT / r).exists()]
            if miss: print("later:", n, "needs", [Path(m).stem for m in miss]); continue
            if "crop" in v: refs = [crop(c, n, v["crop"], v.get("crop_from", "side"))] + refs
            t = {"wide": "One wide 16:9 landscape image. ", "square": "One square 1:1 image. "}[v.get("canvas", "square")]
            if "crop" in v: t += "The FIRST attached picture is an enlarged blurry piece of the animal: show exactly this part from the same direction, the same shapes at the same places, but with real fine detail. "
            jobs.append({"out": path(c, n), "refs": refs, "prompt": t + text(c, v["prompt"]), "force": a.force})
    jobs = [j for j in jobs if j["force"] or not (ROOT / j["out"]).exists()]
    if not jobs: print("nothing to order"); return
    f = ROOT / "Work/jobs" / f"next_{sp}_{a.stage.replace(',', '_')}_{'_'.join(only)[:50]}.json"; f.write_text(json.dumps(jobs, indent=1), encoding="utf-8")
    if a.nowait:
        sys.path.insert(0, str(ROOT / "Tools")); import ref
        ref.ensure_broker(); [ref.order(j) for j in jobs]; print("ordered", [j["out"].split("/")[-1] for j in jobs]); return
    if subprocess.run([sys.executable, str(ROOT / "Tools/ref.py"), "--jobs", str(f)], cwd=ROOT).returncode: print("SOME PICTURES FAILED, run the stage again")      # priority: rules of Work/astra_q/prio.json


if __name__ == "__main__": main()
