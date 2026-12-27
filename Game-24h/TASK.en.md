> Archived notes. Machine translation for reading. Check terms and commands against the [original](TASK.md).

# Task archive · 24h

> For a new task, follow the guide at the root of the repository.

# Dino Hunter development brief

Build an original first-person dinosaur hunting game from scratch. Use the slow, observation-based hunting of theHunter: Call of the Wild as a genre reference. For this YouTube project, prioritize convincing visuals and encounters driven by animal behavior.

Edition **24h**. The brief allows 24 hours for development.

## 1.The main rule: first the reference from GPT 6.3 Astra

Every visible thing in the game first appears in the picture Astra It's about everything: every dinosaur, every rifle and every phase of its animation, hands, trees, bushes, ferns, grass, bark, rocks, dirt, footprints, water, snow, sky, weather, time of day, every season, camp, magazine, interface, gun and blood effects, general light and color.

Team (from the game folder)):

    python Tools/astra.py --out References/dinos/trex_side.png --ref Style/07.png --prompt "..."

- `Style/` contains 10 original pictures of the author and their prompts in `Style/PROMPTS.md`. They give you graphics, terrain, rifles and four animals `Style/README.md` And look at each picture. All the new references should be in the same style, so put the right pictures through the box `--ref`.
- Write the prompts in detail, according to the pattern `Style/PROMPTS.md`: light, light, materials, which should not be.
- For each model, you need a set of views of the same object: side, front, back or top, close-ups (head, paws, skin) `--ref` The first one is successful, so that the object does not change.
- Open every picture and see it yourself. Whether it's anatomy or style wrong, remake it.
- The main source of references — Astra. Additional images of the author are marked in the journal by the source field with the value of author. When there are differences, keep the proportions on the main species of animal. If the desired image is not available, suspend work on this element and deal with the ones for which the references are already ready.
- Filter Astra It's verified that the open shutter is deflected in close-up, a quiet still life with the same rifle and a hand on the handle (`Style/08.png`, `Style/09.png`) Describe honestly what you need. If you do it again, take the nearest reference and mark the gap in the box `NOTES.md`.
- Textures (bark, skin, earth, leaves) can also be asked for Astra.

Work circle for each thing: reference → model and material → frame from the game from the same angle and in the same light → comparison next to the edit. Repeat until the thing is not like. The best pairs fold in `Pairs/` how `<имя>_ref.png` и `<имя>_game.png`: They'll be in the roller.

## 2. Play

One map: a temperate mountain reserve, a glacial lake under two snow-capped peaks, a winding river with pebble shoals, an old closed forest with dirty animal trails and streams, aspen slopes, meadows. There are no buildings except a small camp by the lake: a table, a fire, a tent.

**Graphics: Realism is more important than anything else.**
- Thick, hard-worked vegetation: trees, bushes, ferns, grasses, moss, boulders. Wind, lumens, grass.
- Time of day, weather (clear, fog, rain, thunderstorm, snowfall) and four seasons. Season changes foliage, grass, land, water, snow and ice.
- Light and fog as in references, not engine settings by default.

**Rifle one, worked out as much as possible.** Longitudinal sliding shutter, optics, walnut bed, as in `Style/08.png`. The bolt handle on the right in the direction of the barrel. Top-level animations, gloved hands: transfer, discount, aiming, recoil shot, full bolt cycle with the shell out, single-cart load, inspection, running, idling. Hands touch the parts, not pass through them. Real view through the sight.

**Цель.** Each of the 7 species has a trophy, and there's a seven-silhouette hunting magazine in the camp, and the page is filled (drawing, weight, distance, trophy score)).

**Hunting cycle.** Find (traces, screams, crumpled grass) → sneak up (wind carries a smell, footsteps make noise, movement is noticeable) → shoot (breathing delay, falling bullet, vulnerable areas) → get the wounded in the blood → examine the trophy with the bullet through the body.

**Still in play:**
- Rest by the fire: the choice of the hour, weather and season, the world is changing rapidly right in the frame.
- Camera after bullet at long-range shots, rarely, turns off.
- The player may die, then wake up in the camp.
- Sound: forest, water, wind, thunderstorm, footsteps on different land, rifle, voice of every species.

**Don't do it:** plot, tasks, pumping, shop, crafting, hunger, inventory, transport, construction, network.

## 3. Dinosaurs

All 7 kinds are mandatory. Do one at a time and get to the end. Next thing you start is when the current one holds a close-up in sight, goes without slipping its paws, stands on the slope and in the water, falls believably.

| Order and appearance | Size | Place and clock | The main feeling | Reaction to the hunter |
|---|---|---|---|---|
| 1. Triceratops, 2-5 | 8-9 m, 6-9 t | River, ford 16-19 | Low sounds, close movement; weak scent | Turns around, snores, digs the ground, attacks in a straight line, the tree saves |
| 2. Parasaurolof, herd 4-8 with young | 7.5–9.5 m, 2.6–5 t | Lake, 05–08 and 18–20 | Rumor | Stands on his hind legs, trumpets, herds go apart |
| 3. Tyrannosaurus, one on the map | 12–13 m, in the thigh 3.7–3.9 m, 6–9 t | Old Forest, 20-05 | Nyuh | Checks the wind, follows a step, attacks near or injured |
| 4. Deinonych, 1-3 | 3.4 m, in the thigh 0.87 m, 60-100 kg, in feathers | Forest streams, dawn and sunset | Vision | He freezes, goes for cover, goes around |
| 5. Pachycephalosaurus, 2-5 | 4.5 m, 370-450 kg | Aspen slopes, 06–09 and 16–19 | Vision on movement | Barks, runs up, stops and looks around; in autumn, males push their sides |
| 6. Ankylosaurus, one | 6-8 m, in the thigh 1.4-1.7 m, 4.8-8 tons | Forest slopes and ledges, 08–17 | Smell, poor vision | Snuggles, turns tail, hits mace; armor holds bullet |
| 7. Gallimim, pack 6-15 | 6 m, in the thigh 1.9 m, 400-490 kg, in the down | Meadows and shoals, 07-18 | Vision | The flock breaks off with an arc, after a few hundred meters looks back |

They're animals, not movie monsters: closed lips of a Tyrannosaurus, no roar, two fingers on its paw, diversity within the species: age, size, color, scars, rare colors. You can put a distant pterosaur high in the sky, you don't hunt it.

## 4 Hunting should not look like a script

This is the second most important requirement after the picture.

- The beast lives by needs: food, water, sleep, safety. Not on a given line.
- Each individual has its own character: courage, caution, age.
- Anxiety builds up in the steps and may subside. The herd reacts with a delay, not simultaneously.
- Beasts avoid shooting for a while, the fright of one pack alarms the neighbors.
- Weather and season change behavior: rain and wind drown footsteps, snow drives animals lower.
- No player-in-the-zone triggers: Beasts don't appear or disappear in front of our eyes.

Events arise from these rules and cases:
1. Tyrannosaurus comes to the prey of the player: the forest falls silent, water trembles in puddles, then it appears.
2. Triceratops attack.
3. After the shot, a flock of gallimimites sweeps past.
4. The Deinonychs sneak in, their footprints visible over the player's footprints.
5. Night thunderstorm, lightning illuminates silhouette in the forest.
6. Tyrannosaurus drives herd.

Testing: run one situation with each species 10 times with different starting numbers. You need at least three distinctly different outcomes `NOTES.md`.

## 5. Control and filming

The game is launched by a person: clear standard control from the keyboard and mouse, a short key prompt, access to the menu, an acceptable frame rate on the keyboard RTX 5070 в 2560×1440.

All the footage for the video will then be shot without a person, in teams:

    DinoHunter.exe -Scene=Hunt -Species=TRex -Count=1 -Distance=60 -Place=OldForest -Hour=22 -Weather=Storm -Season=Summer -Seed=7 -Camera=Player -AutoPlay=Hunt -HUD=0 -Seconds=30 -Record=Clips/trex_night

- `-Scene`: `Hunt`, `World` (huntingly), `Showcase` (Beast or rifle large, all animations in turn), `Camp`, `Timelapse` (day or seasons).
- `-Species`: `Triceratops`, `Parasaurolophus`, `TRex`, `Deinonychus`, `Pachycephalosaurus`, `Ankylosaurus`, `Gallimimus`, `Rifle`.
- `-Place`: `Lake`, `River`, `OldForest`, `AspenSlope`, `Meadow`, `Camp`.
- `-Weather`: `Clear`, `Fog`, `Rain`, `Storm`, `Snow`. `-Season`: `Spring`, `Summer`, `Autumn`, `Winter`.
- `-Camera`: `Player`, `Free` (fileway), `Follow`, `Orbit`, `Scope`, `Bullet`.
- `-AutoPlay`: `Walk`, `Stalk`, `Hunt`, `Shoot`, `Reload`. The autoplayer acts through the same control as the human: live camera movements can make a mistake and miss.
- `-Record`: 2560×1440 video, 60 frames per second without jerks, synchronous sound and file `events.json` with timecodes (anxiety, shot, hit, attack, death of the beast or player)).

The scene only sets the conditions. The animals in it act like a normal game.

Teams and examples described in `COMMANDS.md`. Check each parameter with a real start of the collected game and see the resulting footage.
