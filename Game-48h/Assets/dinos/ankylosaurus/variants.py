"""An old male: 3 % longer, a deeper trunk, a raised head, worn horn tips. His sheet is old_side.png with a dark
hide and a healed scar on the shoulder. The outline of the adult is moved to the outline of that sheet."""
import numpy as np
from scipy.interpolate import PchipInterpolator
from .sculpt import D,P,EYE,UPPER,LOWER

METRE = .004535
UNIT = METRE/D.scale
# column of the sheet, shift of the back and of the belly in pixels (down is positive)
_X,_T,_B = np.array([
    (-40,-26,-22),(40,-26,-22),(120,-25,-23),(200,-24,-17),(280,-29,-7),(360,-31,2),(440,-30,10),(520,-31,15),(600,-30,16),(680,-29,17),
    (760,-28,17),(840,-30,14),(900,-29,9),(1000,-31,-3),(1080,-30,-12),(1160,-28,-17),(1240,-24,-18),(1320,-23,-20),(1400,-23,-21),
    (1480,-29,-23),(1560,-26,-21),(1700,-26,-21)],float).T
TOP,BOT = PchipInterpolator(_X,_T),PchipInterpolator(_X,_B)
_U = np.array([(-40,440,490),(40,425,498),(120,372,506),(200,345,512),(280,342,536),(360,305,560),(440,275,590),(520,247,605),(600,234,619),(680,228,623),
    (760,231,617),(840,238,600),(900,250,588),(1000,290,548),(1080,328,512),(1160,358,501),(1240,383,495),(1320,401,491),(1400,410,484),(1480,392,500),(1560,364,519),(1700,400,480)],float)
UP,LO = PchipInterpolator(_U[:,0],_U[:,1]),PchipInterpolator(_U[:,0],_U[:,2])


def smooth(x):
    x = np.clip(x,0,1)
    return x*x*(3-2*x)


def old(p,mask=None,tr=None):
    v = np.array(np.atleast_2d(p),float)
    if tr is not None:
        # a blunt tip: the last 45 % of a horn is a third shorter
        from dinokit.sdf import evaluate, left
        for tip,base,part in ((UPPER,P(200,370,.31),tr.upper),(LOWER,P(207,430,.41),tr.lower)):
            near = np.flatnonzero((v[:,0]>D.point(275,0)[0])&(evaluate(lambda q: part(left(q)),v)<.02))
            q = v[near]*[1,1,1]
            s = np.where(q[:,1]<0,-1.,1.)
            q[:,1] *= s
            a = np.subtract(tip,base)
            L = np.linalg.norm(a)
            a = a/L
            t = (q-base)@a/L
            q -= np.maximum(t-.55,0)[:,None]*.34*L*a
            q[:,1] *= s
            v[near] = q
    px,py = D.pixels(v)
    up,lo = UP(px),LO(px)
    f = np.clip((py-up)/(lo-up),0,1)
    d = TOP(px)*(1-f)+BOT(px)*f
    # the legs stand on the same ground
    d = d*(1-smooth((py-lo)/np.maximum(713.-lo,1.)))
    trunk = smooth((px-300)/160)*smooth((1090-px)/170)*smooth((py-330)/-400+1)
    v[:,1] *= 1+.045*trunk*(1-smooth((py-560)/110))
    v[:,2] -= d*D.scale
    return UNIT*v


def side():
    """landmarks, found at first use"""
    from . import refs
    here = [((138,415),(138,391)),((62,439),(61,414)),((50,505),(51,482)),((79,474),(78,450)),((112,470),(112,447)),((27,466),(26,441)),
            ((246,328),(249,311)),((252,440),(258,417)),((195,430),(198,410)),((205,372),(205,350)),((117,381),(117,356)),
            ((1553,443),(1553,421)),((1553,390),(1553,366)),((1553,497),(1553,475)),((1643,440),(1643,420)),
            ((420,600),(425,600)),((990,600),(990,600)),((960,460),(965,452)),((420,470),(420,458))]
    from .sculpt import D
    marks = [(old(np.array([D.point(*a)]))[0],b) for a,b in here]
    marks += [(old(np.array([p]))[0],q) for p,q in refs.toes((None,(357,697),(376,695),(412,697),(436,697)),(None,(937,697),(964,697),(1004,697)))]
    return marks+refs.cached_marks("old",lambda: refs.plate_marks("old_side",("side",METRE,(954.,714.)),zone=refs.flank,move=old),"variants.py")


SIDE = dict(sheet="old_side",cam="side",scale=METRE,origin=(954.,714.),reach=(18,13,9,6),gain=1.6)


class Lazy(dict):
    def __getitem__(self,k):
        if k=="side" and "marks" not in dict.__getitem__(self,k):
            dict.__getitem__(self,k)["marks"] = side()
        return dict.__getitem__(self,k)


VARIANTS = {"oldbull":Lazy(f=old,tag="_OldBull",side=SIDE,unit=UNIT,mass=7900.,space="variant")}
