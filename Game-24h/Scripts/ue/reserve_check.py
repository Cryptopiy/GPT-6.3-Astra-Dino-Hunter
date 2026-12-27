"""Check actual editor level / C++ map samples, no external Python dependencies."""
import unreal, random, json
from pathlib import Path
def main():
    level = ARGS.get("map", "/Game/World/L_Reserve")
    les=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    eas=unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if not les.load_level(level): raise RuntimeError(level)
    yield .8
    actors=list(eas.get_all_level_actors())
    L=next(a for a in actors if isinstance(a,unreal.Landscape))
    from collections import Counter
    counts=Counter(a.get_class().get_name() for a in actors)
    print("Actors",dict(counts))
    rng=random.Random(3)
    n=ARGS.get("n",1200)
    I=[[rng.randrange(5,4028),rng.randrange(5,4028)] for _ in range(n)]
    J=[[rng.randrange(2,2014),rng.randrange(2,2014)] for _ in range(n)]
    def pts(a,s):
        return [unreal.Vector2D(i*s-151200.,j*s-151200.) for i,j in a]
    r=unreal.DinoWorldLibrary.trace_ground(L,pts(I,75.))
    yield
    q=unreal.DinoWorldLibrary.query_world_map(pts(J,150.),True)
    result=dict(actors=counts,I=I,J=J,land=[[v.x,int(v.y)] for v in r],world=[[float(x) for x in s.split()] for s in q[:n]],log=list(q[n:]))
    path=Path(ROOT)/"Work/world/ue_test.json"
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result),encoding="utf-8")
    print("Samples",len(r),len(q[:n]),"at",str(path))
    for line in q[n:]: print(line)
