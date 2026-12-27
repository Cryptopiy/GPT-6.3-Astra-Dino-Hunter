"""Deinonychus. The rachides, coverts and short down follow the markings
and overlap of the side, dorsal, open-wing and macro reference plates."""
import numpy as np
from dinos.common.feathers import Vanes,normalize,bind,sample_skin
from dinos.common.rigger import SIDES
from .sculpt import D,P,BACK
from .rig import follicle,R,SHOULDER,ELBOW,WRIST
from scipy.spatial.transform import Rotation


def rest(yaw,pitch=0.):
    return Rotation.from_euler("ZY",[yaw,-pitch],degrees=True).as_matrix()


# Anchor positions in the tightly folded neutral pose. The sculpt is
# deliberately spread for skinning. Position the tips in the neutral pose
# first, then carry them back into the open bind pose for export.
QA,QB,QD = rest(18.),rest(-23.,5.),rest(16.)
B0 = np.asarray(SHOULDER)+QA@(np.array(ELBOW)-SHOULDER)
C0 = B0+QB@(np.asarray(WRIST)-ELBOW)


def to_folded(p,proximal):
    return np.where(proximal[:,None],B0+(p-ELBOW)@QB.T,C0+(p-WRIST)@QD.T)

# x0 x1 top bottom in the original transparent deinonychus_vanes.png.
# No resampling or opaque sheets. The row at y=855 sits in the skin.
BOXES = [(11,193,513,849),(205,378,481,858),(387,492,301,855),
         (505,680,405,854),(689,902,261,860),(913,1092,226,857),
         (1103,1309,10,867),(1314,1530,39,864),
         (20,204,455,850),(216,357,367,861),(371,577,69,856),
         (503,680,350,848),(688,895,251,850),(905,1090,182,845),
         (1108,1329,16,864),(1301,1524,65,861)]


def fan_bind(sk,side,t):
    """Continuous bend across the ten shaft guides. Keep all vertices on a
    given feather together so the vane does not shear when the wrist turns.
    """
    guides = np.array([sk.idx[f"vane_{u:02d}"+side] for u in range(1,11)])
    x = np.clip(t*len(guides)-.5,0.,len(guides)-1.)
    lo = np.minimum(x.astype(int),len(guides)-2)
    i = np.zeros((len(t),8),np.uint16)
    w = np.zeros_like(i,dtype=np.float32)
    i[:,0],i[:,1] = guides[lo],guides[lo+1]
    w[:,0],w[:,1] = 1.-(x-lo),x-lo
    return i,w


def wing(out,sk,rng,lod):
    # Twenty-six remiges, then the greater, median and lesser coverts.
    # The tips, not the ulna, determine the external silhouette.
    for sign,side in SIDES:
        reflect = np.array([1.,sign,1.])
        for row,(number,length,width,offset) in enumerate((
                (26,1.,.092,.0),(29,.738,.084,.013),(34,.533,.072,.022),
                (38,.355,.060,.027),(41,.213,.049,.032))):
            if (lod==1 and row==3) or (lod==2 and row in (1,3,4)):
                continue
            t = (np.arange(number)+rng.uniform(.24,.76,number))/number
            root = np.array([follicle(x) for x in t])
            # Each smaller row lies over the preceding one.
            root[:,1] += .004+.48*offset
            root[:,2] += offset*.83
            px = np.interp(t,[0.,.17,.40,.52,.65,.82,1.],[723,744,708,679,698,755,792])
            py = np.interp(t,[0.,.17,.40,.52,.65,.82,1.],[410,469,529,559,573,581,578])
            y = np.interp(t,[0.,.2,.46,.54,.73,.92,1.],[.156,.146,.159,.217,.207,.19,.155])
            target = np.stack(P(px,py,y),1)
            q = to_folded(root,t<.5)
            end = root+(target-q)*(length*rng.uniform(.964,1.034,(number,1)))
            end[:,1] += offset+.012
            end[:,2] += rng.uniform(-.004,.004,number)
            normal = np.stack([.12-.13*t,np.ones_like(t),.4-.74*t],1)
            if row==0:
                kinds = np.where(t>.46,14,15)
                kinds[rng.random(number)<.21] = 6
            elif row==1:
                kinds = rng.choice([12,13,15],number,p=[.51,.19,.3])
            else:
                kinds = rng.choice([9,12,13],number,p=[.35,.17,.48])
            pigment = rng.uniform(.72,1.07,number)
            shade = [1.04,.89,.84,.83,.88][row]
            out.add(root*reflect,end*reflect,normal*reflect,width*rng.uniform(.87,1.09,number),
                    kinds,pigment*shade,.017+offset*.24+(.009+.009*row)*np.sin(np.pi*t),
                    fan_bind(sk,side,t),
                    steps=max(3,10-2*lod-row),across=2 if lod<2 else 1,reverse=sign<0)


def rectrices(out,sk,rng,lod):
    # Paired narrow bands sweep aft and cover both flanks of the tail.
    rows = np.array(BACK)
    vertebrae = np.array(R.tail)
    for sign,side in SIDES:
        for j in range((3,2,1)[lod]):
            n = (42,36,32)[lod]
            x = np.linspace(715+8*j,1527+5*j,n)+rng.uniform(-9,9,n)
            top,bottom,width,mid = (np.interp(x,rows[:,0],rows[:,k]) for k in (1,2,3,4))
            fall = np.interp(x,[715,960,1260,1470,1530],[.76,1.,.94,.76,.53])
            sag = [.66,.4,.18][j]
            y = width*np.sqrt(1.-(sag*2-1.)**2)
            v = np.stack(P(x,top+(bottom-top)*sag,sign*(y-.007)),1)
            tipx = np.minimum(x+np.interp(x,[720,1430,1540],[46.,75.,103.]),1643)
            tz = np.interp(tipx,rows[:,0],rows[:,2 if j==0 else 1])
            target = tz + [17.,34.,-4.][j]*fall
            target += np.interp(tipx,[1470,1580,1643],[0.,0.,9.])
            target += rng.uniform(-7,7,n)
            ty = np.interp(tipx,rows[:,0],rows[:,3])
            ty += [-.004,.012,.002][j]*fall
            end = np.stack(P(tipx,target,sign*ty),1)
            guide = [0,sign,[0.,.15,.84][j]]
            seg = np.searchsorted(-vertebrae[:,0],-v[:,0])-1
            names = [R.caudal[i] for i in np.clip(seg,0,len(R.caudal)-1)]
            kind = rng.choice([8,13,14,15],n,p=[.055,.34,.355,.25] if j==0 else [.01,.24,.4,.35])
            out.add(v,end,guide,(.041+.014*fall)*rng.uniform(.74,1.24,n),kind,rng.uniform(.85,1.19,n),
                    .006*fall,bind(sk,names),steps=(5,4,3)[lod],across=2 if not lod else 1,reverse=sign<0)
    # End fan follows the last mobile vertebra. Do not bind it to the pelvis.
    n = 9 if lod<2 else 5
    k = np.linspace(-1.,1.,n)
    base = np.stack(P(1545-36*abs(k),326+k*k,np.zeros(n)),1)
    tip = np.stack(P(1645-23*k*k,341+6*k*k,.042*k),1)
    normal = np.stack([0.*k,k*1.35,np.ones_like(k)],1)
    out.add(base,tip,normal,.038,15,1.02,.005,bind(sk,[R.caudal[-1]]*n),steps=6-lod,reverse=k>0)


def contours(out,skin,rng,lod):
    # The roots are on real surface triangles, including the moving
    # throat and cylindrical limb charts. Do not scatter across mouth,
    # eyelids, nostrils or the scaled metatarsus.
    v,n,uv,slot,ids,w = sample_skin(skin,rng,(11600,3560,1220)[lod])
    x,y = D.pixels(v)
    side = np.sign(v[:,1])
    depth = np.abs(v[:,1])
    dorsal = n[:,2]>.14
    face = x<270
    crown = (x>143)&(x<289)&(y<218)&(n[:,2]>.33)
    cheek = face&(x>210)&(y>210)&(y<292)&(depth>.078)&(n[:,1]*side>.58)
    bib = (x>137)&(x<428)&(y>292+np.maximum(0,x-214)*.986)&(n[:,2]<.22)
    elbow = (x<565)&(depth>.211)&(y>340)&(y<510)
    thigh = (x>461)&(x<704)&(y>493)
    tail = x>745
    legal = ((~face) | crown | bib | cheek) & (y<631) & (x<1540)
    legal &= ~(tail & (n[:,2]<-.48))
    legal &= ~(elbow & (y>442) & (depth>.248))
    legal &= ~((y>506)&(depth<.106)&(side*n[:,1]<0))
    # Preserve the crest and bib at every distance. The strip pattern
    # remains in the skin atlas underneath the distant contours.
    if lod==2:
        legal &= crown | bib | (n[:,2]>.67) | (thigh & (depth>.19))
    count = len(v)
    fine = crown|cheek|bib
    length = np.select([crown,cheek,bib,thigh,tail,elbow],[.082,.071,.061,.061,.085,.118],.073)
    breadth = np.select([crown,cheek,bib,thigh,tail,elbow],[.020,.016,.018,.021,.027,.035],.030)
    height = np.select([crown,cheek,bib,thigh,tail,elbow],[.033,.009,.017,.011,.009,.016],.011)
    ventral = (n[:,2]<-.34) & (x<614) & (~elbow) & (~thigh)
    # Groom the flow from the brow and nape through the throat, then
    # across the spine. On the legs it changes to a short backward slant.
    ang = np.interp(x,[130,182,239,288,342,464,680,820,1540],[.22,.21,-.51,-1.03,-.83,-.4,-.23,-.025,-.03])
    ang = np.where(thigh,-1.05,ang)
    ang = np.where(bib,-.91,ang)
    ang = np.where(crown,.22-.004*(x-148),ang)
    ang = np.where(dorsal & (x>363) & ~thigh,0.,ang)
    jitter = rng.normal(0,.134,(count,3))
    direction = np.stack([-np.cos(ang),.075*side,np.sin(ang)],1) + jitter
    tangent = direction-n*(direction*n).sum(1,keepdims=True)
    legal &= np.linalg.norm(tangent,axis=1)>.295
    tangent = normalize(tangent)
    base = v-n*np.where(fine,.0035,.0058)[:,None]
    length *= rng.uniform(.72,1.22,count)
    height *= rng.uniform(.6,1.31,count)
    breadth *= rng.uniform(.75,1.27,count) * (1.,1.24,1.39)[lod]
    tip = v+tangent*length[:,None]+n*height[:,None]
    # The dark broken edging of the cap is interrupted by a few russet
    # tips. Keep the warm underside light while the flanks are mottled.
    rnd = rng.random(count)
    kinds = rng.choice([9,13,14,15,12,4],count,p=[.29,.21,.23,.16,.07,.04])
    kinds[crown|cheek] = np.where(rnd[crown|cheek]<.062,11,10)
    kinds[elbow] = rng.choice([9,12,13],elbow.sum(),p=[.21,.38,.41])
    kinds[ventral|bib] = np.where(rnd[ventral|bib]<.53,8,0)
    kinds[tail] = np.where(rnd[tail]<.41,13,15)
    shade = rng.uniform(.81,1.26,count)
    legal &= ((rng.random(count)<.56) | crown | (bib & ~ventral))
    legal &= ~(tail & (rng.random(count)>.19))
    # Smooth the leading edge and keep the thin underwing clean.
    legal &= ~(elbow & ((y>406)|(depth>.319)))
    legal &= ~((x<198)&(y>286))
    legal &= ~(thigh & (rng.random(count)>.53))
    shade[tail] *= .83
    shade[kinds==12] *= .83
    shade *= np.select([crown,cheek,bib,ventral,thigh],[.92,.98,.79,.74,.96],.985)
    keep = np.flatnonzero(legal)
    out.add(base[keep],tip[keep],n[keep],breadth[keep],kinds[keep],shade[keep],
            (.055*length)[keep],(ids[keep],w[keep]),steps=(3,2,2)[lod],
            across=(2,1,1)[lod],reverse=(rnd[keep]>.5))


def plumage(j,sk,skin,lod):
    out = Vanes(BOXES,(1536,1024))
    out.bounds = {10:[(65,449,580),(212,396,515),(370,371,490),(631,367,501),(855,375,500)],
                  14:[(12,1204,1332),(83,1183,1305),(350,1106,1287),(690,1108,1290),(870,1119,1301)],
                  15:[(61,1341,1522),(315,1299,1520),(840,1297,1525)]}
    wing(out,sk,np.random.default_rng(5504),lod)
    mantle(out,sk,np.random.default_rng(534),lod)
    rectrices(out,sk,np.random.default_rng(822),lod)
    contours(out,skin,np.random.default_rng(153),lod)
    print(f"  LOD{lod}: {out.count} individually rooted feathers")
    return out.parts


def mantle(out,sk,rng,lod):
    # Scapular tract. Long dark slanting feathers over the point of the
    # elbow grade into a scattered row of pale tips above the primaries.
    for sign,side in SIDES:
        reflect = np.array([1.,sign,1.])
        for row in range((5,4,2)[lod]):
            n = (21,15,12)[lod]
            k = (np.arange(n)+rng.uniform(0.,.86,n))/n
            u = row/4.
            px = 410+k*94
            py = 369+23*k
            base = np.stack(P(px,py,.169+.188*k+.04*np.sin(np.pi*k)),1)
            if row>=3:
                base = np.stack(P(402+102*k,447-54*k,.46-.103*k+.012*np.sin(np.pi*k)),1)
            y = np.interp(k,[0,.25,.5,.75,1],[.273,.307,.318,.302,.227])+.009*u
            x = px + (71.+164*k)*(.91+.14*u) + rng.uniform(-12,10,n)
            z = 397 - 59*np.sin(np.pi*.96*k) + 32*k + 114*u + rng.uniform(-9,9,n)
            tip = np.stack(P(x,z,y),1)
            normal = np.stack([.11-.08*k,np.ones(n),1.1-.355*k-1.42*u+0*k],1)
            bone = "humerus" if row<3 else "forearm"
            if row<3:
                tip = SHOULDER + (tip-SHOULDER)@QA
                normal = normal@QA
            else:
                tip = ELBOW + (tip-B0)@QB
                normal = normal@QB
            kinds = rng.choice([9,12,13,14,15],n,p=[.26,.055,.225,.31,.15] if row<2 else [.13,.25,.3,.1,.22])
            pigment = rng.uniform(.72,1.13,n)
            pigment[kinds==12] *= .79
            out.add(base*reflect,tip*reflect,normal*reflect,rng.uniform(.046,.070,n),
                    kinds,pigment,.053-.006*u,bind(sk,[bone+side]*n),
                    steps=(5,4,3)[lod],across=2 if not lod else 1,reverse=sign<0)
