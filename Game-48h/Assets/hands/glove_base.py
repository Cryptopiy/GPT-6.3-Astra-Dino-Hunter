"""Glove, step 1: clean hand cage, cut lines and UV layout. Numpy plus one short Blender run for the unwrap.
    python Assets/hands/glove_base.py  ->  Assets/build/hands/glove_base.npz   (right hand; the left one is mirrored later)"""
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import meshing as M  # noqa: E402
import rig as RG  # noqa: E402
from rig import BUILD, FINGERS, IDX  # noqa: E402

CUFF_X = -7.2      # the glove ends here, under the sleeve


def part(W, *bones):
    w = np.zeros(len(W))
    for n, i in IDX.items():
        if any(n == b or n.startswith(b + "_") for b in bones):
            w += W[:, i]
    return w


def dorsal(rig, W):
    """Smooth field of the back-of-the-hand direction (each finger has its own)."""
    D = np.einsum("nk,kj->nj", W, rig.G0[:, :3, 2])
    return D / np.linalg.norm(D, axis=1, keepdims=True)


def landmarks(rig, P, W, D, N):
    tip, web = {}, {}
    for f in (*FINGERS, "thumb"):
        G = rig.G0[IDX[f + "_03"]]
        w = part(W, f + "_03")
        tip[f] = int(np.argmax(np.where(w > 0.5, (P - G[:3, 3]) @ (G[:3, 0] * 0.99 + G[:3, 2] * 0.12), -1e9)))
    for a, b in zip(FINGERS[:-1], FINGERS[1:]):
        wa, wb = part(W, a + "_01"), part(W, b + "_01")
        c = 0.5 * (rig.G0[IDX[a + "_01"], :3, 3] + rig.G0[IDX[b + "_01"], :3, 3])
        k = np.minimum(wa, wb) > 0.12
        web[a, b] = int(np.argmax(np.where(k, P[:, 0], -1e9)))
    wt, wi = part(W, "thumb_01", "thumb_02"), part(W, "index_metacarpal", "index_01")
    k = np.minimum(wt, wi) > 0.10
    web["thumb", "index"] = int(np.argmax(np.where(k, P[:, 0] - 0.15 * np.abs(P[:, 2] + 1.6), -1e9)))
    return tip, web


def main():
    rig = RG.Rig("r")
    P, q, _, W = rig.skin()
    keep = (P[q][:, :, 0].min(1) > CUFF_X - 1.5)
    q = q[keep]
    u, inv = np.unique(q, return_inverse=True)
    P, W, q = P[u], W[u], inv.reshape(-1, 4)
    A = M.adjacency(len(P), q)
    D = dorsal(rig, W)
    N = M.vnormals(P, M.tris(q))
    # nails, tendons and skin folds do not show through leather
    s = (N * D).sum(1)
    nail = np.zeros(len(P))
    for f in (*FINGERS, "thumb"):
        G = rig.G0[IDX[f + "_03"]]
        x = (P - G[:3, 3]) @ G[:3, 0]
        nail += part(W, f + "_03") * np.clip((s + 0.25) / 0.4, 0, 1) * np.clip((x - 0.3) / 0.5, 0, 1)
    P1 = M.blur(P, A, 14, 0.5, np.clip(nail, 0, 1))
    P1 = M.taubin(P1, A, 6)
    # flat straight border of the cuff
    N = M.vnormals(P1, M.tris(q))
    tip, web = landmarks(rig, P1, W, D, N)
    print("tips", {k: P1[v].round(1).tolist() for k, v in tip.items()})
    print("webs", {k: P1[v].round(1).tolist() for k, v in web.items()})
    s = (N * D).sum(1)
    E, fe = M.edges(q)
    border = np.unique(E[np.bincount(fe.ravel()) == 1])
    rad = border[np.argmin(P1[border, 1])]
    uln = border[np.argmax(P1[border, 1])]
    cost = lambda e: 1 + 30 * (0.5 * (s[e[:, 0]] + s[e[:, 1]]) - 0.10) ** 2
    cut = {}
    cut["contour"] = M.path(P1, q, [rad, tip["thumb"], web["thumb", "index"], tip["index"], web["index", "middle"], tip["middle"], web["middle", "ring"], tip["ring"], web["ring", "pinky"], tip["pinky"], uln], cost)
    print("contour", len(cut["contour"]), "length", round(float(np.linalg.norm(np.diff(P1[cut["contour"]], axis=0), axis=1).sum()), 1), "quads", len(q))
    np.savez(BUILD / "glove_cage.npz", P=P1, q=q, cut=np.stack([cut["contour"][:-1], cut["contour"][1:]], 1))
    bl = HERE / "blender_uv.py"
    r = subprocess.run(["blender.exe", "-b", "-t", "4", "--factory-startup", "--python", str(bl), "--", str(BUILD / "glove_cage.npz"), str(BUILD / "glove_uv.npy")], capture_output=True, text=True, errors="replace")
    print("\n".join(x for x in r.stdout.splitlines() if "UV" in x or "Error" in x), r.returncode)
    quv = np.load(BUILD / "glove_uv.npy")
    np.savez(BUILD / "glove_base.npz", P=P1, q=q, W=W, quv=quv, s=s, D=D, cut=cut["contour"], tip=np.array([tip[f] for f in (*FINGERS, "thumb")]),
             web=np.array([web["index", "middle"], web["middle", "ring"], web["ring", "pinky"], web["thumb", "index"]]))
    picture(P1, q, quv)


def picture(P, q, quv):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1000, 1000), "white")
    d = ImageDraw.Draw(im)
    for f in quv:
        d.polygon([(float(a) * 1000, float(b) * 1000) for a, b in f], outline=(60, 60, 60))
    im.save(BUILD / "glove_uv.png")


if __name__ == "__main__":
    main()
