[Русский · машинный перевод](STATE.ru.md)

<!-- archive -->

# State on 25 December, read after Docs/PROJECT.md

The game exists and runs: packaged build `Build/Windows/DinoHunter.exe` (build 12b, do not touch it, only the coordinator replaces it). Six of seven animals are in it, hunting from track to journal works.
About 8 active hours are left for the whole project. Aim: the picture of the video. History and details: NOTES.md (last sections), older documents in Docs/.

## What changed since the documents were written
- **Source, Content, Scripts, Shaders of the main folder are the truth.** All old sandboxes are deleted. For C++ make a fresh one: `python Tools/sb.py create <name>`, build with `bash Tools/build.sh --sb <name>`
  (shared farm, about a minute; owned folders are listed in Work/farm/own.json), test in it, then `python Tools/sb.py push <name> --own <folders>` and say so in the report. Work without C++ needs a sandbox only for its own editor (`Tools/ued.py --sb <name>`).
- Run the real game: `python Tools/game.py --sb <name> -- -Scene=World -Place=River -Hour=8 -Season=Summer -Weather=Clear -Seed=7 -HUD=0 -Res=1920x1080 -Warmup=4 -Shot=Work/<area>/x.png` (about 40 s, uncooked: sees your saved assets at once);
  `--packaged` = build 12b (30 s). `-ShotEvery=0.5 -Seconds=6` gives a series. Camera paths: `-Camera=Free -CamPath=Paths/x.json` (Docs/CAPTURE.md, examples in Paths/). Places: `Content/Data/places.json`.
- **GPT 6.3 Astra makes no pictures until 27 December.** Never call Tools/astra.py or Tools/ref.py. 825 finished pictures are there: find the fitting ones in REFERENCE_MAP.md and References/, look at them, build after them.
  If a visible thing has no fitting picture, do not invent it: add an entry {out, refs, prompt} to References/jobs/wait_astra.json and work on something else. No other picture generator.
- Disk: the folder must stay under 40 GB. Delete your test frames when you are done; keep only what the report names. No bulk copies of assets as backup: at most the few files you change, zipped, in Work/handoff.
- Memory rule and slots as in Docs/PROJECT.md (20 GB for all of us, Tools/slot.py enforces it). Close your editor when you do not need it.
- Never save a map. L_Reserve is assembled by scripts (Scripts/ue/world_build.py, planting_build.py, Scripts/ue/water/...); if your change needs the map rebuilt, say so exactly in the report or do it if your brief says so.

## Working style now
Time and tokens are short. Look first, find the few causes that spoil the picture most, fix them at the root, prove it with new pictures at the same camera, stop. Read only the documents and code you need (search, do not read whole folders).
Make pictures 1280-1920 wide, look at them one by one or as sheets (`python Tools/sheet.py out.png --w 900 --cols 2 a.png b.png`). Compare honestly with the reference beside it. Prefer numbers in json/material parameters to new systems.
Do not start background loops that outlive you. Final answer: what is better now (before/after picture paths), what is still weak, which assets/files changed.

## After the crash (25 December, 16:15)
The computer ran out of memory and restarted. All assets, data and sources were checked: intact. New rules, built into the tools:
- Memory is booked at the desk of both games (`Tools/shared_mem.py`), Tools/slot.py does it for every start: a job begins when its expected peak fits. Up to two Unreal processes of this project run together while the graphics card has 6 GB free. Tools/governor.py stops a job of ours only when the desk names it in an emergency (Work/logs/guard.log): then run it again.
- So every start is precious: collect many pictures, scenes and checks into one start (`Scripts/nature/tour.py`, sets, -ShotEvery), do everything that needs no engine first, never queue two versions of the same thing, never wait in long sleep loops with several queued runs. An idle shared editor closes by itself after a few seconds when somebody waits.
- C++ only? Test in the packaged game: sandbox -> `sb.py push` -> `python Tools/localbuild.py game Development` -> copy Binaries/Win64/DinoHunter.exe to Work/autbuild/Windows/DinoHunter/Binaries/Win64/ -> `python Tools/game.py --packaged --exe Work/autbuild/Windows/DinoHunter.exe -- ...` (16 s start). Staged scenes can be tried there with -SetFile=<json>.
- Final build starts at 18:10 local time: everything must be saved and pushed before 18:00.

