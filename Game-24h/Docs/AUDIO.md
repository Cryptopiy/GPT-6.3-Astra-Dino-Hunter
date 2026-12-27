[Русский · машинный перевод](AUDIO.ru.md)

<!-- archive -->

# Audio

All sounds are synthesised (numpy/scipy), no samples. 48 kHz, 16 bit WAV, `Source_Assets/audio/<group>/<group>_<name>_<nn>.wav`.
Everything per file (length, LUFS, peak, loop flag, channels, start gain, radius, use) is in **`Source_Assets/audio/manifest.json`**: import from it, do not type numbers by hand.
Nobody has listened to these files: they were judged by spectrogram, band levels and the checks below. First listening may ask for changes of taste.

## Build
- `python Scripts/audio/build.py` all (5-10 min, seeds fixed, same result every time); `build.py rifle`, `build.py voices:para`, `build.py nature:beds` one part; `build.py collect` only the manifest.
- `python Scripts/audio/check.py` measures every file, prints PROBLEM / SAME? / LEVEL lines, writes `Work/audio/check.json`.
- `python Scripts/audio/sheet.py out.png "para_*" --cols 5 [--t0 5 --t1 8 --fmin 100]` spectrogram sheet. `bands.py "rain*"` octave levels, centroid, crest. `doc.py` rewrites the table below.
- Code: `core.py` DSP, places, levels, file writing; `mats.py` contacts (metal, twig, leaf, stone, drop, splash, cloth); `rifle.py`, `nature.py`, `voices.py`, `bodies.py`, `camp.py`.

## How to use in the game
- **Level**: files are saved loud enough for 16 bit; the relation between them is made in the mix. Start with volume = `gain_db`. `radius_m` = full volume inside / silent outside; natural falloff between. Low-pass by distance and by foliage (e.g. 12 kHz at 30 m, 5 kHz at 150 m, 1.8 kHz at 500 m).
- **Mono = positional, stereo = 2D or bed.** Rotate or cross-fade beds slowly; start loops at a random time. All loops are circular by construction: play the whole file, no cross-fade needed.
- **Variants**: never the same number twice in a row; add random pitch ±3 % (steps, impacts) or ±1 % (voices), volume ±1.5 dB.
- **Shot** (first person) = `rifle_shot_close` + one `rifle_tail_{forest,open,lake}` started on the same sample; blend tails by place. Bullet impact starts after flight time, its sound returns at 340 m/s. `rifle_shot_far` is for a replay camera at 250 / 400 / 700 / 1200 m (number 01..04). Safety: odd = off, even = on.
- **Bolt**: `bolt_up`, `bolt_back` (ejector at ~90 % of the stroke, stop at 0.13-0.17 s), `case_*` when the case really lands, `bolt_forward`, `bolt_down`: fire each from an animation notify.
- **Calls**: near = `<species>_contact/alarm`; beyond the distance in `use` cross-fade to the stereo `<species>_*_far` with the valley answer. Do not add reverb to `_far`, tails and beds. Dry files hold only a ground reflection and forest at -25 dB: a submix ConvolutionReverb may use `ir_forest/meadow/lake/tent` (wet only).
- `trex_contact` is the closed mouth boom: energy 31-125 Hz, nothing above 500 Hz. Do not high-pass it in the mix, duck the bed 3-4 dB under it.
- **Wind** strengths 1..3: equal power cross-fade by wind speed; broad and conifer by the trees around the camera, `wind_grass` in the open; `bed_high_wind` on ridges and in storm. Autumn aspen: raise broad, winter: broad off, conifer on, `bed_winter_silence`.
- **Rain**: `rain_leaves` or `rain_water` by surface + `rain_hood` in 2D (tent: `rain_tent` alone); `rain_light` stays 1-3 min after rain as canopy drip. Fade the birds of the beds out in rain and near a predator (beds are single files, so change to the night bed or wind layers).
- **Thunder**: `thunder_near` 160-420 m, `thunder_far` 3.5-7.5 km (distance in `use`); delay after the flash = distance / 340.
- **Steps**: `step_<surface>_{slow,run,land}`; surfaces forest, leaves (dry autumn), moss, grass, mud, gravel, rock, water, snow. Animals: `dstep_<class>_<soil|mud|gravel|water|snow>`: giant = Tyrannosaurus, Triceratops; large = Parasaurolophus, Ankylosaurus; medium = Pachycephalosaurus, Gallimimus, young ones; light = Deinonychus. `fall_<class>` starts at the first knee contact; trunk hits the ground 0.12-0.4 s later.
- `heart_beat` 01/02 calm, 03/04 hard: trigger by pulse rate; loops are for menus and tests.
- Music: menu, trophy, waking; each plays once, then silence.

## Decisions
- Voices are pulse trains through throat tubes; each pulse is its own impulse response with jitter, shimmer and period doubling, so no two periods are equal. Tube lengths: Parasaurolophus crest 2.9 m open at both ends (mode every 60 Hz, calls 65-150 Hz, alarm 190-300 Hz), Triceratops 1.9 m, Tyrannosaurus 2.4 m with a closed mouth low-pass, Ankylosaurus 1.55 m, Pachycephalosaurus 0.62 m, Gallimimus 0.42 m (voice breaks upward 1.4x like a goose), Deinonychus 0.32 m.
- Thunder: tortuous 3D channel, each piece sends an N wave, sorted by distance (Ribner-Roy). Shot: Friedlander wave + gas jet + ground reflection; every part of the tail answers with a different version of the blast. Rain, streams: drops and Minnaert bubbles, 6-2600 events per second over noise.
- Limiter takes at most about 4 dB; what is missing is written into `gain_db`.

## Files
Radius = full volume / silent. n = number of variants.

<!-- TABLE -->

**anky**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `anky_alarm` | 2 | 2.4..3.0 | -21..-20 | -2 | +1..+2 |  | 1 | 12 / 400 | blow and rough groan, turns its tail |
| `anky_alarm_far` | 2 | 8.1..8.6 | -26 | -11..-10 | -6 |  | 2 | 150 / 2500 | blow and rough groan, turns its tail, heard from about 260 m (forest) |
| `anky_breath_loop` | 1 | 16.0 | -32 | -14 | +0 | yes | 1 | 4 / 60 | wheezing breath |
| `anky_clubhit` | 4 | 0.8..0.9 | -25..-23 | -1 | +2..+7 |  | 1 | 12 / 600 | tail club hits (even numbers: wood or bone breaks) |
| `anky_contact` | 3 | 2.5..3.4 | -22 | -6..-5 | +0 |  | 1 | 12 / 400 | groan |
| `anky_contact_far` | 3 | 8.0..8.9 | -29 | -16..-14 | -6 |  | 2 | 150 / 2500 | groan, heard from about 260 m (forest) |
| `anky_dying` | 2 | 6.1..6.8 | -22 | -4 | +0 |  | 1 | 12 / 400 | last groan |
| `anky_idle` | 3 | 1.7..2.6 | -28 | -13..-10 | +0 |  | 1 | 6 / 140 | wheeze; low grunt; grunt and snort |
| `anky_pain` | 2 | 2.0..2.4 | -19 | -2 | +0 |  | 1 | 12 / 400 | hit |
| `anky_swing` | 4 | 1.3..1.4 | -24 | -8..-7 | +0 |  | 1 | 8 / 120 | tail club swings past |

**bed**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `bed_dawn_chorus` | 1 | 88.0 | -30 | -13 | +0 | yes | 2 |  | first light, 04:30-07:00 |
| `bed_forest_day` | 2 | 70.0..84.0 | -32 | -18..-16 | +0 | yes | 2 |  | old forest by day; aspen slope, forest edge by day |
| `bed_forest_night` | 1 | 90.0 | -37 | -22 | +0 | yes | 2 |  | forest by night |
| `bed_high_wind` | 1 | 72.0 | -27 | -10 | +0 | yes | 2 |  | ridge, storm |
| `bed_lake_shore` | 1 | 80.0 | -32 | -9 | +0 | yes | 2 |  | lake shore, light air |
| `bed_meadow_insects` | 1 | 76.0 | -32 | -19 | +0 | yes | 2 |  | meadow, warm day |
| `bed_winter_silence` | 1 | 80.0 | -42 | -27 | +0 | yes | 2 |  | snow cover, no wind |

**branch**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `branch_break_big` | 5 | 1.1..1.7 | -25..-23 | -1 | +0..+2 |  | 1 | 11.8 / 246 | big branch breaks under an animal |
| `branch_break_small` | 5 | 0.8..1.0 | -28..-26 | -1 | +0..+2 |  | 1 | 6.4 / 138 | small branch breaks under an animal |

**breath**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `breath_calm_loop` | 1 | 27.6 | -40 | -24 | +0 | yes | 1 |  | calm, through the nose, 13 per minute |
| `breath_effort_loop` | 1 | 18.9 | -33 | -16 | +0 | yes | 1 |  | after walking uphill |
| `breath_exhausted_loop` | 1 | 14.5 | -26 | -9 | +0 | yes | 1 |  | after a sprint |
| `breath_gasp` | 3 | 1.1 | -27 | -11..-9 | +0 |  | 1 |  | sudden fright, hit, waking up |
| `breath_hold` | 3 | 0.8 | -34 | -23..-22 | +0 |  | 1 |  | breath in and hold before the shot |
| `breath_release` | 3 | 1.5 | -32 | -18..-16 | +0 |  | 1 |  | held breath let go |

**brush**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `brush_fern` | 8 | 0.6..1.0 | -33 | -16..-10 | +0 |  | 1 | 1 / 25 | ferns and low leaves brush the hunter |

**bush**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `bush_push_big` | 4 | 1.9..2.5 | -22 | -6..-4 | +0 |  | 1 | 10 / 180 | big body pushes through bushes |
| `bush_push_small` | 4 | 1.6..1.8 | -26 | -8..-4 | +0 |  | 1 | 7.25 / 114 | small body pushes through bushes |

**camp**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `camp_embers_loop` | 1 | 48.0 | -36 | -10 | +0 | yes | 2 | 1 / 14 | embers, late night |
| `camp_fire_loop` | 1 | 56.0 | -25 | -2 | +0 | yes | 2 | 2 / 40 | camp fire |
| `camp_mug` | 4 | 0.1..0.2 | -33..-32 | -5 | +0 |  | 1 | 1 / 15 | enamel mug set on the table |
| `camp_tent_cloth` | 4 | 0.7 | -31 | -15..-9 | +0 |  | 1 | 1 / 18 | tent flap is pushed aside |
| `camp_tent_wind_loop` | 1 | 44.0 | -31 | -8 | +0 | yes | 2 | 3 / 25 | tent cloth in the wind, inside or near |

**dein**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `dein_alarm` | 2 | 1.5..1.8 | -20 | -3 | +0 |  | 1 | 6 / 260 | short bark, attack signal |
| `dein_alarm_far` | 2 | 7.1..7.3 | -27 | -13..-12 | -6 |  | 2 | 150 / 2500 | short bark, attack signal, heard from about 180 m (forest) |
| `dein_breath_loop` | 1 | 9.0 | -36 | -19 | +0 | yes | 1 | 4 / 25 | fast breathing |
| `dein_contact` | 3 | 1.6..2.4 | -24 | -4..-2 | +0 |  | 1 | 6 / 260 | chatter inside the pack |
| `dein_contact_far` | 3 | 7.2..8.0 | -31 | -18..-17 | -6 |  | 2 | 150 / 2500 | chatter inside the pack, heard from about 180 m (forest) |
| `dein_dying` | 2 | 3.2..3.7 | -24 | -8..-6 | +0 |  | 1 | 6 / 260 | last voice |
| `dein_hiss` | 3 | 1.4..1.8 | -25 | -13..-12 | +0 |  | 1 | 4 / 90 | hiss, threat |
| `dein_idle` | 3 | 1.1..1.9 | -30 | -4..-2 | +0 |  | 1 | 3 / 60 | tongue and jaw clicks |
| `dein_pain` | 2 | 1.3..1.6 | -19 | -4..-2 | +0 |  | 1 | 6 / 260 | hit, screech |

**dstep**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `dstep_giant_gravel` | 5 | 0.8 | -21..-20 | -2 | +0..+1 |  | 1 | 8 / 220 | giant animal steps on gravel |
| `dstep_giant_mud` | 5 | 1.2..1.3 | -26..-22 | -2 | +1..+6 |  | 1 | 8 / 220 | giant animal steps on mud |
| `dstep_giant_snow` | 5 | 0.9 | -20 | -2 | +0 |  | 1 | 8 / 220 | giant animal steps on snow |
| `dstep_giant_soil` | 5 | 0.8..0.9 | -20 | -2 | +0 |  | 1 | 8 / 220 | giant animal steps on soil |
| `dstep_giant_water` | 5 | 1.5..1.6 | -24..-20 | -2 | +0..+4 |  | 1 | 8 / 220 | giant animal steps on water |
| `dstep_large_gravel` | 5 | 0.7..0.8 | -23 | -4..-2 | +0 |  | 1 | 7 / 150 | large animal steps on gravel |
| `dstep_large_mud` | 5 | 1.2..1.3 | -24..-23 | -2 | +0..+1 |  | 1 | 7 / 150 | large animal steps on mud |
| `dstep_large_snow` | 5 | 0.8 | -23 | -4..-2 | +0 |  | 1 | 7 / 150 | large animal steps on snow |
| `dstep_large_soil` | 5 | 0.7..0.8 | -23 | -2 | +0 |  | 1 | 7 / 150 | large animal steps on soil |
| `dstep_large_water` | 5 | 1.3..1.5 | -23 | -2 | +0 |  | 1 | 7 / 150 | large animal steps on water |
| `dstep_light_gravel` | 5 | 0.7 | -33 | -9..-7 | +0 |  | 1 | 2 / 35 | light animal steps on gravel |
| `dstep_light_mud` | 5 | 1.0..1.1 | -33 | -8..-5 | +0 |  | 1 | 2 / 35 | light animal steps on mud |
| `dstep_light_snow` | 5 | 0.7..0.8 | -33 | -13..-10 | +0 |  | 1 | 2 / 35 | light animal steps on snow |
| `dstep_light_soil` | 5 | 0.7 | -33 | -12..-9 | +0 |  | 1 | 2 / 35 | light animal steps on soil |
| `dstep_light_water` | 5 | 0.9..1.0 | -33 | -10..-8 | +0 |  | 1 | 2 / 35 | light animal steps on water |
| `dstep_medium_gravel` | 5 | 0.7 | -28 | -7..-4 | +0 |  | 1 | 4 / 80 | medium animal steps on gravel |
| `dstep_medium_mud` | 5 | 1.1 | -28 | -5..-2 | +0 |  | 1 | 4 / 80 | medium animal steps on mud |
| `dstep_medium_snow` | 5 | 0.8 | -28 | -9..-5 | +0 |  | 1 | 4 / 80 | medium animal steps on snow |
| `dstep_medium_soil` | 5 | 0.7 | -28 | -8..-5 | +0 |  | 1 | 4 / 80 | medium animal steps on soil |
| `dstep_medium_water` | 5 | 1.0..1.1 | -28 | -6..-3 | +0 |  | 1 | 4 / 80 | medium animal steps on water |

**fall**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `fall_giant` | 3 | 2.1..2.3 | -20..-18 | -1 | +1..+3 |  | 1 | 12 / 352 | body of a giant animal falls |
| `fall_large` | 3 | 2.0 | -20 | -1 | +0 |  | 1 | 10.5 / 240 | body of a large animal falls |
| `fall_light` | 3 | 1.4..1.5 | -30 | -5..-4 | +0 |  | 1 | 3 / 56 | body of a light animal falls |
| `fall_medium` | 3 | 1.6..1.8 | -25 | -3..-1 | +0 |  | 1 | 6 / 128 | body of a medium animal falls |

**galli**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `galli_alarm` | 2 | 1.7..2.3 | -20 | -10 | +0 |  | 1 | 8 / 600 | alarm whistle, the flock runs |
| `galli_alarm_far` | 2 | 7.0..7.4 | -27 | -19..-18 | -6 |  | 2 | 150 / 2500 | alarm whistle, the flock runs, heard from about 420 m (meadow) |
| `galli_breath_loop` | 1 | 11.4 | -35 | -17 | +0 | yes | 1 | 4 / 25 | breathing after a run |
| `galli_contact` | 3 | 1.3..2.5 | -21 | -8..-6 | +0 |  | 1 | 8 / 600 | honk |
| `galli_contact_far` | 3 | 7.0..8.1 | -28 | -16..-14 | -6 |  | 2 | 150 / 2500 | honk, heard from about 420 m (meadow) |
| `galli_dying` | 2 | 2.7..3.2 | -23 | -8..-7 | +0 |  | 1 | 8 / 600 | last voice |
| `galli_flock` | 3 | 4.9..5.1 | -24 | -8..-6 | +0 |  | 1 | 15 / 350 | flock chatter, 7 birds |
| `galli_idle` | 3 | 1.5..2.2 | -29 | -12 | +0 |  | 1 | 4 / 90 | low talk while feeding |
| `galli_pain` | 2 | 1.6..1.8 | -19 | -7..-5 | +0 |  | 1 | 8 / 600 | hit |

**gear**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `gear_cloth` | 8 | 0.3..0.5 | -36 | -20..-16 | +0 |  | 1 | 1 / 10 | jacket moves with a step or a turn |
| `gear_rustle` | 6 | 0.5 | -34 | -19..-12 | +0 |  | 1 | 1 / 14 | pack, sling and buckles, running or crouching |

**ground**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `ground_scrape` | 4 | 1.1..1.2 | -25 | -4..-2 | +0 |  | 1 | 8 / 160 | triceratops paws the ground before a charge |

**heart**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `heart_beat` | 4 | 0.5 | -28..-24 | -10..-6 | +0 |  | 1 |  | calm single heartbeat, trigger at pulse rate; hard single heartbeat, trigger at pulse rate |
| `heart_calm_loop` | 1 | 15.0 | -32 | -11 | +0 | yes | 1 |  | heartbeat 64 per minute |
| `heart_hard_loop` | 1 | 8.1 | -26 | -6 | +0 | yes | 1 |  | heartbeat 118 per minute |

**horn**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `horn_clash` | 4 | 1.2 | -21 | -1 | +0 |  | 1 | 12 / 450 | triceratops horns meet |

**ice**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `ice_creak` | 6 | 5.8..5.9 | -27 | -10..-6 | +0 |  | 2 | 10 / 400 | ice of the lake works, winter; also when the hunter steps on ice |

**ir**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `ir_forest` | 1 | 2.6 | -20 | -1 | +0 |  | 2 |  | impulse response, wet only: closed forest. For ConvolutionReverb, not for playing |
| `ir_lake` | 1 | 8.0 | -21 | -1 | +0 |  | 2 |  | impulse response, wet only: lake basin, mountain echo up to 6 s. For ConvolutionReverb, not for playing |
| `ir_meadow` | 1 | 1.8 | -37 | -1 | +0 |  | 2 |  | impulse response, wet only: open meadow, answer of the forest edge. For ConvolutionReverb, not for playing |
| `ir_tent` | 1 | 0.3 | -20 | -1 | +0 |  | 2 |  | impulse response, wet only: inside the tent. For ConvolutionReverb, not for playing |

**journal**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `journal_close` | 3 | 0.3 | -31 | -10..-9 | +0 |  | 1 |  | journal closes |
| `journal_open` | 3 | 0.7 | -32 | -11..-7 | +0 |  | 1 |  | leather journal opens |
| `journal_page` | 5 | 0.5..0.8 | -32 | -13..-8 | +0 |  | 1 |  | page turns |
| `journal_pencil` | 5 | 1.0..1.4 | -36 | -14..-8 | +0 |  | 1 |  | pencil draws the trophy, chain at random |

**music**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `music_menu` | 1 | 54.0 | -27 | -11 | +0 |  | 2 |  | menu, plays once, then silence |
| `music_trophy` | 1 | 25.0 | -26 | -10 | +0 |  | 2 |  | trophy page fills, warm G major |
| `music_waking` | 1 | 30.0 | -28 | -13 | +0 |  | 2 |  | death and waking up in the camp |

**pachy**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `pachy_alarm` | 2 | 1.6..2.0 | -20 | -2 | +0 |  | 1 | 8 / 350 | bark |
| `pachy_alarm_far` | 2 | 7.5..7.7 | -27 | -12 | -6 |  | 2 | 150 / 2500 | bark, heard from about 240 m (forest) |
| `pachy_breath_loop` | 1 | 11.5 | -34 | -16 | +0 | yes | 1 | 4 / 25 | breathing |
| `pachy_contact` | 3 | 1.7..2.1 | -23 | -9..-7 | +0 |  | 1 | 8 / 350 | two-part call |
| `pachy_contact_far` | 3 | 7.5..7.7 | -30 | -15..-14 | -6 |  | 2 | 150 / 2500 | two-part call, heard from about 240 m (forest) |
| `pachy_dying` | 2 | 4.0..4.6 | -23 | -5..-4 | +0 |  | 1 | 8 / 350 | last voice |
| `pachy_idle` | 3 | 1.1..2.4 | -28 | -12..-10 | +0 |  | 1 | 4 / 90 | grunt while feeding |
| `pachy_knock` | 4 | 0.9 | -27..-24 | -1 | +2..+6 |  | 1 | 10 / 500 | two domes meet, rut |
| `pachy_pain` | 2 | 1.7..1.9 | -19 | -2 | +0 |  | 1 | 8 / 350 | hit |

**para**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `para_alarm` | 2 | 2.8..3.3 | -16 | -2..-1 | +0 |  | 1 | 15 / 1400 | alarm trumpet, the herd leaves |
| `para_alarm_far` | 2 | 8.8..9.2 | -23 | -10..-9 | -6 |  | 2 | 150 / 2500 | alarm trumpet, the herd leaves, heard from about 650 m (lake) |
| `para_breath_loop` | 1 | 15.2 | -33 | -16 | +0 | yes | 1 | 4 / 60 | breathing through the crest |
| `para_contact` | 3 | 4.2..5.9 | -19 | -6..-4 | +0 |  | 1 | 15 / 1400 | long resonant crest call, slides between notes |
| `para_contact_far` | 3 | 9.8..11.3 | -26 | -13 | -6 |  | 2 | 150 / 2500 | long resonant crest call, slides between notes, heard from about 650 m (lake) |
| `para_dying` | 2 | 5.6..6.4 | -21 | -6..-5 | +0 |  | 1 | 15 / 1400 | last call |
| `para_idle` | 3 | 2.7..3.1 | -27 | -14..-13 | +0 |  | 1 | 8 / 200 | contact hum, herd at rest |
| `para_pain` | 2 | 1.9..2.2 | -17 | -2 | +0 |  | 1 | 15 / 1400 | hit |
| `para_young` | 3 | 1.6..1.9 | -22 | -10 | +0 |  | 1 | 8 / 450 | young one answers |

**rain**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `rain_heavy` | 1 | 58.0 | -21 | -6 | +0 | yes | 2 |  | downpour in a storm |
| `rain_hood` | 1 | 48.0 | -30 | -3 | +2 | yes | 2 |  | drops on the hood of the hunter, 2D |
| `rain_leaves` | 1 | 54.0 | -27 | -3 | +0 | yes | 2 |  | steady rain on leaves and ferns |
| `rain_light` | 1 | 50.0 | -33 | -3 | +0 | yes | 2 |  | light rain, also drip from the canopy after rain |
| `rain_tent` | 1 | 48.0 | -28 | -3 | +0 | yes | 2 |  | inside the tent |
| `rain_water` | 1 | 54.0 | -28 | -8 | +0 | yes | 2 |  | rain on the lake and river |

**rifle**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `rifle_bolt_back` | 5 | 0.4 | -22 | -5..-3 | +0 |  | 1 |  | bolt pulled back, stop, ejector throws the case |
| `rifle_bolt_down` | 5 | 0.3 | -26..-23 | -3 | +0..+3 |  | 1 |  | bolt handle closes, lugs lock |
| `rifle_bolt_forward` | 5 | 0.4 | -23 | -6..-3 | +0 |  | 1 |  | bolt pushed forward, strips a cartridge and chambers it |
| `rifle_bolt_up` | 5 | 0.3 | -24 | -5..-3 | +0 |  | 1 |  | bolt handle lifts, firing pin cocks |
| `rifle_cartridge_in` | 5 | 0.3..0.4 | -26 | -6..-3 | +0 |  | 1 |  | one cartridge pressed into the magazine |
| `rifle_case_dirt` | 4 | 0.5..0.6 | -32 | -8..-5 | +0 |  | 1 | 1 / 15 | fired case falls on dirt |
| `rifle_case_rock` | 4 | 0.6..0.8 | -28 | -8..-5 | +0 |  | 1 | 1 / 15 | fired case falls on rock |
| `rifle_case_water` | 4 | 0.3..0.4 | -31 | -12..-6 | +0 |  | 1 | 1 / 15 | fired case falls on water |
| `rifle_crack_supersonic` | 4 | 0.4 | -31..-30 | -1 | +0 |  | 1 | 5 / 150 | bullet passes the listener (bullet camera, shots over the lake) |
| `rifle_dry_click` | 5 | 0.3 | -28..-26 | -3 | +0..+3 |  | 1 |  | trigger on an empty chamber |
| `rifle_impact_armour` | 4 | 1.0..1.2 | -30..-27 | -2 | +0..+3 |  | 1 | 8 / 450 | bullet glances off ankylosaur plate or horn |
| `rifle_impact_bone` | 4 | 0.5 | -27 | -4..-2 | +0 |  | 1 | 8 / 400 | bullet hits bone or skull |
| `rifle_impact_dirt` | 4 | 0.9 | -27 | -2 | +0 |  | 1 | 5 / 250 | bullet hits earth |
| `rifle_impact_flesh` | 4 | 0.5 | -27 | -5..-2 | +0 |  | 1 | 8 / 350 | bullet hits soft body |
| `rifle_impact_rock` | 4 | 0.7..1.1 | -31..-28 | -2 | +0..+4 |  | 1 | 8 / 400 | bullet hits rock (even numbers with a ricochet) |
| `rifle_impact_water` | 4 | 1.2..1.3 | -27 | -3..-2 | +0 |  | 1 | 6 / 300 | bullet hits water |
| `rifle_impact_wood` | 4 | 0.6 | -27 | -2 | +0 |  | 1 | 6 / 300 | bullet hits a trunk |
| `rifle_lower` | 5 | 0.7 | -31 | -17..-11 | +0 |  | 1 |  | rifle goes down |
| `rifle_raise` | 5 | 0.7 | -29 | -14..-9 | +0 |  | 1 |  | rifle comes up to the shoulder |
| `rifle_safety` | 5 | 0.3 | -32..-28 | -3 | +0..+3 |  | 1 |  | safety catch (odd = off, even = on) |
| `rifle_scope_touch` | 5 | 0.3..0.4 | -32 | -13..-8 | +0 |  | 1 |  | glove touches the scope tube or turret |
| `rifle_shot_close` | 4 | 0.5 | -16 | -3..-1 | +0 |  | 2 |  | first person shot, starts at t=0 together with a tail |
| `rifle_shot_far` | 4 | 7.0 | -21 | -5..-2 | -8 |  | 2 |  | the same shot heard from 250 m; the same shot heard from 400 m; the same shot heard from 700 m; the same shot heard from 1200 m |
| `rifle_tail_forest` | 3 | 4.5 | -18..-17 | -2 | -3..-2 |  | 2 |  | tail of the shot, forest: play with rifle_shot_close |
| `rifle_tail_lake` | 3 | 7.5..7.6 | -18 | -2 | -3 |  | 2 |  | tail of the shot, lake: play with rifle_shot_close |
| `rifle_tail_open` | 3 | 3.0 | -21 | -8..-7 | -3 |  | 2 |  | tail of the shot, open: play with rifle_shot_close |

**step**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `step_forest_land` | 2 | 0.6..0.7 | -23 | -6 | +0 |  | 1 | 1.5 / 50 | landing on forest |
| `step_forest_run` | 7 | 0.4..0.5 | -25 | -6..-2 | +0 |  | 1 | 1 / 35 | hunter on forest, running |
| `step_forest_slow` | 7 | 0.5..0.7 | -30 | -11..-6 | +0 |  | 1 | 1 / 35 | hunter on forest, slow walk |
| `step_grass_land` | 2 | 0.6..0.7 | -25 | -7..-5 | +0 |  | 1 | 1.5 / 50 | landing on grass |
| `step_grass_run` | 7 | 0.5 | -27 | -11..-7 | +0 |  | 1 | 1 / 35 | hunter on grass, running |
| `step_grass_slow` | 7 | 0.6..0.7 | -32 | -15..-8 | +0 |  | 1 | 1 / 35 | hunter on grass, slow walk |
| `step_gravel_land` | 2 | 0.6..0.7 | -21 | -4..-3 | +0 |  | 1 | 1.5 / 50 | landing on gravel |
| `step_gravel_run` | 7 | 0.4 | -23 | -4..-2 | +0 |  | 1 | 1 / 35 | hunter on gravel, running |
| `step_gravel_slow` | 7 | 0.5..0.6 | -28 | -8..-4 | +0 |  | 1 | 1 / 35 | hunter on gravel, slow walk |
| `step_leaves_land` | 2 | 0.6..0.7 | -20 | -2 | +0 |  | 1 | 1.5 / 50 | landing on leaves |
| `step_leaves_run` | 7 | 0.4..0.5 | -22 | -5..-2 | +0 |  | 1 | 1 / 35 | hunter on leaves, running |
| `step_leaves_slow` | 7 | 0.6..0.7 | -27 | -9..-4 | +0 |  | 1 | 1 / 35 | hunter on leaves, slow walk |
| `step_moss_land` | 2 | 0.6 | -29 | -9..-8 | +0 |  | 1 | 1.5 / 50 | landing on moss |
| `step_moss_run` | 7 | 0.4..0.5 | -31 | -14..-11 | +0 |  | 1 | 1 / 35 | hunter on moss, running |
| `step_moss_slow` | 7 | 0.6..0.7 | -36 | -17..-14 | +0 |  | 1 | 1 / 35 | hunter on moss, slow walk |
| `step_mud_land` | 2 | 0.7 | -23 | -5..-4 | +0 |  | 1 | 1.5 / 50 | landing on mud |
| `step_mud_run` | 7 | 0.6 | -25 | -7..-4 | +0 |  | 1 | 1 / 35 | hunter on mud, running |
| `step_mud_slow` | 7 | 0.6..0.7 | -30 | -9..-2 | +0 |  | 1 | 1 / 35 | hunter on mud, slow walk |
| `step_rock_land` | 2 | 0.6 | -24 | -6..-3 | +0 |  | 1 | 1.5 / 50 | landing on rock |
| `step_rock_run` | 7 | 0.4..0.5 | -26 | -8..-2 | +0 |  | 1 | 1 / 35 | hunter on rock, running |
| `step_rock_slow` | 7 | 0.5..0.7 | -31 | -12..-8 | +0 |  | 1 | 1 / 35 | hunter on rock, slow walk |
| `step_snow_land` | 2 | 0.6..0.7 | -23 | -5 | +0 |  | 1 | 1.5 / 50 | landing on snow |
| `step_snow_run` | 7 | 0.4..0.5 | -25 | -10..-5 | +0 |  | 1 | 1 / 35 | hunter on snow, running |
| `step_snow_slow` | 7 | 0.5..0.6 | -30 | -15..-10 | +0 |  | 1 | 1 / 35 | hunter on snow, slow walk |
| `step_water_land` | 2 | 0.8 | -21 | -3..-2 | +0 |  | 1 | 1.5 / 50 | landing on water |
| `step_water_run` | 7 | 0.7..0.8 | -23 | -4..-2 | +0 |  | 1 | 1 / 35 | hunter on water, running |
| `step_water_slow` | 7 | 0.7..0.8 | -28 | -10..-4 | +0 |  | 1 | 1 / 35 | hunter on water, slow walk |

**thunder**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `thunder_far` | 4 | 13.5..14.0 | -25 | -6..-3 | -4 |  | 2 |  | thunder 3.5 km away; thunder 5.2 km away; thunder 7.5 km away; thunder 4.3 km away |
| `thunder_near` | 4 | 9.0..9.5 | -22..-16 | -1 | +0..+6 |  | 2 |  | strike at about 160 m, start 0.5 s after the flash; strike at about 260 m, start 0.8 s after the flash; strike at about 420 m, start 1.2 s after the flash; strike at about 330 m, start 1.0 s after the flash |

**trex**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `trex_alarm` | 2 | 3.0..3.5 | -17 | -1 | +0 |  | 1 | 18 / 1200 | attack: deep growling breath with a hiss, like a crocodile, not a roar |
| `trex_alarm_far` | 2 | 8.5..8.9 | -24 | -9 | -6 |  | 2 | 150 / 2500 | attack: deep growling breath with a hiss, like a crocodile, not a roar, heard from about 500 m (forest) |
| `trex_breath_loop` | 1 | 24.0 | -28 | -10 | +0 | yes | 1 | 4 / 60 | deep breathing behind the hunter; period 6 s |
| `trex_contact` | 4 | 3.6..7.8 | -20 | -5..-4 | +0 |  | 1 | 18 / 1200 | closed mouth boom, felt more than heard; needs a subwoofer path, audible part 60-240 Hz |
| `trex_contact_far` | 4 | 9.1..13.0 | -27 | -14..-12 | -6 |  | 2 | 150 / 2500 | closed mouth boom, felt more than heard; needs a subwoofer path, audible part 60-240 Hz, heard from about 500 m (forest) |
| `trex_dying` | 2 | 7.1..7.8 | -21 | -2 | +0 |  | 1 | 18 / 1200 | last breath |
| `trex_hiss` | 3 | 2.2..3.0 | -21 | -8..-6 | +0 |  | 1 | 18 / 1200 | open mouth hiss, threat at close range |
| `trex_idle` | 3 | 2.5..3.6 | -27 | -11..-3 | +0 |  | 1 | 18 / 1200 | throat rattle at rest; sniffs the wind, breathes out; low grumble |
| `trex_jaw` | 4 | 0.9 | -24..-20 | -1 | +0..+3 |  | 1 | 18 / 1200 | jaws clap shut |
| `trex_pain` | 2 | 2.0..2.5 | -17 | -1 | +0 |  | 1 | 18 / 1200 | hit |

**tri**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `tri_alarm` | 2 | 2.2..2.9 | -19 | -2 | +0 |  | 1 | 12 / 500 | alarm huff before the turn and the charge |
| `tri_alarm_far` | 2 | 7.9..8.5 | -26 | -12..-11 | -6 |  | 2 | 150 / 2500 | alarm huff before the turn and the charge, heard from about 260 m (forest) |
| `tri_breath_loop` | 1 | 17.2 | -31 | -13 | +0 | yes | 1 | 4 / 60 | breathing, large nostrils |
| `tri_calf` | 3 | 1.4..1.7 | -23 | -11..-9 | +0 |  | 1 | 6 / 250 | young one calls |
| `tri_contact` | 3 | 2.9..3.9 | -21 | -4..-3 | +0 |  | 1 | 12 / 500 | low bellow, contact inside the group |
| `tri_contact_far` | 3 | 8.0..9.1 | -28 | -15..-13 | -6 |  | 2 | 150 / 2500 | low bellow, contact inside the group, heard from about 260 m (forest) |
| `tri_dying` | 2 | 5.6..6.4 | -21 | -3..-2 | +0 |  | 1 | 12 / 500 | last groan and breath out |
| `tri_idle` | 3 | 1.5..2.4 | -27 | -11..-4 | +0 |  | 1 | 12 / 500 | snort; low grunt; three soft grunts |
| `tri_pain` | 2 | 1.9..2.3 | -18 | -2 | +0 |  | 1 | 12 / 500 | hit, bawl |

**trunk**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `trunk_hit` | 4 | 2.4..2.7 | -28..-26 | -1 | +5..+8 |  | 1 | 10 / 350 | animal runs into a tree, the crown answers |

**ui**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `ui_back` | 1 | 0.1 | -37 | -11 | +0 |  | 1 |  | interface: back |
| `ui_deny` | 1 | 0.1 | -37 | -12 | +0 |  | 1 |  | interface: deny |
| `ui_mark` | 1 | 0.2 | -37 | -16 | +0 |  | 1 |  | interface: mark |
| `ui_move` | 3 | 0.1 | -37 | -10..-8 | +0 |  | 1 |  | interface: move |
| `ui_page` | 1 | 0.2 | -37 | -14 | +0 |  | 1 |  | interface: page |
| `ui_select` | 1 | 0.1 | -37 | -10 | +0 |  | 1 |  | interface: select |

**water**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `water_drip` | 8 | 0.3..0.5 | -33..-30 | -5..-3 | +0 |  | 1 | 1 / 18 | single drip into water |
| `water_riffle` | 1 | 56.0 | -23 | -8 | +0 | yes | 2 | 5 / 70 | shallow fast water over gravel, the ford |
| `water_river_far` | 1 | 60.0 | -32 | -20 | +0 | yes | 2 | 40 / 260 | river behind the trees, 40-200 m |
| `water_river_near` | 1 | 60.0 | -23 | -10 | +0 | yes | 2 | 6 / 60 | at the bank of the river, up to 8 m |
| `water_stream_forest` | 2 | 52.0 | -26 | -4 | +0 | yes | 2 | 3 / 35 | small stream in the forest |
| `water_waves_shore` | 2 | 66.0 | -27..-24 | -6..-3 | +0 | yes | 2 | 5 / 60 | small waves on pebbles; lake shore in wind |

**wind**

| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |
|---|---|---|---|---|---|---|---|---|---|
| `wind_grass` | 3 | 64.0 | -34..-23 | -10..-4 | +0 | yes | 2 |  | wind in grass, strength 1 of 3; crossfade by wind speed; wind in grass, strength 2 of 3; crossfade by wind speed; wind in grass, strength 3 of 3; crossfade by wind speed |
| `wind_leaves_broad` | 3 | 64.0 | -34..-23 | -8..-4 | +0 | yes | 2 |  | wind in broad, strength 1 of 3; crossfade by wind speed; wind in broad, strength 2 of 3; crossfade by wind speed; wind in broad, strength 3 of 3; crossfade by wind speed |
| `wind_leaves_conifer` | 3 | 64.0 | -34..-23 | -18..-5 | +0 | yes | 2 |  | wind in conifer, strength 1 of 3; crossfade by wind speed; wind in conifer, strength 2 of 3; crossfade by wind speed; wind in conifer, strength 3 of 3; crossfade by wind speed |
<!-- /TABLE -->

## Last check (690 files, `Work/audio/check.txt`)
No clipping, no loop seams (worst step at a loop point 0.57 of the file's own 99.9 % sample step), no repeating envelope over 0.5 in beds, wind, water and rain. Mean offset under 0.004: only in short 20-40 Hz steps, where it is the wave itself and not a constant offset.
Closest variants, on purpose the same object: `ui_move`, `rifle_dry_click`, `rifle_safety`. Level differences inside a group (`thunder_near` 6 LU, `dstep_giant` 4 LU) are balanced by `gain_db` per file.
If a build part fails with a memory error, the shared PC was full: `build.py` waits for 6 GB of free commit and retries.
The runtime side (import, buses, echo) is described in `Docs/SOUND_RUNTIME.md`; after any rebuild run `python Scripts/ue/audio_import.py` again, only changed files are imported.
