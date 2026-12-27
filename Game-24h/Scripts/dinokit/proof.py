"""Check the colour projection on the articulated mesh before baking textures."""
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from scipy.spatial import cKDTree
import sys,json,importlib,argparse
HERE=Path(__file__).absolute().parent
ROOT=HERE.parents[1]
sys.path[:0]=[str(HERE),str(HERE/"species"),str(ROOT/"Tools")]
import look,skin,posetest

def check(name,actions,out,w=600):
    sp=importlib.import_module(name)
    work=ROOT/"Work/dinos"/name
    asset=ROOT/"Source_Assets/dinos"/name
    rig=json.load(open(asset/"rig.json"))
    d=np.load(work/"parts.npz")
    P,F,W=d["P"],d["T"],d["W"]
    art=posetest.poses(rig)
    art.update(getattr(sp,"POSES",{}))
    hi=np.load(work/"high.npz")
    vd=np.load(work/"vert.npz")
    idx=cKDTree(hi["P"]).query(P,workers=3)[1]
    albedo=vd["al"][idx].clip(.002,.992)*1.31
    albedo[d["kind"]==1]=[.117,.049,.044]
    # The eyes themselves use a separate material in game.
    albedo[np.isin(d["kind"],[6,7])]=[.047,.027,.014]
    if getattr(sp,"DENTITION",None):
        import dentition
        a=dentition.attach(sp,d,rig)
        F=np.concatenate([F,a["T"]+len(P)]);P=np.concatenate([P,a["P"]]);W=np.concatenate([W,a["W"]])
        albedo=np.concatenate([albedo,np.tile([.67,.51,.28],(len(a["P"]),1))])
    views=[]
    for action in actions:
        k,v=action.split("/") if "/" in action else (action,"side")
        Q,_,_=skin.pose(P,W,rig,art[k])
        im=Image.fromarray(look.clay(Q,F,v,w,int(.56*w),col=albedo))
        ImageDraw.Draw(im).text((7,6),k,fill=(223,219,208))
        views.append(np.asarray(im))
    if len(views)%2:views.append(np.zeros_like(views[-1]))
    Image.fromarray(np.concatenate([np.concatenate(views[i:i+2],axis=1) for i in range(0,len(views),2)],axis=0)).save(out)
if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("name")
    a.add_argument("out")
    a.add_argument("--actions",default="bind,bind/44_7,step,graze,mouth/60_5,neck_up")
    a.add_argument("--width",type=int,default=600)
    opt=a.parse_args()
    check(opt.name,opt.actions.split(","),opt.out,opt.width)

