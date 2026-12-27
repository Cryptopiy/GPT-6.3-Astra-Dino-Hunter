"""Build the portable reference inventory without rewriting any generation record.
Run from Game-24h with python Tools/reference_audit.py.
"""
from pathlib import Path
import collections,datetime,hashlib,json,re,sys

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'References/manifest.json'

def local(value):
    p=Path(value)
    if p.is_absolute() and not p.is_relative_to(ROOT):
        # The original index preserves the full names from the build machine.
        # Resolve such references under this copy only.
        if ROOT.name not in p.parts: raise ValueError(value)
        p=Path(*p.parts[p.parts.index(ROOT.name)+1:])
    f=(ROOT/p).resolve()
    if not f.is_relative_to(ROOT): raise ValueError(value)
    return f.relative_to(ROOT).as_posix()

def stamp(p):return datetime.datetime.fromtimestamp((ROOT/p).stat().st_mtime)
def digest(p):
    with open(ROOT/p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def relocate(key,n):
    if key.endswith('/hindfoot_front.png') and '/triceratops/' in key:
        name=['hindfoot_34.png','hindfoot_front_5toes_wrong.png'][n]
        return Path(key).with_name(name).as_posix()
    return Path(key).with_stem(Path(key).stem+'_v'+str(n+1)).as_posix()

def check(write=True):
    journal=ROOT/'References/index.jsonl'
    lines=journal.read_text(encoding="utf-8-sig").splitlines()
    by=collections.defaultdict(list);entries=[]
    for i,raw in enumerate(lines,1):
        if not raw.strip():continue
        row=json.loads(raw)
        assert (row['model']=='gpt-6.3-astra' or row.get('source')=='author') and row['prompt'].strip(),i
        original=local(row['file'])
        assert original.startswith('References/'),original
        entry=dict(line=i,record=original,made_at=row['made_at'],inputs=[local(v) for v in row['refs']])
        by[original].append(entry)
        entries.append(entry)
    targets=set()
    for key,versions in by.items():
        for j,s in enumerate(versions):
            name=relocate(key,j) if j+1<len(versions) else key
            if name!=key and j<3:
                # The few early versions were moved to a sibling file. A new
                # name collision must be accounted for explicitly before reuse.
                assert '/triceratops/' in key or '/fxteam/' in key or '/foliage_sheets/' in key,key
            assert name not in targets and (ROOT/name).is_file(),name
            targets.add(name)
            s["file"]=name
    inputs=set();newer=collections.defaultdict(list)
    for s in entries:
        dt=datetime.datetime.fromisoformat(s['made_at'])
        for j,k in enumerate(s['inputs']):
            if len(by.get(k,[]))>1:
                previous=[v['file'] for v in by[k] if datetime.datetime.fromisoformat(v['made_at'])<dt]
                if previous:k=previous[-1]
            assert (ROOT/k).is_file(),k
            if stamp(k)>dt+datetime.timedelta(seconds=20):
                newer[k].append(s["line"])
            s['inputs'][j]=k
            inputs.add(k)
    refs=(ROOT/'REFERENCE_MAP.md').read_text(encoding='utf-8-sig')
    linked=set(local(k) for k in re.findall(r'\]\(((?:References|Style|Pairs)/[^)#]+)\)',refs))
    bad=[x for x in linked if not (ROOT/x).is_file()]
    if bad:raise FileNotFoundError(str(bad))
    frames=sorted((ROOT/'Pairs').glob('*_game.png'))
    signatures={k:digest(k) for k in sorted(targets|inputs|linked)}
    source_of={v:k for k,v in signatures.items() if k.startswith(('Style/','References/'))}
    pairs=[];unpaired=[]
    for g in frames:
        reference=g.with_name(g.name[:-len('_game.png')]+'_ref.png')
        if not reference.exists():
            unpaired.append(local(g))
            continue
        source=source_of.get(digest(reference))
        pairs.append(dict(source=source,reference=local(reference),game=local(g),game_sha256=digest(g)))
    assert len(pairs)==len(list((ROOT/'Pairs').glob('*_ref.png')))
    report=dict(journal="References/index.jsonl",journal_sha256=digest(journal),generations=entries,
        current_file_sha256=signatures,
        inputs_with_later_mtime=dict(sorted(newer.items())),
        pairs=pairs,unpaired_game_frames=unpaired)
    if write:
        text=json.dumps(report,indent=2,ensure_ascii=False)+'\n'
        part=OUT.with_suffix('.new')
        part.write_text(text,encoding='utf-8')
        assert json.loads(part.read_text(encoding='utf-8'))==report
        part.replace(OUT)
    print(len(entries),'generations,',len(targets),'outputs,',len(targets)-len(by),'earlier versions,',
          len(inputs),'distinct inputs,',len(newer),'inputs with later timestamp,',len(linked),'unique links,',len(pairs),'pairs')
    print('All files local. SHA-256 digests describe the present files, not unrecoverable older input bytes.')
    return report

if __name__=='__main__':check('--check' not in sys.argv)

