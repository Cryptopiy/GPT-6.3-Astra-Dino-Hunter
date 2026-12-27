[Русский · машинный перевод](DINO_RIG.ru.md)

<!-- archive -->

# Dinosaur rig contract (same for all seven species)

Space: metres, X forward, Y left, Z up, origin on the ground under the hip joints. Bind pose: neutral standing pose of the side reference, left and right symmetric,
feet flat on Z = 0. **Every bone has identity rotation in the bind pose** (axes = body axes), only positions differ. So a component space rotation of a bone IS its change from the bind pose.

Bones (parents before children; counts may differ by species, names may not):
```
root (0,0,0)
 hips                                   centre between the hip joints
  spine_01 .. spine_04                  from the hips forward, spine_04 = chest over the shoulders
   neck_01 .. neck_0N                   N = 3 (Triceratops) .. 6 (Gallimimus)
    head                                joint at the back of the skull
     jaw, eye_l, eye_r, lid_l, lid_r    lid = upper eyelid, rotates about Y to close
   throat                               soft part under the neck (breathing, calls)
   shoulder_l/r > upperarm_l/r > lowerarm_l/r > hand_l/r > finger_l/r      walking fore feet: hand = metacarpus from the wrist, finger = the toe group
                                        theropod hands: finger_l/r plus finger2_l/r (and finger3 for Deinonychus, Gallimimus)
  belly                                 soft part, breathing and sway
  tail_01 .. tail_10
  thigh_l/r > shin_l/r > foot_l/r > toes_l/r     thigh = hip joint, shin = knee, foot = ankle, toes = ball of the foot
                                        Deinonychus also sickle_l/r (child of foot)
```
`Source_Assets/dinos/<species>/rig.json`:
```
{"species":"Triceratops","mass_kg":7500,
 "bones":[{"name":"root","parent":-1,"pos":[0,0,0],"quat":[1,0,0,0]}, ...],
 "markers":{"snout":[x,y,z],"mouth":[..],"tail_tip":[..],"toetip_l":[..],"toetip_r":[..],"fingertip_l":[..],"fingertip_r":[..],"heel_l":[..],"nostril":[..],
            "horn tips etc":[..]},
 "marker_bones":{"snout":"head","mouth":"jaw", ...}}
```
Files per species in `Source_Assets/dinos/<species>/`: `rig.json`, `body.dmesh` (skinned game mesh, material slots Body, Head, Eye, Horn/Claw, Mouth, Feathers as needed), textures `T_<Species>_<Slot>_{C,N,ORM,H}.png`,
`organs.json` (heart, lungs, brain, spine, big arteries, bones as ellipsoids/capsules: bone name, centre, axes in metres in bind space), `physics.json` (ragdoll bodies).
Species folder names: triceratops, parasaurolophus, trex, deinonychus, pachycephalosaurus, ankylosaurus, gallimimus.
In Unreal: `/Game/Dinos/<Species>/SK_<Species>` etc. with Species as in the command line (`Triceratops`, `TRex`, ...).
