"""Inspect the texture around the cut eyelids, along the anatomical optical axis.
One centimetre spans 24 pixels in each image. The eye opening stays charcoal.
"""
import numpy as np
import cv2,json,sys,importlib
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).parent/'species'))

def side(sp,g,col,sign):
    centre=np.array(sp.EYE)*[1,sign,1]
    normal=np.array(sp.EYE_AXIS)*[1,sign,1]
    up=np.array([0.,0.,1.]);up-=normal*up.dot(normal);up/=np.linalg.norm(up)
    forward=np.cross(normal,up)*sign
    S=480
    points=g["P"]-centre
    Q=points@np.stack((-forward*2400,-up*2400,normal),axis=1)
    Q[:,:2]+=S/2
    T=g["T"];u=g["cuv"]
    subset=(np.linalg.norm(points,axis=1)<.215)&(Q[:,2]>0.)
    mask=np.flatnonzero(subset[T].all(1)&(g["slot"]==2))
    buf=np.full((S,S),-1.)
    uv=np.zeros((S,S,2),np.float32)
    for i in mask:
        X=Q[T[i]]
        a,b=np.floor(X[:,:2].min(0)).astype(int).clip(0,S-1)
        c,d=np.ceil(X[:,:2].max(0)).astype(int).clip(0,S-1)
        rows,cols=np.mgrid[b:d+1,a:c+1]
        A=np.c_[X[:,:2],np.ones(3)]
        if abs(np.linalg.det(A))<1e-8:continue
        L=np.stack((cols,rows,np.ones_like(cols)),axis=2)@np.linalg.inv(A)
        Z=L@X[:,2]
        ok=(L.min(2)>=-1.e-6)&(Z>buf[rows,cols])
        buf[rows[ok],cols[ok]]=Z[ok]
        uv[rows[ok],cols[ok]]=L[ok]@u[i]
    tile=cv2.remap(col,(uv[...,0]*col.shape[1]-.5).astype('f'),((1-uv[...,1])*col.shape[0]-.5).astype('f'),cv2.INTER_LINEAR)
    tile[buf<0]=26
    for i in range(-9,10):
        for j in (0,1):
            x=S//2+24*i
            y=(S-1)*j
            cv2.line(tile,(x,y),(x,y+(-1 if j else 1)*(15 if i==0 else 6)),(0,200,255))
            cv2.line(tile,(y,x),(y+(-1 if j else 1)*(15 if i==0 else 6),x),(0,200,255))
    return tile

def main(sp,tag):
    a=importlib.import_module(sp)
    f=root/"Work"/"dinos"/sp
    g=np.load(f/'game.npz')
    out=root/'Source_Assets'/'dinos'/sp
    col=cv2.imread(str(out/f'T_{a.NAME}_Head_C.png'))
    img=np.hstack([side(a,g,col,sign) for sign in (-1,1)])
    cv2.imwrite(str(root/'Work'/'handoff'/(tag+'.png')),img)
if __name__=="__main__":main(sys.argv[1],sys.argv[2])
