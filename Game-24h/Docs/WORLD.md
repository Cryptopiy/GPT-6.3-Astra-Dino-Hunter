[Русский · машинный перевод](WORLD.ru.md)

<!-- archive -->

# The reserve: one map, fixed geography

Metres here; Unreal = x100. Origin = centre of the playable square. X north, Y east. Lake level Z = 0.
Playable landscape: 3024 x 3024 m (4033 x 4033 samples, 0.75 m step), X and Y from -1512 to +1512. Around it a backdrop terrain mesh
out to 12 km, cut from the same height function, no visible seam.

| Anchor | X | Y | What |
|---|---|---|---|
| Twin peaks | -5800 | -2300 (left peak as seen from the lake is ~600 m further east, right peak ~700 m further west) | two jagged grey peaks with snow streaks, left one higher: +1550 m, right +1380 m, saddle +1050 m; shape as in Style/01, 03, 04 |
| Lake | -650 | -400 | glacial lake ~950 x 650 m, irregular shore, coves, a wooded point reaching in from the east shore (the trees across the water in Style/01), shallows 0..1 m deep 10-40 m wide on the north shore, up to 25 m deep in the middle |
| View "Lake" (camera of Style/01, 04) | -165 | -260 | fern bank between two big conifers on a small shallow inlet, looks at yaw ~197 over the lake to the peaks; boulders and a forked silvery snag as in the picture |
| Camp | -120 | -470 | small flat clearing on the north shore: table, campfire, tent; lake and peaks in view |
| River | from (1400, 1300) to the inlet (-260, -60) | | broad, shallow, winding, gravel bars and islands, 25-60 m wide, 0.2-1.0 m deep, pools to 2 m; surface falls from +34 m to 0 |
| Ford, view "River" (Style/03) | 640 | 620 | shin-deep crossing between gravel bars; grassy bluff on the north-east bank at about (760, 760), +6 m above water, looks at yaw ~228 down the valley to the lake and the peaks |
| OldForest | 150 | -950 | old closed conifer forest on gentle ground, 0.9 x 1.1 km, huge trunks, ferns, muddy winding game trails, 2-3 streams running to the lake, small clearings |
| AspenSlope | 850 | -50 | sunny slope facing south-east above the river, 12-28 degrees, aspen groves with dark firs, grass and shrubs between |
| Meadow | 250 | 900 | rolling tall-grass meadows, lone trees, shallow pools, open sight lines 200-400 m |
| Ledges | -650 | 650 | forested rocky slopes with benches and small cliffs east of the lake (ankylosaur country) |

The whole playable square is a bowl: ridges rise to +180..+420 m at its edges, steeper than 45 degrees near the border on most of the rim, so the player
cannot leave; the river enters through a gap in the north-east, the lake drains through a narrow gorge in the south-west.
The sun rises at yaw 172°, culminates at yaw 213° (45° high in summer, 28° in winter), then sets at yaw 254°. The shorter arc leaves the morning light in the spruce branches left of the lake and the evening light over the ford, as in Style/01 and Style/03.

Generated data (made by `Scripts/world/`, all in `Source_Assets/world/`):
- `height.npy` float32 (4033,4033) metres, index [ix, iy] with x = -1512 + 0.75*ix, y = -1512 + 0.75*iy. `backdrop.dmesh`.
- `maps.npz`, 2017 x 2017 (1.5 m step), same index order: `water_z` (surface height, nan if dry), `depth`, `flow_x`, `flow_y` (m/s), `shore` (signed distance to water edge, m, negative in water),
  `stream`, `trail` (distance to the nearest game trail, m), `slope` (deg), `moisture`, `canopy` (planned crown cover 0..1), and zone weights 0..1:
  `z_oldforest, z_youngforest, z_aspen, z_willow, z_meadow, z_gravel, z_rock, z_marsh, z_camp`.
- `scatter/*.npz` instance lists (position, yaw, scale, variant) for trees, shrubs, logs, rocks.
- `Content/Data/world.bin`: the same maps packed for the game (surface type, depth, cover, zones) used by AI, footsteps and tracks.
