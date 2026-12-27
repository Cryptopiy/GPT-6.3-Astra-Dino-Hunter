"""What the game needs to know about the animal besides its skin: feet, points, organs, armour."""
import numpy as np

from dinokit.export import capsule, masses, point
from dinokit.sdf import evaluate

from . import rig
from .sculpt import BOX, EYE, FORE_TOES, HIND_TOES, HORN, HORN_R, NOSE, P

MASS = 7800.0


def mir(p, s):
    return np.asarray(p, float) * [1, s, 1]


def describe(tr, sk, variant="adult", mass=MASS, map_=lambda p: np.asarray(p, float), unit=1.0):
    """map_ moves points of the adult sculpture into the variant"""
    pt = lambda b, p: point(sk, b, map_(p))
    cap = lambda n, b, p, q, r, **k: capsule(sk, n, b, map_(p), map_(q), r * float(np.linalg.norm(map_(p) - map_(np.asarray(p) + [0.05, 0, 0])) / 0.05), **k)
    feet = []
    for leg, sfx, s, t, bone, toe, base, chain in (("HL", "_l", 1, HIND_TOES, "foot", "toe", "claw", ("thigh", "shin", "meta", "foot", "toe")), ("HR", "_r", -1, HIND_TOES, "foot", "toe", "claw", ("thigh", "shin", "meta", "foot", "toe")),
                                                   ("FL", "_l", 1, FORE_TOES, "hand", "finger", "digit", ("scapula", "humerus", "forearm", "hand", "finger")), ("FR", "_r", -1, FORE_TOES, "hand", "finger", "digit", ("scapula", "humerus", "forearm", "hand", "finger"))):
        c = [t["c"], t["y"] * s, 0]
        toes = []
        for i, (a, sz) in enumerate(zip(t["ang"], t["size"])):
            r = np.radians(a)
            tip = [t["c"] + np.cos(r) * (t["rx"] + sz * 0.95), s * (t["y"] + np.sin(r) * 0.95 * (t["ry"] + sz * 0.95)), 0]
            toes.append({"tip": pt(f"{base}_{i + 1}{sfx}", tip)})
        feet.append({"leg": leg, "chain": [b + sfx for b in chain], "sole": pt(bone + sfx, c), "sole_len": round(200 * unit * (t["rx"] + 0.09), 1), "sole_wid": round(200 * unit * (t["ry"] + 0.06), 1),
                     "heel": pt(bone + sfx, [t["c"] - t["rx"], c[1], 0]), "front": pt(toe + sfx, [t["c"] + t["rx"] + 0.09, c[1], 0]), "toes": toes})
    pts = {"beak_tip": pt("head", P(286, 700, 0)), "muzzle": pt("head", P(262, 640, 0)), "mouth": pt("jaw", P(330, 648, 0)), "nose_horn_tip": pt("head", NOSE[-1]), "tail_tip": pt("tail_08", P(1944, 684, 0)),
           "frill_top": pt("head", P(681, 219, 0)), "withers": pt("spine_05", P(850, 338, 0)), "rump": pt("pelvis", P(1250, 309, 0))}
    for s, sfx in ((1, "_l"), (-1, "_r")):
        pts["eye" + sfx] = pt("head", mir(EYE, s))
        pts["nostril" + sfx] = pt("head", mir(P(310, 598, 0.17), s))
        pts["horn_tip" + sfx] = pt("head", mir(HORN[-1], s))
        pts["horn_base" + sfx] = pt("head", mir(HORN[0], s))
    O = []
    add = lambda *a, **k: O.append(cap(*a, **k))
    add("brain", "head", P(545, 500, 0), P(585, 502, 0), 0.075, effect="instant")
    add("heart", "spine_05", P(835, 628, 0), P(862, 650, 0), 0.19, effect="fatal_fast")
    for s, sfx in ((1, "_l"), (-1, "_r")):
        add("lung" + sfx, "spine_04", mir(P(850, 520, 0.34), s), mir(P(985, 500, 0.42), s), 0.30, effect="fatal")
        add("scapula" + sfx, "scapula" + sfx, mir(rig.SCAP, s) + [0, 0.18 * s, 0], mir(rig.SHOULDER, s) + [0, 0.05 * s, 0], 0.10, effect="bone")
        add("humerus" + sfx, "humerus" + sfx, mir(rig.SHOULDER, s), mir(rig.ELBOW, s), 0.085, effect="bone_break")
        add("femur" + sfx, "thigh" + sfx, mir(rig.HIP, s), mir(rig.KNEE, s), 0.10, effect="bone_break")
        add("tibia" + sfx, "shin" + sfx, mir(rig.KNEE, s), mir(rig.ANKLE, s), 0.075, effect="bone_break")
        add("kidney" + sfx, "pelvis", mir(P(1195, 430, 0.22), s), mir(P(1240, 440, 0.22), s), 0.10, effect="fatal")
        add("carotid" + sfx, "neck_02", mir(P(620, 560, 0.20), s), mir(P(760, 580, 0.24), s), 0.045, effect="fatal_fast")
    add("liver", "spine_03", P(1000, 600, 0.15), P(1050, 620, -0.15), 0.28, effect="fatal")
    add("gut", "spine_01", P(1080, 610, 0), P(1190, 580, 0), 0.52, effect="slow")
    J = [P(585, 498, 0)] + rig._nk[::-1][1:] + rig._sp[::-1][1:]
    bn = ["neck_03", "neck_02", "neck_01", "spine_05", "spine_04", "spine_03", "spine_02", "spine_01", "pelvis"]
    for i, b in enumerate(bn):
        add(f"spine_cord_{i + 1}", b, J[i], J[i + 1], 0.075, effect="paralyse_fall")
    A = [{"name": "horns", "bone": "head", "region": "horn", "stop": 0.85, "ricochet_deg": 40}, {"name": "nose_horn", "bone": "head", "region": "horn", "stop": 0.85, "ricochet_deg": 40},
         {"name": "frill", "bone": "head", "region": "frill", "stop": 0.35, "ricochet_deg": 28, "thickness_cm": 8}, {"name": "skull", "bone": "head", "region": "head", "stop": 0.6, "ricochet_deg": 32, "thickness_cm": 9},
         {"name": "beak", "bone": "head", "region": "beak", "stop": 0.4, "ricochet_deg": 30}, {"name": "hide", "bone": None, "region": "skin", "stop": 0.06, "ricochet_deg": 12, "thickness_cm": 5}]
    return {"format": 1, "species": "Triceratops", "variant": variant, "length_factor": unit, "units": "cm, kg, Unreal axes; 'local' and a/b are in bone space, 'ref' in component space of the reference pose",
            "mass_kg": mass, "feet": feet, "points": pts, "organs": O, "armour": A}


def body_masses(tr, sk, mass=MASS, target=None, map_=None):
    """target, map_: skeleton and deformation of a variant"""
    m, vol = masses(sk, lambda g: evaluate(tr, g), lambda g: rig.weights(tr, sk, g)[0], *BOX, mass)
    if map_:
        for n, q in m.items():
            i = sk.idx[n]
            p = (sk.rot[i] @ (np.array(q["com"]) / 100) + sk.pos[i]) * [1, -1, 1]
            q["com"] = [round(float(x), 3) for x in target.local(n, map_(p))]
    return m, vol
