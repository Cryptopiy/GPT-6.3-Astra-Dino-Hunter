[Русский · машинный перевод](DINO_ANIM.ru.md)

<!-- archive -->

# Living movement of the dinosaurs

One procedural solver for all seven species, no animation assets. Plain C++ (`Source/DinoHunter/Dino/Anim/DinoSolver*, DinoParams.cpp, DinoDeath.*, DinoMath.h`), used unchanged by the game and by the offline tool.
Unreal side: `UDinoMotion` (component, the only header other code needs: `Dino/Anim/DinoMotion.h`) and `UDinoAnimInstance` (own proxy, runs on animation workers).

## Use it
```cpp
Motion->Setup(EDinoSpecies::TRex, Body, /*size*/1.05f, Seed, TEXT(""));   // once; last argument "_calf" = rig of the young; sets the anim instance, scales the mesh component, sets tick order
Motion->Teleport(Location, YawDeg);
Motion->SetMove(DirXY * SpeedCmPerSec, Urgency);                // keep it filled; zero = stop
Motion->SetFacing(Yaw);                                         // turn on the spot, or sidestep/back off while SetMove goes elsewhere; ClearFacing()
Motion->SetGaze(Point); Motion->SetAlert(.8f); Motion->SetCrouch(1); Motion->SetLimp(Leg, .6f);
FDinoActionParams P; P.Time = 12; Motion->PlayAction("graze_low", P);   // Time = seconds in the loop, 0 = until StopAction
Motion->Hit(Dir, 1.f, &Where);  Motion->Die(Dir, /*bSink*/false);
Motion->OnEvent.AddUObject(...);                                // footfalls, bites, calls, body falls, settled
UDinoMotion::SetWorldGround(World, MakeShared<MyGround>());     // terrain, once per world: struct MyGround : dino::Ground { Height(x,y), Water(x,y) }, cm, thread safe
```
- It moves the OWNER actor (origin = ground under the hips, yaw only). The mesh component must sit at the actor without offset. Speeds: `WalkSpeed() RunSpeed() MaxSpeed()`, `TurnRadius(v)`, `BrakeDistance(v)`.
- `SetMove` may jump, the body does not: start delay with weight shift, limited acceleration, braking for turns, slower uphill/downhill and in water. Without `SetWorldGround` animals walk on a plane.
- Leg numbers: 0 hind left, 1 hind right, 2 fore left, 3 fore right.
- Death: `Die` collapses with the current momentum; `bSink` = bled out, goes down in ~4 s, then relaxes. The actor follows the body. After `Settled` nothing is computed any more.
- Needs `Content/Data/dinos/<species>_rig.json` (skeleton, markers, contact hull): **run `python Scripts/dinoanim/measure.py <species>` after every change of joints or shape of a model**. The game warns if mesh and file differ.

## How it works (order of one frame)
1. `Move` (game thread, ~1 us): root motion. 2. `Animate` (worker): actions -> gait -> feet -> ball/toe path -> body -> leg IK -> gaze, neck -> tail -> face -> pose.
- **Gait**: stride length = `stride_k * Froude^0.3 * hip height`, frequency = speed / stride, duty = 1 - swing time * frequency, also limited by the reach of the legs, so running gets its flight phase by itself. Fore feet follow the hind feet by `lag` (walk 0.21 lateral sequence, trot 0.46, gallop 0.42), the pair by `split` (0.5; gallop 0.16). Each leg is an oscillator coupled to the master phase; legs lift early when they get too long.
- **Feet** are locked in the world from touch-down to lift-off, roll over the toe tip at the end (`toe_off`), fly to the place that is right for the middle of the next stance (predicted from speed, acceleration, turning), clear steps, avoid edges, lift higher in water.
- **Leg IK**: metatarsus angle from leg angle and compression, then thigh and shin analytically; the reach never gets fully straight, so no knee pops. Hips and chest go down softly when a foot needs more length.
- **Body**: pelvis and chest each ride on their own pair of feet (height, sway, roll, yaw from the leg phases, landing impact spring); spine blends between. Head is held against a copy of the body without the rhythm (`steady`), neck = weighted least squares IK; `reach` actions bring the mouth to a point, the chest goes down (quadrupeds) or the body tips (bipeds) if the neck is too short. Tail = damped spring chain with ground contact.
- **Death** (`DinoDeath.cpp`): articulated rigid bodies (extended position based dynamics, 0.002 s substeps) on the same ground function; muscle stiffness fades per group (weak side fore leg, hind, other side, neck, tail). This is used instead of a Chaos ragdoll: it starts from the exact pose and speed, needs no collision geometry, does not jitter, costs ~0.3 ms while falling and nothing after settling.

## Tuning without recompiling
`Content/Data/dinos/<species>_motion.json`: `species`, `quad` (walks on four), `heavy` 0..1, `params` {name: value}, `actions` (overrides or new ones; `null` removes one). Everything not listed comes from `Params::Auto(hip height, heavy, quad)` in `DinoParams.cpp`.
Names, units: list `DINO_PARAMS` in `DinoSolver.h`. Most useful: `v_walk v_run v_max` m/s, `acc brake` m/s2, `turn0` deg/s, `stride_k`, `tsw_walk tsw_run` swing seconds, `track_walk` foot distance from the middle line, `lift_walk`, `crouch_*`, `bounce_*`, `sway roll yaw`, `steady nod`, `head_f` head speed Hz, `snap` 1 = bird-like head, `tail_f0 tail_f1 tail_z` tail stiffness base/tip Hz and damping, `reach_x reach_pitch reach_crouch` grazing posture, `lie_hip lie_chest` (printed by measure.py), `gal_fr0/1` gallop, `biped_fr0/1` running on two legs, `act_speed`, `knee_out` degrees the knee swings outwards while the hind leg is folded (long legs beside a deep belly, 0 = off), `fall_tail` stiffness left in the tail of a dead animal (0.002 limp, 0.25 a stiff ostrich dinosaur tail).

## Actions
`Content/Data/dinos/actions_common.json`, keys over control channels (list `DINO_CHANNELS` in `DinoSolver.h`): degrees, lengths in hip heights, `rx` relative to the resting mouth, `rz` above ground or water.
| for | actions |
|---|---|
| all | graze_low (= graze) browse_high (= browse) drink eat chew sniff_ground sniff_air listen alarm alarm_call call rumble snort shake yawn stretch crouch scratch lie (= rest) sleep wallow get_up stumble |
| Triceratops | threat paw charge_pose horn_thrust rub (scratch = rub for the big ones) |
| Ankylosaurus | tail_swing hunker paw threat rub |
| Parasaurolophus | rear_up trumpet paw rub |
| Pachycephalosaurus | head_push flank_butt |
| Deinonychus | pounce bite feed (= eat) |
| TRex | bite feed (= eat) rub |

`graze_low browse_high drink feed bite` take `Target` (world point for the mouth). Looped: graze_low browse_high drink sniff_* listen alarm threat charge_pose hunker rear_up head_push feed rest sleep scratch rub (play their end part on StopAction; `get_up` ends lie/sleep/wallow). A new action replaces the running one; every channel has a top speed, so interrupting never pops (a resting giant still needs ~2 s to stand). `hold` actions stop the animal (rear_up, rest, sleep, paw, scratch, rub).
Event names: bite sip water_touch sniff call alarm_call rumble snort shake scratch rub scrape impact swing leap land rear slam tear swallow stumble chest_down body_down stand.

## Test it
Offline, no Unreal, seconds per try (`Work/anim/` = output):
```
python Scripts/dinoanim/build.py                         compile the solver (sandbox anim, or "main") into Work/anim/dinotest.exe
python Scripts/dinoanim/run.py trex walk,turn,die --view side,q --t 2 6 --n 12 --sum --graph
```
Scenarios: `Scripts/dinoanim/scenarios.json` and `act_<action>`. On a loaded PC use the warm worker: `python Scripts/dinoanim/daemon.py &`, then `bash Scripts/dinoanim/d.sh build | run ... | py file.py`.
In the game (real mesh, real renderer, bones as the engine used them): `python Tools/ued.py --sb anim run Scripts/ue/anim_standins.py` once, then `python Scripts/dinoanim/game_test.py trex,triceratops walk,up,die --view q`. Game switch behind it: `-DinoAnimTest=<scenario.json>`.
Script keys: `t`, `walk run max` (factor of the own speed), `vel [m/s, heading]`, `heading`, `face`, `gaze [x,y,z]`, `urgency alert crouch effort limp`, `act side speed strength time target`, `stop`, `hit [x,y,strength]`, `die [x,y] mode side`. Ground: `flat | slope deg dir | steps h w | hills h w`, `depth` of water (m).
