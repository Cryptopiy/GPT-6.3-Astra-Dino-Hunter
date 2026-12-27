[Русский · машинный перевод](ui-camp-look.ru.md)

<!-- archive -->

AREA: Menu, journal, trophy view, rest, camp. Read Docs/STATE.md, UI.md. You own Source/DinoHunter/UI, Source/DinoHunter/Camp, /Game/UI, /Game/Camp, Content/Data/strings.json, Scripts/ui, Scripts/camp. Sandbox `uic`.
Make fresh pictures of every screen at 2560x1440 (Docs/UI.md describes the test switches): title, settings, controls, pause, field prompts (track, blood, wind), rest at the fire, trophy view, journal with 0, some and 7 trophies, page filling, loading. Compare with References/ui, References/journal, References/camp, Style/08. Known defect: rest panel text is thin, small and unreadable on the bright lake (Pairs/camp_fire_game.png), general contrast of text over the world. The interface must be calm, elegant, readable at video size, in correct Russian (and English switch), consistent spacing, no stock look. Camp: table with journal, mug, lantern, tent, fire ring, firewood must stand believable next to References/camp and Style/08: materials, contact with the ground, fire light at dusk and night, smoke; ground plants belong to the ground agent.
Check the first minutes as a new player: start, opening, first hints, keys, pause, back to menu, quit; death and waking; rest with time lapse in view. Fix what is weak. Pairs into Pairs/ui_*, camp_*.
