[Русский · машинный перевод](fx.ru.md)

<!-- archive -->

AREA: Tracks, blood, effects. Sandbox `fx`. You own Source/DinoHunter/Fx, /Game/Fx, Scripts/fx, Docs/FX.md. Interfaces are fixed in Fx/DinoFx.h and Fx/DinoTracks.h. Targets: Style/02 (deep three-toed track with wet mud, raised rim, water in it), Style/03 (splash, owned by Water), References/tracks, References/fx (being produced now by another agent; each track also as height map).

1. Footprints per species, left/right, fore/hind, and the hunter's boot: real looking depth on mud, forest floor, moss, grass (pressed plants instead of a clean print), gravel (displaced stones), snow (deep with sharp or melted edge), wet sand of the shore; relief by parallax occlusion or mesh, rim, wet inside with standing water after rain, old tracks softer; variation so no two are the same; visible from 15 m as a trail, convincing at 1 m. Hundreds alive at once, cheap (decal batching or own instanced decal boxes), stay for hours of game time, fade by rain and snow. Trackways of herds make beaten ground. The Deinonychus tracks may lie on top of the hunter's.
2. Blood: drops, smears on leaves and grass, pools that grow, pink froth; amounts from the wound model; readable but restrained, wet when fresh, dark when old, washed out by rain.
3. Effects with our own light GPU friendly particles (instanced quads/meshes with material animation from a small C++ emitter, no hand-made Niagara assets needed): bullet impacts per surface, dust and earth crumbs from heavy feet and charging animals, snow puffs, mud splats, leaves and twigs when bodies push through, bark chips at trunks, breath steam in the cold with sunlight in it, muzzle blast and thin lingering smoke, blood mist, dry grass pinch that shows the wind, dust in light, insects around a carcass, sparks and smoke of the camp fire with flames (the camp uses it). Lit by the scene, soft at intersections, never cartoonish.
4. Heavy steps: small camera tremble by distance and mass, falling needles, call UWaterSubsystem::AddTremor for puddles (Water team).
5. Examining: `DescribeTrack(track)` text for the interface: species, direction, how fresh, speed, size; same for blood (which organ probably, how long ago).
Pictures next to the references for everything, in several lights; sequences for motion. Pairs into Pairs/track_*, fx_*.
