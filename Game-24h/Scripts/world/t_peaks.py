"""quick loop for the mountains alone: python t_peaks.py [half]  -> Work/world/pk_*.png"""
import sys, torch, numpy as np, cv2, far, view, qa, tt, geo
O = "Work/world/"
g = far.build(0.5 if "half" in sys.argv else 1.0)
h, s = g[-1]; cv2.imwrite(O + "pk_hill.png", (qa.hill(h, s[2])[::-1] * 255).astype(np.uint8))
class S(view.Scene):
    def __init__(s, g): s.g = g; s.water = None; s.canopy = None; s.color = None; s.tree = 22; s.tops = None; s.st0, s.st1 = .12, .004
sc = S(g)
sc.render(O + "pk_lake.png", (-165, -260, 60.0), 200, 11, 27, size=(1500, 750), sun=(115, 35), trees=False, haze=30000, near=0) if False else sc.render(O + "pk_lake.png", (-3000, -1200, 700.0), 203, 6, 62, size=(1500, 750), sun=(125, 38), trees=False, haze=40000)
