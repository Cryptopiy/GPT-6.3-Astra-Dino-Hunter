"""Play the rifle in the real game and cut the clip into sheets. Waits its turn when the memory of the project is taken.

    python Scripts/fp/clip.py out_name [--sb fpa | --packaged] -- <game args without -Record>
    python Scripts/fp/clip.py out_name --cut 3.2 5.0 [--fps 15] [--cols 6] [--w 400] [--crop x0,y0,x1,y1]    sheet of an existing clip

Clips land in Work/fp/clips/<out_name>.mp4, sheets beside them."""
import argparse, subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]; D = R / "Work/fp/clips"

def cut(name, t0, t1, fps, cols, w, crop, out=None):
    import cv2, numpy as np
    c = cv2.VideoCapture(str(D / f"{name}.mp4")); f = c.get(5); ims = []
    n = int(round((t1 - t0) * fps)) + 1; want = [int(round((t0 + i / fps) * f)) for i in range(n)]
    c.set(1, want[0]); at = want[0]
    for k in want:
        while at < k: c.grab(); at += 1
        ok, im = c.read(); at += 1
        if not ok: break
        if crop: H, W = im.shape[:2]; im = im[int(crop[1] * H):int(crop[3] * H), int(crop[0] * W):int(crop[2] * W)]
        im = cv2.resize(im, (w, im.shape[0] * w // im.shape[1]), interpolation=cv2.INTER_AREA)
        cv2.putText(im, f"{k / f:.2f}", (5, 18), 0, .5, (0, 0, 0), 3); cv2.putText(im, f"{k / f:.2f}", (5, 18), 0, .5, (255, 255, 255), 1); ims.append(im)
    while len(ims) % cols: ims.append(np.zeros_like(ims[0]))
    S = np.vstack([np.hstack(ims[i:i + cols]) for i in range(0, len(ims), cols)])
    p = D / f"{out or name}_{t0:05.2f}.png"; cv2.imwrite(str(p), S); print(p, S.shape)

if __name__ == "__main__":
    av = sys.argv[1:]; k = av.index("--") if "--" in av else len(av)
    a = argparse.ArgumentParser(); a.add_argument("name"); a.add_argument("--sb", default="fpa"); a.add_argument("--packaged", action="store_true")
    a.add_argument("--cut", type=float, nargs=2); a.add_argument("--fps", type=float, default=15); a.add_argument("--cols", type=int, default=6); a.add_argument("--w", type=int, default=400); a.add_argument("--crop"); a.add_argument("--shot", action="store_true")
    o = a.parse_args(av[:k]); D.mkdir(parents=True, exist_ok=True)
    if o.cut: cut(o.name, *o.cut, o.fps, o.cols, o.w, [float(x) for x in o.crop.split(",")] if o.crop else None); sys.exit()
    cmd = [sys.executable, "Tools/game.py"] + (["--packaged"] if o.packaged else ["--sb", o.sb]) + ["--"] + av[k + 1:] + [f"-Shot=Work/fp/clips/{o.name}.png" if o.shot else f"-Record=Work/fp/clips/{o.name}"]
    sys.path.insert(0, str(R / 'Tools')); from slot import our_gb, commit_free_gb
    # One place in the queue of game.py; the memory it asks for (10 of our 20 GB) may still be settling when the slot is ours, so give it a moment instead of losing the place.
    import game, contextlib
    argv = cmd[2:]; note = "sb:" + ("packaged" if o.packaged else o.sb) + " game " + " ".join(av[k + 1:]); t = time.time()
    while True:
        with game.Slot("ue", note):
            w = time.time()
            while (our_gb(fresh=True) > 9.7 or commit_free_gb() < 9) and time.time() - w < 45: time.sleep(2)
            if our_gb(fresh=True) <= 9.9:
                keep, game.Slot = game.Slot, lambda *a, **q: contextlib.nullcontext(); sys.argv = ["game.py"] + argv
                try: rc = game.main()
                except SystemExit as e: rc = e.code
                finally: game.Slot = keep
                print("exit", rc); sys.exit(rc if isinstance(rc, int) else 0 if rc is None else 1)
        if time.time() - t > 3000: print("gave up waiting"); sys.exit(97)
        time.sleep(5)
