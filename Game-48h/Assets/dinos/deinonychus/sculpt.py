"""Feathered Deinonychus, 3.40 m. Loft the body under the vane tips. Both feet
are planted in the middle of the stride and digit II is always clear of the pad.
Coordinates use the side and dorsal sheets of the same living individual.
"""
import numpy as np
from scipy.interpolate import PchipInterpolator
from dinokit.sdf import Ellipsoid, Tube, T, smin, smax, carve, left, torch
from dinos.common.form import Drawing, Skin, eye

M, PX0, PY0 = .002108, 595., 783.
D = Drawing(PX0,PY0,M)
S,P = D.side,D.point
BOX = ([-2.25,-.635,-.016],[1.235,.635,1.385])

# Allow for the layer of contour feathers, especially over throat, tail and crest.
BACK = [
    (175,243,272,.058,.45),(198,218,302,.085,.45),(225,200,328,.105,.48),
    (248,204,367,.112,.48),(267,222,406,.111,.48),(287,248,434,.104,.43),
    (308,290,451,.106,.42),(330,321,462,.126,.42),(353,331,477,.145,.43),
    (381,321,495,.162,.44),(415,308,517,.178,.47),(450,299,535,.189,.49),
    (495,293,544,.186,.52),(551,295,542,.175,.53),(604,297,527,.174,.56),
    (655,304,508,.161,.56),(711,311,480,.143,.57),(777,320,449,.128,.55),
    (822,322,431,.115,.53),(905,322,411,.101,.5),(981,317,398,.091,.5),
    (1061,307,386,.085,.5),(1165,295,371,.081,.5),(1268,289,360,.075,.5),
    (1360,285,351,.065,.5),(1425,285,346,.056,.5),(1498,297,342,.044,.5),
    (1550,311,339,.028,.5),(1586,326,337,.012,.50),(1596,330,335,.005,.5)]
FACE = [
    (31,278,287,.008,.31),(35,266,291,.018,.31),(41,259,291,.024,.33),
    (50,253,291,.030,.34),(65,245,290,.034,.32),(84,235,288,.040,.32),
    (105,224,285,.050,.34),(131,214,279,.061,.35),(153,206,274,.072,.38),
    (171,195,270,.084,.4),(201,188,270,.103,.42),(228,190,277,.113,.44),
    (253,202,287,.100,.48),(271,221,297,.076,.49),(283,250,302,.047,.50)]
JAW = [
    (34,288,294,.013,.59),(41,283,300,.022,.59),(62,279,305,.032,.59),
    (88,277,302,.039,.59),(119,272,299,.049,.6),(151,261,298,.061,.61),
    (175,253,298,.076,.62),(203,247,299,.095,.60),(225,245,299,.109,.57),
    (253,246,309,.095,.54),(267,259,307,.078,.52)]
LIP = [(25,291),(34,291),(57,289),(85,287),(101,284),(128,278),(153,273),
       (179,268),(200,266),(218,264),(231,264),(245,266),(263,266)]
EYE = P(164,234,.068)
EYE_AXIS = (.619,.786,-.011)
EYE_R = .0285

HIND = [
    (548,649,343,.095,.185),(522,663,388,.089,.215),(495,650,434,.083,.231),
    (463,614,479,.072,.238),(459,616,506,.071,.233),(488,636,540,.088,.214),
    (535,668,572,.102,.205),(589,686,606,.116,.193),(629,684,632,.116,.186),
    (631,677,646,.119,.182),(617,656,671,.12,.177),(599,638,706,.123,.179),
    (583,621,738,.121,.184),(575,610,764,.114,.19)]
H_PAD = P(591,766,.151)
# The elbow is behind the shoulder. The forearm returns forward and the
# metacarpus points back. Feather shafts attach to the ulna and metacarpus.
WING = [(411,375,.167),(505,393,.357),(401,447,.46),(469,457,.512),(542,475,.564)]
F_PAD = P(*WING[3])


def feet():
    x,y,z = H_PAD
    out = []
    # Only digits III and IV leave a continuous impression.
    for length, lateral, w in ((.282,-.043,.028),(.198,.057,.0245)):
        pad = Tube([[x+.009,y+.19*lateral,.041,w*1.32,w*1.16],
                    [x+.32*length,y+.5*lateral,.026,w*1.04,w],
                    [x+.5*length,y+.73*lateral,.022,w*.94,w*.94],
                    [x+.66*length,y+.91*lateral,.022,w*.97,w],
                    [x+.775*length,y+lateral,.023,w*.83,w*.97]],
                    up=(0,0,1),n=18,caps=(.74,.91),power=2.21)
        nail = Tube([[x+.705*length,y+.957*lateral,.026,.016,.018],
                     [x+.803*length,y+1.02*lateral,.032,.018,.017],
                     [x+.912*length,y+1.12*lateral,.028,.011,.009],
                     [x+length,y+1.186*lateral,.006,.0033,.0036]],
                    up=(0,0,1),n=14,caps=(.71,.89))
        out.append((pad,nail))
    # The second metatarsal is drawn up and the tip of the recurved claw
    # never enters the footprint. In frontal view its cutting edge is inside.
    out.append((D.muscle([(602,730,.138,.027),(578,734,.121,.026),
                          (564,725,.110,.026),(564,706,.097,.022)], n=20),
                D.muscle([(565,707,.097,.019,.016),(565,697,.095,.023,.019),
                          (555,686,.094,.021,.017),(542,683,.092,.017,.013),
                          (530,687,.090,.012,.009),(520,698,.089,.007,.005),
                          (516,711,.091,.0025,.0029)],n=35,up=(0,1,0))))
    # Short hallux curled down behind the ankle.
    out.append((D.muscle([(606,732,.164,.015),(614,743,.174,.015),
                          (618,752,.174,.012)],n=12),
                D.muscle([(617,750,.174,.011),(621,756,.172,.009),
                          (621,765,.169,.0035)],n=14)))
    return out


def hands():
    rays = []
    for offset,ext,outer in ((-10,-18,.012),(1,0,0.),(11,-9,-.009)):
        rays.append((D.muscle([(461,457+offset,.509+outer,.013),
                                (491+ext*.6,460+offset,.533+outer,.012),
                                (512+ext,465+offset,.549+outer,.010)],n=14),
                     D.muscle([(511+ext,465+offset,.548+outer,.010),
                               (524+ext,467+offset,.557+outer,.009),
                               (533+ext,471+offset,.56+outer,.006),
                               (539+ext,480+offset,.559+outer,.0029)],n=18)))
    return rays


class Wing:
    def __init__(self):
        # The bind pose opens the elbow and wrist enough to keep all three
        # segments apart from each other and the thigh. Fold by articulation.
        self.humerus = D.muscle([(399,373,.134,.069,.061),(420,368,.204,.069,.056),
                         (448,375,.278,.055,.043),(475,386,.329,.046,.039),
                         (505,392,.357,.038,.033)], n=31,up=(0,0,1))
        self.ulna = D.muscle([(505,393,.357,.036,.035),(481,409,.389,.041,.035),
                          (441,423,.428,.041,.034),(401,447,.46,.032,.030)],n=25,up=(0,0,1))
        self.hand = D.muscle([(401,447,.46,.032),(431,453,.489,.028),
                              (469,457,.512,.027)], n=16)

    def __call__(self,p):
        return smin(self.humerus(p),smin(self.ulna(p),self.hand(p),.011),.008)



class Dromaeosaur(Skin):
    def __init__(self):
        self.body = D.outline(BACK,power=2.)
        self.skull = D.outline([(*p,1.9,2.3) for p in FACE])
        self.jaw = D.outline(JAW, power=2.16)
        self.eye_r = EYE_R
        eye(self,EYE,EYE_AXIS,EYE_R,(1.02,.739),.039)
        self.fore,self.hind = Wing(),D.limb(HIND)
        self.limbs = [self.fore,self.hind]
        self.pads = [Ellipsoid(F_PAD,[.031,.021,.031]),Ellipsoid(H_PAD,[.054,.051,.035])]
        self.toes = [hands(),feet()]
        self.groups = [[],[
            (D.muscle([(602,372,.153,.084,.066),(569,428,.166,.12,.064),
                       (530,486,.17,.106,.064),(501,520,.159,.079,.062)],n=25),.068),
            (D.muscle([(719,374,.083,.061,.041),(618,420,.15,.082,.054),
                       (561,464,.17,.091,.053)],n=20),.041),
            (D.muscle([(526,522,.162,.076,.057),(589,554,.163,.068,.061),
                       (637,593,.16,.056,.045),(652,635,.148,.029,.032)],n=22),.04)]]
        self.ridge = D.muscle([(91,236,.028,.009),(119,224,.042,.013),
                               (150,210,.059,.014),(166,206,.079,.013),
                               (181,207,.088,.016),(204,214,.099,.009)],n=39,up=(0,0,1))
        self.cheek = D.muscle([(117,264,.05,.011,.007),(149,253,.068,.015,.008),
                             (178,250,.083,.018,.011),(209,245,.098,.022,.012),
                             (241,244,.104,.028,.014)],up=(0,0,1),n=22)
        self.nosrim = Ellipsoid(P(55,268,.024),[.024,.012,.017])
        self.nostril = D.muscle([(43,274,.043,.009),(53,268,.032,.011),
                                (60,264,.022,.009),(62,263,.016,.005)],n=14)
        self.ear = Ellipsoid(P(223,239,.111),[.012,.013,.018])
        self.folds = [D.crease(*args) for args in (
            ([(72,272),(105,256),(139,251),(147,245)],.006,.0028,.03,.002),
            ([(138,242),(145,251),(162,255),(180,250),(189,241)],.0046,.0031,.051,.0016),
            ([(96,288),(139,281),(183,274),(208,273)],.004,.0021,.034,.001),
            ([(628,638),(649,642),(677,636)],.005,.0032,.126,.001))]
        self.mouth_tab = T(PchipInterpolator(*np.array(LIP).T)(np.arange(25,264)))

    def z_mouth(self,x):
        u = (PX0-x/M-25).clamp(0,237.999)
        i = u.long()
        return (PY0-self.mouth_tab[i]-(u-i)*(self.mouth_tab[i+1]-self.mouth_tab[i]))*M

    def head(self,p):
        q = left(p,.002)
        d = smin(self.skull(p),self.jaw(p),.022)
        d = torch.maximum(d, S(261,0)[0]-p[:,0])
        for obj,k in ((self.orbit,.019),(self.brow,.012),(self.ridge,.014),
                      (self.cheek,.013),(self.nosrim,.01)):
            d = smin(d,obj(q),k)
        return d

    def skin(self,p):
        q = left(p,.002)
        d = self.body(p)
        for i,limb in enumerate(self.limbs):
            m = limb(q)
            for bundle,b in self.groups[i]:
                m = smin(m,bundle(q),b)
            foot = self.pads[i](q)
            for digit,hoof in self.toes[i]:
                foot = smin(foot,digit(q),.008)
                foot = smin(foot,hoof(q),.003)
            m = smin(m,foot,.012)
            d = smin(d,m,.006 if i==0 else .042)
        return smin(d,self.head(p),.039)

    def __call__(self,p):
        d = self.skin(p)
        q = left(p)
        d = carve(d,self.nostril(q),.0031)
        d = carve(d,self.ear(q),.0034)
        x,y,z = q.unbind(1)
        px = PX0-x/M
        inside = ((.018+.00036*(px-51)-y)/.012).clamp(0,1)*((px-36)/7.).clamp(0,1)
        tongue = torch.exp(-((px-132.)/53.)**4-(y/.022)**4)*inside
        mid = z-self.z_mouth(x)
        roof = .0047 + .021*inside
        floor = -.0047 - .022*inside + .014*tongue
        depth = S(217,0)[0] - x + .008*(y/.1)**2
        d = carve(d,torch.maximum(torch.maximum(mid-roof,floor-mid),depth),.0038)
        return self.detail(p,d)


def build():
    return Dromaeosaur()
