"""Height maps of the other footprints (worker 'water')."""
from blocks import *
from water import HEIGHT, T

R = [T + "track_rex_h.png"]
S = "The same technical style, contrast, crumbled raised rims and mud as in the attached height map, but another animal. "
save("water2", [
    job(T + "track_trikefront_h.png", HEIGHT + S + "Subject: one FRONT footprint of a large Triceratops, filling 70 percent of the frame, toes pointing UP: a broad crescent, "
        "clearly wider than long, with three short blunt rounded hoof marks along the front edge and a softly hollowed rear edge.", R),
    job(T + "track_para_h.png", HEIGHT + S + "Subject: one hind footprint of a large hadrosaur (Parasaurolophus), filling 80 percent of the frame, toes pointing UP: three very broad short "
        "blunt rounded toes like a clover leaf, no claws, wide rounded two-lobed heel pad.", R),
    job(T + "track_parafront_h.png", HEIGHT + S + "Subject: one small FRONT footprint of a hadrosaur, filling 55 percent of the frame: a simple smooth crescent or half-moon shaped "
        "hoof mark, wider than long, convex side UP, no separate toes.", R),
    job(T + "track_raptor_h.png", HEIGHT + S + "Subject: one footprint of a Deinonychus, filling 85 percent of the frame height, toes pointing UP: exactly TWO long slender parallel toes with "
        "pads and thin sharp claw points, and only a small short round knob mark at the inner side where the raised sickle claw toe starts, narrow heel.", R),
    job(T + "track_galli_h.png", HEIGHT + S + "Subject: one footprint of an ostrich-like Gallimimus, filling 85 percent of the frame height, toes pointing UP: three long slender separate toes, the "
        "middle one clearly longest, narrow blunt claws, very small heel, the toe marks are almost not joined at the rear.", R),
    job(T + "track_anky_h.png", HEIGHT + S + "Subject: one hind footprint of an Ankylosaurus, filling 78 percent of the frame, toes pointing UP: a short broad sturdy pad with three short wide "
        "blunt rounded toes, wide heel, evenly pressed sole.", R),
])
