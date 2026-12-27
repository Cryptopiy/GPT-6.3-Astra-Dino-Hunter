"""Inspect the actual LOD .dmesh and rig transforms recorded by DinoBodyTest.

python Assets/dinokit/check_pose_surface.py deinonychus Deinonychus07 threat:114 --views 0 30 55 90
"""
import argparse
import importlib
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"Assets"))
from dinokit import check_pose, look, rig, species_name


def audit(sp,folder,tests,out,views,pitch=2.,lod=0,age="",width=832,remap=None):
    R = importlib.import_module("dinos."+sp+".rig")
    sk = rig.Skeleton(R.BONES)
    dump = ROOT/"_scratch/motion"/folder
    dest = ROOT/"_scratch/animals"/out
    assert dump.resolve().is_relative_to((ROOT/"_scratch/motion").resolve())
    assert dest.resolve().is_relative_to((ROOT/"_scratch/animals").resolve())
    dest.mkdir(parents=True,exist_ok=True)
    a = look.Animal(ROOT/"Assets/build/dinos"/sp,species_name(sp),tag=age,lod=lod)
    for item in tests:
        action,ids = item.split(":")
        data = check_pose.read(dump,action,sk.names)
        for k in map(int,ids.split(",")):
            G = check_pose.transform(data[k])
            if remap is not None:
                G = remap(G,sk)
            a.pose(G)
            assert np.isfinite(a.v).all()
            print(action,k,"span cm",np.round(np.ptp(a.v,0)*100.,2),
                  "floor cm",np.round(a.v[:,2].min()*100.,2),flush=True)
            for view in views:
                frame,_ = a.shot((float(view),pitch),width,int(width*.625),ss=1.15)
                look.save(dest/(action+str(k)+"_"+str(view)+".jpg"),frame)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("sp")
    cli.add_argument("folder")
    cli.add_argument("tests",nargs="+")
    cli.add_argument("--out")
    cli.add_argument("--views",nargs="+",default=["0","40","90"])
    cli.add_argument("--pitch",type=float,default=2.)
    cli.add_argument("--lod",type=int,choices=[0,1,2],default=0)
    cli.add_argument("--age",default="")
    cli.add_argument("--width",type=int,default=832)
    args = cli.parse_args()
    args.out = args.out or args.folder+"_LOD"+str(args.lod)
    audit(**vars(args))
