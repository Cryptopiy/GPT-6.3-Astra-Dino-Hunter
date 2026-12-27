"""Neutral, feeding and bite poses for review. Renders the game skinning weights."""
import numpy as np
from pathlib import Path
import sys,json,importlib
from PIL import Image
HERE=Path(__file__).absolute().parent
sys.path[:0]=[str(HERE),str(HERE/"species"),str(HERE.parents[1]/"Tools")]
import skin,dentition,look
def trial(name):
    sp=importlib.import_module(name)
    w=Path("Work/dinos")/name
    g=np.load(w/"parts.npz")
    rig=json.load(open(Path("Source_Assets/dinos")/name/"rig.json"))
    P,T,W=g["P"],g["T"],g["W"]
    col=np.tile([.209,.151,.117],(len(P),1))
    col[g["kind"]==1]=[.138,.061,.047]
    col[g["kind"]>=6]=[.02,.01,.006]
    a=dentition.attach(sp,g,rig)
    T=np.concatenate([T,a["T"]+len(P)]);P=np.concatenate([P,a["P"]]);W=np.concatenate([W,a["W"]])
    col=np.concatenate([col,np.tile([.67,.51,.28],(len(a["P"]),1))])
    xx=sp.S(sp.MOUTH_LINE[0][0]);length=(sp.S(sp.MOUTH_LINE[-1][0])-xx)
    z=sp.REF.Z(sp.MOUTH_LINE[len(sp.MOUTH_LINE)//2][1])
    images=[]
    for angle,v in [(0,(86,1)),(5,(38,-8)),(24,(89,-8)),(31,(38,-9)),(34,(4,-13)),(35,(132,-1))]:
        Q,_,_=skin.pose(P,W,rig,{"jaw":[("y",angle)]})
        r,u,d=look.axes(v)
        center=np.array([xx+.467*length,0,z+.086*length-length*.435*np.sin(np.deg2rad(angle))])
        img=look.clay(Q,T,v,600,490,col=col,centre=(r@center,u@center),ppm=600/(1.59*length))
        images.append(img)
    im=np.concatenate([np.concatenate(images[i:i+2],axis=1) for i in range(0,len(images),2)],axis=0)
    Image.fromarray(im).save(w/"jaw_test.png")
if __name__=="__main__":trial(sys.argv[1])
