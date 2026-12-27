"""Lower vault, shallower rim and narrower neck of the female. Compress
only the portion above the eyes. The mouth, eyelids and feet stay rigid."""
import numpy as np
from .sculpt import D,P
from .refs import standing

UNIT = .976
METRE = UNIT*D.scale*1586/1946


def female(p,mask=None,tr=None):
    v = np.asarray(p)
    x,y,z = v.T
    px,py = D.pixels(v)
    def fade(u):
        a = np.clip(u,0.,1.)
        return a*a*(3.-2.*a)
    crown = fade((px-115.)/68.)*fade((348.-px)/68.)
    upper = np.maximum(0,(218.-py)*D.scale)
    height = z-.491*crown*upper*fade((224.-py)/38.)
    cap = crown * fade((216.-py)/29.)
    neck = fade((px-248.)/58.) * fade((520.-px)/161.)
    girth = fade((px-446.)/130.) * fade((947.-px)/152.)
    return UNIT*np.column_stack((x, y*(1.0-.123*cap-.073*neck-.047*girth),height))


def anchor(point,uv):
    x,y = uv
    px,py = D.pixels(np.array(point))
    q = female(np.atleast_2d(point))[0]
    u = 58+(x-53)*1946/1586
    v = 1017-q[2]/METRE+(y-py)*1946/1586
    if px<332 and py<345:
        u -= np.interp(x,[53,174,225,279,332],[0,-2,7,5,0])
        v += np.interp(y,[115,178,211,228,254,307,345],[0,7,6,7,6,3,0])
    return q,(u,v)


SIDE = dict(sheet="female_side",cam="side",scale=METRE,origin=(862.,1017.),
            marks=[anchor(p,uv) for p,uv in standing(D)],reach=(29,18,11,6))
VARIANTS = {"female":dict(f=female,tag="_Female",side=SIDE,unit=UNIT,mass=390.,space="variant")}
