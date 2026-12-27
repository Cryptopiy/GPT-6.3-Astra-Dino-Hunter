> Archived notes. Machine translation for reading. Check terms and commands against the [original](EVENTS.md).

# Live Hunting Events (Section 4 Tasks))

Checked out on December 25 at the collected game `Build/Windows` (`python Tools/events_check.py`, 960 x 540, 30 fps. The team only sets the conditions, the start of the event is not called anywhere. At a different frame rate, the hunt with the same seed may be different: to check, set the test `-FPS=30`.
The seed repeats the same hunt until the animal code, the arrangement of the forest and the relief have changed: `Scripts/ai/scene.py` (60 seeds in half a minute, then one check in the game.
В `events.json` The decisions of animals are written as `mind_*`: `mind_warn`, `mind_charge`, `mind_rush`, `mind_track`, `mind_eat`, `mind_shadow`, `mind_pass`, `mind_outcome`, `mind_task`; near `attack`, `attack_hit`, `player_hurt`, `player_death`, `lightning`, `thunder`, `death`.

## Teams

Common tail: `-HUD=0 -Record=Clips/<имя>`.

1. **Tyrannosaurus comes to prey**
   `-Scene=Hunt -Species=Triceratops -Count=1 -Distance=35 -Place=Stream -Hour=19.3 -Season=Summer -Weather=Clear -Seed=318 -AutoPlay=Hunt -Seconds=130`
   5.1 with and 7.8 with two hits from 34 and 40 m, Triceratops leaves with a lung wound. 8.2 with a tyrannosaurus 219 m from the hunter turns to sound. Hunter is walking in the blood, 75 with the beast dies. 112 with a Tyrannosur at the site, 74 m from the huntsman, 117 from the track. 130 seconds into the frame it does not get, a longer video was not checked.
2. **Triceratops attack, gun saves**
   `-Scene=Hunt -Species=Triceratops -Count=3 -Distance=17 -Place=OldForest -Hour=17 -Season=Autumn -Weather=Clear -Seed=16 -Seconds=30`
   Triceratops peeks out from behind an old barrel at 14 m. 1.3 with warning, 2.9 with attack, 6.0 with strike and death of the hunter. 8.7 with and 8.9 with the barrel stop attacks at 7 m/s. 11.2 with the hunter waking up in camp: `-AutoPlay` needlessly.
3. **A flock of gallimimites sweeps past**
   `-Scene=Hunt -Species=Gallimimus -Count=11 -Distance=55 -Place=Meadow -Hour=9 -Season=Summer -Weather=Clear -Seed=7 -AutoPlay=Hunt -Seconds=16` (It's 60 k/s, no `-FPS`)
   The pack notices the hunter and breaks down: 2.7 with the first rushing 22 m from him by 10 m / s, followed by two more at 28-30 m. 5.5 with a shot to catch up, hit. On this assembly, the pack runs next to the shot; so that after, the seed is not yet found.
4. **The Deinonychs are sneaking in**
   `-Scene=Hunt -Species=Deinonychus -Count=3 -Distance=45 -Place=AspenSlope -Hour=18.8 -Season=Summer -Weather=Clear -Seed=12 -Camera=Follow -AutoPlay=Walk -Seconds=80`
   The camera goes next to the predator. 5.3 with the first begins to follow the hunter at 53 m, 12.9 with him in hiding at 43 m, 27.5 with the second follows, 43.3 with and the third is already after the hunter. Up to 80 with all three keep in 38-96 m, from shelter to shelter.
5. **Night thunderstorm, silhouette in the forest**
   `-Scene=Hunt -Species=TRex -Count=1 -Distance=60 -Place=OldForest -Hour=22 -Weather=Storm -Season=Summer -Seed=7 -AutoPlay=Hunt -Seconds=30` (It's 60 k/s, no `-FPS`)
   Ready recording: `Clips/trex_night.mp4`. Tyrannosaurus in sight with 2 S. Lightning at 9.3 S, 10.7 S and 14.7 S illuminate the silhouette. Shots at 10, 13, 16, 20 and 27 S, with 13 shots at the hunter, 23 with the beast exhaled 8 m from him.
6. **Tyrannosaurus drives herd**
   `-Scene=Hunt -Species=TRex -Count=1 -Distance=150 -Place=Lake -Hour=19.6 -Season=Summer -Weather=Clear -Seed=92 -Camera=Follow -Seconds=20`
   The video begins in the midst of the throw: Tyrannosaurus runs through shallow water, parasaurolophes break off on the shore, 0.3 with and 2.7 with two go running. 13.5 with he understands that he will not catch up, and goes to a step.

## How often does it happen

Fast simulation of the same rules, the same terrain, and the same individuals, 60 seeds per condition.

| Event | Conditions | Share |
|---|---|---|
| Tyrannosaurus 60m from hunter 7 minutes after prey | Stream / OldForest / Camp, 19:18 | 53 / 40 / 25 % |
| Half the parishes no later than through | there | 228 / 179 / 250 seconds after the shot |
| Warning/attack/barrel stopped | OldForest, 3 Triceratops, 22m | 85 / 78 / 63 % |
| Flock closer 25m | Lake, 140 м, 9:00 | 18 % |
| Deinonychs follow more than 20s/s on his trail | AspenSlope, 18:48, walk | 87 / 23 % |
| Tyrannosaurus rushes after herd in 4 minutes | Lake, 150 м, 19:00 | 25 % |

Before the edits: 4 minutes in OldForest Tyrannosaurus came 60 meters in 6 percent of runs (150 seeds), now 32 percent. It didn't go behind a herd by a lake in 24 runs. It didn’t follow a hunter in 96 runs.

## Ten seeds, seven species

Same beginning, careful hunter, 7 minutes, seeds 1-10. Fast simulation: `Scripts/ai/fast.py run -- -Mode=Hunt -Style=0`.

| species | Hour, season | Exodus | Exodus (seeds)) |
|---|---|---|---|
| Triceratops | 17:00, summer | 4 | I got after searching 1, 7; I got 2, 10; I left before shooting 3, 5; I didn't notice 4, 6, 8, 9 |
| parasauroloph | 6:30, summer | 7 | failed to notice 1; missed and fled 2; left before shot 3; quietly left 4, 5, 9; hunter 6 died; left wounded 7; noticed no shot 8, 10 |
| Tyrannosaurus | 20:30, summer | 4 | I took 1, 8 at once; I noticed that there was no 2, 6, 10 shot; I did not notice 3, 4, 5, 7; I quietly left 9 |
| Deinonych | 5:51, summer | 3 | Did not notice 1, 2, 3, 5, 6, 8, 10; did not notice a 4, 7 shot; left before 9 shot |
| Pachycephalosaurus | 7:24, fall | 4 | left before the shot 1, 2, 6, 8; got 3, 7, 9 at once; did not notice 4, 5; noticed that there was no shot 10 |
| Ankylosaurus | 10:15, summer | 5 | Armor withstood 1, 3, 4, 6; noticed that there was no shot 2, 8; miss, remained 5; did not notice 7, 10; left before the shot 9 |
| gallimim | 9:00, summer | 3 | left wounded 1; left before shot 2, 3, 4, 5, 6, 8, 9, 10; miss and escape 7 |

## Open questions from NOTES.md

- **Third hit on Ledges, seed 19.** The bullet hit the heart at the end of the journey, with almost no energy, and the beast could live with it as long as it wanted `DinoPhysiology.cpp`: Any wound in the heart now loses its strength in 1-3 minutes.
- **Pachycephalosaurs clashes.** You need two adult males in the same group. Fall, 7:36, five animals, `AspenSlope`: The 5-minute skirmish was 23 percent run, 38 percent run. The closest seeds in the simulation are 5, 15, 21, 35, 40.
