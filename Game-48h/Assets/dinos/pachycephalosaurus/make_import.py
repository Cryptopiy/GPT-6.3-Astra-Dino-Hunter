"""Ochre, umber and lichen pattern, narrow tail shafts and amber irises."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from dinos.common.manifest import manifest


def throat(tag):
    p = {n:dict(twist=9.,swing1=19.,swing2=17.) for n in
         ("neck_01","neck_03","neck_04","neck_06")}
    if tag == "_Female":
        p["neck_06"].update(a=[116, 0, 162], b=[122, 0, 168], r=11.2)
    else:
        p["neck_06"].update(a=[118, 0, 166], b=[125, 0, 171], r=12.4)
    p["head"] = dict(twist=11.,swing1=16.,swing2=21.)
    p["jaw"] = dict(bend_min=-2.,bend_max=13.)
    return p


manifest("Pachycephalosaurus",{
    "":([.289,.134,.037,.09],[.102,.045,.016,1.],[.124,.077,.041,1.],[.397,.129,1.01,1.061]),
    "_Female":([.277,.121,.032,.09],[.101,.043,.018,1.],[.114,.069,.029,1.],[.402,.135,1.01,1.063])
},colors=[[.766,.7,.603,.937],[1.138,.941,.72,1.061],[.72,.783,.665,.84]],detail=(40,79,.417),shape=throat,inertia=True)
