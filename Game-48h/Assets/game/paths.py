"""Default camera paths for -Camera=Free, the time-lapse and the menu. Format: Docs/status/game.md.
Positions are metres in the frame of the viewpoint of the place: X ahead, Y right, Z up from the eye of the viewpoint;
"eye" replaces Z by the height above the ground.   python Assets/game/paths.py
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "DinoHunter/Content/DinoData/paths"
K = lambda t, x, y, eye, look, fov, focus=0: dict(t=t, pos=[x, y, 0], eye=eye, look=look, fov=fov, **({"focus": focus} if focus else {}))
P = {
    # The bank of the cove: from the ferns to the open water, then up to the peaks.
    "Lake": dict(handheld=0.12, keys=[K(0, -9, -5, 1.1, [60, 4, -3], 58), K(10, -3, -2, 1.5, [120, 6, 2], 62), K(20, 3, -.2, 1.6, [300, -6, 16], 63), K(30, 9.2, -1.3, 1.45, [600, -20, 48], 60)]),
    # Low over the gravel along the current, rising over the bends.
    "River": dict(handheld=0.12, keys=[K(0, -14, 6, 1.2, [60, 6, -2], 66), K(10, 4, 3, 2.0, [120, 2, 0], 68), K(20, 24, 0, 4.5, [220, 0, 0], 70), K(30, 46, -4, 9.0, [420, 10, 0], 66)]),
    # A walk between the trunks close to the ferns.
    "OldForest": dict(handheld=0.25, keys=[K(0, -8, 0, 0.7, [12, 1, -1], 58), K(10, -1, 1, 1.0, [22, 2, 0], 60), K(20, 6, 1, 1.5, [32, -2, 3], 62), K(30, 12, -1, 1.9, [40, 0, 9], 64)]),
    # Along the slope past the white stems, the valley opens.
    "AspenSlope": dict(handheld=0.18, keys=[K(0, -10, -8, 1.3, [40, 0, 0], 60), K(12, 0, 0, 1.8, [90, -10, 4], 64), K(22, 10, 6, 3.5, [200, -30, 6], 66), K(30, 18, 9, 6.0, [400, -60, 20], 64)]),
    # Through the grass and flowers toward the mountains.
    "Meadow": dict(handheld=0.15, keys=[K(0, -12, 3, 0.45, [30, 0, 0], 56), K(12, 2, 1, 0.8, [80, 0, 3], 60), K(22, 14, -1, 1.7, [200, 0, 14], 62), K(30, 22, -3, 3.4, [500, 0, 50], 60)]),
    # Around the camp by the fire, then to the lake behind it.
    "Camp": dict(handheld=0.15, keys=[K(0, -6.4, 3.2, 1.35, [7.3, -.6, -.4], 58), K(12, -2.6, .4, 1.3, [8, -.8, -.4], 60), K(22, 1.9, -1.9, 1.35, [40, 2, -1], 62), K(30, 5.4, -3.2, 1.6, [300, 6, 14], 62)]),
    # Hours and seasons fly past, the camera only breathes.
    "LapseLake": dict(handheld=0.0, keys=[K(0, -.35, -.45, 1.62, [300, -14, -14], 63), K(30, .55, .35, 1.56, [300, -5, -11], 60)]),
    "LapseRiver": dict(handheld=0.0, keys=[K(0, -.5, -.4, 1.75, [260, 4, -14], 72), K(30, .6, .5, 1.65, [260, 12, -10], 69)]),
    "LapseMeadow": dict(handheld=0.0, keys=[K(0, -.5, -.6, 1.5, [400, -6, 2], 62), K(30, .6, .6, 1.45, [400, 6, 8], 59)]),
    "LapseOldForest": dict(handheld=0.0, keys=[K(0, -.4, -.25, 1.55, [40, -.8, -4.5], 65), K(30, .5, .25, 1.5, [40, .8, -3.6], 62)]),
    "LapseAspenSlope": dict(handheld=0.0, keys=[K(0, -.4, -.4, 1.7, [200, -6, -12], 68), K(30, .5, .4, 1.65, [200, 4, -8], 65)]),
    "LapseCamp": dict(handheld=0.0, keys=[K(0, -.15, -.2, 1.22, [60, .2, -4.4], 64), K(30, .1, .1, 1.16, [60, 1.2, -4.2], 62)]),
    # Behind the main menu: an endless slow drift on the bank.
    "Menu": dict(handheld=0.075, loop=True, ease=False, keys=[
        K(0, -.62, -.26, 1.53, [300, -24, -23], 66),
        K(30, .11, -.65, 1.67, [300, -27, -20], 64),
        K(60, .70, .29, 1.52, [300, -33, -19], 65),
        K(90, -.12, .59, 1.42, [300, -29, -23], 67),
        K(120, -.62, -.26, 1.53, [300, -24, -23], 66)]),
}
OUT.mkdir(parents=True, exist_ok=True)
for name, p in P.items():
    d = dict(space="view", loop=False, ease=True, above_ground=True)
    d.update(p)
    (OUT / f"{name}.json").write_text(json.dumps(d, indent=1), encoding="utf-8")
print(len(P), "paths in", OUT)
