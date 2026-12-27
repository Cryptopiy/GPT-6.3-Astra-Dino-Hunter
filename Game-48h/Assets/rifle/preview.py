"""Quick sphere-traced clay pictures of the distance field, no Blender and no Unreal: python Assets/rifle/preview.py out.png [view ...]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from PIL import Image

import parts as R
from sdf import *

VIEWS = {  # centre, width cm, direction of view, up
    "right": ((29, 0, 1), 114, (0, -1, 0)), "left": ((29, 0, 1), 114, (0, 1, 0)), "top": ((29, 0, 1), 114, (0, 0, -1)),
    "action": ((11, 0, 4), 34, (0.25, -0.85, -0.45)), "action_r": ((11, 0, 4), 36, (0, -1, 0)), "rear": ((8, 0, 5), 34, (0.75, -0.55, -0.4)),
    "action_l": ((11, 0, 4), 34, (0.5, 0.8, -0.3)), "grip": ((-3, 0, 0), 26, (0.3, -0.9, -0.2)), "below": ((12, 0, 1), 34, (0.2, -0.6, 0.75)),
    "fore": ((40, 0, 4), 34, (0.3, -0.85, -0.3)), "muzzle": ((80, 0, 6), 9, (0.3, -0.85, -0.3)), "butt": ((-15, 0, -2), 30, (0.4, -0.85, -0.3)),
}


def render(f, view, W=1100, H=None):
    c, width, d = VIEWS[view]
    H = H or (int(W * 0.24) if width > 100 else int(W * 0.62))
    d = np.array(d, float) / np.linalg.norm(d)
    up = np.array([0, 0, 1.0]) if abs(d[2]) < 0.95 else np.array([0, 1.0, 0]) * -1
    r = np.cross(up, d)          # left-handed axes: right = up x forward
    r /= np.linalg.norm(r)
    u = np.cross(d, r)
    s = width / W
    X, Y = np.meshgrid((np.arange(W) - W / 2 + .5) * s, -(np.arange(H) - H / 2 + .5) * s)
    P = T(np.array(c, float) + X.reshape(-1, 1) * r + Y.reshape(-1, 1) * u - d * 60)
    D = T(d)
    t = torch.zeros(len(P), device=DEV)
    live = torch.arange(len(P), device=DEV)
    for i in range(110):
        v = f(P[live] + t[live][:, None] * D)
        t[live] += torch.clamp(v * 0.75, -0.5, 8)
        live = live[(v > 0.004) & (t[live] < 130)]
        if len(live) == 0:
            break
    hit = (t < 125).cpu().numpy()
    Q = (P + t[:, None] * D).cpu().numpy()
    n = np.zeros_like(Q)
    n[hit] = normals(f, Q[hit], 0.01)
    L1, L2 = -d * 0.5 + u * 0.7 - r * 0.5, r * 0.8 + u * 0.1 - d * 0.3
    L1, L2 = L1 / np.linalg.norm(L1), L2 / np.linalg.norm(L2)
    ao = np.ones(len(Q))
    if hit.any():
        q = Q[hit]
        a = 0
        for k, e in enumerate((0.1, 0.35, 0.9)):
            a = a + np.clip(e - evaluate(f, q + n[hit] * e), 0, e) / e * (0.4, 0.3, 0.3)[k]
        ao[hit] = 1 - 0.85 * a
    sh = 0.12 + 0.75 * np.clip(n @ L1, 0, 1) + 0.25 * np.clip(n @ L2, 0, 1)
    hv = L1 - d
    hv /= np.linalg.norm(hv)
    sh = sh * ao + 0.3 * np.clip(n @ hv, 0, 1) ** 40
    img = np.where(hit, sh, 0.35)
    return Image.fromarray((np.clip(img, 0, 1) ** (1 / 1.6) * 255).astype(np.uint8).reshape(H, W))


if __name__ == "__main__":
    out, views = sys.argv[1], sys.argv[2:] or ["right", "action_r", "action"]
    ims = [render(R.whole if v != "_" else R.whole, v) for v in views]
    H = sum(i.height for i in ims)
    S = Image.new("L", (ims[0].width, H))
    y = 0
    for i in ims:
        S.paste(i, (0, y))
        y += i.height
    S.save(out)
