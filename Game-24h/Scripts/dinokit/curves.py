"""small helpers without torch, so that species files load fast and light"""
import numpy as np


def curve(t, v):
    """monotone cubic through (t,v), clamped outside"""
    from scipy.interpolate import PchipInterpolator
    t = np.asarray(t, float); v = np.asarray(v, float); o = np.argsort(t); t, v = t[o], v[o]; f = PchipInterpolator(t, v)
    return lambda x: f(np.clip(x, t[0], t[-1]))
