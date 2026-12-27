"""Umber hide, buff bone and amber eyes. Three colour variants change the pigment only a little."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from dinos.common.manifest import manifest


def limits(tag):
    # a short thick neck, a stiff tail. The club hangs on the end of the handle
    p = {n:dict(twist=7.,swing1=13.,swing2=11.) for n in ("neck_01","neck_02","neck_03","neck_04")}
    p["head"] = dict(twist=9.,swing1=14.,swing2=16.)
    p["jaw"] = dict(bend_min=-2.,bend_max=14.)
    p["tail_05"] = dict(twist=5.,swing1=7.,swing2=7.)
    p["tail_06"] = dict(twist=2.,swing1=2.,swing2=2.)
    return p


manifest("Ankylosaurus",{
    "":([.232,.092,.020,.45],[.110,.036,.009,1.],[.050,.032,.020,1.],[.335,.095,1.02,.93]),
    "_OldBull":([.205,.083,.022,.42],[.100,.034,.010,1.],[.054,.034,.021,1.],[.335,.095,1.02,.90])
},colors=[[.88,.74,.55,.93],[1.10,.92,.72,1.06],[.72,.76,.70,.88]],detail=(34,64,.42),shape=limits,inertia=True,
# M_DinoSkin turns old animals grey, but the old male is painted from his own dark sheet: give the warmth back
base={"":(.82,.79,.74,0.),"_OldBull":(.90,.775,.61,0.)})
