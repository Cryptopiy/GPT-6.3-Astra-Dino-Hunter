"""Store offline QA history in lossless archives, never a project input.

python Tools/store_diagnostics.py npz triceratops parasaurolophus hands
python Tools/store_diagnostics.py archive hunt_real day watch
python Tools/store_diagnostics.py restore hunt_real
The contents of NPZs stay transparently available via numpy.load.
No references, owner workspaces, packages, current captures or source files.
"""
from pathlib import Path
import os,json,hashlib,zipfile,sys,shutil,time
root=Path(__file__).absolute().parents[1]
work=root/"Work"
allow="triceratops parasaurolophus trex deinonychus pachycephalosaurus ankylosaurus gallimimus hands hands_views planting_maps".split()
sets={key:(work/"ai"/key,"*.json") for key in ["hunt","hunt_real","watch","kill","day","day_real"]}
sets["poses"]=(work/"anim/out","*.pose")
def validate(p):
    p=p.resolve()
    if not p.is_relative_to(work.resolve()) or p.is_relative_to((work/"sb").resolve()):
        raise RuntimeError("Outside QA path")
    return p
def sha(f):
    with open(f,"rb") as d:return hashlib.file_digest(d,"sha256").hexdigest()
def members(f):
    with zipfile.ZipFile(f,"r") as z:
        a={}
        for i in z.infolist():
            assert i.filename not in a
            with z.open(i) as r:a[i.filename]=hashlib.file_digest(r,"sha256").hexdigest()
        return a
def npz(name):
    if name not in allow:raise ValueError(name)
    folder=validate(work/"planting/world" if name=="planting_maps" else work/"hands" if name=="hands" else work/"hands/views" if name=="hands_views" else work/"dinos"/name)
    total=0
    for p in sorted(folder.glob("maps.npz" if name=="planting_maps" else "*.npz")):
        if p.stat().st_size<3*2**20:continue
        validate(p)
        with zipfile.ZipFile(p) as z:
            if all(i.compress_type!=zipfile.ZIP_STORED for i in z.infolist()):continue
            st=p.stat()
            temp=p.with_name(p.name+".packing")
            if temp.exists():raise RuntimeError(temp)
            with zipfile.ZipFile(temp,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=3,allowZip64=True) as q:
                for i in z.infolist():
                    with z.open(i) as a,q.open(i.filename,"w",force_zip64=True) as b:shutil.copyfileobj(a,b,1024*1024)
        src=members(p)
        if members(temp)!=src or st.st_mtime_ns!=p.stat().st_mtime_ns:raise ValueError(p)
        os.utime(temp,ns=(st.st_atime_ns,st.st_mtime_ns))
        gain=st.st_size-temp.stat().st_size
        if gain<=0:temp.unlink();continue
        with open(work/"handoff/npz_members.jsonl","a",encoding="utf-8") as log:
            print(json.dumps({"path":p.relative_to(root).as_posix(),"members":src,"saved":gain}),file=log)
        os.replace(temp,p)
        total+=gain
    print(name,"saved",round(total/2**20,2),"MiB. All arrays verified.",flush=True)
def archive(name,restore=False):
    d,pattern=sets[name]
    validate(d)
    f=d/"prior_trials.zip";m=d/"prior_trials.index.json"
    if restore:
        manifest=json.loads(m.read_bytes())
        assert members(f)=={k:v["sha256"] for k,v in manifest.items()}
        with zipfile.ZipFile(f) as z:
            for k,v in manifest.items():
                dest=validate(d/k)
                assert dest.parent==d.resolve() and dest.match(pattern)
                if dest.exists():
                    if v["sha256"]!=sha(dest):print("Retaining later file",k)
                    continue
                with dest.open("xb") as a,z.open(k) as b:shutil.copyfileobj(b,a)
                assert v["sha256"]==sha(dest)
                os.utime(dest,ns=(v["mtime"],v["mtime"]))
        return
    if f.exists() or m.exists():raise FileExistsError(f)
    files=sorted(p for p in d.glob(pattern) if validate(p).parent==d.resolve())
    assert files
    data={p.name:{"sha256":sha(p),"mtime":p.stat().st_mtime_ns,"length":p.stat().st_size} for p in files}
    with zipfile.ZipFile(f,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
        for p in files:z.write(p,p.name)
    if members(f)!={k:v["sha256"] for k,v in data.items()}:raise ValueError(f)
    m.write_text(json.dumps(data,indent=2),encoding="utf-8")
    print(name,len(files),"files SHA-256 verified. New archive",f,flush=True)
    saved=-f.stat().st_size
    for p in files:
        if data[p.name]["sha256"]!=sha(p):continue
        saved+=p.stat().st_size
        p.unlink()
    print(name,"saved",round(saved/2**20,2),"MiB",flush=True)
if __name__=="__main__":
    assert Path.cwd().resolve()==root.resolve()
    cmd=sys.argv[1]
    for name in sys.argv[2:]:
        if cmd=="npz":npz(name)
        elif cmd in ("archive","restore"):archive(name,cmd=="restore")
        else:raise ValueError(cmd)

