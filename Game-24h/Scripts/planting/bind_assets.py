"""Refresh DFOR headers AND scales from the original scatters. Never randomise placement."""
from pathlib import Path
import numpy as np, json, shutil, subprocess, sys, struct
from types_ import T, NAMES
import output
ROOT=Path(__file__).absolute().parents[2]
A=ROOT/'Source_Assets/world/scatter'
B=ROOT/'Content/Data'
BACKUP=ROOT/'Work/handoff/old_placement'
BACKUP.mkdir(parents=True,exist_ok=True)
for f in ('scatter_types.json','forest.dfor','forest_far.dfor','groundcover.json'):
    if not (BACKUP/f).is_file() and (B/f).exists(): shutil.copy2(B/f,BACKUP/f)
subprocess.run([sys.executable,str(Path(__file__).with_name('make_types_json.py'))],check=True)
rules=json.loads((B/'scatter_types.json').read_text())
ok=lambda n: not 'Standin' in rules[n]["meshes"]["leaf"]
used={}
if '--exact' not in sys.argv:
    # Related species of the same growth form are used while an individual variation is in production.
    for n in NAMES:
        if ok(n): continue
        base=n.rsplit('_',1)[0]
        def candidates(group): return [s for s in NAMES if s.rsplit('_',1)[0]==group and ok(s) and s not in used and s!="snag_forked"]
        opts=candidates(base)
        for group in {"giant":["boulder"], "ledge":["giant","boulder"], "fir_sapling":["fir_young"], "cedar_young":["fir_young"],
                     "aspen_sapling":["aspen"],"snag":[],"stump":[],
                     "driftwood":["log_mossy","log_rotten"], "log_mossy":["log_rotten"]}.get(base,[]):
            if not opts: opts=candidates(group)
        if not opts: continue
        q=min(opts,key=lambda x:abs(T[x]["h"]-T[n]["h"]))
        r=rules[n]; used[n]=q
        r["meshes"]=rules[q]["meshes"].copy()
        k=rules[q].get("k",1)*T[n]["h"]/T[q]["h"]
        r["k"]=k
        for c in r["capsules"]: c.update(a=[v/k for v in c["a"]], b=[v/k for v in c["b"]],r=c["r"]/k)
        if "cover" in r: r["cover"].update({x:r["cover"][x]/k for x in ("radius","z0","z1")})
fallback=[n for n in NAMES if not ok(n)]
print("Temporary variations",used,"unbound",fallback)
if "--check" in sys.argv: sys.exit(int(bool(fallback)))
out=ROOT/'Work/planting'
out.mkdir(parents=True,exist_ok=True)
(out/'bindings.json').write_text(json.dumps(dict(substitutions=used,missing=fallback,variants=rules),indent=1))
far=np.load(A/"far.npy")
blocks=[]
for f in ("tree","shrub","small","log","rock"):
    z=np.load(A/(f+".npz")); assert list(z["type_names"])==NAMES
    w=np.empty(len(z["type"]),dtype=far.dtype)
    for k,l in [('p','pos'),('q','quat'),('s','scale'),('t','type'),('tint','tint')]:
        w[k]=z[l]
    blocks.append(w)
from foreground import compose
blocks.append(compose(A.parent,far.dtype))
for name,w in [("forest",np.concatenate(blocks)),("forest_far",far)]:
    path=B/(name+".dfor")
    temp=B/(name+".dfor.partial")
    output.dfor(temp,w,NAMES,rules,print)
    with temp.open('rb') as r:
        assert r.read(8)==b'DFOR1\0\0\0'
        hdr=json.loads(r.read(struct.unpack('<I',r.read(4))[0]))
        assert sum(t['count'] for t in hdr['types'])==len(w)
        assert temp.stat().st_size==r.tell()+28*len(w)
    temp.replace(path)
