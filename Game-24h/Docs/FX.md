[Русский · машинный перевод](FX.ru.md)

<!-- archive -->

# Tracks, blood, effects (area Fx)

Code `Source/DinoHunter/Fx/`, shaders `Shaders/FxDecals.ush`, `Shaders/FxSprite.ush`, assets `/Game/Fx/`, sources `Scripts/fx/`, `Source_Assets/fx/`.
Nothing has to be placed in a map: both subsystems spawn their own transient actor on first use and read the weather from `MPC_Nature`.
`/Game/Fx` is loaded by path: it must be in `DirectoriesToAlwaysCook`.

## How to call it
```cpp
UDinoFxSubsystem* Fx = UDinoFxSubsystem::Get(this);          // cm, cm/s, kg, J
Fx->FootFall(Loc, Velocity, Surface, MassKg, Impact);         // Impact 0 set down softly .. 0.4 walk .. 1 full gallop. Calls the water splash and the puddle tremor itself
Fx->BulletImpact(Loc, Normal, BulletDir, Surface, EnergyJ);   // every EDinoSurface; soft ground also gets a small crater
Fx->BloodSpray(Loc, Dir, Amount);                             // 0.3 entry, 1 big exit; also puts a few drops on the ground
Fx->Breath(Nostril, Dir, Litres);                             // one breath out: man 0.6, Deinonychus 1.5, Parasaurolophus 40, Tyrannosaurus 90. Nothing in warm air
Fx->MuzzleBlast(MuzzleTransform, Smoke);                      // X = shooting direction. Smoke < 0.5 = seen through the scope: only a trace of haze, no jet, sparks, dust or needles (they would fill the lens)
Fx->Debris(Loc, Dir, Amount, bBark);  Fx->Dust(Loc, Vel, RadiusCm, Surface);  Fx->DryGrassPinch(Hand);
Fx->FallingNeedles(Around, RadiusCm, Amount);  Fx->SetFlies(Key, Center, HalfExtent, Count);  Fx->Motes(Center, RadiusCm, Count, Seconds);

UDinoTrackSubsystem* Tr = UDinoTrackSubsystem::Get(this);
FDinoTrack T; T.Species; T.AnimalId; T.bLeft; T.bFore; T.Location /* on the ground, middle of the foot */; T.Normal; T.Yaw /* walking direction */; T.Length /* cm, 0 = adult */; T.Speed /* m/s */; T.Surface; Tr->AddTrack(T);
FDinoBloodMark B; B.AnimalId; B.Location; B.Normal; B.Amount /* ml */; B.bFroth; B.Organ; B.Direction /* way of travel */; B.bSmear /* brushed off on a plant or trunk, Normal = out of the plant */; B.Surface; Tr->AddBlood(B);
Tr->DescribeTrack(*Tr->NearestTrack(P, 150), bEnglish);  Tr->DescribeBlood(*Tr->NearestBlood(P, 150), bEnglish);   // Russian by default
```
- Hunter: `bHunter = true, AnimalId = -1`. `Depth = 0` lets the subsystem decide from surface, wetness and size. Snow cover over 0.35 turns every ground into snow by itself. Rock, water, ice, wood keep no print.
- Blood marks of one animal close to each other run together: repeat `AddBlood` at the same place and the pool grows (visible growth over ~10 s).
- Camera tremble: added to the player's camera by itself (UDinoTremorModifier). For hands and rifle: `TremorOffset(P, Offset, Rot)`.
- Hooks: `TremorSink`, `SplashSink`, `TemperatureProvider`; if they are empty the Water and Nature subsystems are used when they exist in the build.
- Fire: component `UDinoFireComponent` or actor `ADinoFire`, origin in the middle of the logs ~8 cm above the ground. `Radius`, `Strength` 0 embers .. 1 .. 1.5, `Flicker()` for glowing embers and the crackle, `Poke()` = sparks. Its light is a shadow casting point light.

## How it works
- **Prints** are deferred decals with a real height field: `T_Prints_H` (atlas 4 x 4, 16 bit) from the Astra height maps; the shader marches the view ray through it, so walls hide the bottom and rims stand up; slope, sun shadow, closeness and standing water come from the same field. No two prints are equal: seed bends the outline, spreads the toes, changes depth and size.
  One material for all; the 4 numbers of a decal travel in `DecalColor`: R = picture + 32 x surface + 512 x left + seed, G = depth in cm, B = wear 0..1, A = water 0..1.
- **Ground tiles** `TA_Ground` (array, colour + height in alpha): 0 forest floor, 1 wet mud, 2 moss, 3 pressed grass, 4 turned gravel, 5 lake silt, 6 pressed snow, 7 mud pressed smooth, 8 trodden mud, 9 wood, 10 bark. Outside the print the decal is transparent, so the ground of the map shows; the rim uses the tile.
  To match the ground team's brightness change the luminance column in `Scripts/fx/tiles.py`.
- **Wear** = game hours / life + rain hours / rain life + snowfall hours / snow life, per surface (`WearAt`). Mud 60 h dry, 3 h full rain; grass 9 h; snow 48 h, 1.3 h snowfall. Up to 24 000 prints are remembered, the nearest 700 (`dino.Tracks.Max`) inside 75 m (`dino.Tracks.Distance`) are drawn. Many feet in one 1.3 m cell add a patch of beaten ground.
- **Sprites** (`UDinoSpriteComponent`): CPU simulated, sorted, one draw call, material `M_FxSprite` (premultiplied, volumetric translucent light, soft at intersections). The sheets are real 3D gas simulations (`Scripts/fx/fluid.py`, torch) rendered with light from six sides, so sun from any direction shades them correctly and shines through from behind.
- **Pieces** (clods, stones, snow, splinters, bark, leaves, needles, grass, twigs, drops, flies): instanced meshes with own simulation (drag, flutter, bounce, rest, shrink away).

- **Muzzle flash**: sprites and light last two pictures at any frame rate, 500 cd by day, 90 cd at night. The light has no volumetric scattering, no indirect light and does not touch translucency: fog, smoke and Lumen kept it for half a second, at night that was a glowing wall in the lens.

## Rebuild
```
python Scripts/fx/fluid.py burst puff breath muzzle flame     (gpu slot, 5 min)      python Scripts/fx/tex.py; tiles.py; prints.py; blood.py; leaves.py; debris.py
python Tools/ued.py --sb fx run Scripts/ue/fx_assets.py       (only: {"only":["tracks"]})
```
`prints.py` also writes `DinoPrintTable.inl` (size and depth per species): copy it with the code.
Look-dev without the editor: `python Scripts/fx/preview.py ground|species|trails|bloods|herd` runs the very `.ush` code in Direct3D 11 (seconds), pictures in `Work/fx/pv`.
Pictures from the engine: `Scripts/ue/fx_shots.py` (docstring).

## Mud (25.12, for Style/02)
Forest mud was grey under the green light of the crowns. `FX_MUD` (1.22, .99, .74) in `FxDecals.ush` tints prints and beaten ground of kind Mud; `Ground.ush` uses the same tint for the mud layer: change both together. `FFxGround.Slide` (mud .85, others 0) = walls of a print that have slid: toes with slopes instead of a black cut. Relief of beaten mud 5 -> 2.3 cm. Quick look without the engine: `python Tools/slot.py gpu -- python Work/hero/f/mud.py <name>`.
