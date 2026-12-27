"""Gallimimus, 6.0 m along the spine, hip joint 1.93 m. Pixels of side.png, metres across the sheet.
The skin lies under the down: `SKIN_IN` pixels inside the painted outline, the coat of plumage.py fills the rest.
The near leg of the sheet trails behind; it is swung forward here so that the bind pose stands over its feet (see `leg_to_sheet`)."""
import numpy as np
from scipy.interpolate import PchipInterpolator
from dinokit.sdf import Ellipsoid, Tube, T, smin, smax, carve, left, torch
from dinos.common.form import Drawing, Skin, eye

M, PX0, PY0 = .00283, 905., 1087.
D = Drawing(PX0, PY0, M)
S, P = D.side, D.point
BOX = ([-3.13, -.60, -.016], [2.39, .60, 2.95])

# ---------------------------------------------------------------- trunk and tail: x, top, bottom, half width, height of the widest point
BACK = [
    (352,392,430,.030,.5),(366,372,450,.068,.5),(384,356,466,.096,.5),(410,350,482,.122,.5),(440,349,498,.155,.5),(480,336,519,.200,.5),(530,314,538,.258,.5),(580,300,549,.304,.5),
    (640,291,561,.348,.49),(700,286,574,.383,.48),(760,285,582,.405,.47),(820,285,582,.405,.48),(880,289,572,.383,.5),(930,296,548,.345,.5),
    (980,304,516,.297,.51),(1030,312,484,.247,.52),(1080,318,470,.207,.53),(1140,321,459,.176,.53),(1226,324,441,.146,.53),(1340,330,424,.119,.53),
    (1467,337,406,.093,.53),(1580,342,396,.074,.53),(1709,347,388,.053,.53),(1830,354,380,.033,.53),(1910,363,377,.018,.53),(1965,370,378,.008,.53),(1978,373,378,.004,.53)]
# The neck is a tube along its own axis: x, z, lateral, front and back radius, side radius.
NECK = [(296,112,0,.100,.104),(308,150,0,.095,.092),(316,185,0,.092,.082),(320,230,0,.081,.073),(320,280,0,.088,.082),(330,330,0,.110,.090),
        (360,378,0,.146,.103),(404,408,0,.170,.122),(452,424,0,.185,.155)]
FACE = [
    (71.5,134,141,.010,.34),(74.5,127,143,.024,.34),(81,120.5,143,.042,.33),(93,113.5,142,.058,.33),(110,107.8,140,.068,.33),(130,101.5,137,.076,.33),
    (150,94.5,134,.084,.33),(170,87.5,131,.095,.34),(190,79.5,131,.110,.36),(210,72,132,.123,.40),(232,65,135,.132,.43),(255,61,139,.138,.46),
    (278,61.5,143,.140,.50),(298,67,146,.128,.5),(316,78,144,.104,.5),(329,95,137,.074,.5),(339,108,130,.030,.5)]
JAW = [
    (76.5,139,144,.012,.59),(82,136,147.6,.032,.59),(92,133,149.3,.045,.59),(110,130,148,.055,.59),(135,127,143.7,.065,.59),(165,122,142.2,.075,.6),
    (195,118,143.6,.090,.6),(222,116,149,.106,.58),(248,114,157,.116,.56),(268,112,164,.112,.54),(286,111,168,.092,.52),(300,114,166,.066,.52)]
LIP = [(62,141.4),(71,141),(80,139.6),(100,137),(120,133.6),(140,130.4),(160,126.7),(180,124.1),(200,122.6),(215,122.5),(230,123.6),(240,125.6),(249,128.6),(262,133)]
GAPE = 246.                                     # the corner of the mouth

EYE = P(239.7, 93.5, .1035)
EYE_AXIS = (.27, .96, .045)
EYE_R = .0412

# ---------------------------------------------------------------- hind leg: joints in the sheet and in the bind pose
SHEET = [(912,405),(850,598),(1018,795),(1062,1035)]
BIND = [(912,405),(817,575),(951,797),(931,1035)]
FOOT_SHIFT = BIND[3][0]-SHEET[3][0]


def segment(p, k, src, dst):
    """similarity that carries bone k of `src` onto the same bone of `dst`; pixels (N,2)"""
    a, b = np.array(src[k], float), np.array(src[k+1], float)
    c, d = np.array(dst[k], float), np.array(dst[k+1], float)
    u, w = complex(*(b-a)), complex(*(d-c))
    z = ((p[:,0]-a[0]) + 1j*(p[:,1]-a[1]))*(w/u)
    return np.c_[z.real+c[0], z.imag+c[1]]


def carry(p, src=SHEET, dst=BIND):
    """leg pixels of the sheet -> bind pose (or back with src and dst swapped)"""
    p = np.atleast_2d(np.asarray(p, float))
    shift = np.array(dst[3], float)-src[3]
    y = p[:,1]
    out = np.where((y<src[1][1])[:,None], segment(p,0,src,dst), np.where((y<src[2][1])[:,None], segment(p,1,src,dst), segment(p,2,src,dst)))
    k = np.clip((y-985)/45., 0, 1)[:,None]                 # the foot itself is only shifted
    return out*(1-k) + (p+shift)*k


# sheet row, front edge, back edge (without the down), side radius, lateral centre
SHANK = [(600,838,978,.120,.238),(640,866,984,.112,.225),(680,900,988,.098,.212),(715,934,997,.080,.202),(745,960,1024,.066,.194),(772,977,1046,.078,.186),
         (795,984,1053,.082,.183),(820,994,1056,.078,.184),(845,1009,1057.5,.063,.187),(880,1018,1061,.048,.191),(935,1029,1067,.043,.199),(985,1036.5,1078,.049,.209),
         (1012,1037,1090,.066,.216),(1036,1036,1094,.080,.221)]
H_PAD = P(931, 1050, .222)

# shoulder, elbow, wrist, knuckles, finger tips
ARM = [(522,436,.262),(610,546,.402),(531,682,.408),(533,748,.408),(541,800,.405),(551,845,.402)]
F_PAD = P(533, 746, .408)
FINGERS = [      # knuckle, middle joint, claw root, claw tip; radius
    ([(521,742,.383),(518,772,.374),(519.5,808,.369),(523,822,.367),(528.5,833,.365)],.0165),
    ([(533,748,.410),(532,785,.408),(539,826,.405),(545,838,.403),(552.5,846.5,.401)],.0178),
    ([(545,742,.434),(549,770,.445),(557,798,.450),(561,807,.451),(566,815,.452)],.0148)]


def feet():
    x,y,_ = P(931,1035,.222)
    out = []
    # inner, middle, outer: reach of the claw tip, spread, half width of the pad
    for reach,side,w in ((.262,-.140,.041),(.425,.006,.047),(.158,.145,.041)):
        n = np.hypot(reach, side)
        at = lambda s,h,*r: [x+.012+reach*s, y+side*(.10+.90*s) if s>0 else y+side*.1, h, *r]
        cl = min(.100,.36*n)/n
        pad = Tube([at(0,.052,w*1.45,w*1.25), at(.26,.045,w*1.14,w*1.10), at(.5*(1-cl)+.10,.040,w*.95,w*1.0), at(1-cl*1.12,.037,w*.80,w*.92), at(1-cl*.78,.031,w*.60,w*.72)],
                   up=(0,0,1), n=26, caps=(.8,.8), power=2.25)
        nail = Tube([at(1-cl*1.25,.046,.018,.021), at(1-cl*.86,.052,.0225,.0225), at(1-cl*.46,.045,.0185,.0185), at(1-cl*.16,.026,.0115,.0118), at(1.,.0085,.0048,.0050)],
                    up=(0,0,1), n=30, caps=(.7,.9))
        out.append((pad,nail))
    return out


def hands():
    out = []
    for rows,r in FINGERS:
        k = [1.1,.94,.86]
        out.append((D.muscle([(*rows[i],r*k[i]) for i in range(3)], n=24, up=(1,0,0)),
                    D.muscle([(rows[1][0]*.28+rows[2][0]*.72,rows[1][1]*.28+rows[2][1]*.72,rows[2][2],r*.60),(*rows[2],r*.72),(*rows[3],r*.56),(rows[4][0]+1.2,rows[4][1]+3.5,rows[4][2],.0046)], n=24, up=(1,0,0))))
    return out


class Arm:
    def __init__(self):
        s,e,w,k = ARM[:4]
        self.humerus = D.muscle([(*s,.115,.078),(552,474,.325,.098,.066),(584,512,.374,.074,.055),(*e,.056,.049)], n=36, up=(1,0,0))
        self.ulna = D.muscle([(*e,.055,.048),(596,576,.405,.062,.047),(566,626,.408,.051,.040),(543,664,.409,.041,.035),(*w,.0415,.036)], n=36, up=(1,0,0))
        self.hand = D.muscle([(531,680,.414,.0425,.037),(530,702,.412,.045,.038),(532,728,.409,.043,.040),(534,748,.408,.034,.038)], n=24, up=(1,0,0))
        self.elbow = Ellipsoid(P(615,548,.402),[.048,.042,.046])

    def __call__(self,p):
        d = smin(self.humerus(p), self.ulna(p), .03)
        return smin(smin(d, self.elbow(p), .02), self.hand(p), .018)


def shank():
    rows = []
    for y,a,b,side,lat in SHANK:
        c = carry([((a+b)/2, y)])[0]
        k = 1 if y<795 else 2
        u = np.subtract(SHEET[k+1], SHEET[k])
        cos = abs(u[1])/np.hypot(*u)
        rows.append((c[0], c[1], lat, (b-a)/2*M*cos, side))
    return D.muscle(rows, n=70, up=(1,0,0))


class Ornithomimid(Skin):
    def __init__(self):
        self.body = D.outline(BACK, power=2.08)
        self.neck = D.muscle([(x,z,y,a,b) for x,z,y,a,b in NECK], n=60, up=(1,0,0))
        self.skull = D.outline([(*p,np.interp(p[0],[100,125,175],[1.45,1.5,1.85]),2.3) for p in FACE])
        self.jaw = D.outline(JAW, power=2.12)
        self.eye_r = EYE_R
        eye(self, EYE, EYE_AXIS, EYE_R, (.93,.83), .02)
        self.fore, self.hind = Arm(), shank()
        self.limbs = [self.fore, self.hind]
        self.pads = [Ellipsoid(F_PAD,[.030,.036,.028]), Ellipsoid(P(931,1052,.222),[.064,.062,.050])]
        self.toes = [hands(), feet()]
        self.groups = [[(D.muscle([(500,395,.225,.09,.05),(522,436,.262,.115,.074),(560,482,.330,.085,.056)], n=20), .05)],
            [(D.muscle([(905,378,.225,.215,.130),(878,446,.262,.225,.138),(846,520,.262,.190,.130),(824,574,.242,.128,.110),(838,616,.232,.105,.095)], n=36), .07),
             (D.muscle([(985,392,.200,.135,.095),(958,470,.236,.170,.118),(918,545,.244,.155,.112),(884,612,.236,.135,.102),(886,668,.215,.105,.092)], n=36), .06),
             (D.muscle([(842,596,.232,.120,.110),(868,640,.222,.108,.104),(902,692,.206,.080,.082),(934,745,.192,.050,.055)], n=30), .045)]]
        # sharp upper edge of the beak runs back over the eye as the brow
        self.ridge = D.muscle([(140,103,.036,.010),(165,96,.052,.015),(190,87,.074,.019),(215,79.5,.095,.023),(240,76.5,.110,.025),(265,79,.117,.024),(290,87,.114,.018),(306,95,.104,.010)], n=40, up=(0,0,1))
        self.cheek = D.muscle([(150,117,.080,.012,.009),(185,113,.098,.015,.011),(225,112,.118,.017,.010),(260,113,.124,.022,.012),(284,117,.108,.022,.010)], n=26, up=(0,0,1))
        self.nosrim = Ellipsoid(P(111,118,.036), [.040,.014,.019])
        self.nostril = D.muscle([(102.5,121.4,.060,.0085,.018),(108,119.7,.061,.0118,.021),(113.5,117.4,.062,.0118,.021),(119,115,.063,.0075,.018)], n=20, up=(0,0,1))
        self.earrim = Ellipsoid(P(291,109.5,.128), [.028,.018,.038])
        self.ear = Ellipsoid(P(291,109.5,.146), [.0135,.013,.0225])
        # tendon behind the long metatarsus, the lump of the reversed heel
        self.folds = [D.crease(*a) for a in (
            ([(122,117),(140,109),(160,101),(180,95),(200,90)],.0070,.0036,.03,.0022),
            ([(212,98),(217,107),(228,113),(243,115),(258,110),(265,101)],.0052,.0032,.09,.0018),
            ([(205,99),(211,111),(225,118),(243,120),(262,115)],.0050,.0022,.09,.0012),
            ([(248,128),(262,136),(276,140),(292,138)],.0064,.0034,.09,.0018),
            ([(266,144),(282,150),(296,152)],.0058,.0024,.08,.0012))]
        grid = np.arange(62,263)
        self.mouth_tab = T(PchipInterpolator(*np.array(LIP).T)(grid))

    def z_mouth(self,x):
        u = (PX0-x/M-62).clamp(0,199.999)
        i = u.long()
        return (PY0-self.mouth_tab[i]-(u-i)*(self.mouth_tab[i+1]-self.mouth_tab[i]))*M

    def head(self,p):
        q = left(p,.002)
        d = smin(self.skull(p), self.jaw(p), .016)
        for obj,k in ((self.orbit,.022),(self.brow,.012),(self.ridge,.026),(self.cheek,.026),(self.nosrim,.018),(self.earrim,.014)):
            d = smin(d, obj(q), k)
        return d

    def skin(self,p):
        q = left(p,.003)
        d = smin(self.body(p), self.neck(p), .11)
        for i,limb in enumerate(self.limbs):
            m = limb(q)
            for bundle,b in self.groups[i]:
                m = smin(m, bundle(q), b)
            foot = self.pads[i](q)
            for digit,hoof in self.toes[i]:
                foot = smin(foot, digit(q), .010 if i==0 else .020)
                foot = smin(foot, hoof(q), .003)
            m = smin(m, foot, .018 if i==0 else .030)
            d = smin(d, m, .030 if i==0 else .060)
        return smin(d, self.head(p), .075)

    def __call__(self,p):
        d = self.skin(p)
        q = left(p)
        d = carve(d, self.nostril(q), .0035)
        d = carve(d, self.ear(q), .0045)
        x,y,z = q.unbind(1)
        px = PX0-x/M
        # The horn of the beak closes along a line, the cavity opens behind it.
        half = torch.as_tensor(np.array([[0.]]),device=p.device,dtype=p.dtype)*0 + (.040+.00040*(px-80)).clamp(.02,.105)
        inside = ((half.reshape(-1)-.012-y)/.014).clamp(0,1)*((px-80)/10.).clamp(0,1)
        tongue = torch.exp(-((px-165.)/62.)**4-(y/.026)**4)*inside
        mid = z-self.z_mouth(x)
        roof = .0036 + .017*inside
        floor = -.0036 - .016*inside + .009*tongue
        depth = S(GAPE,0)[0] - x + .010*(y/.12)**2
        d = carve(d, torch.maximum(torch.maximum(mid-roof,floor-mid),depth), .0030)
        return self.detail(p,d)


def build():
    return Ornithomimid()
