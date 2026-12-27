"""Pictures of the planting from above."""
import numpy as np, cv2
from pathlib import Path
COL = dict(fir_old=(30, 90, 40), cedar_old=(20, 120, 90), fir_edge=(60, 160, 60), fir_young=(120, 200, 90), cedar_young=(90, 210, 170), aspen=(240, 200, 40), snag=(200, 200, 210), maple=(230, 120, 40), willow=(170, 220, 70), log=(150, 90, 60), driftwood=(210, 200, 190), rock=(150, 150, 160), small=(200, 230, 150))


def colour(n):
    b = n.rsplit("_", 1)[0]
    if b in COL: return COL[b]
    if b.startswith("log") or b in ("branch", "snag_forked"): return COL["log"]
    if b in ("boulder", "giant", "ledge", "stone", "cobble"): return COL["rock"]
    return COL["small"]


def base(H, M, box, n):
    x = np.linspace(box[0], box[1], n); y = np.linspace(box[2], box[3], n); G = np.stack(np.meshgrid(x, y, indexing="ij"), -1); h = H(G); st = (box[1] - box[0]) / n; gx, gy = np.gradient(h, st)
    sh = np.clip(.62 - .45 * (gx + gy) / np.sqrt(1 + gx ** 2 + gy ** 2), .15, 1); im = np.stack([sh * 95, sh * 88, sh * 76], -1); d = M["depth"](G); im = np.where((d > .02)[..., None], np.array([50, 80, 120.]) , im)
    im = np.where(((M["trail"](G) < 1.0) & (d < .3))[..., None], np.array([170, 120, 70.]), im); return im.astype(np.uint8)


def plan(A, W, NAMES, CAT, H, M, box, path, n=1500, r=None, zoom=1.0):
    from types_ import T
    im = base(H, M, box, n)[..., ::-1].copy(); k = n / (box[1] - box[0]); p = W["p"]; m = (p[:, 0] > box[0]) & (p[:, 0] < box[1]) & (p[:, 1] > box[2]) & (p[:, 1] < box[3]); Q = W[m]; Q = Q[np.argsort(Q["p"][:, 2] + Q["s"] * np.array([T[NAMES[t]]["h"] for t in Q["t"]]))]
    for w in Q:
        N = NAMES[w["t"]]; ty = T[N]; c = tuple(int(v) for v in colour(N)[::-1]); a, b = (w["p"][0] - box[0]) * k, (w["p"][1] - box[2]) * k
        if ty["cat"] == "log":
            q = w["q"]; f = np.array([1 - 2 * (q[1] ** 2 + q[2] ** 2), 2 * (q[0] * q[1] + q[2] * q[3])]) * ty["h"] * w["s"] * k; cv2.line(im, (int(b), int(a)), (int(b + f[1]), int(a + f[0])), c, max(1, int(2 * ty["r"] * w["s"] * k)))
        else:
            rr = (ty["c"] if ty["c"] else ty["r"]) * w["s"] * k; cv2.circle(im, (int(b), int(a)), max(1, int(rr * .8)), c, -1 if rr < 3 else 1 + int(k > 3)); 
            if rr >= 3: cv2.circle(im, (int(b), int(a)), max(1, int(ty["r"] * w["s"] * k)), c, -1)
    cv2.imwrite(str(path), im[::-1])


def maps(A, W, NAMES, CAT, H, M, COV):
    out = Path(__file__).resolve().parents[2] / "Work/planting/qa"; out.mkdir(parents=True, exist_ok=True); f = 1512.
    plan(A, W, NAMES, CAT, H, M, (-f, f, -f, f), out / "all.png", 3000)
    import json; V = json.loads((Path(A.data) / "views.json").read_text())
    for k, v in V.items(): plan(A, W, NAMES, CAT, H, M, (v["x"] - 60, v["x"] + 60, v["y"] - 60, v["y"] + 60), out / f"view_{k}.png", 1000)
    tiles = []; b = np.array([n.rsplit("_", 1)[0] for n in NAMES])
    for g in dict.fromkeys(b):
        h, _, _ = np.histogram2d(W["p"][b[W["t"]] == g][:, 0], W["p"][b[W["t"]] == g][:, 1], 200, [[-f, f], [-f, f]]); q = np.quantile(h[h > 0], .98) if h.max() else 1; im = cv2.applyColorMap((np.clip(h / max(q, 1), 0, 1) * 255).astype(np.uint8), cv2.COLORMAP_VIRIDIS)[::-1].copy()
        im = cv2.resize(im, (300, 300)); cv2.putText(im, f"{g} {int(h.sum())}", (5, 14), 0, .45, (255, 255, 255), 1); tiles.append(im)
    while len(tiles) % 6: tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(str(out / "species.png"), np.concatenate([np.concatenate(tiles[i:i + 6], 1) for i in range(0, len(tiles), 6)]))
