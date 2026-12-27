"""Compile reusable hand clips from rig constraints. Run from Game-24h.
Local bone rotations are calculated from the same world bind poses as the mesh importer.
The keys refer to parts of the rifle, never to positions in the picture.
"""
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation as Rot
from dataclasses import dataclass
import sys,json
sys.path[:0]=['Scripts/hands','Tools']
import rig, pose_out as po

RAW=json.load(open('Work/hands/poses_raw.json'))
FITPATH=Path('Scripts/fp/seat.json')
FITS=json.loads(FITPATH.read_text()) if FITPATH.exists() else {}
KEYS=json.load(open('Scripts/fp/keys.json'))
RIG=json.load(open('Source_Assets/rifle/rifle_rig.json'))
def origin(b): return np.array(RIG['bones'][b]['pos'])*1000
KNOB=origin("knob")
HINGE=origin("shroud")
def X(a):return Rot.from_rotvec([np.radians(a),0,0]).as_matrix()
def Y(a):return Rot.from_rotvec([0,np.radians(a),0]).as_matrix()
def Z(a):return Rot.from_rotvec([0,0,np.radians(a)]).as_matrix()
def mix(a,b,x): return (1-x)*a+x*b
def ease(t):
    x=np.clip(t,0,1)
    return x*x*(3-2*x)
def slerp(a,b,t):
    return a@Rot.from_rotvec(Rot.from_matrix(a.T@b).as_rotvec()*t).as_matrix()
@dataclass
class Pose:
    R:np.ndarray
    P:np.ndarray
    fingers:dict
    E:np.ndarray
    def moved(self,offset=(0,0,0),pivot=(0,0,0),turn=np.eye(3)):
        return Pose(turn@self.R,turn@(self.P-pivot)+pivot+offset,self.fingers.copy(),self.E+np.array(offset)*[.36,.52,.52])
    def open(self,t):
        return Pose(self.R,self.P,{k:mix(v,po.RELAX[k],t) for k,v in self.fingers.items()},self.E)
def blend(a,b,t):
    return Pose(slerp(a.R,b.R,t),mix(a.P,b.P,t),{k:mix(a.fingers[k],b.fingers[k],t) for k in a.fingers},mix(a.E,b.E,t))
def read(n):
    v=RAW[n]
    p=Pose(np.array(v['R']),np.array(v['t']),v['q'].copy(),np.array(po.ELBOW[n],float))
    if n in FITS:
        return refine(p,FITS[n])
    return p
def refine(p,row):
    q=p.moved(np.asarray(row['offset']),p.P,Rot.from_rotvec(np.radians(row['rot'])).as_matrix())
    for k,v in row['angles'].items(): q.fingers[k]+=v
    return q
GRASP={k:Pose(np.array(v['R']),np.array(v['P']),v['q'],np.array([-190.,-300,-110])) for k,v in json.load(open('Scripts/fp/knob.json')).items() if k!='note'}
def knob(angle,travel):
    # Thumb below and behind, bent index above and in front (Scripts/fp/grasp.py). The ball rolls between the two pads as the lever comes up.
    k=HINGE+X(-66*angle)@(KNOB-HINGE)-[108*travel,0,0]
    return blend(GRASP['closed'],GRASP['lifted'],KNOB_TURN(angle)).moved(k)
def KNOB_TURN(a): return ease(a/.8)
def round_pose(name):
    if name=='belt':return np.array([-52,-198,-326]),Z(-11)@Y(-17)
    if name=='offer':return np.array([144,-83,67]),Z(7)@Y(-5)@X(18)
    if name=='port':return np.array([145,-58,54]),Z(3)@Y(2)@X(36)
    if name=='press':return origin("mag_top"),np.eye(3)
    raise ValueError(name)
def anchor(name,opened):
    if name=='knob':return knob(opened,opened)
    if name.startswith('near'):
        # open pinch, drawn back from the ball along the hand: near:40 = 40 mm
        p=knob(opened,opened); f=min(1.,float(name[5:])/8.)
        for k,v in dict(index_1=-22,index_2=-34,index_3=-24,middle_1=-16,middle_2=-22,t_y=-13,t_z=4,t_2=-14,t_3=-9).items(): p.fingers[k]+=v*f
        return p.moved(p.R[:,0]*-float(name[5:]))
    if name=='grip':return read("r_grip_along")
    if name in ('spread','clear'):
        p=read('r_grip_along').moved()
        p.fingers.update(t_z=17,t_y=-22,t_2=2,t_3=13)
        for k in ('middle','ring','pinky'):
            for j in ('1','2','3'):
                key=k+'_'+j
                p.fingers[key]=mix(p.fingers[key],-5 if j=='1' else 2,.48 if name=='spread' else .94)
        return p
    if name=='bridge':return blend(read("r_grip_along"),knob(0,0),.55)
    if name=='bridgeOpen':return blend(read("r_press"),knob(1,1),.5)
    if name=='edge':
        pos,r=loose_for('press',.34)
        return read('r_cartridge').moved(pos,turn=r)
    if name=='press':return read("r_press").moved([42,-28,50])
    pos,r=round_pose(name); return read("r_cartridge").moved(pos,turn=r)
def key_pose(clip,t):
    keys=KEYS[clip]
    i=min(len(keys)-2,max(0,np.searchsorted([k[0] for k in keys],t)-1))
    a,b=keys[i:i+2]; u=(t-a[0])/(b[0]-a[0])
    def one(k):return anchor(k[1],int(clip!='release')).moved(k[2]).open(k[3])
    return blend(one(a),one(b),ease(u)*.72+u*.28)
def raw(clip,t):
    # Rotate the wrist about the held round, not an independent Cartesian wrist arc.
    if (clip=='reach' and t>=.4) or (clip=='caught' and t>=.61) or (clip=='press' and t<=.34):
        a,b=loose_for(clip,t)
        return read('r_cartridge').moved(a,turn=b)
    if clip=='caught' and t>.26:
        # The hand sweeps around the *tip* of the returning cartridge. The
        # fingers settle around the taper as the brass is arrested by the palm.
        a,r=loose_for(clip,t)
        A=read('r_cartridge').moved(a+r@np.array([83.,0.,0.]),turn=r)
        side=1.-ease((t-.41)/.09)
        if t<.50:
            B=A.moved([0,-109*side,42*side]).open(.26*side)
            return blend(key_pose(clip,.26),B,ease((t-.26)/.17))
        return read('r_cartridge').moved(a+r@np.array([83.*(1.-ease((t-.5)/.11)),0.,0.]),turn=r)
    if clip=='support':return read('l_foreend')
    if clip=='grip':return blend(read('r_grip_along'),read('r_grip_trigger'),ease(t))
    if clip=='turn':return knob(t,0)
    if clip=='slide':return knob(1,t)
    if clip in ('release','reach','press','return','caught'):return key_pose(clip,t)
    raise ValueError(clip)

FOLLOWPATH=Path('Scripts/fp/contact_keys.json')
FOLLOW=json.loads(FOLLOWPATH.read_text()) if FOLLOWPATH.is_file() else {}
def sample(clip,t):
    p=raw(clip,t)
    if clip in FOLLOW:
        f=FOLLOW[clip]
        u=t*(len(f)-1)
        ix=min(int(u),len(f)-2)
        def apply(k):
            return refine(p,k) if k else p
        p=blend(apply(f[ix]),apply(f[ix+1]),u-ix)
        return p
    return p

def loose_for(k,t):
    # The loose round remains fixed between the same fingertips until the thumb takes over.
    if k=='reach':
        keys=KEYS[k]
        i=min(len(keys)-2,max(3,np.searchsorted([kk[0] for kk in keys],t)-1))
        a,b=keys[i:i+2]
        def x(anchor):
            pos,r=round_pose(anchor[1])
            return pos+anchor[2],r
        A,Q=x(a); B,U=x(b);u=np.clip((t-a[0])/(b[0]-a[0]),0,1);f=ease(u)*.72+.28*u
        return mix(A,B,f),slerp(Q,U,f)
    if k=='caught':
        f=ease(t/.61)
        a,b=round_pose('offer')
        if t<=.61:
            p=origin('chamber')-[108,0,0]
            m=np.array([145,-32,53])
            return mix(p,m,ease(t/.3)) if t<=.30 else mix(m,a+[-40,-31,17],ease((t-.3)/.31)),slerp(np.eye(3),b,ease((t-.3)/.31))
        u=(t-.61)/.39
        return a+np.array([-40,-31,17])*(1.-ease(u)*.72-.28*u),b
    if k=='press':
        a,r=round_pose('port')
        if t<=.25:
            b,q=round_pose('offer'); u=t/.25
            return mix(b,a,ease(u)*.72+.28*u),slerp(q,r,ease(u)*.72+.28*u)
        path=[(.25,a,r),(.39,np.array([145,-43,53]),X(40)),(.53,np.array([145,-25,51]),X(43)),(.61,np.array([145,-10,49.5]),X(31)),(.665,np.array([144,-1,45]),X(14)),(.70,*round_pose('press'))]
        for (f,b,q),(g,c,s) in zip(path,path[1:]):
            if t<=g:
                u=(t-f)/(g-f)
                return mix(b,c,u),slerp(q,s,u)
        return round_pose('press')
    raise ValueError(k)

def frames(p):
    data={'pose':dict(R=p.R,t=p.P,q=p.fingers)}
    return po.full('pose',data,p.E)
def to_ue(r,h=None,is_left=False):
    # Right hand coordinates are mirrored once for the left hand and once to UE.
    s=np.array([1,1 if is_left else -1,1])
    q=Rot.from_matrix(s[:,None]*r*s).as_quat()
    return np.r_[h*s*.1,q] if h is not None else q
def local(pose,left):
    R,H=frames(pose)
    out=[]
    for i,par in enumerate(rig.PARENT):
        if par<0: out.extend(to_ue(R[i],H[i],left))
        else: out.extend(to_ue(R[par].T@R[i],None,left))
    for k in CORR: out.append(po.weight(k,pose.fingers))
    return np.round(out,6).tolist()
CORR=['fix_'+f for f in ('index','middle','ring','pinky','thumb')]
CLIPS=dict(support=1,grip=10,release=18,turn=14,slide=5,reach=60,caught=60,press=60,**{'return':18})
def main():
    out=dict(format=2,bones=rig.NAMES,morphs=CORR,clips={},loose={},events=KEYS['events'])
    for k in ('caught','reach','press'):
        out['loose'][k]=[np.round(to_ue(R,P),6).tolist() for P,R in (loose_for(k,t) for t in np.linspace(0,1,101))]
    for k,n in CLIPS.items():
        out['clips'][k]=[local(sample(k,t),k=='support') for t in np.linspace(0,1,n+1)]
    f=Path("Content/Data/fp/performance.json"); f.parent.mkdir(exist_ok=True,parents=True)
    f.write_text(json.dumps(out,separators=(',',':'),allow_nan=False))
    print(f,len(rig.NAMES),rig.NAMES[:4],sum(n+1 for n in CLIPS.values()),f.stat().st_size)
if __name__=='__main__':main()
