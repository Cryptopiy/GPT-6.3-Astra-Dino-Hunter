# How Dino Hunter was made

[Русский](WORKFLOW.ru.md) · [AI brief](AI.en.md) · [Build guide](BUILD.en.md) · [Home](README.md#en)

**Start with a single comparison.** Open the [visual target](Game-48h/Pairs/triceratops_charge_ref.png) and the [game capture](Game-48h/Pairs/triceratops_charge_game.png). Compare camera height, the animal's size against the horizon, head angle, foot contact and light direction. Find `triceratops_charge` in the [48h index](Game-48h/Pairs/index.json) to trace the task from reference to in-game result.

## The experiment

Both projects started from the same brief. Original development used Claude Opus 5.6 Max in Ultracode mode. GPT-6.3 Astra generated visual targets and participated in continued development. Folder names identify the planned active work budgets. The plans excluded interruptions and idle time. These labels do not certify actual elapsed work.

Each reserve features Triceratops, Parasaurolophus, Tyrannosaurus, Deinonychus, Pachycephalosaurus, Ankylosaurus and Gallimimus. The core loop runs from finding tracks to recording the encounter in a field journal. Animals respond to sight, sound and scent carried by wind.

| Where to look | [24h](Game-24h) | [48h](Game-48h) |
|---|---|---|
| Code | [Game module](Game-24h/Source/DinoHunter) and editor module | [Separate modules](Game-48h/DinoHunter/Source) for the world, creatures, weapons, audio, graphics and editor |
| Model pipeline | [Scripts/dinokit](Game-24h/Scripts/dinokit) → Source_Assets | [Assets/dinokit](Game-48h/Assets/dinokit) → Assets/build |
| Import | [DinoHunterEditor](Game-24h/Source/DinoHunterEditor) | [DinoHunterEd](Game-48h/DinoHunter/Source/DinoHunterEd) |
| Comparisons | [101 pairs and 4 standalone captures](Game-24h/Pairs) and [camera parameters](Game-24h/Pairs/shots.json) | [47 pairs](Game-48h/Pairs) and the [index](Game-48h/Pairs/index.json) |
| Ledger | [829 entries](Game-24h/References/index.jsonl), including 4 from the author | [431 entries](Game-48h/References/index.jsonl), including 21 from the author |
| Results | [24h report](Game-24h/REPORT.en.md) | [48h report](Game-48h/REPORT.en.md) and [tests](Game-48h/Docs/tests) |

## 1. Establish visual targets

The [Style folder](Game-24h/Style) contains ten shared views. `01` establishes eye height and rifle placement, while `04` returns to the same spot in winter. `02` and `06` show the understory and tracks. Use `03` for herd scale in the river, and `07` and `05` for the same predator in different light. Study `08` and `09` for the rifle and hands. Check the effect of the scope in `10`. Read the [original prompts](Game-24h/Style/PROMPTS.md) and [reference map](Game-24h/REFERENCE_MAP.en.md).

**Create an image for every visible feature before implementing it.** For an animal, capture side, front and top views, head, feet, skin and key poses. For the rifle, cover both sides and hand motion phases. For the world, request wide shots, individual plants, ground, wet surfaces, fog and seasonal changes. Plan UI and effects visually too. Reject mirrored parts, anatomical errors and inconsistent views.

For example, the 24h team used both `Style/01.png` and `Style/09.png` to make `References/rifle/fp_bolt_lift.png`. The first locks the camera, the second guides the hand. The bolt handle belongs on the right when looking from the stock toward the muzzle. The receiver can hide it from a left-side view.

Each line of `References/index.jsonl` is a JSON record with a target `file`, `model`, `prompt` and input `refs`. The companion `translations.jsonl` keeps the same line numbers. Reuse the original prompt when reproducing a task. Twenty-five entries carry `source=author`. A temporary crop named `flank_in.png` is missing from one 48h input set. The record lists it under `missing_inputs` and the resulting image is present. When a filename was reused, prior versions may have a suffix such as `_v1`.

## 2. Bring one asset all the way into the game

Begin with one animal and one area. For 24h, read the [sculpting notes](Game-24h/Docs/DINO_SCULPT.md), [rig notes](Game-24h/Docs/DINO_RIG.md) and [pipeline script](Game-24h/Scripts/dinokit/full.sh). Refinement leads to retopology, splitting into parts, UV unwrapping in Blender, texturing, building the game mesh and reviewing matching views.

The 48h [creature toolkit](Game-48h/Assets/dinokit/README.md) uses metres, X forward, Y left, Z up. `export.py` converts to Unreal centimetres. Species and import settings live in `Assets/dinos/<species>/`. The sequence `mesh → uv → fine → bake → final` separates form, UVs, detail, baking and export. After rigging and weighting, check feet on slopes, head rotation, breathing and walk-to-run transitions. Review age variants separately.

## 3. Complete the play loop

1. Pick a lakeshore, a patch of forest and a clearing. Fix a camera. Change season and time with geometry held constant. Compare the horizon, foliage coverage, precipitation, reflections and night silhouettes.
2. Follow the rifle from carry to aiming. Match the wrist, bolt and round at key poses. Check reloading with different round counts, sound timing and return to aim.
3. Separate perception, decisions and animation. Save the seed, place, time and weather. Run each encounter with ten seeds. The original brief targeted at least three distinguishable outcomes per species. Record actual results.
4. Play from tracks to journal. Check that the trophy matches the shot, the animal reacts to the actual hit and hints and controls work in both languages.

## 4. Compare with a game capture

After [restoring the data](BUILD.en.md), run commands from the respective game folder. The first game includes [camera paths](Game-24h/Paths), the second supports [scripted player input](Game-48h/COMMANDS.en.md). Keep new captures separate until reviewed.

```powershell
# Game-24h
.\Build\Windows\DinoHunter.exe -Scene=Showcase -Set=style07 -HUD=0 -Shot=Shots/review07
python Tools/pairs.py shoot --only trex_ridge
python Tools/pairs.py sheet --only trex_ridge

# Game-48h
python Tools/pair.py --verify
python Tools/reference_audit.py
```

`sheet` uses the new take from `shoot`. Run `accept` only after review because it overwrites the game side of the stored comparison. Some pairs show earlier revisions of the world. Check the current build for the final look.

## 5. Hand off the work

Record the engine version, build command, map, asset list, inputs, prompts, reproduction settings, before and after frames, known issues and the next specific test. Track active time separately from downloads or downtime. Keep session logs local. Publish technical findings after removing private data.

The original `Tools/astra.py` utilities require an authenticated local Codex installation and model access. They send selected images and the prompt to the generator. Existing materials are usable offline after download. You can also save a new image manually, record its provenance and apply the same checks. Marked archival translations may contain terminology errors. Cross-check commands against the source.
