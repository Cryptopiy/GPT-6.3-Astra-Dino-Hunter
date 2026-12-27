> Archived notes. Machine translation for reading. Check terms and commands against the [original](REPORT.md).

# Dino Hunter, 48 hours: report

Realistic first-person hunt for dinosaurs Unreal Engine Launch: double-click on `Build/Windows/DinoHunter.exe`. The filming teams are in `COMMANDS.md`, comparison with references in `Pairs/`.

## The most powerful scenes

All twelve teams with seconds stand at the beginning `COMMANDS.md`, crewed `-Record`. Add to each one `-HUD=0 -Record=Clips/<имя>`.

1. **Flight after bullet in Triceratops on the sunset river.** The bullet reaches the shoulder, the camera stops at the head: `Clips/01_bullet_sunset.mp4`.
   `-Scene=Hunt -Species=Triceratops -Count=3 -Distance=55 -Place=River -Hour=17.6 -Weather=Clear -Season=Autumn -Seed=4 -Camera=Bullet -AutoPlay=Shoot -Seconds=12`
2. **Tyrannosaurus in a night storm.** Walks between the trunks, looks at the sight, throws himself and falls at the feet of the hunter.
   `-Scene=Hunt -Event=StormShadow -Seed=12 -Camera=Player -AutoPlay=Hunt -Seconds=60`
3. **Chasing the river.** Tyrannosaurus takes parasaurolof right in the water, you can see it in sight.
   `-Scene=Hunt -Event=RexChase -Seed=1 -Camera=Player -AutoPlay=Hunt -Seconds=24`
4. **Predator comes to prey.** The whole story of two minutes: the shot, the trophy, the tyrannosaurus, the chase, the death of the hunter.
   `-Scene=Hunt -Event=RexCarcass -Seed=7 -Camera=Player -AutoPlay=Hunt -Seconds=131`
5. **Triceratops emerges from the river for a hunter.**
   `-Scene=Hunt -Event=TrikeCharge -Seed=1 -Camera=Player -AutoPlay=Hunt -Seconds=30`

## Ready

- **Seven species:** Triceratops, parasaurolof, Tyrannosaurus, Deinonych, Pachycephalosaurus, Ankylosaurus, Gallimim. Each has its own model, skin, gait, voice, footprint, lesions and behaviors. There are cubs, old males and female Pachycephalosaurus.
- **Live Hunting Without Scripts.** Animals see, hear and smell in the wind, drink, graze, sleep, warn the herd, attack and pursue. On 10 grains, each species has at least three different outcomes, the table in the graph is `NOTES.md`.
- **Six events** For the film: a predator comes to prey, a Triceratops attack, a flock of gallimites fleeing, a pack of deinonychs on the hunter's trail, a tyrannosaurus in a thunderstorm, chasing a herd. In the simulation, each is visible in at least 8 grains out of 10.
- **Reserve:** lake, river, old forest, aspen slope, meadow and camp. Four seasons, clear, fog, rain, thunderstorm, snow, full day.
- **Rifle:** discount, optics with multiplicity, breath retention, ballistics, shutter, recharging one cartridge, camera by bullet.
- **Player's path:** menu, new hunting, clues, footprints and blood, inspection of the trophy by bullet, magazine, rest by the fire with the choice of hour and weather, death and awakening in the camp, pause, exit and continuation.
- **Roller recording** game itself: 2560×1440, 60 frames per second, sound, event timecodes.

## Checked out

Everything below is running at the final assembly, unless otherwise stated.

| What | Outcome |
|---|---|
| Twelve film teams from the film `COMMANDS.md`, word for word, through `-Record` | The first one was shot in 2560 x 1440: 720 frames exactly on the same time 1/60 c, no broken frames, sound audible (-22 dB)) |
| Seven species are large and in motion | all-place |
| Six events | Five in the record, Deinonychs on the track in the record of the previous build and in the pictures of this |
| All other shooting parameters, 67 launches | Most of it was shot two hours older, and since then, the color of the sky and the camera of the fallen hunter have changed |
| Player's path by real input: menu, camp, walking, sight, shot, recharging, magazine, pause, exit | passed |
| The whole hunt for 22 minutes: the beast, the trophy, the entry in the magazine, rest by the fire, the exit to the menu, the continuation | Passed at assembly 02:53 without failure |
| Random game on four grains: 20, 22, 18 and 6 minutes, assembly until 01:30 | There are no failures, no one has fallen through the earth |
| Double-click launch: real full-screen window, 1600×900 window, change of resolution, loss of focus, output | The window opened on a hidden desktop |
| Post restart settings | persist |
| Pairs "reference and play"» | 47 pairs, checksums converge, animals in them are arranged for a frame in the real places of the reserve, these are not moments of hunting |

**Speed** in 2560×1440 on default settings (high quality, scale 72%), on a free machine with RTX 5070:

| Place | Footage per second | 95% of employees are faster |
|---|---|---|
| River | 69 | 16.0 ms |
| Lake | 68 | 17.4 ms |
| Lug | 64 | 17.4 ms |
| aspen-side | 64 | 17.3 ms |
| Hunting with the herd | 62 | 18.1 ms |
| Old forest | 57 | 19.2 ms |

There were no jerks longer than 50 ms on the move. If another game is running nearby, the speed drops significantly.

## Weaknesses aren't ready

**You can see it in the shot**

- In a regular hunt (`-Scene=Hunt` without `-Event`) The animals are often far away or behind the bushes.
- The shooter of the auto player sometimes beats through a thick bush, the beast is not visible at this moment.
- Deinonychi on the trail gray among ferns, in sight they are difficult to see.
- The midday clouds are like ragged paper in places, and the far slopes are like a rug with yellow dots.
- The dirt on the trail doesn't shine like a reference, the imprint in it hardly reads `Pairs/` нет.
- The fog over the lake at dawn is weak, the foam at the feet of animals is quieter than on the reference of the river.
- On the winter river, the edge of snow on boulders is jagged, on a forest stream the ice lies white plate.
- Carcasses lie in different positions than in references, sometimes with their backs to the camera.
- The muzzle is closely held well, but the dome of Pachycephalosaurus is squarer and paler than the reference, and the young Triceratops has hard rings on its horns.

**Getting in the game**

- If you walk close to a thick barrel, the gun enters the bark for about half a second.
- When recharging the hand for half a second goes beyond the edge of the frame.
- Ankylosaurus mace passes through trees. If you shoot only the shields, it can withstand up to twenty shots, and there's no clue where to target.
- An hour of rest at the campfire is chosen only by the mouse.
- In a normal game, if you change the camera abruptly, you can occasionally get one frame that's corrupted.

**Untested**

- The real Alt+Tab and Alt+Enter on the author's screen: I didn't do it. Loss of focus and window mode change checked by teams.
- Ankylosaurus mace strikes the hunter in the simulation, it is not filmed on the video.
