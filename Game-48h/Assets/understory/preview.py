"""Quick software picture of built meshes, no engine: painter's algorithm, one colour per triangle.

    python Assets/understory/preview.py out.jpg SM_SwordFern_A SM_Bracken_A:dry ... [--w 800] [--pitch 8] [--yaw 30] [--cm 0]
"""
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "Tools"))
import dmesh  # noqa: E402

B = HERE.parent / "build/understory"
ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("names", nargs="+")
ap.add_argument("--w", type=int, default=800)
ap.add_argument("--cols", type=int, default=3)
ap.add_argument("--pitch", type=float, default=8)
ap.add_argument("--yaw", type=float, default=30)
ap.add_argument("--cm", type=float, default=0)
a = ap.parse_args()
C = cv2.cvtColor(cv2.imread(str(B / "small_C.png")), cv2.COLOR_BGR2RGB)
D = cv2.cvtColor(cv2.imread(str(B / "small_D.png")), cv2.COLOR_BGR2RGB)
pics = []
for n in a.names:
    n, _, mode = n.partition(":")
    _, m = dmesh.load(B / f"{n}.dmesh")
    P, T, U = m["pos"], m["tri"], m["uv0"]
    y, p = np.radians(a.yaw), np.radians(a.pitch)
    f = np.array([np.cos(y) * np.cos(p), np.sin(y) * np.cos(p), -np.sin(p)])
    r = np.array([-np.sin(y), np.cos(y), 0])
    u = np.cross(f, r) * 1.0
    u = u if u[2] > 0 else -u
    X, Y, Z = P @ r, P @ u, P @ f
    S, H = a.w, a.w * 9 // 16
    ext = a.cm or max((X.max() - X.min()) / S, (Y.max() - Y.min()) / H) * 1.08 * S
    k = S / ext
    ss = 3
    x = ((X - (X.max() + X.min()) / 2) * k + S / 2) * ss
    yy = (H * .96 - (Y - Y.min()) * k) * ss
    t = T
    uv = U[t].mean(1)
    ix = np.clip((uv * 1024).astype(int), 0, 1023)
    c = C[ix[:, 1], ix[:, 0]].astype(float) / 255
    d = D[ix[:, 1], ix[:, 0]].astype(float) / 255
    col = m["col"][t].mean(1) / 255
    al = (m["uv2"][t][:, :, 0].mean(1) > 1.5) | ((mode == "dry") & (col[:, 1] > .5))
    c[al] = d[al]
    N = m["nrm"][t].mean(1)
    N *= np.sign(-(N @ f))[:, None]
    L = np.array([-.35 * f[0] - .4 * r[0], -.35 * f[1] - .4 * r[1], .85])
    L /= np.linalg.norm(L)
    sh = (.45 + .3 * N[:, 2] + .45 * np.clip(N @ L, 0, 1)) * (.35 + .65 * col[:, 0])
    c = np.clip(c ** 2.2 * sh[:, None] * 1.5, 0, 1) ** (1 / 2.2)
    img = np.full((H * ss, S * ss, 3), 128, np.uint8)
    o = np.argsort(-Z[t].mean(1))
    pts = (np.stack([x, yy], -1)[t] * 8).astype(np.int32)
    cc = (c * 255).astype(int)
    for i in o:
        cv2.fillConvexPoly(img, pts[i], tuple(int(v) for v in cc[i]), cv2.LINE_AA, 3)
    img = cv2.resize(img, (S, H), interpolation=cv2.INTER_AREA)
    cv2.putText(img, f"{n} {len(T)} tris {int(X.max() - X.min())}x{int(P[:, 2].max())} cm", (6, 16), cv2.FONT_HERSHEY_SIMPLEX, .45, (255, 255, 255), 1, cv2.LINE_AA)
    pics.append(img)
while len(pics) % a.cols:
    pics.append(np.full_like(pics[0], 60))
s = np.concatenate([np.concatenate(pics[i:i + a.cols], 1) for i in range(0, len(pics), a.cols)])
cv2.imwrite(a.out, cv2.cvtColor(s, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
