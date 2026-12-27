"""Painted views: our own mesh is rendered from any orthographic camera, Astra turns the render into a photo of the animal (pixel aligned),
then into a flat lit colour picture and a normal map. The result is a camera for refine.py / project.py.
    python Scripts/dinokit/paint.py triceratops --stage guide,photo,maps [--only front,q40] [--mesh fit.npz]
Files: Work/dinos/<species>/paint/<name>.json (camera) .guide.png .mask.png  + color/albedo/normal.png after alignment; Astra originals in References/dinos/<species>/paint/."""
import sys, os, json, argparse, importlib, subprocess
import numpy as np, cv2
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "species"), os.path.join(ROOT, "Tools")]
WIDE, SQ = (1672, 941), (1254, 1254)

PHOTO = ("Turn the FIRST attached picture (a plain grey 3D model render of an animal) into a photograph of the REAL living animal shown in the other attached picture(s). Pixel aligned: exactly the same frame, size, camera, pose and outline as the first picture; "
         "every horn, scute, eye, nostril, mouth line, toe, hoof nail, joint and skin fold stays at the place where the model has it; nothing moved, no zoom, no crop. {what} "
         "The animal: {animal}. Colours: {colours}. "
         "Replace the smooth plain surface by true natural skin as in the other picture(s): polygonal scales of varying size, fine pebble scales between them, deep natural wrinkles and folds at the joints, believable muscles under the skin. Natural and irregular, no repeated pattern, no plastic look. "
         "Perfectly even shadowless diffuse light from all sides, no cast shadows, no gloss. Plain uniform mid grey background (#808080), no ground, no text. Sharp everywhere like a 100 megapixel camera.")
DETAIL = ("Restore the FIRST attached picture (a low resolution, partly blurred picture of an animal, {what}) as a tack sharp macro photograph of the REAL animal shown in the other attached picture. Pixel aligned: same frame, size, position; every horn, scute, eye, mouth line, toe, nail, large scale, wrinkle, fold and colour patch stays exactly where it is; nothing moved, no zoom. "
          "Blurred, smeared or plain areas get the same kind of natural skin as their surroundings. Real micro detail: polygonal scales with fine pits, hairline cracks and worn edges, fine pebble scales between them, small creases, dust in the grooves. Natural, irregular, no repeated pattern, no plastic or painted look. "
          "Same colours and same perfectly even shadowless light, no gloss. Plain grey background stays plain grey. No text.")
NORMAL = ("Convert the attached picture into its camera space NORMAL MAP, pixel aligned: same frame, same size, every outline, scale, wrinkle and fold at exactly the same pixel. OpenGL convention: red = right, green = up, blue = towards the camera, a surface facing the camera is (128,128,255). "
          "The big round volumes of the body are included (surfaces turning to the right are pink, to the left are teal, upward surfaces are green, downward surfaces are purple), and so is every scale, groove and wrinkle as crisp relief. Pure geometry: no colours, light or shadows of the photo. Background flat (128,128,255). No text.")

def cam_spec(name, c, P, look):
    """c: yaw, pitch or view; box (metres around centre) -> camera json"""
    W, H = SQ if c.get("sq") else WIDE; k = 1.0
    r, u, d = look.axes(c["view"] if "view" in c else (c["yaw"], c.get("pitch", 0)))
    if "at" in c: ce = np.array(c["at"], float); ppm = W / c["w"]; o = (W / 2 - ce @ r * ppm, H / 2 + ce @ u * ppm)
    else:
        a, b = P @ r, P @ u; ppm = min(W / (a.max() - a.min()), H / (b.max() - b.min())) * (1 - 2 * c.get("margin", .04)); o = (W / 2 - (a.max() + a.min()) / 2 * ppm, H / 2 + (b.max() + b.min()) / 2 * ppm)
    return {"size": [W, H], "px_per_m": float(ppm), "origin_px": [float(o[0] - .5), float(o[1] - .5)], "axis_u": list(map(float, r)), "axis_v": list(map(float, -u)), "view_dir": list(map(float, -d)), "files": {"mask": name + ".mask.png"}, "close": "at" in c, **({"clip": c["clip"]} if "clip" in c else {})}


def guide(sp, w, only, mesh):
    import torch, raster as R, cams as C, mesh as M, look
    d = np.load(os.path.join(w, mesh)); P, T = d["P"].astype(float), d["T"].astype(np.int64); N = M.normals(P, T); names = [str(n) for n in d["names"]]
    if "col" in d: col = d["col"]
    else:
        col = np.tile(np.array([[.17, .145, .115]]), (len(P), 1))
        for n, q in getattr(sp, "CLAY", {}).items():
            if n in names: col[d["L"] == names.index(n)] = q
        if hasattr(sp,"guide_marks"): sp.guide_marks(P,col)
        for q in (1, -1):                                            # eye: amber disc with a dark pupil, so that Astra puts it at the right place
            c = np.array(sp.EYE) * [1, q, 1]; ax = np.array(sp.EYE_AXIS) * [1, q, 1]; v = P - c; al = v @ ax; r = np.linalg.norm(v - al[:, None] * ax, axis=1); m = (al > 0) & (al < .25); rs = sp.EYE_R; col[m & (r < 1.07*rs)] = (.07, .055, .045); col[m & (r < .74*rs)] = (.42, .17, .03); col[m & (r < .29*rs)] = (.01, .01, .01)
    pd = os.path.join(w, "paint"); os.makedirs(pd, exist_ok=True)
    for n, c in sp.PAINT.items():
        if (only and n not in only) or c.get("detail"): continue
        s = cam_spec(n, c, P, look); cam = C.Cam(n, s, pd); X = C.t(P); TT = torch.as_tensor(T, device=R.DEV); ss = 2
        q = cam.px(X, ss); 
        for n_, o_ in c.get("clip", []): TT = TT[((X @ C.t(n_)) < o_)[TT].all(1)]           # cut away what hides the part
        tid, ba, z = R.raster(q, TT, s["size"][0] * ss, s["size"][1] * ss); n3 = R.interp(N, TT, tid, ba); n3 = n3 / n3.norm(dim=2, keepdim=True).clamp(min=1e-6)
        nn = torch.stack([n3 @ cam.u, -(n3 @ cam.v), -(n3 @ cam.d)], 2); a = R.interp(col, TT, tid, ba)
        L = C.t([-.3, .55, .78]); sh = (.42 + .10 * nn[..., 1] + .55 * (nn @ L).clamp(min=0) + .12 * nn[..., 2]) if "col" not in d else (.80 + .06 * nn[..., 1] + .2 * nn[..., 2])
        im = (a * sh[..., None] * (1.35 if "col" not in d else 1)).clamp(0, 1) ** (1 / 2.2) * 255; im[tid < 0] = 128
        im = cv2.resize(im.cpu().numpy(), tuple(s["size"]), interpolation=cv2.INTER_AREA); m = cv2.resize((tid >= 0).float().cpu().numpy(), tuple(s["size"]), interpolation=cv2.INTER_AREA)
        cv2.imwrite(os.path.join(pd, n + ".guide.png"), im[..., ::-1]); [cv2.imwrite(os.path.join(pd, n + k), (m * 255).astype(np.uint8)) for k in (".mask.png", ".gmask.png")]; json.dump(s, open(os.path.join(pd, n + ".json"), "w")); print("guide", n, round(s["px_per_m"]), "px/m", flush=True)


def guide_tex(sp, w, only, mesh):
    """second pass: the finished textured animal is rendered by Cycles in flat light from a close camera; Astra only sharpens it"""
    import look, render
    d = np.load(os.path.join(w, "high.npz"), mmap_mode="r"); P = np.asarray(d["P"][::7], float); pd = os.path.join(w, "paint"); sh = {}; ss = 1
    for n, c in sp.PAINT.items():
        if not c.get("detail") or (only and n not in only): continue
        s = cam_spec(n, c, P, look); W, H = s["size"]; v = (90, 0) if c.get("view") == "side" else (c["yaw"], c.get("pitch", 0))
        json.dump(s, open(os.path.join(pd, n + ".json"), "w")); sh[n] = dict(cam=list(v), at=list(c["at"]), w=c["w"], size=[W * ss, H * ss], light="even", power=1.0, alpha=True)
    out = render.run(sp, sh, "guide_", samples=48)
    for n in sh:
        a = cv2.imread(os.path.join(w, f"r_guide_{n}.png"), cv2.IMREAD_UNCHANGED); m = a[..., 3] if a.shape[2] == 4 else np.full(a.shape[:2], 255, np.uint8); k = (m / 255.)[..., None]; im = a[..., :3] * k + 128 * (1 - k)
        cv2.imwrite(os.path.join(pd, n + ".guide.png"), im.astype(np.uint8)); [cv2.imwrite(os.path.join(pd, n + q), m) for q in (".mask.png", ".gmask.png")]; print("guide", n, flush=True)


def guide_proj(sp, w, only, mesh):
    """second pass guides: everything known so far is projected onto every pixel of the close camera (no baking needed); Astra only sharpens it"""
    import torch, raster as R, cams as C, mesh as M, look, project as PJ
    d = np.load(os.path.join(w, mesh)); P, T = d["P"].astype(float), d["T"].astype(np.int64); X, TT = C.t(P), torch.as_tensor(T, device=R.DEV); N = C.t(M.smooth(M.normals(P, T), T, 4)); pd = os.path.join(w, "paint")
    cs = [c for c in C.load_cams(ROOT, sp.FOLDER, sp.CAMS) if not c.name.startswith("d_")]
    PJ.PHOTO = 1.0; PJ.prepare(cs, X, TT, normals=False); [PJ.to_gpu(c, "lo") for c in cs]; g = PJ.colour_gains(cs, X[::5], N[::5], sp.MAIN); n8 = N
    for n, c in sp.PAINT.items():
        if not c.get("detail") or (only and n not in only): continue
        s = cam_spec(n, c, P, look); cam = C.Cam(n, s, pd); W, H = s["size"]; ss = 2; q = cam.px(X, ss); tid, ba, z = R.raster(q, TT, W * ss, H * ss); m = tid >= 0; p, nn = R.interp(X, TT, tid, ba)[m], R.interp(N, TT, tid, ba)[m]; nn = nn / nn.norm(dim=1, keepdim=True)
        al, cf, _ = PJ.project(cs, p.cpu(), nn.cpu(), g, normals=False); im = torch.full((H * ss, W * ss, 3), .2159); im[m.cpu()] = al * .72; im = cv2.resize((im.numpy().clip(0, 1) ** (1 / 2.2) * 255), (W, H), interpolation=cv2.INTER_AREA); mm = cv2.resize(m.float().cpu().numpy(), (W, H), interpolation=cv2.INTER_AREA)
        cv2.imwrite(os.path.join(pd, n + ".guide.png"), im[..., ::-1]); [cv2.imwrite(os.path.join(pd, n + k), (mm * 255).astype(np.uint8)) for k in (".mask.png", ".gmask.png")]; json.dump(s, open(os.path.join(pd, n + ".json"), "w")); print("guide", n, round(s["px_per_m"]), "px/m, unseen", round(float((cf < .01).float().mean()), 3), flush=True)


def jobs_run(jobs, tag):
    if not jobs: return
    f = os.path.join(ROOT, "Work", "jobs", tag + ".json"); os.makedirs(os.path.dirname(f), exist_ok=True); json.dump(jobs, open(f, "w"), indent=1)
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "Tools", "ref.py"), "--jobs", f], cwd=ROOT, stdout=open(f[:-5] + ".log", "w"), stderr=subprocess.STDOUT)
    print(f"{len(jobs)} pictures ordered (pid {p.pid}), log {f[:-5]}.log; run --stage align / collect when they are there")      # this process does not wait: memory is scarce


def names_of(sp, only): return [n for n in sp.PAINT if not only or n in only]


def photo(sp, w, only, force):
    J = json.load(open(os.path.join(HERE, "views_species", sp.FOLDER + ".json"))); rd = f"References/dinos/{sp.FOLDER}/paint"; js = []
    for n in names_of(sp, only):
        c = sp.PAINT[n]; t = (DETAIL if c.get("detail") else PHOTO).format(what=c.get("what", ""), animal=J["animal"], colours=J["colours"])
        if hasattr(sp, "COVER"):
            t = t.replace("polygonal scales of varying size, fine pebble scales between them, deep natural wrinkles and folds at the joints, believable muscles under the skin.", sp.COVER)
            t = t.replace("polygonal scales with fine pits, hairline cracks and worn edges, fine pebble scales between them, small creases, dust in the grooves.", sp.COVER + " Individual slender shafts, fine barbs splitting at the ends, soft shadows at the overlaps.")
        js.append({"out": f"{rd}/{n}.png", "refs": [f"Work/dinos/{sp.FOLDER}/paint/{n}.guide.png"] + [f"References/dinos/{sp.FOLDER}/{r}.png" for r in c.get("refs", ["side_nearlegs"])], "prompt": t, "force": force})
    jobs_run(js, f"paint_{sp.FOLDER}_{'_'.join(only)[:40]}")


def align(sp, w, only):
    """photo -> color.png: small warps against the guide, outline check"""
    rd = f"References/dinos/{sp.FOLDER}/paint"; pd = os.path.join(w, "paint")
    for n in names_of(sp, only):
        p = os.path.join(ROOT, rd, n + ".png")
        if not os.path.exists(p): continue
        g = cv2.imread(os.path.join(pd, n + ".guide.png")); a = cv2.imread(p); a = cv2.resize(a, (g.shape[1], g.shape[0]), interpolation=cv2.INTER_CUBIC) if a.shape != g.shape else a
        gm = os.path.join(pd, n + ".gmask.png"); m = cv2.imread(gm if os.path.exists(gm) else os.path.join(pd, n + ".mask.png"), 0) > 127; exterior = cv2.dilate(m.astype(np.uint8), np.ones((9, 9))) == 0
        if exterior.sum() < 256:
            cv2.imwrite(os.path.join(pd, n + ".color.png"), a)
            cv2.imwrite(os.path.join(pd, n + ".mask.png"), m.astype(np.uint8)*255)
            print(n, "interior plate, no silhouette to adjust")
            continue
        lab = cv2.cvtColor(a, cv2.COLOR_BGR2LAB).astype(np.float32); bg = np.median(lab[exterior], 0); pm = np.linalg.norm(lab - bg, axis=2) > 9; pm = cv2.morphologyEx(pm.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8)) > 0
        # Astra keeps the pixels: only the outline is corrected, by a smooth flow made from the two masks (zero deep inside)
        e = lambda k: cv2.distanceTransform(k.astype(np.uint8), cv2.DIST_L2, 5) - cv2.distanceTransform((~k).astype(np.uint8), cv2.DIST_L2, 5); da, dg = e(pm), e(m); gy, gx = np.gradient(cv2.GaussianBlur(dg, (0, 0), 4)); near = np.exp(-(dg / 10) ** 2) * (np.abs(da) < 40); d = np.clip(dg - da, -12, 12); wn = cv2.GaussianBlur(near.astype(np.float32), (0, 0), 8) + .15
        f = np.dstack([cv2.GaussianBlur((-gx * d * near).astype(np.float32), (0, 0), 8) / wn, cv2.GaussianBlur((-gy * d * near).astype(np.float32), (0, 0), 8) / wn]) * -1; sh = (float(np.median(np.linalg.norm(f, axis=2)[m])), float(np.percentile(np.linalg.norm(f, axis=2)[m], 95)))
        yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]].astype(np.float32); iou = lambda x: round(float((x & m).sum() / (x | m).sum()), 4); best = (iou(pm), None)
        for sg in (1, -1):
            q = cv2.remap(pm.astype(np.float32), xx + sg * f[..., 0], yy + sg * f[..., 1], cv2.INTER_LINEAR) > .5
            if iou(q) > best[0]: best = (iou(q), sg)
        b, pm2 = (a, pm) if best[1] is None else (cv2.remap(a, xx + best[1] * f[..., 0], yy + best[1] * f[..., 1], cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), cv2.remap(pm.astype(np.float32), xx + best[1] * f[..., 0], yy + best[1] * f[..., 1], cv2.INTER_LINEAR) > .5)
        cv2.imwrite(os.path.join(pd, n + ".color.png"), b); cv2.imwrite(os.path.join(pd, n + ".mask.png"), ((m & pm2) * 255).astype(np.uint8) if iou(pm2) > .9 else (m * 255).astype(np.uint8)); print(n, "shift px median/95%", np.round(sh, 1), "outline IoU before/after", iou(pm), iou(pm2), flush=True)
    collect(sp, w, only)


def maps(sp, w, only, force):
    rd = f"References/dinos/{sp.FOLDER}/paint"; js = []
    for n in names_of(sp, only):
        if os.path.exists(os.path.join(w, "paint", n + ".color.png")) and sp.PAINT[n].get("normal", True): js.append({"out": f"{rd}/{n}_normal.png", "refs": [f"Work/dinos/{sp.FOLDER}/paint/{n}.color.png"], "prompt": NORMAL, "force": force})
    jobs_run(js, f"paintmaps_{sp.FOLDER}_{'_'.join(only)[:40]}")


def collect(sp, w, only):
    """fix the systematic errors of the normal maps against the mesh, match albedo colours to the main view, write the camera files"""
    rd = os.path.join(ROOT, "References", "dinos", sp.FOLDER, "paint"); pd = os.path.join(w, "paint")
    for n in names_of(sp, only):
        f = os.path.join(pd, n + ".json")
        if not os.path.exists(f): continue
        s = json.load(open(f)); W, H = s["size"]; s["files"] = {"mask": n + ".mask.png"}
        for k in ("color", "normal", "albedo"):
            q = os.path.join(pd, f"{n}.color.png") if k == "color" else os.path.join(rd, f"{n}_{k}.png")
            if not os.path.exists(q): continue
            im = cv2.imread(q); im = cv2.resize(im, (W, H), interpolation=cv2.INTER_CUBIC) if im.shape[1] != W else im
            if k != "color": cv2.imwrite(os.path.join(pd, f"{n}.{k}.png"), im)
            s["files"][k] = f"{n}.{k}.png"
        json.dump(s, open(f, "w")); print(n, list(s["files"]))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("species"); ap.add_argument("--stage", default="guide,photo,maps"); ap.add_argument("--only", default=""); ap.add_argument("--mesh", default="fit.npz"); ap.add_argument("--force", action="store_true"); a = ap.parse_args()
    sp = importlib.import_module(a.species); w = os.path.join(ROOT, "Work", "dinos", sp.FOLDER); only = [x for x in a.only.split(",") if x]
    for s in a.stage.split(","):
        if s == "guide": guide(sp, w, only, a.mesh)
        if s == "guide_proj": guide_proj(sp, w, only, a.mesh)
        if s == "guide_tex": guide_tex(sp, w, only, a.mesh)
        if s == "photo": photo(sp, w, only, a.force)
        if s == "maps": maps(sp, w, only, a.force)
        if s == "align": align(sp, w, only)
        if s == "collect": collect(sp, w, only)


if __name__ == "__main__": main()
