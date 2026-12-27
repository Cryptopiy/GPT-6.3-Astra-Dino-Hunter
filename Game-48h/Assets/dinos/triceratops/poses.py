"""Test poses: (roll, pitch, yaw) in degrees about the animal's axes (X forward, Y left, Z up); pitch > 0 turns the front of a horizontal bone DOWN,
and swings the lower end of a vertical bone BACK."""


def two(d):
    """entries without side go to both sides"""
    return d


POSES = {
    "walk": ({"thigh_l": (0, -24, 0), "shin_l": (0, 14, 0), "meta_l": (0, 4, 0), "foot_l": (0, 4, 0), "thigh_r": (0, 22, 0), "shin_r": (0, 12, 0), "meta_r": (0, 18, 0), "foot_r": (0, -18, 0),
              "scapula_l": (0, 8, 0), "humerus_l": (0, 18, 0), "forearm_l": (0, 8, 0), "hand_l": (0, 22, 0), "finger_l": (0, -26, 0), "scapula_r": (0, -8, 0), "humerus_r": (0, -20, 0), "forearm_r": (0, 6, 0), "hand_r": (0, 6, 0),
              "spine_02": (0, 0, 2), "tail_02": (0, 0, 4), "tail_04": (0, 2, 6), "tail_06": (0, 2, 6), "neck_02": (0, 4, -4)}, {}),
    "graze": ({"neck_01": (0, 16, 0), "neck_02": (0, 18, 0), "neck_03": (0, 16, 0), "head": (0, 14, 0), "jaw": (0, 16, 0), "spine_05": (0, 6, 0), "spine_04": (0, 4, 0)}, {}),
    "raised": ({"neck_01": (0, -12, 6), "neck_02": (0, -13, 8), "neck_03": (0, -12, 8), "head": (0, -8, 10), "jaw": (0, 10, 0), "tail_01": (0, -5, 0), "tail_03": (0, -8, 10), "tail_05": (0, -8, 12)}, {}),
    "kneebend": ({"thigh_l": (0, -42, 0), "shin_l": (0, 74, 0), "meta_l": (0, -36, 0), "thigh_r": (0, -42, 0), "shin_r": (0, 74, 0), "meta_r": (0, -36, 0),
                  "humerus_l": (0, 42, 0), "forearm_l": (0, -76, 0), "hand_l": (0, 34, 0), "humerus_r": (0, 42, 0), "forearm_r": (0, -76, 0), "hand_r": (0, 34, 0)}, {"pelvis": (0, 0, -0.42)}),
    "lying": ({"thigh_l": (12, -68, 0), "shin_l": (0, 118, 0), "meta_l": (0, -52, 0), "thigh_r": (-12, -68, 0), "shin_r": (0, 118, 0), "meta_r": (0, -52, 0),
               "humerus_l": (6, 62, 0), "forearm_l": (0, -128, 0), "hand_l": (0, -10, 0), "humerus_r": (-6, 62, 0), "forearm_r": (0, -128, 0), "hand_r": (0, -10, 0), "neck_02": (0, 8, 10), "head": (0, 0, 10)}, {"pelvis": (0, 0, -0.88)}),
}
