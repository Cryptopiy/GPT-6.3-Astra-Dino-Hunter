"""Spatial sampling of the same twig clusters for distant stands.
No new seed for tree shape.  Preserve low branches and their attachment points.
Source tree.json always stays intact. The density is per growth form.
"""
from collections import defaultdict
import math,random
def thin(j,maximum=800):
    nodes=j['instances']
    if not nodes or len(nodes)<=maximum: return j
    names=[p["name"] for p in j["parts"]]
    groups=defaultdict(list)
    # Keep one sample in each angular/vertical region, including the thin crown tip.
    for i,n in enumerate(nodes):
        k,x,y,z=n[:4]
        kind=names[k]
        if kind.startswith(('Moss','Beard')): layer='epiphyte'
        elif 'Dead' in kind: layer='dead'
        elif kind.endswith('Tip') or z>j['meta']['height']*.955: layer='tip'
        elif z<4: layer='near'
        else: layer='sprays'
        groups[layer].append(i)
    rng=random.Random(286)
    base=sum(len(v)*dict(epiphyte=.36,near=2.2,sprays=1.,dead=1.,tip=1.6)[k] for k,v in groups.items())
    chosen={}
    for layer,indices in groups.items():
        prob=min(1.,maximum*dict(epiphyte=.36,near=2.2,sprays=1.,dead=1.,tip=1.6)[layer]/base)
        if prob>=.97:
            chosen.update({i:1. for i in indices}); continue
        def cell(i):
            _,x,y,z=nodes[i][:4]
            return (int(z/.9),int((math.atan2(x,y)+math.pi)*2.8),round((x*x+y*y)**.5/1.5),rng.random())
        ids=sorted(indices,key=cell)
        # Uniform sampling in spatial order, preserve more of the outermost points.
        count=max(1,int(len(ids)*prob+.5))
        for b in range(count):
            values=ids[b*len(ids)//count:(b+1)*len(ids)//count]
            score=lambda i: nodes[i][-1]**.48 *(.5+rng.random())
            picked=max(values,key=score)
            # Compensate for lost area across the cluster, bounded to keep the silhouette.
            size=(sum(nodes[i][-1]**2 for i in values)/nodes[picked][-1]**2)**.48
            chosen[picked]=min(size,1.8 if layer in ('near','epiphyte','tip') else 2.85)
    j["instances"]=[n[:-1]+[round(n[-1]*chosen[i],5)] for i,n in enumerate(nodes) if i in chosen]
    return j

