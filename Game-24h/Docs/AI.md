[Русский · машинный перевод](AI.ru.md)

<!-- archive -->

# Minds of the animals

Code `Source/DinoHunter/AI/`, numbers `Content/Data/ai/<Species>.json` + `common.json` (units: m, m/s, degrees, real seconds, needs per game hour; every field is explained in `DinoAIParams.h`).
Nothing in this folder starts an event. An animal acts on what its own senses told it, after its own reaction time. The only places that know the true position of the hunter are the senses
(`SeeMan`, `Hear`, `Smell`), level of detail and the rule "never place an animal near or in view".

| File | Holds |
|---|---|
| `DinoEcosystem` | `UDinoEcosystem` (world subsystem): population, groups, carcasses, hunter's foot scent, level of detail, blows, arrivals, time skip |
| `DinoMind` + `DinoMindSenses/Move/Everyday/Danger/Hunt.cpp` | one mind: evidence -> beliefs, suspicion -> alarm -> decision; needs; doing it |
| `DinoAIBody` | bridge mind -> body: wanted velocity, facing, gaze, posture, one action. `FDinoPointBody` = point with mass (simulation), `FDinoActorBody` (in `DinoAILinks.cpp`) = `ADinosaur` |
| `DinoAIMap` | the reserve as animals know it: 3 m grid + 24 m places (food, drink, mud, shelter); from `UWorldMapSubsystem`, without it a synthetic stand-in with the same geography |
| `DinoNav` | ways without navmesh: cost grid per species, A* on 24 m then on 3 m inside the corridor, on workers, smoothed to curves |
| `DinoAILinks` | **the only file that includes other areas** (World, Nature, Foliage, Hunter, body of ADinosaur, Sound), each optional by `__has_include`: touch it after a new area lands |
| `DinoAISim`, `DinoAIDebug` | fast simulation, `dino.AI.Debug 1` |

## Use from the game
```
UDinoEcosystem* E = UDinoEcosystem::Get(World);
FDinoStart S;  S.bStaged = true; S.Species = ...; S.Count = 0 /*natural*/; S.Distance = 60; S.Bearing = -1000 /*in front of the hunter*/;   // or S = FDinoStart() for a normal game
E->Begin(S);            // after map, nature (hour, season, weather) and the hunter pawn are in place; seed = FDinoRandom::SetSeed
E->SkipTime(Hours);     // after resting / time lapse: animals nobody sees go where they would be, those in view stay
```
A scene only places one group; it lives as always from the first second. About 60-70 animals in 17-20 groups, one Tyrannosaurus. Nobody starts nearer than `StartClear` (170 m) or in view, except the staged group.
Console: `dino.AI.Debug 1` (task and reason, needs, suspicion, beliefs as circles of their uncertainty, ways, danger places), `dino.AI.Log 1`, `dino.AI.Reload` (json), `dino.AI.Freeze 1`.
Results of ways are taken at fixed game times (0.2 s after asking) when the engine runs with a fixed time step, so the same seed and input give the same hunt; in a free running game a late way is simply used later.

## How a mind works
- **Senses.** Sight: size x motion x light x fog x cover along the line x skyline x field of view x attention (0.45 with the head down, 0.12 asleep), collected over time (`SeenMan`); at 0.35 "something", 0.7 "a man, perhaps", 1.0 sure.
  Hearing: level at the ear against background minus `HearBelow` (how far under the noise the species still picks something out) plus own noise; direction with 6-28 degrees error, distance guessed 0.65-1.45x; each kind of noise wears off (`Habit`).
  Smell: puffs of `UDinoStimulusSubsystem` for man and predator; carcasses and herds by a long plume along the mean wind of the last minute (carcass up to `SmellFarM` = 1.5 km); foot scent of the hunter for `TrailMinutes`.
- **Evidence** sinks in after the reaction time (0.2-3 s), adds to **suspicion** (0..1, never above a cap that falls with distance) and to a **belief**: what, where, how badly known, how sure, how bad. Beliefs fade, their circle grows.
- **Mood of the others** (raised heads, alarm calls, running) counts as evidence with its own delay, but every fright counts only once: news carry the time of the first-hand cause (`CauseAt`), otherwise a herd frightens itself in circles.
- **Steps**: calm, attentive 0.20, alarmed 0.50, flight 0.80 (shifted by caution), each may fall back. `Nerves` (minutes) stay after a shot or flight: shorter feeding, more looking up, leaves sooner. `Dismissed`: looked into it, was nothing, only fresh news count.
- **Danger memory** per group: places of shots, flights, deaths; ways go round them, feeding there is avoided for about `ShotMemoryHours` game hours.
- **Needs** hunger, thirst, tiredness, mud, itch, company; utility = need x what the place offers x hour x character x noise. For something that is not here an animal makes a **plan** and sets off (calls, waits, looks back); the others join one by one or not at all; if nobody comes it returns.
  Haunts in the json = hours and places of TASK.md section 3.
- **Moving**: shared way of the leader with own lane and gap; steering by 15 directions against trunks, water, slopes, neighbours.

## Species in the code
`Defend` ceratopsian: warn (turn, snort, paw), then bluff or straight charge at `ChargeSpeed` with at most `ChargeTurn` deg/s, a trunk over 17 cm radius ends it. `TailGuard` ankylosaur: presses down, turns the tail, swings under ~7 m. `Sneak` deinonychus: freeze, slip behind
cover, shadow (ring `ShadowNear..Far`, only moves while he looks elsewhere, along his own trail when out of sight), leaves when stared at; two or more hungry bold ones may dash at his back. `Hunts` tyrannosaur: patrol, track (against the wind while the smell is there, zigzag across it when lost), stalk from down-wind,
rush `RushSeconds`, eat, stand over the meat, leave. `bRearUp` parasaurolophus, `bBark` + `FleeUphill` pachycephalosaur, `FleeArc` gallimimus (one flock, bends round, looks back). `SparSeason` flank butting in autumn.

## Simulation without rendering
`python Scripts/ai/fast.py build --sb ai` compiles the same sources without Unreal in ~50 s (shim in `Scripts/ai/fast/`), `python Scripts/ai/fast.py run --out Work/ai/hunt -- -Mode=Hunt -Seeds=10 [-Species=TRex] [-Style=0|1|2] [-Weather=Rain] [-Season=2.5]` runs it 50-1000x faster than real time;
the same inside Unreal: `python Scripts/ai/sim.py ...` (`-run=DinoAISim -nullrhi`). Styles: 0 careful down-wind with rifle, 1 upright up-wind with rifle, 2 unarmed, wants to come near.
`Scripts/ai/timeline.py <folder> [--pics N] [--text <run>] [--table file]`: classifies every run from its log, draws map + lanes. `Scripts/ai/daymap.py <day.json>`: whole day of the reserve.
If `Work/ai/ground.bin` exists (written by `Scripts/ai/ground.py` from `Content/Data/world.bin`), the fast build uses the real terrain, else the stand-in.

## Added on 25 December (life check)
- Events of TASK.md section 4: `Docs/EVENTS.md` (commands, seeds, proofs, ten-seed table).
- `python Scripts/ai/scene.py --place Stream --species Triceratops --count 1 --distance 35 --hour 19.3 --seeds 1-60 --style 0|2|3 [--show N]` = a command line scene in the fast simulation (same places, wind, individuals and herds as the game
  with this seed; shots and ways differ): 60 seeds x 200 s in ~25 s, prints how often each event comes. Use it to look for conditions, then prove a seed in the game. `Scripts/ai/ground.py` again after the terrain or trees change.
- `python Scripts/ai/probe.py jobs.json --out p1 --record` = many scenes in ONE start of the real game (`-AIProbe`, `AI/DinoAIProbe`), events per scene, `--sheet`, `--read`; `Scripts/ai/sound_probe.py p1 <scene>` = band levels in time.
  `Scripts/ai/field.py jobs.json` = plain commands one after the other. In events.json decisions of the animals are now `mind_*` (warn, charge, rush, track, eat, shadow, pass, outcome, task of the tyrannosaur) with the distance to the man.
- New rules. Tyrannosaur: goes to a shot or carcass at 2.2-2.8 m/s while far; starts hungrier (0.33-0.8); a herd nearer than 420 m counts more than a man farther than 75 m; a herd that breaks away is followed at a heavy trot
  (looks for one that falls behind) instead of being given up; having decided to leave a man it does not look at him again every 15 s.
  Deinonychus: walks on the man's own footprints (phase 4 of Shadow), steps aside and lets him pass, a walking man does not "stare". Gunshot: who has not seen the man often takes the crack and the blow of the bullet for the place of danger
  (`bCrackFools`) and may run towards the rifle; a fleeing flock parts round a man it sees. Anybody caught between trunks looks for the widest gap (`Jam`, `WayOut`), gives up the goal after four tries. Rut of the pachycephalosaurs: mostly 5:30-9:30 and 16-19 h.
