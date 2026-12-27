"""Fused opaque shoots, with high resolution bark and natural foliage from the original growth tables.
For a production stand every individual branch is preserved. The smaller side shoots are
folded groups of needles with normals for their sun and shade sides. No billboard or mask.
Full twig parts and complete assembly inputs stay in Source_Assets/trees.
"""
import numpy as np
from pathlib import Path
import sys,json,time,zlib
ROOT=Path(__file__).absolute().parents[2]
sys.path.insert(0,str(ROOT/'Tools'))
import dmesh, species, parts as pt
base=ROOT/"Source_Assets/trees"
out=ROOT/"Work/trees/field"
out.mkdir(exist_ok=True,parents=True)
def nrm(x):
    return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1.e-10)
def fan(name,detail):
    raw=species.PARTS[name][2]()
    rng=np.random.default_rng(zlib.crc32(name.encode()))
    isced=name.startswith("Ced")
    ax=raw.shoots[0]
    ax=np.vstack(([0.,0.,0.],ax))
    m=pt.Mesh()
    def blade(path,rad,segments,opacity,fr,kind,tilt):
        a,b=path[0],path[-1]
        s=np.linspace(0,1,segments+1)
        p=pt.at(path,s)
        f=nrm(np.gradient(p,axis=0))
        v=nrm(np.cross(f,[0.,-np.sin(tilt),np.cos(tilt)]))
        u=nrm(np.cross(v,f))
        w=rad*(1-.46*s)*(.94+.1*np.cos(s*segments*np.pi))
        w[-1]*=.18
        # Fuzzy terminal shoots and a broad, dull centre shade.
        x=p-v*w[:,None]; y=p+v*w[:,None]
        p0=np.stack([x,y],axis=1).reshape(-1,3)
        n=nrm(np.stack([u-.75*v,u+.75*v],axis=1).reshape(-1,3))
        i=np.arange(segments)[:,None]*2
        t=np.concatenate([i+[0,2,1],i+[1,2,3]])
        c=np.zeros((len(p0),4))
        c[:,0]=np.repeat(np.clip((s-.40)*1.6,0,1)*fr,2)
        c[:,1]=rng.uniform(.22,.85)
        c[:,2]=np.repeat(np.clip(.4+.37*s+.18*opacity,0,1),2)
        c[:,3]=np.repeat(.28+.61*s,2)
        uv=np.stack([np.tile([0.,1.],len(s)),np.repeat(s,2)],1)
        m.add(p0,t,n,uv,c,(float(kind),rng.random()))
        if detail and kind==0:
            # Individual clusters of scale leaves break the outline in the lower crown.
            length=np.linalg.norm(b-a)
            for sign in (-1,1):
                count=max(1,int(length/.024))
                pos=rng.uniform(.06,.97,count)
                knot=np.minimum((pos*segments).astype(int),segments-1)
                start=pt.at(path,pos)
                tips=start+sign*v[knot]*rad*rng.uniform(1,1.9,(count,1))+f[knot]*rng.uniform(.01,.038,(count,1))+u[knot]*rng.uniform(-.008,.011,(count,1))
                points=np.stack([start,tips,start+f[knot]*.013],axis=1).reshape(-1,3)
                ids=np.arange(len(points)).reshape(-1,3)
                m.add(points,ids if sign<0 else ids[:,::-1],np.repeat(nrm(u[knot]+v[knot]*sign*.5),3,axis=0),np.tile([[0,0],[.5,1.],[1,0]],(count,1)),np.tile([fr*.52,rng.random(),.75,.72],(len(points),1)),(0.,rng.random()))
    blade(ax,.0039,4 if detail else 3,.34,0.,1,0.)
    for i,path in enumerate(raw.shoots[1:]):
        if not detail and isced and i%2: continue
        length=pt.arclen(path)[-1]
        if length<.03: continue
        width=.020 if isced else .0195
        blade(path,width*rng.uniform(.77,1.26),min(5,max(2,int(length/.064))) if detail else 2 if length>.154 else 1,rng.random(),rng.uniform(.35,1.),0,rng.uniform(-.64,.64))
    a=m.arrays()
    a["materials"]=['Cedar' if isced else 'Needle']
    return a
def packed(source):
    return dmesh.load(str(source))
def build(name):
    t0=time.time(); src=base/name; m=packed(src/'trunk.dmesh'); z=np.load(src/'tree.npz'); x=z['xform']; pi=z['part']
    desc=json.loads((src/'tree.json').read_text()); files=[p['name'] for p in desc['parts']]
    keys=['P','N','UV0','UV1','COL','T','MAT']
    acc={k:[] for k in keys}
    slots=[]
    nv=0
    def add(part,trans=None):
        nonlocal nv
        ids=[]
        for label in part['materials']:
            if not label in slots:slots.append(label)
            ids.append(slots.index(label))
        v=part['P'].astype('f4'); n=part['N'].astype('f4')
        num=1 if trans is None else len(trans)
        if trans is not None:
            R=trans[:,:,:3].astype('f4')
            v=(v[None,:,:]@R.transpose(0,2,1)+trans[:,:,3][:,None,:]).reshape(-1,3)
            n=nrm(n[None,:,:]@R.transpose(0,2,1)).reshape(-1,3)
        acc["P"].append(v.astype("f4")); acc["N"].append(n.astype('f4'))
        for k in ('UV0','UV1','COL'):acc[k].append(np.tile(part[k].astype('f4'),(num,1)))
        tri=(part['T'][None,:,:]+(nv+np.arange(num,dtype='i4')*len(part['P']))[:,None,None]).reshape(-1,3).astype("i4")
        acc['T'].append(tri)
        acc['MAT'].append(np.tile(np.array(ids,dtype='u2')[part['MAT']],num))
        nv+=len(v)
    add(m)
    rng=np.random.default_rng(zlib.crc32(name.encode()))
    for i in np.unique(pi):
        label=files[i]
        chosen=x[pi==i]
        if label in species.SNOWY:
            low=chosen[:,2,3]<3.2
            # Keep fine sprays at eye height. Dense stands use less detail in the interior.
            budget=370 if name.startswith('FirYoung') else 200
            if low.sum()>budget: low &= rng.uniform(size=len(chosen)) < float(budget)/low.sum()
            for detail,mask in ((False,~low),(True,low)):
                if mask.any(): add(fan(label,detail),chosen[mask])
        else:
            part=packed(base/'parts'/(label+'.dmesh'))
            if label.startswith("Moss"):
                # Small moss sprouts stay near the viewer. Bark's moss handles the rest.
                chosen=chosen[chosen[:,2,3]<3.7]
                if len(chosen)>65: chosen=chosen[rng.choice(len(chosen),65,replace=False)]
            if label.startswith("Beard") and len(chosen)>40: chosen=chosen[rng.choice(len(chosen),40,replace=False)]
            if len(chosen): add(part,chosen)
    a={k:np.concatenate(v) for k,v in acc.items()}
    dst=out/(name+'.dmesh')
    dmesh.save(str(dst),a.pop('P'),a.pop('T'),materials=slots,**a)
    print(name,len(pi),'shoots',len(a["MAT"]),'tris',round(dst.stat().st_size/1e6,1),'MB',round(time.time()-t0,1),'s',flush=True)
if __name__=="__main__":
    for n in sys.argv[1:]:build(n)
