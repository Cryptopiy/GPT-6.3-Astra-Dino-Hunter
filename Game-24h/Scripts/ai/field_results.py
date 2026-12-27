"""Read the traces of a repeatable encounter and verify the group roster on every seed."""
from pathlib import Path
import collections,json,sys
from timeline import classify
def check(folder, expected=10):
    files=sorted(folder.glob('*_*.json'))
    out=[];results=collections.Counter()
    for f in files:
        d=json.loads(f.read_text(encoding="utf-8-sig"))
        if d.get("mode")!="Hunt":continue
        groups=collections.defaultdict(list)
        for a in d['animals']:groups[a["group"]].append(a)
        for g in groups.values():
            assert not all(a['calf'] for a in g),(f,g)
        c=classify(d); results[c['end']]+=1
        row={key:d[key] for key in ("seed","species","style","weather","hour","season","shoot_at","seconds","in_water","in_rock","flips")}
        row.update(c)
        row.update(stuck=sum(a['stuck'] for a in d['animals']),n_animals=len(d['animals']),n_young=sum(a['calf'] for a in d['animals']))
        out.append(row)
    out.sort(key=lambda r:r['seed'])
    assert len(out)==expected and len({r['seed'] for r in out})==expected,len(out)
    assert len({tuple(r[k] for k in ('species','style','weather','hour','season')) for r in out})==1
    print(folder.name,'n',len(out),'end',dict(results))
    for k in ('stuck','flips','in_water','in_rock','n_animals','n_young'):
        print(k,sum(r[k] for r in out),end='  ')
    print()
    print(' '.join(str(r['seed'])+' '+r['end']+('/'+','.join(r['tags']) if r['tags'] else '') for r in out))
    report=folder.parent/'reports'
    report.mkdir(exist_ok=True,parents=True)
    (report/(folder.name+'.json')).write_text(json.dumps(out,indent=2))
    return out
if __name__=="__main__":
    check(Path(sys.argv[1]),*(map(int,sys.argv[2:])))

