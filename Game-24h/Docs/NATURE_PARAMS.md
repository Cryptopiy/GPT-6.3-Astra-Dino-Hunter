[Русский · машинный перевод](NATURE_PARAMS.ru.md)

<!-- archive -->

# MPC_Nature: names are fixed, every outdoor material reads them

Scalars (0..1 unless noted)
- `Season` 0..4 continuous: 0 = start of spring, 1 = start of summer, 2 = start of autumn, 3 = start of winter, 4 = 0.
- `SpringTint` fresh yellow-green of new leaves; `AutumnTint` 0 green .. 1 full autumn colour; `LeafFall` 0 all leaves .. 1 bare deciduous trees; `GrassDry` 0 green .. 1 straw; `FernDead` 0 .. 1 rusty bracken.
- `SnowCover` 0 none .. 1 deep; `Frost` thin rime; `IceCover` ice on still water from the shore inwards; `Wetness` surfaces wet from rain; `Puddles` water standing in hollows; `Rain` current rain intensity; `SnowFall` current snowfall.
- `WindSpeed` m/s (0..20); `WindGust` 0..1 current gust; `WindPhase` seconds, integrated wind time (so changing speed never jumps).
- `Daylight` 0 night .. 1 full day; `SunElevation` degrees; `GameSeconds` seconds.
- `TrampleSize` world size in cm of the trample/disturbance texture.
Vectors
- `WindDir` (x, y, 0, 0) unit vector, direction the wind blows TO; `SunDir` xyz towards the sun; `CameraPos` xyz of the player camera; `TrampleOrigin` xy world position of the trample texture centre.
Render targets (global textures set by code): `/Game/Core/RT_Trample` RGBA16F: RG = push direction, B = flattening 0..1 (recovers slowly), A = wet/blood; `/Game/Core/RT_Ripples` RG = height, velocity of water ripples around the camera.
