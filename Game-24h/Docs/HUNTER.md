[Русский · машинный перевод](HUNTER.ru.md)

<!-- archive -->

# The hunter: movement, rifle logic, ballistics, scope, bullet camera, autopilot

Code `Source/DinoHunter/Hunter/`, shader `Shaders/HunterScope.usf`, tuning `Content/Data/hunter.json`, tests `Scripts/hunter/`. No assets of its own.

| File | Holds |
|---|---|
| `HunterTypes.h` | `FHunterInput`, `FRifleAnimState`, enums, `FHunterConfig`, `FHunterOptions`, `FHunterRifleGeometry` |
| `HunterPawn` | `ADinoHunterPawn` (ACharacter): eye, head motion, steps, noise/scent/visibility, rifle pose, examine, hurt, death, waking, bullet camera |
| `HunterMovement` | speeds, slopes, wading, vault |
| `HunterRifle` | rifle as a pure state machine (no world) |
| `HunterMoves` | pose, weight, jolts and swing of the rifle in the view, data in `Content/Data/fp/moves.json`, see Docs/FP_ANIM.md |
| `HunterBody` | stamina, heart, breath, sway (no world) |
| `HunterBallistics` | G7/G1 solver, `UHunterBulletSubsystem` (flying bullets, delayed sounds) |
| `HunterScope` | scene view extension that draws lens, tube, reticle, surroundings, hurt look, fades |
| `HunterAutopilot` | plays through `FHunterInput`, see "The autopilot" below |
| `HunterRoute` | short ways on a 1.15 m grid round trunks, water, steep ground, bushes at eye height |
| `HunterSight` | what an eye really gets of an animal: two depth pictures 112x112 (animal alone, animal in the wood), only for the autopilot |
| `HunterEnv` | the only file that includes headers of World, Water, Foliage, Nature, Capture. Every one is optional (`__has_include`): **touch `HunterEnv.cpp` after a new area lands** |
| `HunterTest` | test range, stand-in animal, scripted input, number tests |

## Use
- Game mode: `DefaultPawnClass = ADinoHunterPawn::StaticClass()`, any `APlayerController`. Then `PlaceAt(feet, yaw)`. `CampFeet`, `CampYaw` = where he wakes.
- Autopilot: `Pawn->SetDriver(MakeShared<FHunterAutopilot>(EDinoAutoPlay::Hunt))`; `SetDriver(nullptr)` = keyboard again.
- Interface: delegates `OnMenu, OnJournal, OnHints, OnWindTest, OnExamine(FHunterExamine), OnDied, OnWoke`; `Looking()` = what E would take now; `SetControl(false)` while a menu, journal or trophy view is open.
  Options: change `FHunterConfig::Get().Options` (sensitivity, invert, bullet camera, fov, head motion, keys), then `SaveUser()` writes `Saved/hunter_user.json` (same sections `options`, `keys` as `hunter.json`, wins over it).
- Things that can be examined: an actor with the tag `Examine` within 2.6 m (kind Prop), dead animals 4.2 m, tracks and blood 3.3 m.
- Attacks: `TakeHit(By, ImpulseCmPerS, Severity)`, severity adds up, 1 kills; health comes back in 150 s. `Frighten(0..1)` pulse, `Shake(0..1)` heavy steps near by.
- Death: 1 s fall, fade, 5.2 s later he lies in camp, `UNatureSubsystem` is set to 6:40 clear, `OnWoke`, gets up in 5.7 s. Sound fades with it (primary volume).
- Animals read `Visibility()` (size by stance x movement x light; 1 = standing man walking by day), noise through `UDinoStimulusSubsystem`, scent kind `Hunter`.
- Events: `shot, hit, miss, player_hurt, player_death, wake, stage` (autopilot thoughts).

## Units and view space
View space: X forward, Y right, Z up, cm, origin = eye of the hip camera. Rifle space as in `Docs/RIFLE.md`: root at the grip, +X muzzle.
`Anim.RifleInView` already contains pose, sway, lag, recoil. Meshes attach to `RifleRoot`, which follows it. `ShowStandIn(false)` removes the boxes. `SetRifleGeometry` with ocular centre, clear ocular radius,
muzzle and ejection port of the real model: the lens drawn by the shader is the projection of exactly this ocular, so the model must have it there.
`bScoped` = the main view is the scope picture: first person meshes hidden (RifleRoot visibility is switched, not propagated: hide yours when `bScoped`).

## Rifle phases
`Ready, Trigger, Recoil, BoltUp, BoltBack, BoltOpen, BoltForward, BoltDown, LoadReach, LoadPress, LoadReturn, DryFire, Inspect`, `PhaseTime` 0..1, lengths in `hunter.json` `rifle`.
- Several cartridges in a row: LoadPress goes straight to the next LoadReach, LoadReturn only after the last one. `LoadBlend` (part of `WorkBlend`) turns the port to the eye.
- Shot at the end of Trigger. Recoil stays while the button is held; the bolt starts when it is released. After the last round the bolt stays open; R loads, LMB closes it, next LMB clicks.
- R opens the bolt, one cartridge per press (presses queue up). A live round in the chamber is caught and goes into the magazine first (`bCaughtFromChamber`, short LoadReach). Full magazine: the fifth is laid into the chamber. Bolt closes 0.85 s after the last cartridge or at once with RMB/LMB.
- Moments for sounds and effects: `OnRifle(EHunterRifleEvent, rifle transform)`. Case leaves at 88 % of BoltBack, cartridge is stripped at 30 % of BoltForward, pressed in at 70 % of LoadPress.
- Sprint is refused during a moving bolt or a loading hand, and holds an open bolt open. Bolt work is possible on the eye; the picture shakes and shadows.
- The pawn plays all rifle, step and breath sounds itself through `UDinoSoundSubsystem` (names of Docs/AUDIO.md). If the sound team takes them over: remove them in `OnGun` and `Steps`.

Surroundings of the scope (25.12, for Style/10): `HunterScope.usf` ScopePS lifts them by 1.45 and opens the shadows with a warm share of the air colour; what is seen there depends on the place, so style10 stands between trunks and ferns.

## The autopilot (25 December, second version)
States: Search, Glass, Stalk, Adjust, Setup, Shoot, After, Trail, Overlook, Approach, Trophy, Hide, Watch, Danger (+ Walk, Follow, ReloadShow). Every change is a `stage` event with the thought in plain words.
- **First sight.** In a Hunt scene he knows a direction (error 6 deg) and a poor distance (x0.8-1.2) of the nearest animal, as a noise would give it. Search: eyes there; line closed -> walks to a place with a view.
- **Share.** Nobody aims at or stares at what cannot be seen: `FSeen::Share` = open part of the silhouette. Source: `HunterSight` (every 0.16 s one animal in turn while recording, 0.5 s in a live game), between two measurements or without a renderer the estimate
  `Visible()` (9 points of the body x trunks, ground, `CoverAlong` x1.5, `FHunterEnv::Grass`). The forest list alone is far too kind: a T. rex behind drooping spruce boughs had 0.69 and nothing of it was in the picture.
  Needed: 0.42 for the look through the scope and the first shot, falls to 0.25 after 32 s of stalking, 0.26 for an animal that is hit. Less -> Adjust (a few steps) or Stalk; `FindSpot` takes 60 places by estimate and really looks from the best 8.
- **Aim.** One raise: minimum 1.1 s up, 2.1 s pause after lowering. The shot needs 1.35-2.1 s of a still reticle (x0.9 when urgent), eye offset < 0.30, reticle inside the zone, free lane. Not more than two shots from one place at an animal that stands and shows less than 60 %: then closer.
- **After the shot** the eye stays in the glass (6 s with a good view, 3.2 s with a bad one, 11 s while it runs), shoots again when it can; then Trail with the eyes up, first blood gets a stop, later marks a glance; deep water: ford, else Overlook (glasses the other bank).
- **Danger.** Faces the animal, a trunk over 24 cm within 9 m goes between them, shot if there are 1.2-2 s, dodge below 1.15 s, turns after it. Eyes never leave it.
- **Test:** `python Scripts/hunter/auto_clips.py Work/aut/x trex,tri,para,galli:9,deino,anky --many` = all scenes in ONE start (40 s of game = about 30 s), per scene a sheet and a table second by second (state, distance, share, scope, thoughts). `-AutoLog` writes the `[eye]` lines it reads.
- **Stand.** Before the first frame of a Hunt scene (`TakeStand`) he is put on the best of up to 26 measured places within 19 m (34 m when less than 30 % of the animal is open), facing it with 4-11 deg error. Open line over 62 % at the place itself: nothing moves. The log says `stand: ...`.
- **In the wood** (share 0.4-0.85) he shoots as soon as the animal walks or after 1.6 s, instead of stalking away from the open line; crouches only when the measured share from down there is as good; holds on the haunch when the shoulder stays hidden.
- **Measured** (40 s clips, 960x540, seeds in `auto_clips.py`; share >= 0.3 on screen / shots): T. rex night OldForest 86 % / 4 (shots 4.8 s, 7.2, charge 7.3-18 s on screen behind a trunk, 15.1 at 14 m, 36.4), Triceratops River 84 % / 3, Parasaurolophus Lake 99 % / 5,
  Ankylosaurus Ledges 91 % / 4, T. rex Meadow evening 71 % / 3, Gallimimus Meadow 40 % / 1 (the flock is gone after 11 s), Deinonychus AspenSlope 61 % / 0, Ankylosaurus winter Stream 41 % / 2.
- **Weak:** raptors: stands 4 s in the open in the glass and he does not fire (zone too strict for a small body); leaves at the lens up to 2-3 s when he stops beside a bush; after a flock has fled he walks on without an aim; at under 10 m he still goes to the scope.

