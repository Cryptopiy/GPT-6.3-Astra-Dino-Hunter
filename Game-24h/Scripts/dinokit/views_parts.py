"""Part masks: Astra paints a flat colour ID map over the whole view, we classify it and snap it to the alpha."""
import cv2, numpy as np
from pathlib import Path
import views_img as V, views_astra as A, views_maps as M, views_frames as F
ROOT = Path(__file__).resolve().parents[2]
COL = {"body": (128, 128, 128), "head": (0, 200, 0), "horn": (255, 255, 0), "beak": (0, 0, 255), "eye": (255, 0, 0), "claw": (255, 0, 255), "leg": (0, 255, 255), "tail": (255, 128, 0)}
P_ID = ("Convert the attached picture into a flat SEGMENTATION ID MAP, pixel aligned with it: same frame, same size, same silhouette, every outline exactly in the same place. Use only these pure flat colours, no shading, no texture, no lines, no gradients, no anti-aliasing: {list}. Background pure black RGB(0,0,0). No text.")


def ids(cfg, only, force):
    jobs = []
    for v in cfg["frames"]:
        i = f"{cfg['ref_dir']}/whole/{v}_in.png"
        if (only and v not in only) or v.startswith("head_") or not (ROOT / i).exists(): continue
        t = "; ".join(f"{cfg['parts'][k]} = RGB{c}" for k, c in COL.items() if k in cfg["parts"])
        jobs.append({"out": f"{cfg['ref_dir']}/whole/{v}_id.png", "refs": [i], "prompt": P_ID.format(list=t), "force": force})
    A.run(jobs, f"{cfg['species']}_id_{'_'.join(only) or 'all'}")
    for v in cfg["frames"]:
        p = f"{cfg['ref_dir']}/whole/{v}_id.png"
        if (only and v not in only) or not (ROOT / p).exists(): continue
        m = V.read(f"{cfg['out_dir']}/{v}.mask.png", 0).astype(np.float32) / 255; H, W = m.shape
        im = M.unpack(V.read(p), W, H, cv2.INTER_LINEAR)[..., ::-1].astype(np.float32); names = [k for k in COL if k in cfg["parts"]]
        k = 4; small = cv2.resize(im, (W // k, H // k), interpolation=cv2.INTER_AREA); ms = cv2.resize(m, (W // k, H // k), interpolation=cv2.INTER_AREA) > .5
        D = np.stack([np.linalg.norm(small - np.array(COL[n], np.float32), axis=2) for n in names] + [np.linalg.norm(small, axis=2)])
        lab = D.argmin(0); lab[((lab == len(names)) | (D.min(0) > 45)) & ms] = -1; bad = lab < 0      # mixed colours at borders are no part
        if bad.any():                                     # black inside the animal: take the nearest labelled pixel
            from scipy.ndimage import distance_transform_edt as edt
            idx = edt(bad | (lab == len(names)) | (D.min(0) > 45), return_distances=False, return_indices=True); near = lab[idx[0], idx[1]]; lab = np.where(bad, near, lab)
        rep = {}
        for i, n in enumerate(names):
            q = ((lab == i) & ms).astype(np.uint8); q = cv2.morphologyEx(cv2.morphologyEx(q, cv2.MORPH_OPEN, np.ones((3, 3))), cv2.MORPH_CLOSE, np.ones((3, 3)))
            q = cv2.GaussianBlur(cv2.resize(q.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR), (0, 0), 3); q = np.clip((q - .5) * 3 + .5, 0, 1) * m
            rep[n] = round(float(q.sum() / m.sum()), 4)
            if rep[n] > 0: V.write(f"{cfg['out_dir']}/{v}.m_{n}.png", (q * 255).astype(np.uint8))
        print(v, "parts (share of the silhouette):", rep, flush=True)
    for v in cfg["frames"]:                             # the head views take the masks of their parent view
        q = M.parent(cfg, v)
        if not q or (only and v not in only) or not (ROOT / f"{cfg['out_dir']}/{v}.mask.png").exists(): continue
        m = V.read(f"{cfg['out_dir']}/{v}.mask.png", 0).astype(np.float32) / 255
        for p in (ROOT / cfg["out_dir"]).glob(f"{q}.m_*.png"):
            a = np.clip(F.to_canvas(cfg, v, V.read(p.relative_to(ROOT), 0).astype(np.float32) / 255, interp=cv2.INTER_LINEAR, border=0), 0, 1) * m
            if a.mean() > 1e-4: V.write(f"{cfg['out_dir']}/{v}.{p.name.split('.')[1]}.png", (a * 255).astype(np.uint8))
        print(v, "parts from", q, flush=True)
    F.write_json(cfg)
