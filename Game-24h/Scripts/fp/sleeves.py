"""Bounds and wrist-preservation test for the first-person arm placement. UE centimetres."""
import numpy as np,json
from scipy.spatial.transform import Rotation
DATA=json.load(open("Content/Data/fp/performance.json"))
MOVES=json.load(open("Content/Data/fp/moves.json"))["poses"]
VIEWS=dict(MOVES,hip=[41.5,22.2,-5.2,0,-11.4,-8.4],aim=[9,0,0,0,0,0])
def mat(v):
    r=Rotation.from_euler("ZYX",[v[4],-v[3],-v[5]],degrees=True).as_matrix()
    return r,v[:3]-r@[-.3,0,8.78]
def pose(v,k="support",index=0):
    a=DATA["clips"][k][index]; r,p=mat(v)
    u=Rotation.from_quat(a[3:7]).as_matrix(); l=Rotation.from_quat(a[7:11]).as_matrix()
    U=r@u; L=U@l
    S=p+r@a[:3]; E=S+29.2*U[:,0]; W=E+26.8*L[:,0]
    return S,E,W,U,L
def print_bounds():
    for name,v in VIEWS.items():
        print(name)
        for k in (["support","grip","release","turn","slide","press","reach"] if name=="work" else ["support","grip"]):
            s,e,w,u,l=pose(v,k,0 if k=="reach" else -1)
            print(k,*[np.round(x).astype(int) for x in [s,(s+e)*.5,e,w]])
if __name__=="__main__":print_bounds()
def unit(a):return a/np.maximum(np.linalg.norm(a),1.e-6)
def solve(S,E,W,U,L,left):
    side=-1 if left else 1
    # Forearm takes its bearing from a point at the hunter's side.
    diff=W-np.array([.31*W[0], -20, min(-56.,-.68*W[0]-20.)] if left else [8,34,-46])
    guide=unit(diff)
    a=.75 if left else .6
    d=unit((1-a)*L[:,0]+a*guide)
    e=W-26.8*d
    target=np.array([-5.,-19. if left else 17.,min(-18.,-1.4*e[0]-2.) if left else min(-30.,-.55*e[0]-6.)])
    u=unit(e-target)
    s=e-29.2*u
    return s,e,W,u,d
def assess(old=False):
    for name,v in VIEWS.items():
        print(name)
        for k in (["support","grip","release","turn","slide","press","reach"] if name=="work" else ["support","grip"]):
            s,e,w,u,l=pose(v,k,0 if k=="reach" else -1)
            S,E,W,U,L=solve(s,e,w,u,l,k=="support")
            end=E+(S-E)*.46
            print(k,*[np.round(x).astype(int) for x in [end,E,w]],
                  "d",int(np.rad2deg(np.arccos(np.clip(l[:,0]@L,-1,1)))),"margin",round(max(abs(end[1])-end[0]*.77,abs(end[2])-end[0]*.44)-8.,1))
def swing(a,b):
    # FQuat::FindBetweenNormals, for directions well clear of the antipodal case.
    q=np.r_[np.cross(a,b),1.+a@b]
    return Rotation.from_quat(q).as_matrix()
def fit(v,Q,H,left):
    sign=np.array([1.,1 if left else -1,1.])
    c,x=mat(v)
    # Convert the mirrored millimetre hand frames into local camera coordinates.
    R=c@(sign[:,None]*Q*sign)
    P=(H*sign*.1)@c.T+x
    S,E,W,U,L=solve(P[0],P[1],P[3],R[0],R[1],left)
    dU=swing(R[0,:,0],U)
    dL=swing(R[1,:,0],L)
    P[0],P[1]=S,E
    P[2]=E+dL@(P[2]-(W-26.8*R[1,:,0]))
    R[0]=dU@R[0]; R[1:3]=dL@R[1:3]
    assert np.linalg.norm(P[1]+R[1,:,0]*26.8-P[3])<1.e-5
    R=sign[:,None]*(c.T@R)*sign; P=((P-x)@c)*sign*10
    assert np.max(abs(P[3:]-H[3:]))<1.e-4 and np.max(abs(R[3:]-Q[3:]))<1.e-4
    return R,P
def check_cloth(filename='cloth',sub=1):
    import verify, contact
    reader=verify.Reader()
    sl=np.load('Work/hands/part_sleeve.npz')
    ids=np.unique(np.round(sl['P'],4),axis=0,return_index=True)[1]
    d=sl['P'][ids]; weights=sl['W'][ids]
    out={}
    work=[k for k in verify.CLIPS if k not in('support','grip')]
    for view,clips in dict(hip=['support','grip'],run=['support','grip'],down=['support'],bolt=['support','release','turn','slide'],load=['support','reach','press','return'],left=['support'],right=['support','release','turn'],aim=['support']).items():
        v=VIEWS[view]
        for k in clips:
            rows=[]
            for t in np.linspace(0,1,1+sub*verify.CLIPS[k]):
                if view=='inspect2' and k=='slide' and t>.3:continue
                l,s,tr,loose=contact.state(k,t)
                reader.r.state(l,s,tr,reader.case(k,t) if loose else None)
                reader.camera=v
                glove=reader.vertices(k,t)
                M,T=reader.last
                X=(weights@M.reshape(len(M),9)).reshape(-1,3,3)
                cloth=np.einsum('vij,vj->vi',X,d)+weights@T
                if k=='support': cloth[:,1]*=-1
                gap=reader.r.gap(np.vstack((glove,cloth)),limit=9)
                I=gap[len(glove):,0].argmin()+len(glove)
                rows.append(dict(t=round(float(t),4),cloth=round(float(gap[I,0]),3),
                                 part=reader.r.name(int(gap[I,4])),glove=round(float(np.min(gap[:len(glove),0])),3)))
            key=view+'_'+k;out[key]=rows
            worst=min(rows,key=lambda a:a["cloth"])
            print(key,'cloth',worst['cloth'],worst['part'],worst['t'],'glove',min(r['glove'] for r in rows),flush=True)
    open('Work/fp/'+filename+'.json','w').write(json.dumps(out,indent=2))
if __name__=="__main__":
    import sys
    if '--check' in sys.argv:check_cloth(sub=2)
