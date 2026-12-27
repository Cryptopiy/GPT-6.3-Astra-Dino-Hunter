"""An older, darker bull with a thicker nape and enlarged jaw muscles.
The healed cheek and neck scars come from the old_side and rex_old sheets.
"""
import numpy as np
from .sculpt import D,P
from .refs import standing

UNIT = 1.019
METRE = UNIT*D.scale*1954/1599


def mature(p,mask=None,tr=None):
    v = np.asarray(p)
    x,y,z = v.T
    large = np.exp(-((x-3.32)/.88)**2 - ((z-3.26)/.91)**2)
    hip = np.exp(-((x+.08)/1.01)**2 - ((z-2.95)/1.3)**2)
    arm = np.exp(-((x-2.24)/.78)**2 - ((z-2.2)/.52)**2)
    return UNIT*np.column_stack((x, y*(1.025 + .052*large + .026*hip + .018*arm),
                                  z+(.059*large + .024*hip)*np.tanh((z-3.07)/.45)))


def anchor(point,uv):
    x,y = uv
    return mature(np.atleast_2d(point))[0],(39+(x-53)*1599/1954,743+(y-909)*1599/1954)


SIDE = dict(sheet="old_side",cam="side",scale=METRE,origin=(708.,743.),
            marks=[anchor(p,uv) for p,uv in standing(D)],reach=(27,18,11,6))
VARIANTS = {"oldbull":dict(f=mature,tag="_OldBull",side=SIDE,unit=UNIT,mass=8810.,space="variant")}
