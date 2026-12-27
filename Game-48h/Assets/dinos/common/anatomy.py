"""Physical and ballistic data in the skin's bind pose. Variants carry
the same anatomical landmarks through the deformation of the skeleton.
"""
import numpy as np
from dinokit.sdf import evaluate
from dinokit.export import point,capsule,masses
from .rigger import FRONT,HIND,SIDES


def mirror(p,s):
    return np.asarray(p)*[1,s,1]


def describe(name,rig,sk,variant,mass,transform,unit,footprints,points,organs,spinal_radius,armor):
    def pt(b,p):
        return point(sk,b,transform(p))
    def cap(n,b,p,q,r,effect):
        center = np.array(p)
        radius = r*float(np.linalg.norm(transform(center+[.05,0,0])-transform(center)))/.05
        return capsule(sk,n,b,transform(p),transform(q),radius,effect=effect)
    feet = []
    for k,(leg,labels,base,foot,toe) in enumerate((("F",FRONT,"digit","hand","finger"),("H",HIND,"claw","foot","toe"))):
        for s,side in SIDES:
            pad,back,front,width = footprints[k]
            free = k == 0 and pad[2]>.22*rig.scale
            center = np.array([pad[0],pad[1]*s,pad[2] if free else 0.])
            toes = []
            for i,(_,tip) in enumerate(rig.digits[k]):
                toes.append(dict(tip=pt(f"{base}_{i+1}"+side,mirror(tip if free else [*tip[:2],0],s))))
            feet.append(dict(leg=leg+side[1].upper(),chain=[b+side for b in labels],
                       sole=pt(foot+side,center),sole_len=round((back+front)*100*unit,2),
                       sole_wid=round(width*100*unit,2),heel=pt(foot+side,center-[back,0,0]),
                       front=pt(toe+side,center+[front,0,0]),toes=toes))
    marks = {key:pt(b,p) for key,(b,p) in points.items()}
    for key in ("eye_l","nostril_l","horn_tip_l","horn_base_l"):
        if key in points:
            b,p = points[key]
            marks[key[:-1]+"r"] = pt(b,mirror(p,-1))
    marks["tail_tip"] = pt(rig.caudal[-1],rig.tail[-1])
    zones = [cap(*q) for q in organs]
    cord = rig.spine+rig.neck[1:]
    for i,b in enumerate(rig.axial+rig.cervical):
        zones.append(cap(f"spine_cord_{i+1}",b,cord[i],cord[i+1],spinal_radius,"paralyse_fall"))
    surface = [dict(name=label,bone=bone,region=region,stop=stop,ricochet_deg=angle)
                for label,bone,region,stop,angle in armor]
    return dict(format=1,species=name,variant=variant,length_factor=unit,
                units="cm, kg, Unreal axes. local and a/b in bone space. ref in component space.",
                mass_kg=mass,feet=feet,points=marks,organs=zones,armour=surface)


def distribution(tr,sk,total,target,transform,box,weight_fn):
    h = max(.027,(box[1][0]-box[0][0])*.007)
    stats,volume = masses(sk,lambda q:evaluate(tr,q),lambda q:weight_fn(tr,sk,q)[0],*box,total,step=h)
    if transform is not None:
        for key,o in stats.items():
            i = sk.idx[key]
            center = (sk.rot[i]@(np.array(o["com"])*.01) + sk.pos[i])*[1,-1,1]
            o["com"] = [round(float(x),3) for x in target.local(key,transform(center))]
    return stats,volume
