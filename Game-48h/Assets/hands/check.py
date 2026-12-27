"""Independent check of the exported file: rebuilds both hands from anims.bin (parent-relative bones, linear skinning of the finished glove)
and measures them against the distance fields of the rifle in every frame. python Assets/hands/check.py [clip ...]"""
import json
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "solver")]
import clips as CL  # noqa: E402
import contact as C  # noqa: E402
import fields as FL  # noqa: E402
import rig as RG  # noqa: E402
from contact import ten  # noqa: E402

torch.set_grad_enabled(False)


def mats(x):
    M = np.tile(np.eye(4), (*x.shape[:-1], 1, 1)).reshape(-1, 4, 4)
    M[:, :3, :3] = CL.unquat(x.reshape(-1, 7)[:, :4].astype(float))
    M[:, :3, 3] = x.reshape(-1, 7)[:, 4:]
    return M.reshape(*x.shape[:-1], 4, 4)


def world(L, parent):
    G = L.copy()
    for b in range(1, L.shape[1]):
        G[:, b] = G[:, parent[b]] @ L[:, b]
    return G


def main():
    doc = json.loads((RG.BUILD / "anims.json").read_text())
    data = np.fromfile(RG.BUILD / "anims.bin", np.float32).reshape(-1, doc["stride"])
    lay, nb = doc["layout"], len(doc["parent"])
    F, hands = FL.Fields(), {s: C.Hand(s) for s in "rl"}
    sc = {n: i + lay["scalars"] for i, n in enumerate(doc["scalars"])}
    first = {}
    for n, c in doc["clips"].items():
        d = data[c["first"]:c["first"] + c["frames"]]
        first[n] = (d[0], d[-1], c)
        if sys.argv[1:] and n not in sys.argv[1:]:
            continue
        R = mats(d[:, :7])
        st = C.state(len(d), lift=d[:, sc["bolt_lift"]], slide=d[:, sc["bolt_slide"]], trig=d[:, sc["trigger"]])
        cart = mats(d[:, lay["cart"]:lay["cart"] + 7])
        cart[d[:, sc["cart_visible"]] < 0.5, :3, 3] = (0, 300, 0)
        line = f"{n:15s}"
        for s in "rl":
            o = lay["arm_" + s]
            G = world(mats(d[:, o:o + nb * 7].reshape(len(d), nb, 7)), doc["parent"])
            X = RG.lbs(hands[s].rig, ten(np.linalg.inv(R)[:, None] @ G), hands[s].tP, hands[s].tW)
            s2 = {k: v for k, v in st.items() if k[0] != "_"}
            if s == "r":
                s2["cart"] = ten(cart)
            D = torch.stack(list(F.rifle(X, s2).values())).amin(0)
            pen = (-D.amin(1) * 10).cpu().numpy()
            # smoothness: largest change of speed of the finger tips between frames, in the space of the rifle
            tip = X[:, [hands[s].pads[f + "3"][0] for f in RG.FINGERS]].cpu().numpy()
            acc = np.linalg.norm(np.diff(tip, 2, axis=0), axis=-1).max() if len(d) > 3 else 0
            line += f" | {s}: deepest {pen.max():5.2f} mm (frame {int(pen.argmax())}), frames over 1 mm {int((pen > 1).sum())}, jerk {acc * 10:.1f} mm"
        r = json.loads(str(np.load(CL.OUT / f"{n}.npz")["report"]))
        g = [v for s in r.values() for k, v in s["gap"].items()]
        print(line + f" | largest gap of an active pad {max(g) if g else 0:.2f} mm", flush=True)
    # clips that share a state must meet
    ref = {"carry": first["idle"][0], "aim": first["aim_hold"][0], "load": first["reload_round"][0], "run": first["run"][0]} if len(first) > 15 else {}
    skip = [sc[k] for k in ("cocked", "cart_visible", "case_visible")] + list(range(lay["cart"], lay["arm_r"]))
    for n, (a, b, c) in first.items():
        for x, s in ((a, c["from"]), (b, c["to"])) if not c["loop"] and ref else ():
            e = np.abs(np.where(np.isin(np.arange(len(a)), skip), 0, x - ref[s])).max()
            if e > 0.02:
                print("state", s, "is not met by", n, "difference", round(float(e), 3))


if __name__ == "__main__":
    main()
