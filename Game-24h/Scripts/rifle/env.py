"""Light surroundings for the comparison renders (Work/rifle/env_<n>.hdr) built from the backgrounds of Style/08 and 01: sky holes in the canopy, trees, lake, ground."""
import numpy as np, cv2
W, H = 2048, 1024; g = np.random.default_rng(4)
def fbm(w, h, o=5, base=8):
    a = np.zeros((h, w), np.float32); k = 1
    for i in range(o): n = base * 2 ** i; q = g.random((max(2, n // 2), n), np.float32); q = np.concatenate([q, q[:, :1]], 1); a += k * cv2.resize(q, (w + w // n, h), interpolation=cv2.INTER_CUBIC)[:, :w]; k *= .55
    return (a - a.min()) / (a.max() - a.min())
def lin(a): a = a.astype(np.float32) / 255; return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
for n, crop, sky, canopy, ground in (("08", (0, 0, 1672, 190), (1.5, 1.9, 2.5), .52, (.10, .085, .07)), ("01", (0, 0, 1672, 470), (1.7, 1.9, 2.2), .60, (.05, .07, .025))):
    im = lin(cv2.imread(f"Style/{n}.png")[:, :, ::-1]); c = im[crop[1]:crop[3], crop[0]:crop[2]]; e = np.zeros((H, W, 3), np.float32); el = (H / 2 - np.arange(H)) / (H / 2) * 90; f = fbm(W, H)
    leaf = np.clip((f - (1 - canopy)) * 14, 0, 1); el2 = el[:, None]; leaf = leaf * np.clip((el2 - 8) / 25, 0, 1) * np.clip((88 - el2) / 25, .35, 1); s = np.array(sky, np.float32) * (1 + .6 * np.exp(-((el2 - 20) / 25) ** 2))[..., None]; tree = np.array((.035, .055, .018), np.float32) * (.4 + 1.6 * fbm(W, H, 6, 24))[..., None]; e[:] = s * (1 - leaf[..., None]) + tree * leaf[..., None]
    hb = int(H * 34 / 180); b = cv2.resize(c, (W // 2, hb)); b = np.concatenate([b, b[:, ::-1]], 1); y1 = H // 2 + int(H * 7 / 180); a = np.clip(np.arange(hb) / (hb * .3), 0, 1)[:, None, None]; e[y1 - hb:y1] = e[y1 - hb:y1] * (1 - a) + b * 1.5 * a; e[y1:] = np.array(ground, np.float32) * (.5 + fbm(W, H, 6, 16)[y1:, :, None])
    e = np.roll(e, W // 4 - W // 4, 1); cv2.imwrite(f"Work/rifle/env_{n}.hdr", e[:, :, ::-1])
