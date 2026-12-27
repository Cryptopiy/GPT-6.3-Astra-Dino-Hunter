"""Camera of Style/08 (or 09, 01) from named points: pixel + prior 3D position with its uncertainty. Bundle solve."""
import numpy as np, sys, json
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as Rot
W,H=1672,941
def proj(c,P):
    f,rv,C=c[0],c[1:4],c[4:7]; M=Rot.from_rotvec(rv).as_matrix()  # world->cam, cam: x right, y down, z fwd
    q=(np.asarray(P)-C)@M.T; return np.stack([W/2+f*q[:,0]/q[:,2],H/2+f*q[:,1]/q[:,2]],1)
def look(C,T,up=(0,0,1)):
    C=np.array(C,float);z=np.array(T)-C;z/=np.linalg.norm(z);x=np.cross(z,up);x/=np.linalg.norm(x);y=np.cross(z,x);return Rot.from_matrix(np.stack([x,y,z])).as_rotvec()
def solve(pts,C0,T0,f0,sp=2.5,fprior=None,up=(0,0,1)):
    names=list(pts);px=np.array([pts[n][0] for n in names],float);P0=np.array([pts[n][1] for n in names],float);S=np.array([np.broadcast_to(pts[n][2],3) for n in names],float)
    x0=np.r_[f0/1000,look(C0,T0,up),np.array(C0)/1000.,np.zeros(P0.size)]
    def un(x): return np.r_[x[0]*1000,x[1:4],x[4:7]*1000],P0+x[7:].reshape(-1,3)*S
    def res(x):
        c,P=un(x);r=[((proj(c,P)-px)/sp).ravel(),x[7:]]
        if fprior:r.append([np.log(c[0]/fprior[0])/fprior[1]])
        return np.concatenate(r)
    r=least_squares(res,x0,method='trf',max_nfev=600,loss='soft_l1');c,P=un(r.x)
    return names,c,P,proj(c,P)-px,r.cost
if __name__=='__main__':
    # x fwd, y left, z up ; the rifle lies tilted, its own frame is the world here, so the camera may roll
    e=(2,2,2)
    pts={'muzzle':((1570.5,165.5),(751,0,0),(1,.5,.5)),
     'pad_heel':((78,640),(-350,0,-28),(2,8,12)),'pad_toe':((168,889),(-345,0,-155),(6,8,15)),
     'oc_c':((637,349),(-58,0,43.5),(15,1,6)),'oc_top':((640,288),(-56,0,65),(15,1,7)),
     'ob_front':((1108,240),(264,-22,43.5),(20,2,6)),'turret':((859,221),(115,0,73),(15,2,7)),
     'knob':((772.5,474),(-9,-39,-39),(8,8,8)),'guard_bot':((768,597),(12,0,-85),(10,3,10)),
     'cap_front':((612,682),(-60,0,-112),(20,6,15)),'cap_rear':((508,683),(-112,0,-112),(20,6,15)),
     'fore_tip':((1325,276),(420,-12,-16),(25,6,6)),'brl_start':((1041,322),(205,-12,9),(10,3,3)),
     'shroud_end':((628,461),(-85,-4,-11),(8,5,4)),'comb_nose':((498,509),(-150,-3,-20),(20,5,10))}
    best=None
    for C in ((-250,-900,500),(-100,-700,600),(-350,-700,350)):
        r=solve(pts,C,(150,0,-20),1700,fprior=(1600,.35))
        if best is None or r[-1]<best[-1]:best=r
    n,c,P,d,cost=best
    print('cost',cost,'f',c[0],'rv',c[1:4],'C',c[4:7])
    for a,p,q in zip(n,P,d):print(f'{a:12s}',np.round(p,1),np.round(q,1))
