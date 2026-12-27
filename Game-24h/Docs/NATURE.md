[Русский · машинный перевод](NATURE.ru.md)

<!-- archive -->

# Sky, light, weather, seasons, time (Source/DinoHunter/Nature)

`UNatureSubsystem` (world subsystem, state and rules) + `ANatureDirector` (actor with every light, sky, cloud, fog, post process and particle component).
In a game world the director appears by itself unless the map holds a DirectionalLight or `-NoNature` is given. Do not put own lights, fog, sky or an unbound post process into outdoor maps.
Start values from the command line: `-Hour= -Weather= -Season= -Seed=`.

## C++
```cpp
#include "Nature/NatureSubsystem.h"
UNatureSubsystem* N = UNatureSubsystem::Get(this);
N->SetHour(17.5f); N->SetWeather(EDinoWeather::Rain, 90.f /*blend s, 0 = at once and the ground is already wet*/); N->SetSeason(2.4f); N->SetSeasonType(EDinoSeason::Autumn);
N->SetWeatherMix(EDinoWeather::Rain, EDinoWeather::Clear, 0.45f);            // frozen in between: sun through the last rain (Style/06)
N->StartTimelapse(6.f, EDinoWeather::Fog, -1.f /*keep season*/, 12.f /*seconds*/, 0 /*extra days*/); N->IsTimelapse();
N->SetTimeScale(12.f);  N->SetAutoWeather(true);  N->TriggerLightning(yaw, metres);
FVector Wind = N->GetWindAt(P);          // m/s, blows TO, gust fronts travel, calmer and swirling under crowns
float   L = N->GetLightLevelAt(P);       // 0 black .. 0.12 full moon .. 0.35 dusk .. 1 day
N->GetVisibility() /*m*/, GetRainNoise(), GetWindNoise() /*0..1*/, GetBackgroundDb(P), GetTemperature() /*C*/, GetCanopy(P), GetMistAmount(), GetSurface().SnowCover, GetFlash()
N->OnLightning (at the flash), N->OnThunder (when the sound arrives, 340 m/s; Strike.Distance, .Strength, .Ground)
```
`UDinoStimulusSubsystem::WindProvider` is set to `GetWindAt` at begin play.
Console: `dino.Hour 17.5`, `dino.Weather Storm [blend s]`, `dino.WeatherMix Rain Clear 0.45`, `dino.Season Autumn|2.4`, `dino.TimeScale 12`, `dino.Timelapse 6 Fog -1 12`, `dino.Lightning [yaw] [m]`, `dino.EV +0.5`, `dino.FxDensity 0..1`, `dino.LightningShadows 0|1`.

`dino.Stage Mist 0.6 Fog 0.0006 SunTurn 4 Warm -2900 SnowCover 0.5 Wind 0.5`: the air of a staged scene (C++ `SetStage`, works in Shipping): any field of FNatureLook, SunTurn = degrees added to the azimuth of sun and moon, Warm = kelvin on the white balance (minus = bluer), SnowCover, IceCover, Frost, Wetness. Values replace those of the weather until the next call; `dino.Stage` alone = normal. A calm lake that mirrors the forest: `Wind 0.5 Gusts 0.1`.

## Time and seasons
- Clock: 12 game seconds per second. One game hour = 5 minutes, 20 minutes of hunting = 4 hours of light, a day = 2 hours; use the camp fire to skip.
- Sun rises at yaw 110, noon 12.4 h at yaw 180 (45 deg summer, 28 winter), sets at yaw 250. Rise/set: spring 6.25/18.55, summer 4.85/19.95, autumn 6.15/18.65, winter 7.45/17.35. The moon is almost full and up all night.
- `Spring` = 0.45, `Summer` = 1.45, `Autumn` = 2.5 (peak colour), `Winter` = 3.5. Early winter as in Style/04 = 3.2.
- Ground state follows game hours: rain wets in 5 game minutes, puddles in 1-2 h, drying 2-8 h, snow +0.55 per hour of snowfall, melts by temperature. Jumps (blend 0, SetSeason) put the ground into the state that weather leaves behind.
- Same seed + same fixed time step = same wind, lightning, auto weather.

## Looking at the light (25 December)
- `python Scripts/nature/tour.py tour.json Work/lit/out --sb lit`: ONE start of the game, 20 pictures in ~100 s. Every shot has its own `place` (or `pos` [m, m, m above ground] + `rot` + `fov`), `hour`, `season`, `weather` and console commands `cmd`.
  Prints GPU ms, brightness percentiles, share of black and white pixels, average colour of the shade per picture, and makes `sheet.png`. In the game it is `-LookTour=<json>` with `-Shot -ShotEvery` (Nature/NatureTour.cpp, not in Shipping).
- `dino.Tune <Name> <Value>` changes a knob without compiling (`dino.Tune` alone = all back). Names are in the `NT("...", default)` calls of NatureDirector.cpp; `dino.Tune Look.Cover 0.6` overrides a field of FNatureLook. When a value is right, write it into the code.
- `dino.CompFlag SM_Fir df 0`: switches distance field / gi / shadow of a group of meshes, to find out who blocks light.

## How the light works now
- **Shade.** Two causes made the forest black: the crowns are closed solids in Lumen's distance fields (sky blocked by ~5 EV), and the lower limit of the auto exposure was 5 EV above what the forest measured.
  Now a part of the sky light passes the crowns (Lumen skylight leaking, tinted like light through leaves, full strength from 4 m on, so contacts stay dark) and `Shade` = canopy above the camera (nature_map, smoothed 1.6 s) opens the exposure range, warms the white balance like the "shade" setting of a camera and adds a little saturation.
- **Clear sky changes with the hour**: thin morning sky, heaps around noon, flat broken fields and coloured altocumulus in the evening (`WeatherLook(.., Hour)`). Volumetric heaps = `NfxCloudColumn/Density`; high clouds = `NfxHighCloud`, one sheet in the sky dome lit through its own thickness (almost free). `Look.Alto` 0 fibres .. 1 altocumulus. Offline preview of the sheet: `Scripts/nature/cloud_proto.py`.
- **Twilight** was magenta because the engine's ozone values are for narrow spectral lines; ours are for the sRGB primaries.
- **Shafts**: `VolumetricFogExtinctionScale` grows under crowns and at dawn. It acts only in the near 140 m, the distance stays clear.
- **Wind and TSR**: a Material Parameter Collection has no previous frame, so all swaying leaves had zero motion vectors and smeared. Every material that moves by `WindPhase` must take it from `Scripts/ue/windphase.py` (matlib, plants_lib, trees_lib do). Existing materials: `Scripts/ue/nature_windfix.py`.

`dino.Stage` also knows `Warm` (kelvin), `Tint` (+ magenta, - green; .1 is much in a green forest), `LumenTrace`, `LumenView` (cm, 20000 is normal). After a jump of the hour or weather (> .35 EV) the exposure follows 20 EV/s for 3 s (`bHurry`), so a clip does not start white or black.
Mirror of still water: white holes beside an animal are rays that pass behind it. `r.Lumen.Reflections.HierarchicalScreenTraces.RelativeDepthThickness 20` closes them (normal .005; used by style10 only: near grass is mirrored too far when it stands in front of the water).
