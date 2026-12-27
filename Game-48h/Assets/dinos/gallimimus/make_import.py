"""Sand and umber down over the hide of the sheets, blue-grey face, amber eye."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from dinos.common.manifest import manifest
from dinos.gallimimus.coat import coat

# grey-brown (the darker animal of gallimimus_winter), warm rust, pale straw
hues = [[.86,.90,.98,.72],[1.10,.94,.80,.92],[1.03,1.04,1.02,1.16]]

# four bodies carry the long neck: a dead one lies in a soft bow and does not fold up
neck = {f"neck_{k:02d}":dict(twist=11.,swing1=17.,swing2=19.) for k in (1,3,5,7)}
neck["head"] = dict(twist=14.,swing1=20.,swing2=22.)
neck["jaw"] = dict(bend_min=-1.,bend_max=12.)

manifest("Gallimimus",{
    "":([.400,.112,.013,.62],[.185,.038,.005,1.],[.035,.022,.016,1.],[.338,.30,1.,1.35]),
    "_Juvenile":([.430,.130,.016,.62],[.200,.046,.006,1.],[.035,.022,.016,1.],[.338,.30,1.,1.35]),
},colors=hues,detail=(42,70,.30),base=(.90,.905,.93,0.),inertia=True,shape=neck,feathered=coat,nanite={"ShapePreservation":"PreserveArea"})
