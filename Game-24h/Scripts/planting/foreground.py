"""Detailed ecotones at the two clearings on the lake. Coordinates in metres relative
to the fire ring and the foot of the trail. Base survey and other landmarks untouched.
References/camp/morning.png, References/world/lake_fern_bank.png, Style/01.png.
"""
import math
from pathlib import Path
import numpy as np
from types_ import T, NAMES

def compose(source, dtype):
    z = np.load(source / "height.npy", mmap_mode='r')
    rng = np.random.default_rng(9481127)
    out = []
    def height(x,y):
        i,j=(x+1512)/.75,(y+1512)/.75
        u,v=int(i),int(j)
        return float(np.array([1-i+u,i-u]) @ z[u:u+2,v:v+2] @ np.array([1-j+v,j-v]))
    def frame(x0,y0,angle):
        sn,cs=math.sin(math.radians(angle)),math.cos(math.radians(angle))
        def grow(t,x,y,size,yaw=None,sink=None):
            cat=T[t]['cat']
            if sink is None: sink=dict(tree=.12,shrub=.05,rock=.13,log=.025,small=.02).get(cat,.01)
            X,Y=x0+x*cs-y*sn,y0+x*sn+y*cs
            A=math.radians(angle+yaw)*.5 if yaw!=None else math.pi*rng.random()
            out.append((NAMES.index(t),(X,Y,height(X,Y)-size*sink),(0,0,math.sin(A),math.cos(A)),size,rng.uniform(.25,.82)))
        return grow
    camp=frame(-120,-470,200)
    # Large trunks on either side leave a shaft of skylight on the occupied grass.
    for row in [
        ('fir_old_a',4.9,-5.85,.88),('cedar_old_a',1.8,-6.84,.85),
        ('fir_old_b',5.65,4.96,.97),('fir_edge_b',8.4,-5.45,.84),
        ('fir_edge_a',-4.1,-4.58,.78),('cedar_old_b',-2.15,8.85,.84),
        ('fir_old_c',-9.2,7.8,.72),('fir_edge_a',-10.3,-3.7,.69),
        ('cedar_old_a',9.8,7.40,.77),('cedar_young_a',10.7,-8.5,.57),
        ('fir_young_a',5.8,-7.76,.55),('fir_young_c',6.9,7.83,.72),
        ('fir_young_d',-3.5,4.62,.49),('fir_young_a',9.8,6.1,.42),
        ('aspen_b',3.04,5.25,.84),('aspen_c',3.91,5.02,.92),('aspen_a',2.93,6.31,.79),
        ('aspen_d',8.8,-7.1,1.05),('aspen_c',8.76,-6.64,.81),
        ('maple_b',4.7,3.98,.82),('maple_a',6.61,-4.15,.84),
        ('maple_b',-1.6,-4.95,.52),('maple_c',-3.1,4.2,.73),
        ('stump_b',4.6,-5.2,.47),('fir_sapling_a',6.2,3.19,.82),
        ('aspen_sapling_a',5.12,-4.71,.90),('fir_sapling_b',-.45,5.4,.95),
        ('boulder_a',-2.67,-1.3,.96),('boulder_f',-3.61,-.77,.67),('boulder_d',-3.2,-1.68,.64),
        ('boulder_b',-2.61,2.4,.76),('boulder_e',-2.14,3.1,.55),('boulder_d',-2.86,2.86,.51),
        ('boulder_c',3.75,4.29,1.12),('boulder_a',4.7,3.4,.62),
        ('boulder_c',5.6,-3.05,.73),('boulder_b',5.1,-3.82,.94),
        ('log_rotten_b',6.75,4.28,.73,-48),('log_mossy_c',10.0,-5.12,.66,33),
        ('branch_c',-3.83,-.31,.58,120),('branch_a',-1.7,3.76,.51,-35),
        ('branch_d',5.5,-1.74,.61,20),('driftwood_c',14.7,-2.35,.49,-41),
        ('boulder_b',14.3,1.5,.77),('boulder_c',15.11,2.54,.56),
        ('boulder_a',18.4,-4.1,1.13),('willow_c',14.3,4.1,1.06),
        ('willow_a',13.5,-6.62,.83),('willow_c',11.1,-4.3,.82)
    ]:camp(*row)
    lake=frame(-165,-260,199)
    for row in [
        ('boulder_d',5.22,-1.8,.92),('boulder_c',5.64,-1.15,.73),
        ('boulder_b',6.59,.48,.56),('boulder_f',5.3,-.03,.29),
        ('boulder_e',3.75,-1.23,.87),('boulder_e',8.41,2.7,.57),
        ('boulder_a',11.9,1.9,.86),('boulder_c',11.53,1.2,.46),
        ('boulder_b',15.42,-.57,.82),('boulder_f',16.71,-.92,.49),
        ('boulder_c',17.12,-1.13,.37),('boulder_a',20.18,1.5,.74),
        ('boulder_e',22.4,1.26,.57),('boulder_b',29.6,-5.23,.62),
        ('fir_sapling_b',8.04,-3.32,.93),('aspen_sapling_a',8.98,3.68,.85),
        ('branch_c',4.25,-.53,.61,125),('branch_b',3.3,-.39,.48,-73),
        ('branch_f',6.75,-.4,.65,25),('branch_a',7.9,1.86,.74,63),
        ('driftwood_d',12.23,2.05,.42,26),('driftwood_a',15.62,5.8,.76,95)
    ]: lake(*row)
    for f,u,v,number,radius in [(camp,-2.5,-1.38,29,1.7),(camp,4.7,4.3,18,1.27),
                              (camp,7.4,-3.4,20,2.2),(lake,5,-.4,40,2.1),(lake,10,1.5,35,3.0),
                              (lake,14,-.3,48,3.0),(camp,15.2,2.4,28,2.1)]:
        for i in range(number):
            dx,dy=rng.uniform(-radius,radius,2)
            f('stone_'+rng.choice(list('abcdef')),u+dx,v+dy,rng.uniform(.16,.66),sink=.031)
    # Stream across the old cedars. Left bank is steep. Set the log's
    # buried ends from the landscape, leaving the animal's path open.
    # Style/06.png, References/world/forest_stream.png, vegetation/log_mossy.png
    creek=frame(4.12,-939.79,31)
    creek("log_mossy_c",-2.84,-1.47,.554,2.1,sink=.225)
    from scipy.spatial.transform import Rotation
    tid,p,q,scale,tint=out[-1]
    slope=(height(p[0]+3.6,p[1]+2.35)-p[2]-.10)/4.3
    rot=Rotation.from_quat(q)*Rotation.from_euler('y',-math.atan(slope))
    out[-1]=tid,p,rot.as_quat(),scale,tint
    for row in [
        ("boulder_e",-2.3,-1.6,.64),("boulder_c",-2.46,.63,.54),("boulder_d",-1.92,.17,.44),
        ("boulder_a",-2.73,1.83,.56),("boulder_f",-2.51,2.02,.37),
        ("boulder_b",2.86,-1.52,.62),("boulder_a",3.41,-1.27,.53),
        ("boulder_b",.74,-2.61,.39),("boulder_d",-.08,-2.4,.51),
        ("boulder_a",1.77,1.29,.29),("boulder_b",1.83,1.42,.25),
        ("maple_b",2.28,-3.18,.54),("maple_c",-3.82,-2.48,.88),
        ("branch_f",-2.02,1.49,.53,61),("branch_a",1.57,-1.05,.42,56),
        ("branch_b",1.6,1.08,.38,26),("branch_c",.55,-4.32,.56,22)
    ]:creek(*row)
    for u,v,radius,n in [(-2.01,.31,.9,28),(-1.73,1.24,.62,14),(-.32,1.21,.66,16),
                          (.6,.41,.38,7),(.44,-2.32,1.3,25),(-1.14,-3.03,1.4,28)]:
        for i in range(n):
            x,y=rng.uniform(-radius,radius,2)
            if (x+u)**2+(y+v)**2<.24: continue
            creek('stone_'+rng.choice(list('abcdef')),u+x,v+y,rng.uniform(.25,.65),sink=.042)
    return np.array(out,dtype=dtype)

