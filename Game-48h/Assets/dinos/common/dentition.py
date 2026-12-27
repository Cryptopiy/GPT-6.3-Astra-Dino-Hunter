"""Tapered, recurved teeth in the oral material. The ivory fades into warm
dentine towards the neck. Each row moves with its own side of the bite.
"""
import numpy as np


def enamel(normal, albedo, properties):
    n = len(normal)
    y,x = np.mgrid[0:int(.122*n),0:n]
    # The gum is at V=.026. Short longitudinal striae fade into a polished tip.
    h = np.clip(((len(y)-y)/n-.026)/.071,0,1)
    w = x/n*2*np.pi
    streak = (np.sin(w*53+h*4)+.48*np.cos(w*161-h)+.36*np.sin(w*307+h*12))*(1-h**3)
    v = np.clip((h+.08)*1.51,0,1)
    c = np.array([105.,141.,165.])+v[...,None]*np.array([60.,60.,65.])
    albedo[-len(y):] = c+streak[...,None]*3.9
    normal[-len(y):] = np.stack([255+0*h,128+h*2,128+streak*6],2).astype('u1')
    properties[-len(y):] = np.stack([81+21*(1-v),155+95*v,0*v,0*v,126+streak*7,248+0*v,0*v],2)


def crowns(row,upper,scale=1.):
    """row is a list of (origin on the lip line, half width, crown, root,
    sweep, inward tilt), expressed in metres on the left side."""
    rings = 10 if scale>.7 else 5
    sides = 17 if scale>.7 else 9
    v,t,uv = [],[],[]
    for i,(p,w,height,root,sweep,inward) in enumerate(row):
        start = len(v)
        up = 1 if upper else -1
        for j,h in enumerate(np.linspace(0.,1.,rings)):
            x,y,z = p
            x -= sweep*(h*h-.25)
            y -= h*inward
            z += up*(root-h*(height+root))
            # A broad round base, asymmetric transverse section, narrower tip.
            a = (1-h**2.21)**.72*.94+.06
            for k,phi in enumerate(np.arange(sides)*2*np.pi/sides):
                v.append([x+w*a*np.cos(phi),y+w*.79*a*np.sin(phi),z])
                uv.append([(.48+.42*np.cos(phi)+i*.079)%1,.026+.07*h])
                if j==0: continue
                m = start + sides*(j-1)+k
                q = start + sides*(j-1)+(k+1)%sides
                t.extend([[m,m+sides,q],[m+sides,q+sides,q]])
        for k in range(1,sides-1):
            m = start + sides*(rings-1)
            t.extend([[start,start+k,start+k+1],[m,m+k+1,m+k]])
    V,T,U = np.array(v,'f'),np.array(t,'i'),np.array(uv,'f')
    for s in (1,-1):
        faces = T.copy() if (s==1)==upper else T[:,::-1].copy()
        yield V*np.array([1,s,1],'f'),faces,("head" if upper else "jaw"),U
