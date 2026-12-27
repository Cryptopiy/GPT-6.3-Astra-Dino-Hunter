"""Parasaurolophus. Profile measured on side.png, neutral stance halfway
between the two steps. The beaded fin follows true arc length over the neck.
"""
import numpy as np
from scipy.interpolate import PchipInterpolator
from dinokit.sdf import Ellipsoid, Tube, T, smin, carve, left, torch
from dinos.common.form import Drawing, Skin, eye, nails

M = .0054
PX0,PY0 = 820.,818.
D = Drawing(PX0,PY0,M)
S,P = D.side,D.point
BOX = ([-4.53,-1.23,-.03],[4.39,1.23,3.90])

# Side heights without scutes. Transverse radius measured on top.png (4.44 mm/px).
# The anterior rib cage tucks in to receive both scapulae.
BACK = [
    (174,240,302,.149,.52),(193,226,323,.218,.54),(220,212,355,.276,.56),
    (248,216,399,.274,.51),(272,229,430,.261,.48),(292,247,447,.257,.47),
    (306,274,459,.252,.47),(321,312,468,.265,.47),(339,330,477,.272,.47),
    (359,338,487,.298,.48),(376,336,506,.348,.47),(400,325,527,.411,.45),
    (425,309,543,.455,.45),(450,292,553,.496,.43),(488,273,566,.565,.45),
    (525,259,574,.656,.46),(575,246,580,.708,.47),(625,237,581,.758,.48),
    (670,232,578,.782,.48),(703,230,577,.757,.47),(743,230,578,.671,.46),
    (783,232,570,.633,.46),(820,235,560,.607,.45),(863,240,550,.586,.45),
    (902,246,537,.555,.46),(940,254,519,.509,.47),(975,262,499,.449,.47),
    (1015,271,479,.392,.47),(1052,281,469,.352,.47),(1100,293,463,.312,.48),
    (1150,307,460,.273,.49),(1200,321,458,.236,.49),(1250,337,457,.208,.49),
    (1300,351,456,.183,.50),(1350,364,455,.158,.50),(1400,378,454,.133,.50),
    (1450,391,453,.112,.50),(1500,405,452,.089,.50),(1550,417,453,.067,.50),
    (1600,433,455,.047,.50),(1620,441,456,.029,.50),(1631,447,454,.016,.50),
    (1634,450,453,.006,.50)]
# Thick cheeks, a narrow nasal bridge and a wide horny spatulate bill.
FACE = [
    (37,318,326,.027,.41),(39,310,331,.083,.32),(45,298,331,.117,.37),
    (54,285,329,.138,.42),(69,271,325,.144,.45),(86,255,318,.143,.45),
    (107,236,309,.154,.40),(133,219,303,.177,.34),(158,207,301,.207,.40),
    (177,201,304,.227,.44),(200,199,305,.243,.42),(223,196,304,.242,.4),
    (245,202,310,.187,.47),(263,234,290,.096,.46)]
MANDIBLE = [
    (49,328,334,.060,.5),(57,322,340,.094,.57),(75,318,342,.116,.53),
    (95,307,335,.128,.47),(125,296,327,.166,.50),(155,282,326,.222,.54),
    (175,278,327,.242,.48),(214,269,323,.253,.5),(236,277,309,.122,.51)]
# The osseous tube is one continuous swept cross section, free of the nape.
CREST = [
    (74,277,0,.056,.066),(109,245,0,.069,.073),(160,208,0,.084,.085),
    (216,181,0,.094,.091),(256,168,0,.103,.096),(309,157,0,.103,.096),
    (355,154,0,.104,.096),(389,155,0,.101,.092),(418,160,0,.105,.094),
    (441,169,0,.105,.095)]
WEB = [
    (154,210,226,.042,.56),(189,193,226,.085,.47),(213,187,224,.123,.45),
    (236,183,224,.131,.49),(261,173,219,.116,.52),(270,168,207,.105,.51),
    (285,162,196,.091,.47),(311,156,182,.068,.51),(340,153,172,.046,.45)]
LIP = [(30,332),(42,331),(55,328),(67,326),(79,320),(88,314),(95,311),
       (109,308),(121,304),(135,300),(151,297),(169,295),(176,297)]
EYE = P(176.5,235.4,.243)
EYE_AXIS = (.405,.913,.015)
EYE_R = .058
FORE = [
    (390,491,457,.135,.599),(385,490,501,.142,.604),(399,482,547,.144,.54),
    (418,491,584,.135,.474),(426,495,610,.122,.44),(420,483,633,.107,.415),
    (409,466,667,.095,.392),(412,459,712,.09,.364),(411,461,735,.083,.377),
    (411,458,758,.089,.362),(411,459,790,.084,.371)]
HIND = [
    (755,872,318,.209,.676),(730,906,368,.225,.788),(705,902,426,.25,.8),
    (707,887,478,.268,.82),(724,865,512,.30,.816),(740,861,543,.31,.81),
    (770,899,579,.351,.821),(804,921,606,.391,.815),(831,928,641,.423,.826),
    (847,925,671,.46,.836),(851,923,696,.472,.844),(844,911,722,.491,.823),
    (837,898,758,.502,.807),(831,901,789,.494,.83)]
F_PAD,H_PAD = P(431,808,.224),P(856,807,.655)


class Hadrosaur(Skin):
    def __init__(self):
        self.body,self.skull,self.jaw = (D.outline(t) for t in (BACK,FACE,MANDIBLE))
        self.crest = D.muscle(CREST, up=(0,0,1),n=70,caps=(.9,.95))
        self.web = D.outline(WEB)
        self.suporb = Ellipsoid(P(182,217,.177),[.164,.106,.114])
        self.eye_r = EYE_R
        eye(self,EYE,EYE_AXIS,EYE_R, (.975,.605))
        self.fore,self.hind = D.limb(FORE),D.limb(HIND)
        self.limbs = [self.fore,self.hind]
        self.pads = [Ellipsoid(F_PAD,[.164,.147,.147]), Ellipsoid(H_PAD,[.242,.224,.164])]
        self.toes = [nails(F_PAD[0],F_PAD[1],[(.196,-.052,.064,.11),(.17,.064,.064,.102)]),
                     nails(H_PAD[0],H_PAD[1],[(.285,-.13,.087,.157),(.36,0,.095,.173),(.245,.129,.085,.14)])]
        # Anterior deltoid and oblique triceps, iliofemoralis and the long
        # caudofemoral muscle, taper into their respective tendons.
        self.groups = [[
            (D.muscle([(499,336,.377,.157,.109),(449,409,.463,.238,.131),
                       (426,462,.478,.244,.135),(424,520,.411,.146,.114)],n=22),.176),
            (D.muscle([(476,416,.508,.106),(480,488,.499,.124),(477,561,.354,.085)],n=16),.14)],
            [(D.muscle([(805,293,.414,.26,.159),(788,348,.509,.36,.206),
                        (773,429,.585,.35,.211),(782,514,.585,.243,.201)],n=28),.21),
             (D.muscle([(920,347,.333,.223,.126),(891,410,.475,.235,.162),
                        (838,522,.561,.154,.142),(833,574,.555,.09,.117)],n=23),.19)]]
        self.cheek = D.muscle([(94,303,.128,.041,.046),(131,286,.165,.102,.069),
                               (173,282,.215,.158,.083),(203,278,.226,.183,.112),
                               (222,269,.205,.135,.079)],up=(0,0,1),n=32)
        self.nosrim = Ellipsoid(P(63,299,.123),[.075,.035,.063])
        self.nostril = D.muscle([(60,300,.172,.037,.039),(64,299,.117,.032,.035),
                                 (70,297,.081,.017,.024)],up=(0,0,1),n=12)
        self.ear = Ellipsoid(P(227,235,.281),[.029,.045,.039])
        self.folds = [D.crease(*args) for args in (
            ([(503,491),(506,520),(518,548),(575,554),(654,524),(688,476)],.042,.029,.41,.010),
            ([(399,409),(377,444),(367,486),(388,532)],.03,.024,.33,.007),
            ([(716,313),(697,351),(696,416),(710,463),(762,538)],.059,.047,.516,.024),
            ([(898,332),(928,379),(940,435),(914,505)],.04,.031,.41,.015),
            ([(245,224),(247,266),(243,301),(222,323)],.019,.014,.15,.006),
            ([(279,250),(275,309),(247,357)],.021,.013,.147,.003),
            ([(353,340),(330,387),(326,418),(330,465)],.032,.023,.155,.01),
            ([(379,339),(353,414),(355,474)],.026,.018,.158,.007),
            ([(304,295),(300,348),(280,390),(281,423)],.027,.017,.16,.008),
            ([(225,239),(206,251),(181,258),(155,248)],.016,.009,.166,.004),
            ([(129,246),(149,220),(179,207),(215,223)],.022,.006,.136,.002),
            ([(101,309),(93,300),(105,277),(134,252)],.011,.008,.075,.002),
            ([(130,310),(158,307),(191,323),(215,312)],.018,.01,.111,.004))]
        self.mouth_tab = T(PchipInterpolator(*np.array(LIP).T)(np.arange(30,177)))
        xx = np.linspace(240,1615,2751)
        yy = PchipInterpolator(*np.array([row[:2] for row in BACK]).T)(xx)
        # Scutes shorten on the upper neck and rapidly diminish near the tail.
        r = np.interp(xx,[240,277,330,512,752,1056,1490,1615],[.0,.021,.023,.035,.044,.036,.018,.0])
        dl = np.hypot(np.gradient(xx),np.gradient(yy))*M
        step = np.cumsum(dl/(.036+1.32*r))
        self.ridge = T(np.stack([(PY0-yy)*M,step,r],1))


    def z_mouth(self,x):
        u = (PX0-x/M-30).clamp(0,145.999)
        i = u.long()
        return (PY0-self.mouth_tab[i]-(u-i)*(self.mouth_tab[i+1]-self.mouth_tab[i]))*M

    def head(self,p):
        q = left(p,.006)
        sk = smin(self.skull(p),self.jaw(p),.035)
        sk = smin(sk,self.cheek(q),.061)
        sk = smin(sk,self.suporb(q),.069)
        sk = smin(sk,self.orbit(q),.068)
        sk = smin(sk,self.brow(q),.041)
        sk = smin(sk,self.nosrim(q),.033)
        sk = smin(sk,self.web(p),.068)
        return smin(sk,self.crest(p),.035)

    def skin(self,p):
        d = self.legs(p,self.body(p),(.16,.18))
        return smin(d,self.head(p),.095)

    def scutes(self,p):
        x,y,z = p.unbind(1)
        u = ((PX0-240-x/M)*2).clamp(.0,len(self.ridge)-1.001)
        i = u.long()
        h,t,r = (self.ridge[i]+(self.ridge[i+1]-self.ridge[i])*(u-i)[:,None]).unbind(1)
        k = torch.round(t)
        r = (r*(.91+.14*torch.sin(k*21.81))).clamp(.001)
        l = (t-k)*(.036+1.32*r)
        # Disks are pushed from the skin. Suppress the lower half of the same
        # cross-section, the free end of the tube and the ventral tail seam.
        fall = ((z-h+.05)/.05).clamp(0,1)*((h-z+.18)/.06).clamp(0,1)
        return r*torch.exp(-((l/r)**2+(y/r)**2)*1.12)*fall

    def __call__(self,p):
        d = self.skin(p)
        d = d - self.scutes(p)
        q = left(p)
        d = carve(d,self.nostril(q),.013)
        d = carve(d,self.ear(q),.019)
        x,y,z = q.unbind(1)
        # A continuous U-shaped oral cavity reaches across the centre plane.
        # The tongue is a pad of the floor, framed by the horny cutting edges.
        # Keep a thin aperture in the neutral pose for the remesher.
        reach = ((S(47,0)[0]-x)/.066).clamp(0,1)
        inside = ((.113-y)/.038).clamp(0,1)*reach
        tongue = torch.exp(-((x-S(91,0)[0])/.18)**4-(y/.072)**4)*inside
        mid = z-self.z_mouth(x)
        roof = .0098 + .012*inside
        floor = -.0098 - .017*inside + .015*tongue
        depth = S(148,0)[0] - x + .050*(y/.2)**2
        gap = torch.maximum(torch.maximum(mid-roof,floor-mid),depth)
        d = carve(d,gap,.0095)
        return self.detail(p,d)


def build():
    return Hadrosaur()


def calf():
    # Build a separate continuous dome, including the bridge of the bill.
    # Shortening the tube in place would turn the underside into a hook.
    a = Hadrosaur()
    a.young = True
    a.crest = D.outline([
        (61,282,308,.049,.52),(86,250,302,.076,.51),
        (120,220,267,.096,.48),(152,197,245,.108,.45),
        (177,183,232,.12,.43),(198,178,231,.126,.42),
        (218,179,237,.134,.43),(240,190,258,.158,.44),
        (260,208,271,.158,.46),(278,228,284,.157,.49),
        (292,261,288,.08,.51)],power=2.)
    a.web = Ellipsoid(P(216,228,.0),[.25,.182,.199])
    return a
