[Русский · машинный перевод](GAME_DESIGN.ru.md)

<!-- archive -->

# Game design: how the hunt works (contract for all gameplay code)

Source of truth for content: TASK.md sections 2-5. This file says who does what in code. All rules are systems; nothing is triggered by "player entered a zone",
nothing appears or disappears in view.

## Areas (folders in Source/DinoHunter/, one owner each)
| Area | Owner team | Holds |
|---|---|---|
| Core | coordinator | shared headers: `DinoTypes.h`, `DinoStimulus`, `DinoRandom`, stubs' interfaces. Do not edit, ask |
| Capture | capture | command line scenes, recorder, cameras, event log |
| World | terrain | `UWorldMapSubsystem`: heights, water, surfaces, zones |
| Foliage | foliage | `ADinoForest`: instances, trunks, cover |
| Nature | nature | time, weather, seasons, wind, light level |
| Water | water | surfaces, ripples, splashes, trample texture |
| Dino | animal teams | `ADinosaur`, anim, body and wounds, species data |
| AI | ai | senses, needs, herds, navigation, ecosystem |
| Hunter | hunter | player pawn, movement, rifle logic, ballistics, scope, autopilot |
| Fx | fx | tracks, blood, impacts, dust, breath, wound shading |
| Sound | sound | playback, beds, occlusion, silence around a predator |
| UI | ui | menu, hints, journal, trophy view, camp |
| Game | coordinator | game mode, start-up, scenes glue |

## The hunter
Eye height 1.62 m standing, 1.05 crouched, 0.35 prone. Speeds 1.4 walk (default), 2.6 jog, 5.0 sprint (stamina), 0.9 crouch, 0.4 prone. Wading slower with depth, stops at 1.3 m. Slopes over 42 degrees slide. Head movement: small, natural, never sickening.
Keys: WASD move, mouse look, Shift sprint / hold breath while aiming, C crouch, X prone, Space step over/up (vault up to 0.9 m), RMB aim, LMB fire (hold after the shot to stay on target; the bolt is cycled when LMB is released), R press in one cartridge (again and again), wheel = scope magnification 3-9x while aiming, F look at the rifle, E examine (track, blood, trophy, camp things), Q let a pinch of dry grass fall to see the wind, J journal, Esc menu, F1 key hints.
Rifle: 4 in the magazine + 1. Muzzle velocity 890 m/s, 11.7 g bullet, G7 BC 0.28, zero at 150 m, real drop, drag, wind drift. Recoil lifts the view and settles. Sway depends on stance, heart rate, breath, wind. Holding breath: 6-8 s calm, then worse.
Noise the hunter makes (dB at 1 m, before surface factors): crouch step 28, walk 40, jog 52, sprint 60, brushing bushes +8, water +10, bolt 55, cartridge 40, shot 160. Quiet stalking over moss, loud over gravel, dry leaves (autumn), crusted snow.
Scent: always, stronger when hot from running; carried by the wind.
Visibility: size by stance, movement speed, contrast (sky line behind, light), cover between.
Death: trampled, gored, bitten: short fall to the ground, sound fades, dark, wakes in camp next morning.

## Ballistics and wounds
The bullet flies as a simulated projectile (sub-stepped), can hit leaves (tiny deflection), trunk (stops), water, ground, animal. On an animal: exact entry point on the skin, then the path through the body in bind space: skin/armour, muscle, bones, organs from `organs.json`, with energy loss, expansion, possible exit. Ankylosaur armour: osteoderms stop or deflect flat hits; soft parts are neck underside, belly, legs, eyes.
Result = physiology, not hit points: brain or upper spine: drops at once; heart: runs on 5-15 s then falls; lungs: 20-90 s, laboured breath, pink froth; liver: minutes; gut: long, needs tracking; leg: limps, slower; blood volume falls with the open wounds, speed and alertness fall with it, a wounded animal may lie down in cover and get up again when approached. All numbers scale with body mass: one good shot kills any species, a bad one does not.
`FDinoShotRecord` keeps the whole path (points, organs, energy) for the trophy view.

## Animals
Each individual: species, sex, age (calf/subadult/adult/old), size, mass, coat variant (normal, dark, pale, rare), scars, and character: boldness, caution, curiosity, sociability, stamina, reaction time; all from the seed.
Needs (0..1): hunger, thirst, rest, safety, company, comfort (wind, cold, heat), curiosity. Needs change with time, activity, weather. Choice = utility of (need x how good the known place is x time of day habit of the species x distance x danger memory), with hysteresis and noise. Group members decide for themselves; an animal that wants to go starts to walk and calls, others follow with their own delay if company or the same need pulls them; old ones weigh more. No fixed route, no patrol points.
Daily habits, senses and reactions per species: TASK.md section 3 table (places, hours, main sense, reaction).

### Senses
- Hearing: `UDinoStimulusSubsystem::EmitNoise`. Level at the ear = source - 20 log10(d) - absorption by vegetation - wind direction effect; heard if above the masking noise (wind, rain, river near by) plus the species threshold and the animal's attention. Gives a direction with an error, a type guess.
- Smell: scent puffs leave the hunter (and carcasses, blood, predators) every half second, drift with the wind of that moment and spread. Concentration at the nose above the species threshold = certain and frightening. Swirling wind near cliffs and in the forest at low wind.
- Sight: angular size x contrast x light x fog x cover along the line x movement, inside the field of view of the species, collected over time, more when attentive. Some species see mainly motion.
### Alarm
Suspicion 0..1 rises with evidence, falls with calm (time constant by character). Steps with visible behaviour: calm; attentive (head up, chewing stops, looks, turns ears/nose towards it, maybe walks a few steps to see better); alarmed (stiff, alarm call, herd bunches, calves go inside); flight or attack. It may fall back at every step. Others notice posture, calls and running with their own delay (0.2-2.5 s). A belief "danger is about there, of this kind, this sure" is kept and fades. False alarms happen (falling branch, thunder, another animal).
Flight: away from the believed danger, along passable ground, towards cover or open ground as the species likes, vigour by fear, breaks up around trees, stops to look back, regroups by contact calls.
Memory: places of shots, blood and death are avoided for hours (fades with time); a fleeing group is itself noise and a sight for the neighbours.
Weather: rain, wind, river mask sounds and wash out tracks and scent; fog and night shorten sight; snow and cold push animals to lower ground and sheltered forest, heat to water and shade.
### Encounters that must grow out of the rules (TASK.md section 4)
The Tyrannosaurus smells carcasses and blood from far downwind and comes to feed, also on the hunter's kill; small life falls silent around it; its steps shake puddles. Ceratopsians defend themselves when surprised near or with calves: warning first, then a straight charge that cannot turn sharply and stops at big trunks. A shot sends flocks off in an arc that may cross the hunter. Deinonychus follow a lone hunter behind cover, out of curiosity and hunger, and leave when stared at or hurt. The Tyrannosaurus hunts herds.

## Performance rules
60 animals live at once. Near (< 120 m or visible large) full tick; middle: thinking 2-4 per second; far: 1 per second, moves along paths without animation. AI budget 2 ms on the game thread, animation on workers.
All randomness from `FDinoRandom` streams made from the seed, fixed time step in recordings: same seed + same input = same hunt.
