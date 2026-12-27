"""Set the pigment accents, aged hide and amber eyes seen on the sheets."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from dinos.common.manifest import manifest

# This vertebra sits deep under the adductors. All outer vertices near it
# are driven by the head and the preceding neck joint. Do not fit this
# collider from the handful of remaining skin influences on LOD2.
def throat(tag):
    p = {n:dict(twist=7.,swing1=13.,swing2=15.) for n in
         ("neck_01","neck_03","neck_04","neck_06")}
    if tag == "_OldBull":
        p["neck_06"].update(a=[364, 0, 348], b=[386, 0, 339], r=53.)
    else:
        p["neck_06"].update(a=[358, 0, 339], b=[379, 0, 331], r=50.)
    p["head"] = dict(twist=12.,swing1=19.,swing2=23.)
    p["jaw"] = dict(bend_min=-2.,bend_max=13.)
    return p


manifest("TRex",{
    "":([.488,.202,.022,.09],[.196,.072,.012,1.],[.151,.084,.047,1.],[.363,.143,1.01,.935]),
    "_OldBull":([.422,.158,.017,.09],[.144,.049,.008,1.],[.136,.069,.042,1.],[.367,.139,1.01,.978])
},colors=[[.723,.648,.54,.91],[1.128,.924,.734,1.08],[.736,.761,.683,.81]],detail=(40,79,.472),shape=throat,inertia=True)
