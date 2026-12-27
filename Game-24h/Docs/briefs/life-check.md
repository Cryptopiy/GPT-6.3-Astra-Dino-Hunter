[Русский · машинный перевод](life-check.ru.md)

<!-- archive -->

AREA: Living hunt and the events of TASK.md section 4. Read Docs/STATE.md, GAME_DESIGN.md, AI.md, NOTES.md (what was already tested per species). You own Source/DinoHunter/AI, Content/Data/ai, Source/DinoHunter/Fx, Source/DinoHunter/Sound, Scripts/ai. Sandbox `liv`. Another agent finishes the Gallimimus body; its AI numbers may be tuned by both, talk through the json only.
Work in the real game (not only the fast simulation): prove each event, find what prevents it, repair rules or numbers, never add triggers or timers:
1. Tyrannosaurus comes to the hunter's kill: small life falls silent, puddles tremble, then it appears (kill made at 17-21 h in or near the old forest, wind towards its range). 2. Triceratops warning and charge, a trunk saves the hunter. 3. Flock passes the hunter after a shot (as soon as the Gallimimus runs). 4. Deinonychus stalking the hunter, their tracks on top of his. 5. Night storm, lightning shows the silhouette of the Tyrannosaurus in the forest. 6. Tyrannosaurus drives a herd.
For each: a command line with seed that shows it within 60-120 s from a natural start (scene parameters give only conditions), a frame series that proves it, the events.json entries. If chance makes it rare, find starting conditions (place, hour, wind, distance, hunger) that make it likely, not a script.
Then general life: herds react with delays, alarm falls again, animals drink, feed, rest at the right hours; no freezing, no gliding, no walking into water or rocks; blood trail readable; sounds of each animal, steps, hush are really audible (record short clips with sound and analyse levels). Fix the most visible problems. Also the open points in NOTES.md (third hit on Ledges seed 19; how often Pachycephalosaurus butt).
Write the event commands and a table of the ten-seed outcomes of all species into Docs/EVENTS.md (Russian, short), ready to be copied into COMMANDS.md and NOTES.md.
