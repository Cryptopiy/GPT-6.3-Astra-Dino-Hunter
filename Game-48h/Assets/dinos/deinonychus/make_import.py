"""Warm russet brow, patterned wing, gold iris and pale bib."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from dinos.common.manifest import manifest

hues = [[.623,.586,.513,1.11],[1.098,.871,.687,1.02],[.959,1.079,1.191,.57]]

manifest("Deinonychus",{
    "":([.651,.208,.016,.094],[.236,.051,.007,1.],[.03,.012,.008,1.],[.40,.142,1.,.95])
},colors=hues,detail=(51,86,.276),inertia=True,feathered=True,shape={
    "neck_06":dict(a=[71.5,0.,112.8],b=[75.9,0.,115.4],r=7.6,twist=10.,swing1=17.,swing2=19.),
    "head":dict(twist=14.,swing1=21.,swing2=25.),
    "jaw":dict(bend_min=-2.,bend_max=21.)})
