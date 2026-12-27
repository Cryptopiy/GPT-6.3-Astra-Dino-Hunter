"""Writes the shots file of the test level: python Assets/understory/shots.py out.json [set ...]   sets: plants close forest autumn winter wind"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LINE = eval(re.search(r"LINE = (\[.*?\])", (HERE / "scenes.py").read_text(encoding="utf-8"), re.S).group(1))


def light(pitch, yaw, sun, color, angle, sky, tint, fog, fogc, bias):
    c = lambda v: "(R=%d,G=%d,B=%d,A=255)" % tuple(int(255 * q) for q in v)
    return [f"SET DirectionalLightComponent Intensity {sun}", f"SET DirectionalLightComponent RelativeRotation (Pitch={pitch},Yaw={yaw},Roll=0)", f"SET DirectionalLightComponent LightColor {c(color)}",
            f"SET DirectionalLightComponent LightSourceAngle {angle}", f"SET SkyLightComponent Intensity {sky}", f"SET SkyLightComponent LightColor {c(tint)}", f"SET ExponentialHeightFogComponent FogDensity {fog}",
            "SET ExponentialHeightFogComponent FogInscatteringLuminance (R=%g,G=%g,B=%g,A=1)" % fogc, f"SET PostProcessVolume Settings (bOverride_AutoExposureBias=True,AutoExposureBias={bias})"]


GREY = light(-55, -40, 2.2, (1, 1, 1), 25, 1.6, (1, 1, 1), 0.0, (.2, .2, .2), 0.0)
MORN = light(-24, 163, 4.6, (1, .88, .66), 1.5, 1.7, (.90, 1, .93), .04, (.20, .26, .13), 0.3)
SET_ = light(-9, 172, 6.0, (1, .74, .46), .8, 1.7, (.86, .92, 1), .01, (.50, .34, .22), 0.4)
DUSK = light(-12, 160, 1.6, (1, .72, .66), 4, 2.4, (.74, .83, 1), .02, (.20, .25, .40), 0.6)
SIZE = dict(SwordFern_A=(205, 100), SwordFernDead_A=(190, 45), LadyFern_A=(160, 85), Bracken_A=(190, 108), Crozier_A=(30, 20), Huckleberry_B=(230, 135), VineMaple_A=(380, 225), Blueberry_A=(125, 62), Willow_A=(400, 265),
            Willow_B=(270, 170), WillowBare_A=(400, 265), Sorrel_A=(60, 18), Bunchberry_A=(50, 16), Moss_A=(62, 16), MeadowGrass_A=(150, 108), MeadowGrass_D=(150, 122), BunchGrass_A=(140, 90), Reed_A=(210, 142), ReedDead_A=(230, 130),
            Yarrow_A=(60, 56), Lupine_A=(80, 74), Buttercup_A=(45, 36), Daisy_A=(30, 19), Clover_A=(45, 16), Herb_A=(45, 30), Herb_B=(40, 12), AspenLeaves_A=(110, 8), Litter_A=(100, 4), DeadBranch_A=(200, 42), Cone_A=(12, 5),
            Sedge_A=(120, 52), GrassTuft_B=(80, 32), HuckleberryBare_B=(230, 135), MeadowGrassDead_A=(150, 85), LadyFernDead_A=(150, 38), SwordFern_B=(160, 75), SwordFern_C=(110, 50), SwordFern_D=(180, 90), BrackenDead_A=(150, 40), Huckleberry_A=(120, 92))


def plant(n, season="Summer", weather="Clear", tag="", pitch=4, fov=20):
    import math
    i = LINE.index(n)
    w, h = SIZE[n]
    ext = max(w, h * 16 / 9) * 1.08
    d = ext / 2 / math.tan(math.radians(fov / 2))
    y, zc = 180000 + 600 * i, h * .5
    return {"name": f"{n}{tag}", "pos": [-d * math.cos(math.radians(pitch)), y, zc + d * math.sin(math.radians(pitch))], "look": [0, y, zc], "fov": fov, "season": season, "weather": weather, "exec": GREY}


def main():
    out, want = sys.argv[1], sys.argv[2:] or ["plants", "close", "forest", "autumn", "winter"]
    S = []
    if "plants" in want:
        S += [plant(n, "Winter" if "Dead" in n or "Bare" in n else "Summer", pitch=20 if n in ("Sorrel_A", "Moss_A", "Bunchberry_A", "Herb_B", "Clover_A", "AspenLeaves_A", "Litter_A") else 4) for n in LINE]
        S += [plant(n, "Autumn", tag="_autumn") for n in ("Bracken_A", "SwordFern_A", "VineMaple_A", "Huckleberry_B", "Blueberry_A", "MeadowGrass_A", "Reed_A", "Willow_A")]
    for w in want:
        if w in LINE:
            S.append(plant(w))
    y = 180000
    if "close" in want:
        S += [{"name": "close_fern", "pos": [-75, y - 62, 95], "look": [0, y - 30, 40], "fov": 45, "season": "Summer", "exec": GREY},
              {"name": "close_fern_wet", "pos": [-75, y - 62, 95], "look": [0, y - 30, 40], "fov": 45, "season": "Summer", "weather": "Rain", "exec": GREY},
              {"name": "macro_fern_wet", "pos": [-42, y - 62, 72], "look": [-8, y - 40, 48], "fov": 40, "season": "Summer", "weather": "Rain", "exec": GREY},
              {"name": "back_fern", "pos": [-120, y - 20, 45], "look": [0, y - 10, 45], "fov": 45, "season": "Summer", "exec": light(-22, 170, 7, (1, .9, .7), 1, 1.2, (1, 1, 1), 0, (.2, .2, .2), 0)}]
    if "forest" in want:
        F = {"season": "Spring", "weather": "Rain", "exec": MORN}
        S += [{"name": "forest", "pos": [0, 0, 95], "look": [330, 5, 38], "fov": 62, **F}, {"name": "forest_left", "pos": [60, 5, 80], "look": [190, -105, 32], "fov": 50, **F},
              {"name": "forest_dry", "pos": [0, 0, 95], "look": [330, 5, 38], "fov": 62, "season": "Summer", "weather": "Clear", "exec": MORN}, {"name": "forest_walk", "pos": [420, 30, 165], "look": [1200, 180, 90], "fov": 75, "season": "Summer", "exec": MORN},
              {"name": "forest_gpu", "pos": [420, 30, 165], "look": [1200, 180, 90], "fov": 75, "season": "Summer", "warm": 90, "exec": MORN + ["ProfileGPU"]}]
    if "autumn" in want:
        A = {"season": "Autumn", "exec": SET_}
        S += [{"name": "autumn", "pos": [0, 60000, 150], "look": [700, 60040, -20], "fov": 62, **A}, {"name": "autumn_close", "pos": [70, 59960, 100], "look": [260, 59960, 25], "fov": 50, **A}]
    if "winter" in want:
        W = {"season": "Winter", "exec": DUSK}
        S += [{"name": "winter", "pos": [0, 120000, 150], "look": [600, 120000, 20], "fov": 62, **W}, {"name": "winter_ferns", "pos": [20, 119960, 110], "look": [260, 119800, 20], "fov": 52, **W}]
    if "wind" in want:
        S += [{"name": "wind", "pos": [0, 60000, 150], "look": [700, 60040, -20], "fov": 62, "season": "Autumn", "weather": "Storm", "exec": SET_, "repeat": 4, "every": 20}]
    Path(out).write_text(json.dumps({"out": "_scratch/understory/shots", "defaults": {"hour": 12, "warm": 60, "weather": "Clear", "season": "Summer"}, "shots": S}, indent=0))
    print(len(S), "shots")


main()
