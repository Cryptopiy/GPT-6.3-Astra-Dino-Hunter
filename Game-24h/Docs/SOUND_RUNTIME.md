[Русский · машинный перевод](SOUND_RUNTIME.ru.md)

<!-- archive -->

# Sound in the game (sound runtime team)

Code `Source/DinoHunter/Sound`, sounds `/Game/Audio`, tables `Content/Data/audio.json, audio_ir.bin, audio_world.bin`. Files and their making: Docs/AUDIO.md.

## How to use (C++)
`UDinoSoundSubsystem* S = UDinoSoundSubsystem::Get(this);` never null in a game world; every call is safe without an audio device.

| Who | Call |
|---|---|
| anything in the world | `Play("camp_mug", Location)`: name without `_NN`; variant, distance, delay, echo, hills, leaves are done inside. `LoudnessDb` = dB at 1 m, 0 = table |
| in the hunter's hands / head | `Play2D("rifle_safety")`, interface `Play2D("ui_move")` |
| exact moments of an animation | `PlayIn(delay, ...)`, `Play2DIn(delay, ...)`: call once when the phase starts, one call per mark (`rifle_bolt_up` 0.00, `rifle_bolt_back` at the mark, `rifle_bolt_forward`, `rifle_bolt_down`; the case: `PlayIn(0.45, "rifle_case_dirt", ...)`) |
| shot | `Shot(Muzzle, Direction)` and nothing else: blast, tail of forest / open / lake, deaf ears and ringing, silence of the small life; for a listener further than 30 m the late far report and the bullet's crack. `Play("rifle_shot_close")` ends up here too |
| bullet strikes | `BulletHit(EDinoSurface, Location)`: the delay of the sound is added inside, call it at the moment of the strike |
| hunter's feet | `HunterStep(Surface, FootLocation, SpeedMs, Stance)` per foot, `HunterLand(...)`. Snow cover, dry autumn leaves and wetness are added inside |
| hunter's body | `SetHunterBody(FDinoHunterBody)` every tick: breath loops, held breath, heartbeat at the real pulse, plants brushing |
| animals' feet | `AnimalStep(MassKg, Surface, Location, Impact)` per foot (1 walk, 2 run, 3 landing) |
| animals' voices | `float Sec = Voice(Dino, EDinoVoice::Alarm, Excitement)`: own pitch from size, age and Id; returns the length for the jaw |
| death | `BodyFall(MassKg, Location)` when the body meets the ground |
| silence | `Hush(Location, RadiusCm, Amount, Seconds)`; done automatically for shots, alarm calls, fights and round every living Tyrannosaurus (90 m) |
| hearing of animals | `BackgroundDb(Location)`; already registered as `UDinoStimulusSubsystem::MaskingProvider` |
| menu, death, sleep | `SetWorldVolume(0..1, seconds)`; interface and music are not touched |

Done by the subsystem alone: all beds, wind, rain, water, thunder (from UNatureSubsystem's strikes), small life, breathing of animals near by, bodies in bushes.
`Play` returns a component that the subsystem drives every tick (volume, filter, place): use it only for `Stop()` / `FadeOut()`. Loops (`*_loop`, `camp_fire_loop`) run until `Stop()`.

## New or changed sounds
`python Scripts/ue/audio_import.py [--sb name]` measures all WAVs, writes the tables and imports what changed (stamp = md5). Default level, size, echo, priority of a sound: the list `RULES` in that script (first match wins).
Run it again when `Source_Assets/world/maps.npz` changed: it makes `audio_world.bin` (6 m grid: crown cover, conifer/broadleaf share, grass, rock, height, distance to the lake, level of running water; list of noisy water cells). Check picture: `Work/snd/world.png`.
`Scripts/audio_rt/small_life.py` makes the single birds, frog, owl, rustle, cone, creak, insect and ringing ears in `Source_Assets/audio_rt` (they were not in the main set).
All waves: ForceInline (no streaming, so nothing starts late), Bink.

## The law of levels
- Everything is counted in dB SPL. At the ear: `L1m - 20 log10(d) - 0.0045 d - leaves(<= 18) - hill(<= 24, Maekawa)`; inside the size of the source no louder.
- One curve turns the level at the ear into loudness of the mix (`Loudness()`): 20 dB -> -45 LUFS, 40 -> -30, 60 -> -20, 80 -> -14, 100 -> -10, 120 -> -7, 140 -> -5. So quiet things keep nearly true distances (4.5 dB per doubling below 40 dB), loud ones are pressed together as the ear does; the order of loudness is always true.
- Air: four one-pole filters with 0.026 dB/m at 4 kHz. Leaves and hills: low-pass of the source. Voices beyond ~0.45 of the recorded distance use their `_far` recording.
- Echo: impulse responses forest 1.8 s, meadow 1.8 s, lake basin 7.6 s in three convolution buses; the send of each sound follows the place of the source and of the listener, falls only 10 log10(d), so far things are wetter.
- Speed of sound 343 m/s for everything further than 6 m.
- Near shot: the ears lose 20 dB and highs, back in about 4 s, faint ringing 3 s.
- Output stage: +6 dB, look-ahead limiter 5 ms at -1 dBFS.
- 96 mixer voices; 52 single sounds at most (the quietest and least important fades), sounds more than 24 dB under the background do not start.
- Direction: own spatializer `DinoSpatial` (registered in code, no ini): time difference, head shadow, darker behind; stereo files are a 30 m wide front at the distance of the emitter. Beds play twice, facing north and south, so the field stays fixed in the world when the head turns.
- Wind: one emitter 25 m upwind and one downwind, each with the wind at its own place: gusts are heard travelling through.
- Water: energy of all noisy cells within 420 m, two sliding emitters per kind (river, riffle, stream, lake shore).

## Test without a window
`python Scripts/audio_rt/record.py --sb snd every` (or names) records the scenes of `Sound/DinoSoundTest.cpp` through the offline device (`-nullrhi -deterministicaudio`), then `python Scripts/audio_rt/analyse.py Work/snd/out` makes a table and spectrogram pictures.
Console: `dino.Sound.Debug 1` lists the voices every second, `dino.Sound.Life 0..n` rate of small life.

- **Never set the volume of a returned component as if it were the level.** The subsystem writes `VolumeMultiplier` itself; a value set from outside is now taken as an extra gain 0..1 (`FDinoSoundActive::Own`). Before 25 December the camp fire
  (`DinoCamp.cpp`, every frame) overwrote its level: a -8 dBFS roar at 40-600 Hz lay under every clip and every game, anywhere in the reserve. Check of a clip: `python Scripts/ai/sound_probe.py`; find a wrong sound: cvar `dino.Sound.Solo <beginning of the name>`.
