[Русский · машинный перевод](WATER.ru.md)

<!-- archive -->

# Water: how it works, how to use it

Owner: water team. Code `Source/DinoHunter/Water`, shaders `Shaders/WaterSim.usf` (compute) and `Shaders/Water.ush` (look), scripts `Scripts/water`, `Scripts/ue/water`, assets `/Game/Water`.
Status and measured numbers: see the end.

## For other teams: `UDinoWaterSubsystem` (`#include "Water/DinoWater.h"`, `UDinoWaterSubsystem::Get(this)`)
The name is not `UWaterSubsystem`: the engine's own Water plugin has that header name. World centimetres, cm/s everywhere. All calls are cheap, do nothing on dry ground or far from the camera.

| Call | When |
|---|---|
| `AddDisturbance(Location, Radius, Strength, Velocity)` | EVERY FRAME for every leg, tail, body part that cuts the surface, also when it stands still: the river flows round it, small rings leave it. Radius of the part, Strength 1 = a leg of that radius, Velocity of the part. Makes rings, bow wave, wake, foam, and spray above about 0.7 m/s relative to the current |
| `Splash(Location, Radius, Speed, Direction)` | once when a foot, a body or a bullet comes down into water. Speed = impact speed (step of a walking Triceratops 200-300, running 400-600, falling body 500 with Radius 80). Direction = way of travel |
| `AddImpulse(Location, Radius, HeightCm, Foam)` | single ring: a drop from a muzzle, a leaf, -0.5..-3 cm |
| `AddTremor(Location, Strength, Radius)` | a heavy step shakes puddles and shores. Strength 1 = step of an adult Tyrannosaurus 10 m away; scale by distance yourself |
| `AddTrample(Location, Radius, Direction, Strength, Wet)` | every foot fall and lying body on plants; Wet = blood or water, alpha channel |
| `WaterAt(P)` -> `FDinoWaterPoint` {bWater, SurfaceZ, Depth, Flow, Shore, Riffle}, `SurfaceAt`, `DepthAt`, `FlowAt` | queries, any thread after loading. SurfaceZ without the ripples (a few cm). Depth is also given just outside the shore as a negative number |
Tests: `SetManual(true)` + `Step(dt)` run the water by hand (picture sequences), `SetFocus(P, true)` fixes the simulation centre, `SetTestWind`. Console: `dino.Water.Wind`, `dino.Water.Ripples 0|1|2`, `dino.Water.Caustics`.

## For materials
- `/Game/Core/RT_Trample` as in NATURE_PARAMS.md. 60 m, 1024, centre `TrampleOrigin` (cm), size `TrampleSize` (cm), both set by the subsystem: `uv = (P.xy - TrampleOrigin.xy) / TrampleSize + 0.5`. RG = push direction (springs back in ~14 s), B = flattening (~1.5 min), A = wet (~14 min).
- `/Game/Core/RT_Ripples` RG = height (m), velocity. It is TOROIDAL: `uv = frac(P.xy / 5120)` with wrap addressing, valid within 24 m of the camera, no origin needed. Puddle materials: slope = difference of two taps 5 cm apart / 0.10 m.

## A map with water
1. `python Scripts/water/build_water.py` reads `Source_Assets/world/maps.npz` + `height.npy` (and `scatter/rocks.npz`) -> `Source_Assets/water/water_*.dmesh` + `Content/Data/water.bin`. Run it again after every terrain change.
2. `python Tools/ued.py --sb <x> run Scripts/ue/water/place_water.py --args '{"map": "/Game/World/L_Reserve"}'` imports the meshes and puts one `ADinoWater` actor into the map (or updates it).
`Content/Data/water.bin` must be shipped with the packaged game (non-asset directory `Data`).

## How it is made
- Ambient waves: spectra in 256^2 tiles through an inverse FFT each frame: long wind waves (17.3 m tile), short ones (3.07 m), river turbulence (4.1 m). Wind sea = JONSWAP for 700 m of fetch + tail that needs wind to exist. Each tile stores slope and slope^2; the mips keep what a pixel cannot show, the material turns it into roughness: that is the glitter road in low sun.
- Current: the surface is cut into soft cells of 2.7 and 4.3 m, each drifts with its own current for ever (no two-phase flow map, so no pulsing).
- Ripples: 1024^2 window of 51.2 m, exact dispersion relation (FFT, propagate, inverse FFT), carried by the current, absorbed at the shore: rings of several crests, Kelvin wakes, standing waves behind boulders come out of the physics.
- Caustics: 768^2 photons refracted by the waves and splatted.
- Everything else (foam, ice, rain rings, mud, colour) is in `Water.ush`. Rain rings are analytic. Ice grows from the shore with `IceCover` by the plate mask in `T_WaterIce_C` (alpha = distance to the next open lead).

## Look (25 December): what the material does and why
Everything is in `DWaterShade` (Shaders/Water.ush); after an edit run `Scripts/ue/water/make_water_material.py --args '{"only":["M_Water","M_WaterNear"]}'` (needed only when inputs change; an edited .ush alone is recompiled at the next start of a game or editor).
- **The engine does not dim the bed by Fresnel** (`EvaluateWaterVolumeLighting`: transmittance above water is multiplied by 1) and fades `ColorScaleBehindWater` to 1 when the water is thinner than 50 cm along the view. Sunlit sand came through at full brightness at 3 degrees: that was the white lake.
  So ALL dimming goes into the absorption: we compute the wanted transmittance `want` = bed colour x light nets x 0.62 (1/n^2 and inner bounces) x (1 - Fresnel to the eye) x (1 - Fresnel of the sun) x exp(-extinction x true path) and turn it into the coefficients that give exactly this over the path the engine will use (`eng`, `tot`).
- **Refraction is real**: `DWBed` follows the refracted ray to the bed (scene depth without water, 2 steps, at flat angles the water map) and the picture is fetched there. The path in the water is depth / cos(refracted), never more than 1.5 x depth. Things in front of the water and the edge of the picture reduce the bend.
- Extinction per metre: lake absorb 0.50 0.17 0.24, scatter 0.005 0.009 0.010; river 0.38 0.31 0.60 / 0.012 0.012 0.008 (material parameters LakeAbsorb, LakeScatter, RiverAbsorb, RiverScatter).
- The bed: cobbles of `/Game/Ground/Textures/T_riverbed_CH` (tiles 3.4 and 5.3 m) near the shore and in the river, dark silt from ~2-16 m off the shore of the lake, only where the scene lies on the terrain (legs and boulders stay clean).
- **Sun glitter**: GGX has a far too long tail; at flat view it turned everything below the sun white. The roughness is limited where a bell curve of facets would not mirror the sun. Calm water is almost a mirror (roughness 0.09).
- Foam needs riffle AND speed (> 0.3 m/s), sits on the crests of the standing waves and always keeps the threads of the photograph (`DW_FOAM`): no white sheets. Boulders leave foam only in water faster than 0.35 m/s (DinoWater.cpp).
- Rain rings: slope factor in `DWaterShade` (1.9); they need something dark or bright to mirror, over plain grey sky they stay faint.
- `has_pixel_animation` is on, so TSR does not smear rings and glitter.
- Pictures: `python Scripts/water/views.py <outdir> L8 Ls8 R17.8a L17wS "L8-x=console command"`: many views, hours, weathers in one game run (needs Nature/NatureTour.cpp, -LookTour). `dino.Water.TestMaterial <far> <near>` swaps the material in the game to compare look and cost.
