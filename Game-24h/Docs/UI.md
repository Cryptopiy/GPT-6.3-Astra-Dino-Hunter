[Русский · машинный перевод](UI.ru.md)

<!-- archive -->

# Interface, journal, trophy view, camp

Code: `Source/DinoHunter/UI`, `Source/DinoHunter/Camp`. Assets: `/Game/UI`, `/Game/Camp`. Scripts: `Scripts/ui`, `Scripts/camp`, `Scripts/ue/ui_build.py`, `Scripts/ue/camp_build.py`.
No stock widgets, no blueprints: one Slate canvas (`SDinoRoot`) over the viewport, everything painted by `FDinoPen` (DinoUIStyle.h) in design units: the screen is always 1440 high.

## For other code: `UDinoUISubsystem::Get(this)->`
| Call | What |
|---|---|
| `ShowTitle()` | main menu over the living camp (spawns `ADinoCamp` at the anchor of WORLD.md if the map has none) |
| `StartHunt(bOpening)` | leaves all screens, gives view and keys to the pawn; `true` = the 20 s opening first |
| `OnStartHunt`, `OnQuitToTitle` | bind to do more than that on "Охота" / "Выйти в меню"; unbound = the UI does it itself |
| `BlocksInput()` | a screen has mouse and keyboard. `ADinoHunterPawn::SetControl` is called by the UI |
| `ShowLoading(bool)`, `Fade(to, seconds)` | loading picture with a hint, black screen |
| `Say(text, s)`, `HintOnce(id, s)` | quiet line at the lower edge; key hint once per save game |
| `ExamineTrophy(animal)`, `AddTrophy(trophy, bShowPage)` | trophy view, or straight into the book |
| `Text("key", {args})` | string table in the current language |

The UI binds itself to `ADinoHunterPawn` (OnJournal, OnMenu, OnHints, OnExamine, OnWindTest, OnWoke, `Looking()` for the prompt, `CampFeet/CampYaw`), to `UNatureSubsystem` (rest, hour, season, wind) and to `ADinosaur::MakeTrophy()`. All of these are optional at compile time (`__has_include`).
With `-HUD=0` nothing is painted except fades and the loading picture; the path of the bullet in the trophy view is part of the 3D picture and stays.

## Texts
`Scripts/ui/make_strings.py` -> `Content/Data/strings.json`: `"key": ["русский", "English"]`. Edit the script, run it. Numbers, weights, clock, compass words, "5 минут" forms, reason of the score: `FDinoText`.

## Fonts (drawn by us, Cyrillic + Latin)
- `Content/Data/Fonts/DinoHand.ttf` (`Scripts/ui/handfont.py`): pen paths + steel nib model, three variants of every letter in the private area, chosen in turn by `FDinoPen`.
- `Content/Data/Fonts/DinoPrint.ttf` and `DinoText.ttf` (`Scripts/ui/printfont.py`): book face with serifs from skeletons, automatic spacing and a kern table. `DinoText` is the cut with stronger hairlines;
  `FDinoUIStyle::Font` takes it by itself for every `EDinoFont::Print` under 64 units and for the key caps. A missing file falls back to Roboto.
- The title picture `T_UI_Title` is set in the same face: `Scripts/ui/title.py`.

## Rules of the look
- The interface speaks in the book face, handwriting lives only in the journal. One heading style (`Head`: 84-104 units, warm pen stroke below), left margin 172, right panels end 172 before the edge.
- Text over the world always has something dark behind it: `Pen.Side(X1, X2, A)` = full strength up to X1, soft end at X2 (menus .55-.82), `Pen.Patch` = soft patch without edges (prompt, hint, note, wind, rounds .70-.86).
  Nothing that must be read is under 36 units (27 px at 1080p) or under 0.84 opacity; exceptions: footer of the journal 30.
- Slate blur (`Pen.Blur`) is drawn under pause, controls and the flat book, but does not show in offscreen test pictures: the look never depends on it, the dark side does the work.
- `FString::ToUpper/ToLower` do not touch Cyrillic: use `FDinoText::Upper/Lower`.
- Engine messages on screen are switched off by the UI (`GAreScreenMessagesEnabled`).

## Journal
`UDinoJournal`: save slot `DinoJournal` (best trophy per species, number taken, hints seen, opening seen). `-ResetJournal` deletes it. While recording or taking pictures the book is not saved (`-SaveJournal` forces it).
Spread 0 = contents with seven silhouettes, 1..7 species. A spread is painted into a 2560 x 1600 render target (`Render(spread, fill, slot)`), shown on the 3D book when the hunter is within 3.2 m of the table, otherwise full screen.
The drawing: `T_Plate_<Species>_C` (wash colour as a ratio to paper, A = ink lines) and `_M` (R order of ink, G order of wash, B pencil outline), made by `Scripts/ui/ui_tex.py plates` from `References/journal/page_*.png`; material `M_UI_Plate` with `Ink`, `WashT`, `Pencil`.
The faint pencil drawing of an empty page is made by `sketch()` in `ui_tex.py` out of the finished page (`THR` = darkness per species that still counts as animal and not as ground shadow).
The pages on the table are lit for reading: `Read` (0.60) in `M_BookPage`/`M_BookLeaf` is brightness tied to the exposure, one third is the real light, so dapples stay visible but do not hide the text, and the book can be read at night.
Filling takes 11.5 s: ink 0.4-3.4, wash 2.4-6.6, values from 5 s one after another, score ring last.

## Trophy view
`ADinoTrophyView`: organs are meshes from `Scripts/ui/organs.py` (reads `Content/Data/dinos/<species>_organs.json`, run again when it changes, then `ui_build.py` part `organs`), one per bone, listed in `Content/Data/organ_meshes.json`. A scene capture draws only them and the line; `M_TrophyPost` lays the picture over the skin (custom depth of the body, so grass in front stays in front).

## Camp
`ADinoCamp`, +X looks to the lake. Plan in metres at the top of `DinoCamp.cpp` (`DinoCampPlan`). Pieces settle on the ground by traces at the start and once more after 0.7 s.
Actors with the tag `Examine`: journal, fire. `WakeSpot()`, `TitleView/FireView/BookView/OpeningView`, `SetFire(0..1)`; the fire follows the light of the day by itself.
Models: `Scripts/camp/props.py` (hard things, numpy), `Scripts/camp/cloth.py` (tent, bedroll: Blender cloth), `Scripts/camp/drape.py` (jacket over the table corner: own cloth in numpy, 2 min), `Scripts/camp/textures.py` (Astra pictures -> C, N, ORM; all 15 are made from real pictures now, `logends` is one disc cut out of the sheet), then `Scripts/ue/camp_build.py`. Look-dev without Unreal: `bash Scripts/camp/pv.sh '<json>'` (Cycles), or in seconds without any slot `python Scripts/camp/splat.py out.png '<json>'` (numpy, shows holes and wrong sides like the game).
Embers are real brightness in nits (`Embers` 80-170 in `SL` of camp_build.py): invisible by day, glowing at night. `camp_build.py` ends with `save_dirty()`: `matlib` does not notice when another editor or a running game holds an asset file and the save fails silently.
Vertex colour: r = soot and dirt, g = random per piece, b = ember glow, a = moss or worn edge.

## Rest
Hour, weather, season on one panel, then the camera sits by the fire and `UNatureSubsystem::StartTimelapse(..., 14 s)` runs in view.

## Tests without hands
`-UiScript="title;wait 3;shot Work/ui/title.png;key Down;key Enter;wait 1;shot Work/ui/x.png;quit"` (or `@file`, one step per line). Steps: `cam x,y,z,tx,ty,tz,fov` (free camera in camp metres), `hour h, weather 0-4, season 0-3, hurt` (death and waking), `title, open <settings|controls|pause|journal|rest|loading>, back, start [opening], page n, fill <species 0-6>, examine, rest h,w,s, note, prompt <key>, hint <id>, wind, ammo n, keys, key <UE key>, click x,y, hover x,y, lang en|ru, exec <console>, wait s, shot file, quit`.
`-UiTrophies=N` fills the first N pages with sample values (never saved). `-Lang=en`. Options are kept in `Saved/dino_options.json`.

## Needed in files of others
- `Config/DefaultGame.ini`: `+DirectoriesToAlwaysCook=(Path="/Game/UI")` and `(Path="/Game/Camp")` (all assets are loaded by name).
