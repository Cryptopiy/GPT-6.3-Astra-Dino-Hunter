"""Copies the best pictures of Work/lit into Pairs/light_<name>_ref.png / _game.png."""
import shutil, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
P = {"lake_morning": ("Style/01.png", "final/lake_morning"), "forest_morning": ("References/world/oldforest_morning.png", "final/forest_morning"), "noon_lake": ("References/world/sky_clear_noon_lake.png", "final/noon_lake"),
     "sunset_river": ("Style/03.png", "final/sunset_river2"), "blue_hour": ("Style/04.png", "finalw/w_bluehour"), "night_forest": ("Style/05.png", "final/night_forest"), "night_lake": ("References/world/sky_moon_lake.png", "final/night_lake"),
     "rain_lake": ("References/world/sky_rain_lake.png", "final/rain_lake"), "storm": ("References/world/sky_storm_lake.png", "final/storm_meadow"), "night_storm": ("References/world/forest_rex_storm.png", "fin2/night_storm"),
     "snow_lake": ("References/world/sky_snowfall_lake.png", "finalw/w_snow_lake"), "fog_meadow": ("References/world/sky_fog_meadow.png", "fin2/fog_meadow"), "fog_river": ("References/world/river_dawn_fog.png", "fin2/fog_river"),
     "trex_shade": ("Pairs/trex_ridge_ref.png", "rex/rex3"), "deinonychus_shade": ("Style/06.png", "dei/dei0")}
for n, (r, g) in P.items():
    f = R / "Work/lit" / (g + ".png")
    if not f.exists(): print("missing", n, g); continue
    shutil.copy(R / r, R / f"Pairs/light_{n}_ref.png"); shutil.copy(f, R / f"Pairs/light_{n}_game.png"); print(n)
