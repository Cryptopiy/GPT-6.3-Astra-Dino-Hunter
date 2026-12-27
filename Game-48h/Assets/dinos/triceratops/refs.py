"""Triceratops: which pictures exist, how they map to the animal, which parts are enlarged by Astra."""
SHARP = "head_side.png"
H = ", crisp fibrous growth lines and hairline cracks on the ivory-brown horn"
HIRES = {
    "flank": ("side.png", (760, 290, 1443, 674), "the flank of a living Triceratops seen exactly from the left side"),
    "muzzle": ("side.png", (222, 490, 590, 697), "the muzzle of a living Triceratops seen exactly from the left side: nose horn, nostril, dark horny beak, closed mouth, cheek", H),
    "eye_area": ("side.png", (340, 385, 660, 565), "the eye region of a living Triceratops seen exactly from the left side: brow horn base, eye with wrinkled lids, temple", H),
    "frill_up": ("side.png", (520, 208, 850, 394), "the upper part of the bony frill of a living Triceratops seen from the left side, with blunt horny knobs on its rim"),
    "frill_low": ("side.png", (490, 370, 846, 578), "the lower part of the bony frill, the cheek horn and the folded neck of a living Triceratops seen from the left side"),
    "horns": ("side.png", (98, 300, 510, 530), "the two brow horns of a living Triceratops seen from the left side", H),
    "neck": ("side.png", (540, 480, 967, 720), "the folded neck, throat and shoulder of a living Triceratops seen from the left side"),
    "forelegs": ("side.png", (570, 640, 1094, 937), "the forelegs of a standing Triceratops seen from the left side, with hoofed toes"),
    "hindlegs": ("side.png", (1050, 640, 1574, 937), "the hind legs of a standing Triceratops seen from the left side, with hoofed toes"),
    "belly": ("side.png", (860, 540, 1330, 804), "the lower flank, the belly and the knee fold of a standing Triceratops seen from the left side"),
    "tail_base": ("side.png", (1310, 360, 1850, 700), "the rear of the thigh and the tail of a living Triceratops seen from the left side"),
    "tail_tip": ("side.png", (1590, 520, 1954, 725), "the end of the tail of a living Triceratops seen from the left side"),
    "front_up": ("front.png", (578, 14, 1094, 304), "the frill and brow horns of a living Triceratops seen exactly from the front", H),
    "front_low": ("front.png", (590, 250, 1082, 540), "the face of a living Triceratops seen exactly from the front: eyes, nose horn, nostrils, dark horny beak, cheek horns", H),
    "front_legs": ("front.png", (530, 575, 1140, 918), "the legs of a standing Triceratops seen exactly from the front, with hoofed toes"),
    "front_chest": ("front.png", (550, 380, 1120, 700), "the chest, shoulders and upper forelegs of a standing Triceratops seen exactly from the front, below its beak"),
    "back_up": ("back.png", (620, 120, 1420, 570), "the hips and the tail base of a living Triceratops seen exactly from behind, with the frill beyond"),
    "back_low": ("back.png", (620, 480, 1420, 930), "the thighs and the tail of a living Triceratops seen exactly from behind"),
    "back_feet": ("back.png", (660, 700, 1390, 1110), "the hind legs of a standing Triceratops seen exactly from behind"),
    "top_front": ("top.png", (570, 240, 1010, 487), "the shoulder and one half of the back of a living Triceratops seen exactly from above, spine horizontal at the bottom"),
    "top_rear": ("top.png", (900, 240, 1340, 487), "the hip, one half of the back and the tail base of a living Triceratops seen exactly from above, spine horizontal at the bottom"),
    "top_tail": ("top.png", (1140, 330, 1660, 623), "the tail of a living Triceratops seen exactly from above"),
    # old bull and juvenile
    "ob_frill": ("old_bull_side.png", (380, 165, 640, 475), "the brick red frill with two dark eye patches of an old Triceratops bull seen from the left side", H),
    "ob_head": ("old_bull_side.png", (160, 340, 520, 600), "the head of an old Triceratops bull seen exactly from the left side", H),
    "ob_horns": ("old_bull_side.png", (60, 225, 400, 410), "the brow horns of an old Triceratops bull seen from the left side, one tip broken", H),
    "ob_shoulder": ("old_bull_side.png", (560, 280, 980, 620), "the charcoal shoulder and flank of an old Triceratops bull with old pale healed scars, seen from the left side"),
    "ob_hip": ("old_bull_side.png", (900, 230, 1300, 600), "the charcoal hip and thigh of an old Triceratops bull with old pale healed scars, seen from the left side"),
    "ob_tail": ("old_bull_side.png", (1120, 330, 1610, 590), "the charcoal tail of an old Triceratops bull seen from the left side"),
    "ob_legs": ("old_bull_side.png", (460, 560, 1180, 800), "the legs of an old Triceratops bull seen from the left side"),
    "jv_head": ("juvenile_side.png", (175, 330, 560, 680), "the head of a juvenile Triceratops with a big amber eye and short stub horns seen exactly from the left side", H),
    "jv_frill": ("juvenile_side.png", (400, 205, 700, 540), "the small frill with pointed rim knobs of a juvenile Triceratops seen from the left side", H),
    "jv_fore": ("juvenile_side.png", (560, 330, 1000, 700), "the neck, shoulder and flank of a juvenile Triceratops seen from the left side"),
    "jv_hip": ("juvenile_side.png", (980, 300, 1450, 700), "the hip, thigh and flank of a juvenile Triceratops seen from the left side"),
    "jv_tail": ("juvenile_side.png", (1350, 420, 1950, 700), "the tail of a juvenile Triceratops seen from the left side"),
    "jv_legs": ("juvenile_side.png", (500, 620, 1000, 960), "the forelegs of a juvenile Triceratops seen from the left side"),
    "jv_hlegs": ("juvenile_side.png", (1000, 620, 1480, 960), "the hind legs of a juvenile Triceratops seen from the left side"),
}

# sheet -> (camera, metres per pixel, pixel of the world origin)
VIEWS = {
    "side": ("side", 0.005, (1280.0, 930.0)),
    "front": ("front", 0.00415, (835.0, 906.0)),
    "back": ("back", 0.00335, (1021.0, 1096.0)),
    "top": ("top", 0.00553, (1075.0, 467.0)),
}


def _setup():
    """sources of the texture: cameras, landmarks, zones"""
    from .sculpt import EYE, FORE_TOES, HIND_TOES, HORN, KNOBS, NOSE, P, S
    import numpy as np

    knob3 = [P(px, py, y) for px, py, y in KNOBS]                      # corner .. top
    kf = [(1003, 385), (1030, 373), (1051, 347), (1071, 307), (1079, 262), (1075, 213), (1058, 165), (1030, 122), (993, 84), (947, 53), (892, 33), (835, 27)]
    kb = [None, None, (1375, 785), (1425, 730), (1465, 635), (1475, 535), (1445, 425), (1375, 310), (1285, 225), (1175, 155), (1012, 100), (828, 65)]
    mir = lambda p: [p[0], -p[1], p[2]]
    fc, bc = 835.0, 834.0
    fh = []
    for p, q in zip(knob3, kf):
        fh += [(p, q)] + ([(mir(p), (2 * fc - q[0], q[1]))] if p[1] else [])
    for p, q in ((EYE, (905, 329)), (HORN[-1], (948, 129)), (HORN[4], (969, 178)), (HORN[0], (900, 262)), (P(311, 599, 0.17), (873, 419)), (P(540, 604, 0.53), (947, 424))):
        fh += [(p, q), (mir(p), (2 * fc - q[0], q[1]))]
    fh += [(NOSE[-1], (836, 318)), (P(286, 700, 0), (837, 529)), (P(290, 562, 0), (836, 392)), (P(258, 592, 0), (837, 420))]
    fb = []
    for p, q in zip(knob3, kb):
        if q:
            fb += [(p, q)] + ([(mir(p), (2 * bc - q[0], q[1]))] if p[1] else [])
    fb += [(P(700, 395, 0), (832, 470)), (P(760, 366, 0), (832, 690))]
    front = []
    for y, q in ((0.505, 958), (0.735, 1075)):
        x = FORE_TOES["c"] + 0.1 if y < 0.6 else HIND_TOES["c"] + 0.1
        front += [([x, y, 0.38], (q, 815)), ([x, -y, 0.38], (2 * fc - q, 815))]
    front += [([2.4, 0.505, 0.45], (962, 790)), ([2.4, -0.505, 0.45], (708, 790)), ([2.3, 0.0, 0.93], (836, 684)), ([2.35, 0.9, 1.6], (1040, 520)), ([2.35, -0.9, 1.6], (630, 520))]
    back = [([-0.62, 0.735, 0.1], (794, 1070)), ([-0.62, -0.735, 0.1], (1250, 1070)), ([0, 0, 3.1], (1021, 140)), ([-3.3, 0, 1.23], (1023, 850)), ([-0.6, 0.76, 0.6], (799, 900)), ([-0.6, -0.76, 0.6], (1245, 900))]
    top = [([-3.32, 0, 1.23], (1646, 467)), ([0.05, 1.22, 1.9], (1005, 686)), ([0.05, -1.22, 1.9], (1005, 248)), ([2.15, 1.05, 1.8], (640, 676)), ([2.15, -1.05, 1.8], (640, 262)), ([0, 0, 3.1], (1010, 452)),
           ([2.45, 0, 2.9], (600, 458)), ([-1.8, 0, 1.8], (1378, 460)), ([1.2, 0, 3.1], (790, 448))]
    HX = P(556, 0, 0)[0]
    # points that must not move: the sculpture was drawn on this sheet
    still = [(P(x, y, 0.3), (x, y)) for x, y in ((441, 512), (420, 512), (462, 512), (441, 490), (441, 534), (400, 540), (490, 540), (311, 599), (300, 599), (322, 599), (330, 630), (372, 647), (341, 641), (300, 661), (480, 592), (540, 604), (440, 640),
             (455, 432), (420, 455), (488, 410), (318, 538), (262, 577), (290, 562), (520, 470), (600, 470), (680, 420), (700, 330), (690, 260), (620, 520), (560, 520), (850, 600), (850, 700), (870, 740), (820, 500), (1000, 500), (1100, 600), (1200, 600),
             (1300, 600), (1300, 420), (1340, 760), (1500, 560), (1650, 620), (850, 850), (1350, 850), (150, 326), (150, 334), (200, 340), (200, 360), (250, 347), (250, 375), (300, 349), (300, 387),
             (350, 354), (350, 405), (400, 368), (400, 436), (430, 383), (430, 456), (138, 320), (237, 503), (250, 540))]
    def toe(t, i, h=0.06):
        r, s = np.radians(t["ang"][i]), t["size"][i]
        return [t["c"] + np.cos(r) * (t["rx"] + s * 0.6), t["y"] + np.sin(r) * 0.95 * (t["ry"] + s * 0.6), h]
    still += [(toe(FORE_TOES, 2), (786, 917)), (toe(FORE_TOES, 3), (820, 917)), (toe(FORE_TOES, 4), (861, 917)), (toe(HIND_TOES, 1), (1291, 916)), (toe(HIND_TOES, 2), (1328, 916)), (toe(HIND_TOES, 3), (1376, 916))]
    for t, px in ((FORE_TOES, (913, 948, 985, 1013)), (HIND_TOES, (1026, 1051, 1086, 1115))):
        for i, x in enumerate(px):
            y = 892 if t is FORE_TOES else 884
            front += [(toe(t, i), (x, y)), (mir(toe(t, i)), (2 * fc - x, y))]
    ax = [(30, 358), (53, 350), (83, 344), (126, 345), (168, 350), (211, 361), (252, 378), (279, 392)]
    th = [(p, (q[0], 933 - q[1])) for p, q in zip(HORN[::-1], ax)] + [(mir(p), q) for p, q in zip(HORN[::-1], ax)]
    th += [(NOSE[-1], (90, 467)), (P(318, 538, 0), (183, 467)), (P(290, 560, 0.13), (160, 490)), (P(290, 560, -0.13), (160, 445))]
    headz = lambda v: (v[:, 0] > HX) & (v[:, 2] > 1.0)
    import numpy as np
    fr = lambda reg: (reg == 1)
    return {
        # name: sheet, camera, scale, origin, landmarks, zone(v, n, region) 0..1, gain, mirror, outline matching
        "side": dict(sheet="side", cam="side", scale=0.005, origin=(1280.0, 930.0), marks=still, zone=lambda v, n, r: 1.0 * np.ones(len(v)), gain=1.0, mirror=True, outline=True, reach=(12, 9, 7, 5),
                     through=lambda v, n, r: 0.35 * ((r == 0) | (r == 5)) * np.clip((1.05 - v[:, 2]) / 0.2, 0, 1) + 0.7 * (r == 3) * (v[:, 0] > 3.4)),
        "front_head": dict(sheet="front", cam="front", scale=0.00484, origin=(835.0, 763.8), marks=fh, zone=lambda v, n, r: (headz(v) | (r == 1) | ((r == 3) & (v[:, 2] > 1.5))) * 1.0, gain=1.0, outline=False),
        "front": dict(sheet="front", cam="front", scale=0.00415, origin=(835.0, 906.0), marks=front, zone=lambda v, n, r: (~headz(v) & (r != 1) & (v[:, 2] < 2.1) & (np.where(v[:, 2] < 1.05, v[:, 0] > -0.6, v[:, 0] > 1.6))) * 0.8, gain=0.8, outline=True),
        "back": dict(sheet="back", cam="back", scale=0.00335, origin=(1021.0, 1096.0), marks=back, zone=lambda v, n, r: ((v[:, 0] < 1.0) & (r != 1) & (r != 5)) * np.clip((v[:, 2] - 0.20) / 0.08, 0, 1), gain=0.8, outline=True),
        "top": dict(sheet="top", cam="top", scale=0.00553, origin=(1075.0, 467.0), marks=top, zone=lambda v, n, r: ((v[:, 0] < 2.75) & (r != 1) & (v[:, 2] > 1.2)) * 1.0, gain=0.9, outline=True),
        "top_head": dict(sheet="top", cam="top", scale=0.00553, origin=(1075.0, 467.0), marks=th, zone=lambda v, n, r: ((r == 3) & (v[:, 0] > 3.4)) * 1.0, gain=0.6, outline=False),
        "frill_back": dict(sheet="frill_back", cam=(180.0, 25.0), scale=0.00182, origin=(833.0, 1953.0), marks=fb, zone=lambda v, n, r: (((r == 1) | (r == 3)) & (n[:, 0] < 0.1) | ((r == 0) & (v[:, 0] > 2.45) & (v[:, 2] > 2.2))) * 1.0, gain=1.0, outline=False),
    }


SOURCES = _setup
# painted eyes: x, y, half axes in pixels of the sheet
ERASE = {"side": [(441, 511, 13, 8)], "front": [(766, 329, 10, 9), (905, 329, 10, 9)], "old_bull_side": [(334, 417, 11, 7)], "juvenile_side": [(356, 488, 23, 20)]}


def tiles(j):
    """synthetic skin for hidden zones: triplanar tiles, colour relative to their mean"""
    import cv2
    import numpy as np
    from dinokit import prep, sheets

    T = []
    for name, size in (("trike_skin_flank", 1.15), ("trike_skin_belly", 0.95)):
        im = cv2.imread(str(sheets.ROOT / "References" / "textures" / f"{name}.png"))
        im = cv2.resize(im, (1024, 1024), interpolation=cv2.INTER_AREA)
        w = cv2.copyMakeBorder(im, 128, 128, 128, 128, cv2.BORDER_WRAP)
        h1, h2, _, pg = prep.maps(w, np.ones(w.shape[:2], bool), size / 1024)
        c = slice(128, -128)
        lo = cv2.GaussianBlur(w.astype(np.float32) / 255, (0, 0), 60)
        T.append((np.dstack([(w.astype(np.float32) / 255 / lo)[c, c], h1[c, c], h2[c, c], pg[c, c]]).astype(np.float32), size))

    def at(k, x, y):
        a, size = T[k]
        n = len(x)
        K = 8192
        pad = (-n) % K
        X = np.pad(((x / size) % 1 * 1024).astype(np.float32), (0, pad)).reshape(-1, K)
        Y = np.pad(((y / size) % 1 * 1024).astype(np.float32), (0, pad)).reshape(-1, K)
        r = [np.concatenate([cv2.remap(a[..., s], X[i:i + 8192], Y[i:i + 8192], cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP) for i in range(0, len(X), 8192)]).reshape(-1, r_)[:n]
             for s, r_ in ((slice(0, 3), 3), (slice(3, 6), 3))]
        return np.concatenate(r, 1)

    def f(p, n):
        w = np.abs(n) ** 6
        w /= w.sum(1, keepdims=True)
        # gentle bending of the pattern, so that the repetition is not seen
        b = 0.05 * np.stack([np.sin(p[:, 1] * 3.1 + p[:, 2] * 2.3), np.sin(p[:, 0] * 2.7 + 1), np.sin(p[:, 0] * 1.9 + p[:, 1] * 2.9)], 1)
        q = p + b
        und = np.clip((-n[:, 2] - 0.1) / 0.5, 0, 1) * np.clip((p[:, 2] - 0.05) / 0.3, 0, 1)
        o = 0
        for k, ww in ((0, 1 - und), (1, und)):
            g = at(k, q[:, 0], q[:, 1]) * w[:, 2:3] + at(k, q[:, 0], q[:, 2]) * w[:, 1:2] + at(k, q[:, 1], q[:, 2]) * w[:, 0:1]
            o = o + g * ww[:, None]
        return o[:, :3], o[:, 3], o[:, 4], o[:, 5] * 0.5

    return f

# close pictures: camera (yaw, pitch), centre (m), width of the picture (m)
CLOSE = {
    "head": ((90, 0), (3.9, 0, 2.2), 3.6), "head34": ((45, 6), (3.8, 0, 2.2), 3.6), "headfront": ((0, 0), (3.8, 0, 2.3), 3.8), "eye": ((68, 2), (4.2, 0.3, 2.08), 0.9), "muzzle": ((70, 4), (4.8, 0.1, 1.6), 1.3),
    "shoulder": ((80, 5), (2.2, 0.9, 1.6), 1.8), "flank": ((95, 10), (0.6, 1.0, 1.8), 1.0), "forefoot": ((55, 10), (2.25, 0.5, 0.35), 1.3), "hindfoot": ((60, 12), (-0.3, 0.75, 0.4), 1.3),
    "back34": ((150, 22), (0.3, 0, 1.8), 6.5), "under": ((60, -25), (0.8, 0, 1.2), 4.0), "frillback": ((165, 18), (2.8, 0, 2.8), 3.2), "rear": ((180, 0), (0, 0, 1.6), 5.0)}
