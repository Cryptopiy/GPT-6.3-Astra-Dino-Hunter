[Русский · машинный перевод](README.ru.md)

<!-- archive -->

# Assets/audio: every sound of the game, computed

No samples, no downloads. `python Assets/audio/build.py` makes 48 kHz 24 bit WAV files, the import manifest, the run-time bank and the table of levels.

| File | Contents |
|---|---|
| `dsp.py` | noise with a given spectrum, fractal envelopes, modal bodies, granular crunch, air bubbles (Minnaert), vocal folds, vocal tracts, air absorption (ISO 9613), echoes from scatterers and slopes, loudness |
| `reg.py` | `@snd(name, n, group, spl, kind, var, ref, verb)` registers a sound; `spl` is the level at 1 m in dB |
| `weapon.py` | rifle, echoes, bullet impacts, cloth, breath, heart; also `place_ir`, the impulse responses of the reserve |
| `steps.py` | hunter, animals by weight, falls, plants, horns, club |
| `voices.py` | seven species, eleven calls each, distant pterosaur |
| `ambience.py` | wind, rain, water, thunder, insects, frogs, winter, menu (loops are computed on a circle, there is no seam to hide) |
| `birds.py` | 17 birds as syllable grammars, wing beats |
| `camp.py` | fire, tent, journal, interface |
| `build.py` | makes what changed (hash of module + `dsp.py`), `--only pattern,pattern`, `--jobs`, `--force`, `--ir` |
| `look.py` | spectrogram sheets: `look.py out.png name_01 pattern*` |
| `report.py` | analysis of a recording of `-TestAudioOut` |
| `levels.csv` | length, loudness, spectrum, seam, level at 1 m of every file |

A new sound: write a function with `@snd`, run `build.py --only name`, look at it with `look.py`, import with
`python Tools/ue.py --project _wt/tools/DinoHunter cmdlet DinoImport -Manifest=Assets/audio/import.json`. The bank JSON is read at the start of the game, so
levels can be tuned without compiling. Start the full build through the guard: `python Tools/guard.py 1.5 -- python Assets/audio/build.py --jobs 3`.
