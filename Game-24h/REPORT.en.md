> Archived notes. Machine translation for reading. Check terms and commands against the [original](REPORT.md).

# Dino Hunter: report

Assembly: `Build/Windows/DinoHunter.exe`, It's double-clicked: `COMMANDS.md`. Pairs "reference and play"»: `Pairs/` (14 of the 42 pairs from December 24 are reshot on the last assembly, the remaining old ones show the old water and land: `References/`.

## Ready

- **Мир.** One map 3 by 3 km: a lake under two peaks, a river with pebble spits, an old forest with trails and streams, aspen slopes, meadows, camp. About 430,000 trees, bushes, stones and logs, grass and ferns around the player, wind.
- **Lights, weather, seasons.** The day, clear, fog, rain, thunderstorm, snowfall, four seasons. The rest by the campfire changes the hour, the weather and the season accelerated in the frame. The team shoots a day or a year in half a minute.
- **Rifle and hands.** Transfer, discount, sight, recoil shot, full shutter stroke with the shell out, single round recharge, inspection, running, idle descent.
- **Seven species** with his model, skin, skeleton, animation, voice and character: Triceratops, parasaurolof, Tyrannosaurus, Deinonich, Pachycephalosaurus, Ankylosaurus, Gallimim.
- **The whole hunt:** footprints, wind and noise, gunshot, blood, trophy inspection with a bullet, magazine page, lost hunter wakes up in camp.
- **Live behaviour.** Animals live according to their needs, there are no scenario points. Ten seeds for each species have produced 3 to 7 different outcomes (table in the table below) `Docs/EVENTS.md`), Six events from the task are described in the same place with commands and seconds.
- **Shooting by teams:** video 2560×1440, 60 frames per second, sound, `events.json`.
- **Ten pictures `Style` assembled in the game** staged `-Set=style01` … `style10`.

## Not ready

- **Playing in the hands of a man.** No mouse or keyboard has been used, menus, tips, hunting, fire and pauses are only checked by teams, leaving the game through the menu is not checked by mouse.
- **A complete hunt for every species in a packed game.** From the first shot to the page of the magazine, all seven species went completely, but on different days and on the previous assemblies, the last assemblage tested the start of the hunt, shots, blood and behavior, not the entire cycle.
- **New pictures Astra.** Limit Astra It's closed until December 27th, and the author made four kinds of gallimim, and the rest is from 829 references `Pairs/` They don't have a reference, they lie without a pair.
- **Pterosaur in the sky** (In the task it is at will) not done.

## Broken or weak

- **Охотник-автомат.** After a successful shot, the beast goes into the thicket, and the hunter sometimes walks for a long time in an empty forest or for two or three seconds climbs his face into the branches `-Seed`.
- **Stages `Style`.** `style05` moonless, `style06` It was taken against the light and darker pictures, in `style10` the dark edges around the sight `style02` footprint.
- **Зима.** Gloves skin and jacket in low sun too red, snow on sleeve spotted.
- **Sunset in accelerated shooting.** For about a second, the sky is already dark, and the shore is still bright: reflected light does not keep up with the sun.
- **Dust for running animals** The cry of parasaurolophus close to the camera is louder than any other sound.
- **Галлимим.** Straw color, cub and wet down are visible only on the screening stage, in the hunt itself are not filmed.
- **Видеопамять.** The game is designed for the entire map. If another heavy engine is running nearby, the frequency drops several times, and the recording takes longer, but without jerking in the file.

## How tested

All but ten seeds were launched on December 25 on a collected game with the latest content, footage viewed.

| What | What | Outcome |
|---|---|---|
| All shooting parameters: 11 videos, 2560×1440, 60 fps, sound, `events.json` | `Tools/params_check.py` | 11 out of 11 |
| Ten productions `Style` | team `COMMANDS.md` | 10 out of 10 |
| Menu, rest at the campfire with the transition of summer to autumn, awakening, the beginning of hunting | keystroke | working |
| Twelve seats at different hour, weather and season | `Scripts/nature/tour.py` | marriageless |
| Day and year accelerated | `-Scene=Timelapse` | wholehearted |
| Camera after bullet: flight, hit, return to sight | `-Camera=Bullet`, `Clips/bullet_camera.mp4` | working |
| Hunting autoplayer on all kinds | `Scripts/hunter/auto_clips.py` | seven out of seven: the beast in the frame from the first seconds, all have a shot and hit; Tyrannosaurus in the day for 26 from the shot did not give |
| Six events of the hunt | `Tools/events_check.py` | All six happen on their own; in two caveats: Tyrannosaurus comes to prey, but for 130 seconds it does not fall into the frame, and the pack sweeps 22 meters from the hunter to the shot, not after |
| Ten seeds in appearance | `Scripts/ai/fast.py`, quick-model | 3-7 outcomes |
| Real-time frame rate, 2560×1440 | `Tools/fps_check.py` | a river with four Triceratops 70 fps, lake 68, old forest 60 (worst 5% of frames up to 26 ms). Meadow with a pack 45, but the map then shared the second game |

During the check, five errors were found and corrected: the sight fell on the camera picture “behind the beast”; the animals noticed the hunter before the first frame of the video; the accelerated day skipped the sunset; `-Lapse=Seasons` It didn't change the season; camera after beast in the lake went underwater. Parameters, productions and five hunts out of nine were checked until the last edits of the program. Each edit was checked by a separate launch, a full circle after the last one was not repeated.
