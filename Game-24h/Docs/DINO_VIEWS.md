[Русский · машинный перевод](DINO_VIEWS.ru.md)

<!-- archive -->

# Dinosaur views: pictures -> data

`python Tools/slot.py cpu -- python Scripts/dinokit/views.py <species> --stage <name>[,<name>] [--only side,front] [--nowait]`
Text and numbers of a species: `Scripts/dinokit/views_species/<species>.json`. Raw pictures: `References/dinos/<species>/`. Result: `Source_Assets/dinos/<species>/views/` + `views.json`.
Everything is resumable: existing pictures are never ordered again. `--nowait` orders the pictures and uses what exists; run the stage again later.

## For the sculptor: views.json
`views.<name>`: `size`, `px_per_m`, `origin_px` (pixel of the body origin = ground under the hip joints), `axis_u` (image right), `axis_v` (image down), `view_dir` (camera looks along it), all in the body frame of DINO_RIG.md.
- point of a pixel in the picture plane: `p = axis_u*(px-ox)/ppm + axis_v*(py-oy)/ppm`; pixel of a body point: `px = ox + dot(p,axis_u)*ppm`, `py = oy + dot(p,axis_v)*ppm`
- normal map (OpenGL colours, camera space): `n = rgb/255*2-1`, `n_body = n.x*axis_u - n.y*axis_v - n.z*view_dir`
- files (`<view>.<kind>.png`, all kinds of a view have the same size): `raw` enlarged picture, `mask` alpha, `color` picture with real fine detail from the tiles, `albedo` light removed,
  `normal` complete (volume + detail), `height` 16 bit fine relief in metres = (v/65535-0.5)*0.06 (structures up to ~6 cm, no body volume), `m_<part>` soft part masks (body, head incl. frill, horn, beak, eye, claw, leg = below elbow and knee, tail).
- views: `side` (strict left profile, only the near legs and the near brow horn), `front`, `back`, `top`, `bottom` (weight 0.5, no tiles), `head_side` (1200 px/m).
- `proportions` = extents and widths of every view at stations, metres.
- tileable close-up skin: `views/detail/<flank|leg|wrinkle|horn>_{C,N,H}.png` 2048, `detail.json` (size in metres, height range, average colour, where to use).

## Stages, in order
1. `References/dinos/<species>/side.png` must exist (strict left profile, grey background, Astra). LOOK at it.
2. `raw`: front, back, top, bottom, `side_nearlegs` (side without far legs and far horn). LOOK. Measure in the pictures: snout and tail tip (px_per_m = pixels / length_m), ground line, hip x.
3. `sheets`: front and back AGAIN as a turnaround sheet: left part = piece of the finished side view, right part empty, pixel heights of the landmarks written in the prompt. Heights then agree within ~2 % and all feet stand on
   one ground line; separate pictures were 5-10 % off and had perspective. `edits`: aligned local corrections (e.g. no hooves seen from behind).
4. json `frames`: for every view `src`, `ppm` [x,y] and `origin` in pixels of the source, `window` in metres, output `px_per_m`. Different x and y scale corrects a too narrow picture; `warp_v` [[y in picture, y where it belongs]] moves
   single heights. `base` cuts the masks and makes raw/mask; `measure` prints all widths: change numbers until the views agree within 3 %.
5. `whole`: one Astra normal map and one delit albedo per view. `ids`: part masks from a flat colour ID picture.
6. `tiles`: overlapping crops, each redrawn by Astra with fine detail (`tile_style` in the json; the second reference is ONE good close-up, `skin_shoulder`, it keeps the scale size the same in all tiles). Then optical flow against the enlarged original,
   low frequencies from the original, wavy soft seams -> `color`.
7. `maps`: normal, height, albedo. 8. `detail`: tileable maps. `details`: close-ups to look at.
Pictures per species: 5 raw + 2 sheets + 1-2 edits + 9 whole/ids + ~25 body tiles + 9 head tiles + 4 detail + ~6 close-ups = about 60.

## How the maps are made (views_maps.py, views_net.py)
- Low frequencies of the normal (> 3 cm): Astra's whole-view map, one gain and a bias fitted on round parts (outward component must be 1-d/R on a cross section of half width R; Astra is too weak and leans to the light), outline turned to 90 degrees.
- Fine detail: a small network (`Source_Assets/dinos/_net/skin_normal.pt`) that learned colour -> slope from Astra's own tile pairs (`views_species/pairs.json`). It is always aligned with the colour, equally strong everywhere and saves ~35 pictures per species.
  Train more: add pairs, `python Tools/slot.py gpu -- python Scripts/dinokit/views_net.py train 8 [index of a pair to hold out]`. For feathers add 2-3 feather pairs first.
- Height = integrated slopes. Albedo = tiles x (delit whole view / picture), smoothed without crossing edges, 80 % (`delit_amount`), hue average kept, 60 % (`delight`) of the groove shading removed with the height.

## Lessons
- Astra keeps alignment to 1-2 px when it gets the crop and the words "pixel aligned, same frame"; a crop that has another aspect than the canvas is moved: always send full 1672x941 or 1254x1254.
- Without a close-up reference the tiles get large blurry scales; with it real pebble skin. Horns got cells until the prompt said "bare keratin, NO scales".
