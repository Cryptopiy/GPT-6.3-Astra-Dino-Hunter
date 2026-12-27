"""Emit the DinoImport manifest only once every surface, material and level
of detail for an animal is available. The eye is a separate opaque shader.
"""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[3]
KIND = dict(D="hero",N="normal",M="masksbc7",R="masksbc7")
PARAM = dict(D="Color",N="Normal",M="Mask",R="Region")
COMMON = "/Game/Dinos/Common/"


def inertial_shares(model):
    """Fold the sampled soft tissue into the matching rigid bodies.
    Keep the segment selection in sync with DinoImportSkeletal::DefaultBodies.
    """
    bones = model["bones"]
    names = {b["name"] for b in bones}
    rigid = {"pelvis", "head", "jaw"}
    for side in ("_l", "_r"):
        rigid.update(base+side for base in ("humerus","forearm","hand","thigh","shin","meta","foot"))
    for prefix,count in (("spine_",3),("neck_",4),("tail_",7)):
        chain = sorted(n for n in names if n.startswith(prefix) and n[len(prefix):].isdigit())
        span = min(count,len(chain))
        for i in range(span):
            rigid.add(chain[int(.5+i*(len(chain)-1)/max(1,span-1))])
    masses = {k:0. for k in sorted(rigid & names)}
    for b in bones:
        n = b["name"]
        mass = model["bodies"].get(n,{}).get("mass",0.)
        while n not in masses and b["parent"]>=0:
            b = bones[b["parent"]]
            n = b["name"]
        masses[n if n in masses else "pelvis"] += mass
    if abs(sum(masses.values())-model["mass_kg"])>max(1.,.001*model["mass_kg"]):
        raise ValueError("Incomplete mass distribution")
    # Keep a finite inertia on tiny distal phalanges and sparsely sampled
    # tail segments. The importer normalizes back to the exact body mass.
    return {n:dict(share=round(max(.00045,m/model["mass_kg"]),7)) for n,m in masses.items()}


def manifest(species,eyes,colors,detail,base=(1.,1.,1.,0.),shape=None,inertia=False,feathered=False,nanite=None):
    f = species.lower()
    assets = []
    b = f"Assets/build/dinos/{f}/"
    g = f"/Game/Dinos/{species}/"
    layers = None
    if callable(feathered):                 # a species with its own coat: returns its entries and the instances per age
        coat,layers = feathered(colors,base,eyes)
        late = [a for a in coat if a["type"]=="instance"]
        assets.extend(a for a in coat if a["type"]!="instance")
    elif feathered:
        from .plume_material import plumage
        coat = plumage(species,colors)
        assets.extend(coat)
    for tag,eye in eyes.items():
        name = species+tag
        data = ROOT/b/f"{name}.json"
        if not data.exists():
            if not tag:
                raise RuntimeError(f"No anatomy for {name}")
            continue
        model = json.loads(data.read_text())
        if len(model["bones"])<15 or not model["organs"]:
            raise ValueError(f"{name} has no rig or organs")
        materials = {}
        for slot in ("Head","Body","Mouth"):
            maps = {"Detail":COMMON+"T_HideDetail_N"}
            for letter,kind in KIND.items():
                stem = f"T_{name}_{slot}_{letter}"
                img = f"{b}{stem}.png"
                assert (ROOT/img).is_file(),img
                assets.append(dict(type="texture",src=img,path=g+stem,kind=kind))
                maps[PARAM[letter]] = g+stem
            inst = f"{g}MI_{name}_{slot}"
            materials[slot.lower()] = inst
            look = [detail[slot=="Body"],detail[2],1.,.6 if slot=="Mouth" else .19]
            vectors = {f"Var{i+1}":c for i,c in enumerate(colors)}
            assets.append(dict(type="instance",path=inst,parent=COMMON+"M_DinoSkin",
                               textures=maps,vectors=dict(vectors,Base=list(base[tag] if isinstance(base,dict) else base),Look=look)))
        materials["eye"] = f"{g}MI_{name}_Eye"
        tint,inner,sclera,params = eye
        assets.append(dict(type="instance",path=materials["eye"],parent=COMMON+"M_DinoEye",
                           vectors=dict(Iris=tint,IrisInner=inner,Sclera=sclera,Shape=params)))
        lods = [f"{b}SK_{name}_{i}.dmesh" for i in ("LOD0","LOD1","LOD2","Hit")]
        for m in lods:
            assert (ROOT/m).is_file(),m
        sk = dict(type="skeletal",src=lods[0],lods=lods[1:3],hit=lods[3],mass=model["mass_kg"],
                  path=f"{g}SK_{name}",nanite=nanite or {},materials=materials)
        if layers:
            for a in late:
                if a["path"] in layers[tag].values():
                    assets.append(a)
            materials.update(layers[tag])
        elif feathered:
            coats = [a["path"] for a in coat if a["type"]=="instance"]
            materials["feathers"] = coats[0]
            if len(coats)>1:
                materials["coverts"] = coats[1]
        physics = inertial_shares(model) if inertia else {}
        if shape:
            for n,overrides in (shape(tag) if callable(shape) else shape).items():
                physics.setdefault(n,{}).update(overrides)
        if physics:
            sk["physics"] = physics
        assets.append(sk)
        print(name,len(model["bones"]),"bones,",len(model["organs"]),"organs,",model["mass_kg"],"kg")
    path = ROOT/"Assets"/"dinos"/f/"import.json"
    path.write_text(json.dumps(dict(assets=assets),indent=1)+"\n")
    print(len(assets),"entries at",path.relative_to(ROOT))
