"""Preserve semantic events from a -Shot run. The game writes events.json directly for -Record."""
import re,json,sys,gzip
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).absolute().parents[1]
def parse(p):
    data=(gzip.open(p,'rt',encoding='utf8',errors='replace') if p.suffix=='.gz' else p.open(encoding='utf8',errors='replace'))
    with data as f:
        out=dict(config={},events=[])
        for l in f:
            if "LogDino:" not in l:continue
            if "[Scene] Scene=" in l:
                params=l.partition('[Scene] ')[-1].strip()
                out["config"]={m[1]:m[2] for m in re.finditer(r'(\w+)=(.*?)(?= [A-Za-z0-9]+=|$)',params)}
            if "LogDino: Reserve: " in l:out["reserve"]=l.partition("LogDino: Reserve: ")[-1].strip()
            if "LogDino: Display: [route]" in l:
                row=l.partition("[route] ")[-1].strip()
                vals=re.findall(r'-?\d+(?:\.\d+)?',row)
                if len(vals)==9:
                    t,x,y,gx,gy,leg,speed,heading,sign=map(float,vals)
                    out.setdefault('route',[]).append(dict(t=t,xy=[x,y],goal=[gx,gy],leg=int(leg),speed=speed,heading=heading,sign=int(sign)))
            if "LogDino: event " in l:
                m=re.search(r'LogDino: event (\S+) (.*?) at frame (-?\d+) \(([^)]+)\) (.*)',l)
                if m:
                    kind,who,index,location,extra=m.groups()
                    try:extra=json.loads(extra)
                    except ValueError:extra=dict(detail=extra.strip())
                    fps=int(out["config"].get('FPS','60'))
                    out['events'].append(dict(type=kind,who=who,frame=int(index),t=round(int(index)/fps,4),pos=list(map(float,location.split(','))),data=extra))
            if '[Record] DONE' in l:out['done']=l.split('[Record] ')[-1].strip()
            if '[Record] scene ready' in l:out['load']=l.split('[Record] ')[-1].strip()
        out["counts"]=dict(Counter(e["type"] for e in out['events']))
    return out
def dump(data):
    path=data['config'].get("Shot","")
    if not path or "done" not in data: return
    base=Path(path).resolve().parent
    if not base.is_relative_to(ROOT/'Work'/'shots') or not base.exists():return
    p=base/(Path(path).stem+'.timeline.json')
    p.write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf-8')
    return p
if __name__=="__main__":
    p=Path(sys.argv[1]) if len(sys.argv)>1 else Path('Work/logs/game_main.log')
    if not p.exists():p=ROOT/'Work/logs'/('game_'+str(p)+'.log')
    d=parse(p)
    print(dump(d),d['counts'])
    for a in d['events']:
        if a['type'] in ('stage','alarm'):continue
        print(a['t'],a['type'],a['who'],str(a['data'])[:148])
