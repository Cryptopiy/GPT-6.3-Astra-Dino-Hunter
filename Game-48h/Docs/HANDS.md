[Русский · машинный перевод](HANDS.ru.md)

<!-- archive -->

# Hands of the hunter: meshes, skeleton, animation file

Owner: `hands` (Assets/hands). Consumer: `weapon` (C++). The FORMAT below is fixed; the content of the clips gets better with every rebuild, so
load the names and counts from the JSON and never hard-code them.

## Assets

| Asset | What |
|---|---|
| `/Game/Rifle/Hands/SKM_ArmR`, `SKM_ArmL` | skinned arm: glove, sleeve, snap button; material slots `glove`, `sleeve`, `snap` |
| `/Game/Rifle/Hands/M_Glove`, `M_Sleeve`, `M_Snap` | read `MPC_Dino` (wetness, rain, snow) by themselves |
| `Assets/build/hands/anims.json` + `anims.bin` | all clips (also copied to `DinoHunter/Content/RifleData/`, loose files, please stage that folder) |

Both arm components are attached to the first-person camera with an IDENTITY relative transform: component space = camera space (X forward, Y right,
Z up, cm, origin = eye). Do not scale them. Shoulders are far below the picture, no cut end is visible at 60-75 degrees field of view.

## Skeleton (69 bones per arm, the suffix is `_r` or `_l`)

`root` (camera) > `upperarm` > `upperarm_twist_01/02`, `lowerarm` > `lowerarm_twist_01/02`, `hand` > `index_metacarpal` > `index_01` > `index_02` > `index_03`
(same for `middle`, `ring`, `pinky`), `thumb_01` > `thumb_02` > `thumb_03`. Correctives: `index_02_half` (half of the bend), `index_02_out` (knuckle), `index_02_in`
(inner fold). They are ordinary bones and are baked into the clips; whoever moves fingers by code must recompute them (`Assets/hands/rig.py`, `fk_hand`).
Frames: X toward the child, Z = back of the hand, Y = Z x X. Positive turn about Y bends a finger on both hands.

## anims.json

```
{ "version": 1, "fps": 60, "stride": <float32 per frame>, "bin": "anims.bin",
  "bones_r": ["root","upperarm_r",...], "bones_l": [...], "parent": [-1,0,...],
  "layout": { "rifle": 0, "scalars": 7, "cart": o, "case": o, "arm_r": o, "arm_l": o },       // offsets inside one frame, in floats
  "scalars": ["bolt_lift","bolt_slide","trigger","cocked","follower","safety","mag_ring","cart_visible","case_visible","cam_pitch","cam_yaw","cam_roll"],
  "states": { "carry": "idle", "aim": "aim_hold", "load": "reload_round", "run": "run" },
  "clips": { "bolt_aim": { "first": <first frame in the file>, "frames": 79, "loop": false, "from": "aim", "to": "aim",
                           "events": [ {"t": 0.27, "name": "bolt_up"}, ... ], "blend_in": 0.0, "blend_out": 0.0 } } }
```

`anims.bin`: little-endian float32, frame `f` of a clip starts at `(first + f) * stride`. A transform is 7 floats: quaternion x y z w, then position x y z.

| Block | Space |
|---|---|
| `rifle` | rifle in CAMERA space: put the rifle root (`Assets/rifle/rifle_parts.json`, origin in the pistol grip) there |
| `scalars` | see below |
| `cart`, `case` | cartridge being fed or loaded / fired case still held by the bolt, in RIFLE space (origin = centre of the base, +X = bullet); show only while `*_visible` > 0.5 |
| `arm_r`, `arm_l` | one transform per bone, relative to the PARENT bone, in the order of `bones_*` (`root` = identity) |

Sample at time `t`: `x = t * 60`, frames `floor(x)` and `floor(x) + 1` (wrap when `loop`, clamp otherwise), lerp positions and scalars, nlerp quaternions
(neighbouring frames never flip sign). A loop has no duplicated last frame.

Scalars: `bolt_lift` 0..1 -> 0..60 degrees about +X; `bolt_slide` 0..1 -> 0..10 cm back; `trigger` 0..1 -> 0..7 degrees; `cocked` 1 cocked, 0 fired
(cocking piece forward); `follower` 0..1 extra depression of the follower while a round is pressed in (1 = one round); `mag_ring` 0..1 of its range;
`cam_*` degrees to add to the camera (recoil, tug of the bolt), already eased, 0 at both ends.

## Clips

| Clip | from > to | What | Events |
|---|---|---|---|
| `idle` | carry, loop 6 s | breathing, small shifts of weight, fingers | |
| `walk` | carry, loop 1.10 s = two steps | play rate = speed / 1.4 m/s | `step` x2 |
| `run` | run, loop 0.70 s = two steps | rifle across the chest | `step` x2 |
| `run_in`, `run_out` | carry > run > carry | | |
| `raise`, `lower` | carry > aim > carry | shoulder, cheek, settle | `cloth`, `shoulder` |
| `aim_hold` | aim, loop 5 s | breathing is small, use `breath` below | |
| `trigger_ready` | aim > aim | first stage of the trigger; optional | |
| `fire` | aim > aim | shot at t = 0, 2.5 cm and 4 degrees of recoil | `shot`, `settle` |
| `fire_carry` | carry > carry | shot from the hip | `shot` |
| `bolt_aim`, `bolt_carry` | same state | full cycle, 1.3 s | `bolt_up`, `bolt_back`, `case_out`, `bolt_stop`, `round_in`, `bolt_forward`, `bolt_down`, `hand_back` |
| `reload_start` | carry > load | turns the rifle in, opens the bolt | `bolt_up`, `bolt_back`, `case_out`, `bolt_stop` |
| `reload_round` | load > load | one cartridge from the pocket into the magazine; repeat | `pocket`, `round_touch`, `round_in`, `click` |
| `reload_end` | load > carry | closes the bolt | `bolt_forward`, `bolt_down` |
| `inspect` | carry > carry | turns the rifle, opens, looks at the action, closes | bolt events |
| `dry_fire`, `dry_fire_carry` | aim / carry | click only | `click` |
| `scope_check` | carry > carry | hand to the magnification ring, turns it, back | `ring` |

All clips that share a state begin and end in exactly the same pose, so they can be chained without a blend. When a clip is interrupted, crossfade 0.12-0.2 s.

**Blending without losing the grip.** Do not mix the parent-relative arm transforms of clips whose rifle poses differ. Instead mix (a) the rifle in camera space,
(b) the hand in RIFLE space, `inverse(rifle) * hand` in component space, (c) the finger bones parent-relative, then rebuild upper arm and forearm with the
two-bone solution below. The same recipe is needed when you add your own sway, inertia or recoil to the rifle: move rifle, then hands with it, then rebuild the arms.
Adding the same rigid offset to the rifle component and to BOTH arm components is the cheap and also correct way (shoulders are never visible).

Two-bone solution (`arm_ik` in `Assets/hands/rig.py`): S = shoulder (component position of `upperarm` from the clip), W = wrist (new `hand`), a = |lowerarm|, b = |hand| (lengths
of the reference pose), pole p = old elbow minus the line S-W. If |W - S| > 0.985 (a + b) move S along the line. Then E = S + e a cos + p a sin. X of the bones along
the bone, Z = -p. `lowerarm_twist_02/01` take 0.33 / 0.72 of the roll between forearm and hand.

`case_out` carries `"vel"` (cm/s) and `"spin"` (degrees/s) in rifle space: hide the `case`, spawn a simulated fired case with them.

## Rebuild

```
python Assets/hands/read_dna.py                 # base body of the engine -> Assets/build/hands/body.npz
python Assets/hands/solver/fields.py            # distance fields of the rifle (run again when the rifle shape changes)
python Assets/hands/solver/grips.py [names]     # contact poses
python Assets/hands/clips.py [clip names]       # clips -> anims.json, anims.bin; prints the largest gap and penetration per clip
```
