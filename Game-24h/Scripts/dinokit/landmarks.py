"""Read the scanned profiles relative to the native pixel grid of an Astra plate."""
from pathlib import Path
import numpy as np
from PIL import Image
import sys
def groups(sp,n,cols,axis='x',minrun=3):
    p=Path('References/dinos')/sp/(n+'.png')
    a=np.asarray(Image.open(p).convert("RGB"),np.float32)
    border=np.concatenate((a[:8],a[-8:]))
    m=np.linalg.norm(a-np.median(border,axis=(0,1)),axis=2)>14
    if axis=='x':m=m.T
    result={}
    for col in cols:
        line=np.convolve(m[col].astype(float),np.ones(5)/5,mode="same")>.45
        lim=np.flatnonzero(np.diff(np.r_[False,line,False].astype(int)))
        result[col]=[(int(a),int(b-1)) for a,b in lim.reshape(-1,2) if b-a>=minrun]
    return result
def table(sp,side,x,y):
    sideX=groups(sp,side,x)
    topY=groups(sp,'top',x)
    print("column   sideY | topY")
    for px in x:print(px,sideX[px],topY[px])
    print("row   sideX")
    for py,q in groups(sp,side,y,'y').items():print(py,q)
if __name__=="__main__":
    table(sys.argv[1],"side_nearlegs",range(35,1647,20),range(360,820,20))

