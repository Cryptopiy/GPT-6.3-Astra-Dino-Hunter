"""Verify live packaged runs against capture arguments and timecoded files.

Reads command history from Tools/game.py. Records a value as exercised only
when the captured config agrees with the argument and output still exists.
"""
import argparse,json,collections,re
from pathlib import Path
from PIL import Image,ImageStat
HERE=Path(__file__).absolute().parents[1]
VALUES=dict(Scene='Hunt World Showcase Camp Timelapse',Species='Triceratops Parasaurolophus TRex Deinonychus Pachycephalosaurus Ankylosaurus Gallimimus Rifle',
 Place='Lake River OldForest AspenSlope Meadow Camp',Weather='Clear Fog Rain Storm Snow',Season='Spring Summer Autumn Winter',Camera='Player Free Follow Orbit Scope Bullet',AutoPlay='Walk Stalk Hunt Shoot Reload',HUD='0 1')
ARGS="Count Distance Hour Seed Seconds Record CamPath".split()
def rel(p):return p.relative_to(HERE).as_posix()
def capture(row,frames):
 args={a[1:].split('=',1)[0]:a.split('=',1)[1] for a in row['args'] if a.startswith('-') and '=' in a}
 video='Record' in args
 prefix=args.get('Record') or args.get('Shot')
 if not prefix:return
 p=(HERE/Path(prefix)).resolve()
 if not p.is_relative_to(HERE.resolve()):return
 if video:
  p=p.with_suffix('.mp4')
  meta=p.with_suffix('.events.json')
 else:
  meta=p.with_suffix('.timeline.json')
 if not meta.is_file():return dict(error='missing capture metadata',picture=rel(p))
 j=json.loads(meta.read_text(encoding="utf-8-sig"))
 if video:
  # Full command strings in a recording may contain spaces in several
  # file arguments, or explicit empty Shot= / CamPath= fields.
  actual=dict(re.findall(r'(?:^|\s)(\w+)=(.*?)(?=\s+\w+=|$)',j['scene']))
  verify=p.is_file() and p.stat().st_size>1024 and j['frames']>0 and j['repeated_frames']==0
  ns=j['frames']
 else:
  actual=j['config']
  pictures=sorted(q for q in p.parent.iterdir() if q.suffix in ('.png','.webp') and re.fullmatch(re.escape(p.stem)+r'_\d{3,5}',q.stem))
  # Key frames may retain an original PNG alongside the QA WebP.
  # An index is one frame, regardless of available encodings.
  by_index={}
  for q in pictures:by_index.setdefault(int(q.stem.split('_')[-1]),q)
  pictures=[by_index[k] for k in sorted(by_index)]
  if not pictures and p.is_file():pictures=[p]
  ns=len(pictures)
  verify=ns>0 and (not by_index or sorted(by_index)==list(range(ns)))
  if verify and frames:
   for q in (pictures[0],pictures[len(pictures)//2],pictures[-1]):
    with Image.open(q) as im:
     im.thumbnail((120,80))
     y=ImageStat.Stat(im.convert("L"))
     if y.mean[0]<.02 or y.stddev[0]<.05:verify=False
 mismatch={k:[v,actual.get(k)] for k,v in args.items() if k in VALUES and v!=actual.get(k)}
 for key in ('Seed','Count','Distance','Hour','Seconds','FPS','Warmup'):
  if key not in args:continue
  try: equal=abs(float(args[key])-float(actual[key]))<.00101
  except (KeyError,ValueError,TypeError):equal=False
  if not equal:mismatch[key]=[args[key],actual.get(key)]
 for key in ('Record','Shot','CamPath'):
  if key not in args:continue
  q=(HERE/args[key]).resolve()
  if key=='Record':q=q.with_suffix('.mp4')
  if not actual.get(key) or q!=(HERE/actual[key]).resolve():
   mismatch[key]=[str(q),actual.get(key)]
 if 'Res' in args and actual.get('Res')!=args['Res']:mismatch['Res']=[args['Res'],actual.get('Res')]
 if not video:
  expected=re.search(r'DONE (\d+) pictures?',j.get('done',''))
  if expected and ns!=int(expected[1]):mismatch['pictures']=[int(expected[1]),ns]
 else:
  if abs(ns/j['fps']-j['seconds'])>.0011:mismatch['duration']=[ns/j['fps'],j['seconds']]
 fps=float(actual.get('FPS','60'))
 for event in j.get('events',[]):
  if abs(float(event['frame'])/fps-float(event['t']))>.0011:
   mismatch['timecode']=[event['frame'],event['t']];break
 record={k:args[k] for k in (*VALUES,*ARGS) if k in args}
 for k in ['Record','CamPath']:
  if k in record:
   q=(HERE/Path(record[k])).resolve()
   record[k]=rel(q) if q.is_relative_to(HERE.resolve()) else ''
 counts=dict(collections.Counter(e['type'] for e in j.get('events',[])))
 data=dict(date=row['start'],metadata=rel(meta),mode='video' if video else 'still',count=ns,verified=bool(verify and not mismatch),args=record,mismatch=mismatch,events=counts)
 if video:data.update(video=rel(p),duration=j['seconds'],fps=j['fps'],size=[j['width'],j['height']],repeated=j['repeated_frames'],sound=j['sound_peak'])
 return data
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument('--check-frames',action='store_true')
 a=ap.parse_args()
 rows=[json.loads(line) for line in (HERE/'Work/logs/runs.jsonl').read_text(encoding='utf-8-sig').splitlines() if line.strip()]
 runs={};failed=[]
 for row in rows:
  if row['kind']!='packaged':continue
  if row['rc']:
   failed.append([row['start'],row['rc']]);continue
  d=capture(row,a.check_frames)
  if d:runs[d.get('metadata',d.get('picture'))]=d
 out={k:{v:[] for v in expected.split()} for k,expected in VALUES.items()}
 misc={k:[] for k in ARGS}
 valid=0
 for key,d in runs.items():
  if not d.get('verified'):
   print('Check',key,d.get('mismatch',d.get('error')));continue
  valid+=1
  for k,v in d['args'].items():
   if k in out:out[k].setdefault(v,[]).append(key)
   if k in misc:misc[k].append(key)
 missing=[k+'='+v for k,vs in out.items() for v,ls in vs.items() if not ls]+[k for k,ls in misc.items() if not ls]
 p=HERE/'Work/qa/capture_runs.json';p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(json.dumps(dict(verified=valid,total=len(runs),missing=missing,values=out,args=misc,errors=failed,runs=list(runs.values())),ensure_ascii=False,indent=2),encoding='utf-8')
 print('Verified',valid,'of',len(runs),'failed launches',len(failed),'frames',a.check_frames)
 print('Remaining',*missing)
if __name__=='__main__':main()

