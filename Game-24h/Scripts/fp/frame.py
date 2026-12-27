"""Convert solved rifle cameras to practical UE first-person poses (cm, Euler)."""
import numpy as np,json
from scipy.spatial.transform import Rotation
from scipy.optimize import least_squares
CAMS=json.load(open("Work/rifle/cams.json"))
pts=[[81,0,4.5],[80.4,0,6.6],[-.3,0,8.78],[-.4,0,10.64],[-.4,0,6.92],[32.4,-2.2,8.78],[16.7,0,11.95],[16.7,-1.85,8.78],[-2,0,3.2],[21.6,-2.4,2.4],[24.4,-2.4,1.35],[51.6,-.6,3.]]
for k,(f,*a) in CAMS.items():
    M=Rotation.from_rotvec(a[:3]).as_matrix()
    U=np.array([[0,0,1],[1,0,0],[0,-1,0]])@M
    yaw,pitch,roll=Rotation.from_matrix(U@np.diag([1,-1,1])).as_euler('ZYX',degrees=True)
    loc=U@([-63,0,42.8]-np.array(a[3:]))*.1
    x=np.r_[loc,-pitch,yaw,-roll]
    def proj(v,f):
        R=Rotation.from_euler('ZYX',[v[4],-v[3],-v[5]],degrees=True).as_matrix()
        p=(np.array(pts)-pts[2])@R.T+v[:3]
        return p[:,1:]*np.array([f,-f])/p[:,:1]
    ref=proj(x,f)
    print(k,'Original',x.round(2),'fov',round(2*np.degrees(np.arctan(836/f)),1))
    for fv in ([60,70,80] if k=='01' else [60]):
        fp=836/np.tan(np.radians(fv)*.5)
        l=least_squares(lambda v:(proj(v,fp)-ref).ravel(),x)
        print(fv,l.x.round(2),np.std(l.fun).round(2))

