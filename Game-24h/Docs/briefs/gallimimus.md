[Русский · машинный перевод](gallimimus.ru.md)

<!-- archive -->

AREA: The seventh animal, Gallimimus, from the present half-finished state to a living flock in the game. Read Docs/STATE.md, CLAUDE_HANDOFF.md ("Где остановились", "С чего продолжить"), NOTES.md: how species 4 to 6 were finished (sections 13:31 to 17:04), DINO_SCULPT.md, DINO_BODY.md, DINO_ANIM.md, AI.md, DINO_SPECIES.md (search for Gallimimus). You own Scripts/dinokit (species and shared parts, carefully), Source_Assets/dinos/gallimimus, /Game/Dinos/Gallimimus, the Gallimimus entries in Content/Data (dinos, ai, showcase), Source/DinoHunter/Dino. Sandbox `gal`.
State: sculpture, fit, retopology, rig.json, feathers.json and three plumage maps exist (Work/dinos/gallimimus, Source_Assets/dinos/gallimimus). Four last pictures References/dinos/gallimimus/paint/hand.png, paint/inner.png, paint/hindfoot.png, mouth.png were never looked at: open them, check toes (three forward), fingers (three), closed beak, no text; use only good ones. Four pictures for coats, young, wet, winter do not exist (Astra is away): derive coat variants only from the existing pictures of this animal, do not invent a new look.
1. Finish textures (colour projection, down and feather cards, eyes, toothless beak, claws, legs with scales), body.dmesh, organs, physics, young ones; compare with References/dinos/gallimimus at the same views.
2. Import with Scripts/ue/dino_import.py and dino_materials.py; check in the game: side, head close-up, scope at 60 m, shade and sun, water, slope.
3. Motion: walk, nervous looking round, feeding, drinking, run at 12-15 m/s with flight phase, turning flock, sudden start, looking back, lying down, death; feet must not slide (tools in Scripts/dinoanim), legs and neck without breaks.
4. Flock life: 6-15 animals on meadows and bars 07-18, sharp eyes, sentinels, breaking away in an arc that can pass the hunter, looking back after some hundred metres, regrouping; run the 10-seed test of Scripts/ai like the other species, at least three outcomes; full hunt in the game to the journal page.
5. Pairs/gallimimus_* (side, head, run, scope, flock, fall, trophy). Entry in NOTES.md in Russian like the other species.

ADDITION 25.12 (second version, the author replaced three pictures; open them again, the older reservations about spots, short fur and a light throat are void). The four pictures References/dino_body/coats_gall.png, gall_young.png, gall_wet.png, gall_winter.png exist and are allowed references (made by the author himself in another generator, an exception he granted). Shape and skin pattern come from the Astra views (References/dinos/gallimimus); the animal in the new pictures agrees with them.
- coats_gall: three coats, ash brown, sand and rare straw; black throat and cream stripe in all of them (the shoulders there look like feathers, ours is down).
- gall_young: about half the height of the adult, soft rufous down, the throat darkens less.
- gall_wet: wet down in sharp strands, black throat. The eye is grey there by mistake: the iris stays brown.
- gall_winter: long thick winter down, bushy tail, rime on the back.
