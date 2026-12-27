"""Shared drawing tools. Coordinates belong to each animal's Astra reference,
measurements transverse to the sheet are in metres. Dinokit is right-handed.
"""
from dataclasses import dataclass
import numpy as np
from dinokit.sdf import Ellipsoid, Tube, Fold, Loft, T, smin, smax, carve, left, torch


@dataclass(frozen=True)
class Drawing:
    hip: float
    floor: float
    scale: float

    def side(self, px, py):
        return (self.hip - px) * self.scale, (self.floor - py) * self.scale

    def point(self, px, py, y=0.):
        x,z = self.side(px, py)
        return [x, y, z]

    def pixels(self, v):
        return self.hip-v[...,0]/self.scale, self.floor-v[...,2]/self.scale

    def outline(self, rows, power=2.15):
        return Loft([[self.side(x,0)[0], self.side(0,t)[1], self.side(0,b)[1], w, *rest]
                     for x,t,b,w,*rest in rows], defn=power)

    def muscle(self, rows, **kw):
        return Tube([self.point(x,z,y)+r for x,z,y,*r in rows], **kw)

    def limb(self, rows, **kw):
        # The thickness is specified by the horizontal silhouette, including
        # the calf. Correct for the inclination of the centreline.
        r = np.array(rows, float)
        x,z = self.side(r[:,:2].mean(1), r[:,2])
        y = r[:,3:5].mean(1)
        w = (r[:,4]-r[:,3])/2
        h = (r[:,1]-r[:,0])*self.scale/2
        dx = np.gradient(x,z)
        h = h / np.sqrt(1 + .82*dx*dx)
        return Tube(np.c_[x,y,z,h,w], n=64, **kw)

    def crease(self, pts, width, depth, minimum, lip=.0):
        return Fold([self.side(*p) for p in pts], width, depth, minimum=minimum, lip=lip, n=18)


def eye(dino, pos, axis, radius, aspect=(.98,.61), projection=.06):
    """Sclera recess, paired tear ducts and a fleshy first lid with brow shelf.
    The eye sphere and lid bones are assembled by final.py and rig.py.
    """
    e = np.asarray(pos,dtype=float)
    a = np.array(axis)/np.linalg.norm(axis)
    f = np.cross(a, [0.,0.,1.])
    f /= np.linalg.norm(f)
    u = np.cross(f,a)
    R = np.stack([f,a,u], 1)
    dino.eye_frame = e, a, f, u
    r = radius
    arc = []
    for deg,offset,size in [(198,-.95,.28),(154,-.4,.51),(105,-.18,.59),(62,-.25,.57),(25,-.45,.42),(-21,-.78,.24)]:
        t = np.radians(deg)
        o = e + r*(1.85*f*np.cos(t) + 1.55*u*np.sin(t) + offset*a)
        arc.append([*o, r*size])
    dino.brow = Tube(arc,up=a,n=24)
    dino.orbit = Ellipsoid(e-a*r*.85, r*np.array([2.35,1.56,2.1]), R)
    dino.lids = Ellipsoid(e,[r*1.22]*3)
    dino.ball = Ellipsoid(e,[r*1.025]*3)
    dino.slit = Ellipsoid(e+a*r*.95+u*r*projection, r*np.array([aspect[0],1.53,aspect[1]]), R)


def nails(x,y,rows):
    """Blunt keratin hoof, soft digital pad. Rows give longitudinal and lateral
    toe extensions from the sole centre, width radius and toe cap length."""
    out = []
    for dx,dy,w,l in rows:
        up = (0,0,1)
        curve = lambda a,b,h: [x+a*dx,y+b*dy,h*w]
        pad = Tube([curve(.04,.50,1.13)+[1.52*w,1.05*w],curve(.44,.82,.81)+[1.29*w,1.16*w],
                    curve(.72,1,.48)+[.91*w,1.03*w]], up=up,n=12,power=2.27)
        nail = Tube([[x+dx-l*.72,y+dy,w*.71,w*.75,w*.91],
                     [x+dx-l*.38,y+dy*1.035,w*.54,w*.63,w*.88],
                     [x+dx-l*.12,y+dy*1.081,w*.30,w*.36,w*.71],
                     [x+dx-l*.016,y+dy*1.10,w*.12,w*.13,w*.42]], up=up, n=14, caps=(.53,.61),power=2.23)
        out.append((pad,nail))
    return out


class Skin:
    def legs(self, p, d, k):
        q = left(p,.009)
        for limb, pad, toes, musculature, union in zip(self.limbs, self.pads, self.toes, self.groups,k):
            m = limb(q)
            for bundle,b in musculature:
                m = smin(m,bundle(q),b)
            foot = pad(q)
            for digit,hoof in toes:
                foot = smin(foot,digit(q),.038)
            m = smin(m,foot,.08)
            for digit,hoof in toes:
                m = smin(m,hoof(q),.0075)
            d = smin(d,m,union)
        return d

    def detail(self,p,d):
        q = left(p)
        for fold in self.folds:
            d = d + fold(q)
        d = smin(d, self.lids(q), self.eye_r*.39)
        d = carve(d, self.ball(q), .002)
        d = carve(d, self.slit(q), self.eye_r*.145)
        return smax(d, -p[:,2], .016)
