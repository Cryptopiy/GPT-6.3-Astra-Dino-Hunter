"""Ground tiles for prints, beaten ground and crumbs: colour + height in alpha, 1024, truly tileable -> Source_Assets/fx/tile_NN.png
    python Scripts/fx/tiles.py
Order = slices of TA_Ground. Missing pictures are replaced by the listed stand-in (printed).
"""
import numpy as np, cv2, sys
from pathlib import Path
from scipy.ndimage import gaussian_filter
ROOT = Path(__file__).resolve().parents[2]; TX, OWN = "References/textures/", "References/fxteam/"
#        name             candidates (first existing one is used)                          mean luminance, saturation
TILES = [("forest_floor", [TX + "forest_floor", TX + "mud_wet"], .062, .95), ("mud_wet", [TX + "mud_wet", "@mud"], .060, .95), ("moss_dense", [TX + "moss_dense"], .085, .95),
         ("grass_pressed", [OWN + "grass_pressed", TX + "meadow_soil", TX + "thatch_dry", "@mud"], .115, .95), ("gravel_turned", [OWN + "gravel_turned", TX + "gravel_river", TX + "riverbed", "@mud"], .175, 1), ("lake_silt", [TX + "lake_silt", "@mud"], .165, 1),
         ("snow_pressed", [OWN + "snow_pressed", TX + "snow_crust", TX + "snow_fresh"], .74, .8), ("mud_smooth", [OWN + "mud_smooth", "@smooth"], .052, .95), ("mud_trodden", [OWN + "mud_trodden", TX + "mud_wet", "@mud"], .062, .95),
         ("wood_fresh", [TX + "wood_rotten", "References/fxteam/wood"], .26, .8), ("bark", [TX + "bark_douglasfir"], .10, 1)]
def lin(c): return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
def srgb(c): c = np.clip(c, 0, 1); return np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)
def read(p, g=False):
    im = cv2.imread(str(ROOT / p), 0 if g else 1); im = cv2.resize(im, (1024, 1024), interpolation=cv2.INTER_AREA).astype(np.float32) / 255; return im if g else im[..., ::-1]
def tileable(im, seed):
    n = 1024; b = np.roll(im, (n // 2, n // 2), (0, 1)); x = np.minimum(np.arange(n), n - 1 - np.arange(n)) / n; d = np.minimum(x[:, None], x[None]); R = np.random.default_rng(seed)
    nz = gaussian_filter(R.normal(size=(n, n)), 9, mode="wrap"); nz /= nz.std(); m = np.clip((d - .055 + nz * .018) / .035, 0, 1); m = m * m * (3 - 2 * m); return im * m[..., None] + b * (1 - m[..., None])
def crop_mud(smooth):
    im = cv2.imread(str(ROOT / "References/tracks/tyrannosaurus.png"))[..., ::-1].astype(np.float32) / 255; k = im.shape[0] / 1254
    a = im[int(830 * k):int(1110 * k), int(500 * k):int(780 * k)] if smooth else im[int(160 * k):int(480 * k), int(775 * k):int(1095 * k)]
    return cv2.resize(a, (1024, 1024), interpolation=cv2.INTER_CUBIC)
out = ROOT / "Source_Assets/fx"; sheet = []
for i, (n, cand, lum, sat) in enumerate(TILES):
    src = next((c for c in cand if c[0] == "@" or (ROOT / (c + ".png")).exists()), None)
    if src is None: print("!!", n, "nothing"); src = "@mud"
    c = crop_mud(src == "@smooth") if src[0] == "@" else read(src + ".png"); c = lin(np.clip(c, 0, 1))
    hp = ROOT / (src + "_H.png"); own = False
    if src[0] != "@" and hp.exists(): h = read(src + "_H.png", True)
    else: L = c.mean(-1); h = gaussian_filter(L, 1.5) - gaussian_filter(L, 40); h = .5 + h / (h.std() * 5); own = True
    lo = gaussian_filter(c.mean(-1), 130, mode="reflect"); c = c / (lo[..., None] / lo.mean()) ** .8                       # no large bright and dark areas
    h = h - gaussian_filter(h, 170, mode="reflect") * .8; a, b = np.percentile(h, [1, 99]); h = np.clip((h - a) / (b - a), 0, 1)
    im = tileable(np.concatenate([c, h[..., None]], -1), i); c, h = im[..., :3], im[..., 3]
    c = c.astype(np.float32); h = h.astype(np.float32); y = (c @ np.array([.2126, .7152, .0722], np.float32))[..., None]; c = y + (c - y) * sat; c *= lum / y.mean()
    u = np.concatenate([srgb(c), h[..., None]], -1); cv2.imwrite(str(out / f"tile_{i:02d}.png"), (np.clip(u, 0, 1)[..., [2, 1, 0, 3]] * 255 + .5).astype(np.uint8))
    v = cv2.resize(np.hstack([u[..., :3], np.repeat(u[..., 3:], 3, 2)]).astype(np.float32), (512, 256), interpolation=cv2.INTER_AREA); sheet.append(v); print(i, n, "<-", src, "(height guessed)" if own else "")
while len(sheet) % 3: sheet.append(np.zeros_like(sheet[0]))
cv2.imwrite(str(ROOT / "Work/fx/tiles.png"), (np.vstack([np.hstack(sheet[k:k + 3]) for k in range(0, len(sheet), 3)])[..., ::-1] * 255).astype(np.uint8))
