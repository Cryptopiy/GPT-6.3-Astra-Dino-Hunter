"""python Scripts/ground/pairs.py : Pairs/ground_* from the last check pictures (Work/ground/gpu/<label>_*.png, 2560x1440)"""
import sys
from pathlib import Path
from PIL import Image
R = Path(__file__).resolve().parents[2]
def put(name, ref, game):
    a = Image.open(R / ref).convert("RGB"); g = Image.open(R / game).convert("RGB"); a.thumbnail((1920, 1920), Image.LANCZOS); g.thumbnail((1920, 1080), Image.LANCZOS); a.save(R / f"Pairs/ground_{name}_ref.png"); g.save(R / f"Pairs/ground_{name}_game.png"); print(name, a.size, g.size)
if __name__ == "__main__":
    F, A, W = sys.argv[1:4]
    for n, r, g in (("meadow", "References/world/meadow_summer.png", F + "_002.png"), ("aspen", "References/world/aspen_summer.png", F + "_001.png"), ("trail", "Style/02.png", F + "_007.png"), ("forest", "References/world/oldforest_morning.png", F + "_006.png"),
                    ("gravelbar", "References/ground/place_gravelbar.png", F + "_009.png"), ("camp", "References/camp/morning.png", F + "_004.png"), ("lake", "References/ground/place_shore.png", F + "_005.png"), ("river_autumn", "Style/03.png", A + "_003.png"), ("snow", "References/ground/place_snow.png", W + "_007.png")): put(n, r, g)
