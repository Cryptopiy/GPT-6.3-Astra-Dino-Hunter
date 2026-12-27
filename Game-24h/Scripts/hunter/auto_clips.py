"""Test clips of the autopilot hunter, with a sheet and a second by second table of what is really on the screen.
    python Scripts/hunter/auto_clips.py out_folder name[,name...] [--exe path] [--seconds 40] [--seed N] [--extra "-X=1"]
    python Scripts/hunter/auto_clips.py out_folder a,b,c:12,d --many    all scenes in ONE start (name:seed = another seed), 36 s each: use this one
    python Scripts/hunter/auto_clips.py out_folder name --read        (table again, no run)
Table: d m to the animal, yaw deg beside the middle, share of the body that is open to the eye, leaf = leaves within 1.3 m of the lens."""
import subprocess, sys, json, re, argparse, os
from pathlib import Path
R=Path(__file__).resolve().parents[2]; os.chdir(R); NW=0x08000000
C={
 'trex':'-Species=TRex -Count=1 -Distance=60 -Place=OldForest -Hour=22 -Weather=Storm -Season=Summer -Seed=7',
 'tri':'-Species=Triceratops -Count=3 -Distance=60 -Place=River -Hour=17 -Season=Autumn -Seed=7',
 'para':'-Species=Parasaurolophus -Count=4 -Distance=80 -Place=Lake -Hour=6.5 -Season=Summer -Seed=3',
 'galli':'-Species=Gallimimus -Count=8 -Distance=90 -Place=Meadow -Hour=9 -Season=Spring -Seed=5',
 'deino':'-Species=Deinonychus -Count=3 -Distance=35 -Place=AspenSlope -Hour=9 -Season=Autumn -Seed=5',
 'deinostalk':'-Species=Deinonychus -Count=3 -Distance=30 -Place=AspenSlope -Hour=9 -Season=Autumn -Seed=5 -AutoPlay=Stalk',
 'anky':'-Species=Ankylosaurus -Count=1 -Distance=55 -Place=Ledges -Hour=11 -Season=Summer -Seed=4',
 'ankyw':'-Species=Ankylosaurus -Count=1 -Distance=55 -Place=Stream -Hour=11 -Season=Winter -Weather=Snow -Seed=4',
 'pachy':'-Species=Pachycephalosaurus -Count=2 -Distance=60 -Place=Ledges -Hour=16 -Season=Summer -Seed=6',
 'trexday':'-Species=TRex -Count=1 -Distance=70 -Place=Meadow -Hour=18.5 -Weather=Clear -Season=Summer -Seed=11',
}
DO='Walk Search Glass Follow Stalk Watch Adjust Setup Shoot After Trail Overlook Approach Trophy Hide Danger Reload'.split()
def table(o,n,log,events=None):
    if events is None: events=json.loads((o/f'{n}.events.json').read_text(encoding='utf-8'))['events']
    E=[e for e in events if e['type'] in('stage','shot','hit','miss','player_hurt','player_death','attack','trail') or e['type'].startswith('mind_rush') or e['type'].startswith('mind_charge')]
    rows=[]
    for l in log.splitlines():
        m=re.search(r'\[eye\] ([\d.]+) do (\d+) d ([\d.]+) yaw (-?[\d.]+) pitch (-?[\d.]+) fov ([\d.]+) share (-?[\d.]+) screen (-?[\d.]+) aim ([\d.]+) scoped (\d) leaf ([\d.]+) speed ([\d.]+) look (-?[\d.]+) alarm (\d) v ([\d.]+) alive (\d) loaded (\d)',l)
        if m: rows.append([float(x) for x in m.groups()])
    out=[]; seen=[r for r in rows if r[6]>=.3]; T=max(1,len(rows))
    out.append(f"{n}: first seen (share>=.3) {seen[0][0] if seen else '-'} s, on screen {100*len(seen)/T:.0f} %, leaves at the lens (>.5) {100*sum(r[10]>.5 for r in rows)/T:.0f} %, looks below -18 deg {100*sum(r[12]<-18 for r in rows)/T:.0f} %")
    out.append('shots '+' '.join(f"{e['t']:.1f}" for e in E if e['type']=='shot')+' hits '+' '.join(f"{e['t']:.1f}" for e in E if e['type']=='hit'))
    k=0
    for s in range(int(max([r[0] for r in rows] or [0]))+1):
        q=[r for r in rows if s<=r[0]<s+1]
        if not q: continue
        a=q[len(q)//2]; txt=[]
        while k<len(E) and E[k]['t']<s+1: e=E[k]; txt.append((e.get('data') or {}).get('autopilot') or e['type']); k+=1
        out.append(f"{s:3d} {DO[int(a[1])]:9s} d{a[2]:5.0f} yaw{a[3]:6.0f} share {max(r[6] for r in q):.2f} {'SCOPE' if a[9] else 'aim%.1f'%a[8]} leaf {max(r[10] for r in q):.1f} walk {a[11]:.1f} look {a[12]:4.0f} alarm {int(a[13])} v{a[14]:.1f} {'' if a[15] else 'DEAD'} L{int(a[16])} | "+'; '.join(txt))
    return '\n'.join(out)
def many(o,names,a):
    J=[]
    for x in names:
        n,_,s=x.partition(':'); l='-Scene=Hunt '+C[n]
        if 'AutoPlay' not in l: l+=' -AutoPlay=Hunt'
        if s: l=re.sub(r'-Seed=\d+',f'-Seed={s}',l)
        J.append((n+('_'+s if s else ''),l+' -Camera=Player'))
    S=float(a.seconds); fps=int(a.fps); (o/'jobs.txt').write_text('\n'.join(f'{S:g}|{k}|{v}' for k,v in J),encoding='utf-8'); v=o/'s.mp4'
    if not a.read:
        if v.exists(): v.unlink()
        p=subprocess.run([sys.executable,'Tools/game.py','--packaged','--exe',str(R/a.exe).replace(chr(92),'/'),'--timeout','1500','--log','--']+J[0][1].split()+['-HUD=0','-Warmup=1','-AIProbe','-AutoLog','-dpcvars=r.Streaming.PoolSize=900,r.Shadow.Virtual.MaxPhysicalPages=1536,r.Nanite.Streaming.StreamingPoolSize=300',f'-Seconds={S*len(J)+5:.0f}',f'-Res={a.res}',f'-FPS={fps}',f'-Record={a.out}/s.mp4']+a.extra.split(),capture_output=True,text=True,errors='replace',creationflags=NW)
        (o/'s.log').write_text(p.stdout+p.stderr,encoding='utf-8')
        if not v.exists(): print('FAILED',(p.stdout+p.stderr)[-1500:]); return
    cur=None; L={}
    for l in (o/'s.log').read_text(encoding='utf-8').splitlines():
        m=re.search(r'event (\S+) (.*?) at frame (-?\d+) \(.*?\) ?(\{.*\})?',l)
        if m and m[1]=='probe': cur=json.loads(m[4])['scene']; L[cur]=[int(m[3])/fps,[],[]]; continue
        if not cur: continue
        L[cur][1].append(l)
        if m:
            try: d=json.loads(m[4] or '{}')
            except ValueError: d={}
            L[cur][2].append(dict(type=m[1],t=int(m[3])/fps-L[cur][0],data=d))
    for k,(t0,lines,ev) in L.items():
        t=table(o,k,'\n'.join(lines),ev); (o/f'{k}.txt').write_text(t,encoding='utf-8'); print(t,'\n',flush=True)
        sheet(v,o/f'{k}.jpg',[t0+x+.5 for x in range(int(S)-1)],480,6,t0)
def sheet(mp4,jpg,times=None,w=480,cols=5,t0=0):
    import cv2, numpy as np
    c=cv2.VideoCapture(str(mp4)); f=c.get(cv2.CAP_PROP_FPS); n=int(c.get(cv2.CAP_PROP_FRAME_COUNT)); im=[]
    for t in (times or [x+.5 for x in range(int(n/f))]):
        c.set(cv2.CAP_PROP_POS_FRAMES,int(t*f)); ok,x=c.read()
        if not ok: break
        x=cv2.resize(x,(w,w*x.shape[0]//x.shape[1]),interpolation=cv2.INTER_AREA); cv2.putText(x,f'{t-t0:g}',(6,24),0,.8,(0,0,0),4); cv2.putText(x,f'{t-t0:g}',(6,24),0,.8,(0,255,255),2); im.append(x)
    while len(im)%cols: im.append(np.zeros_like(im[0]))
    cv2.imwrite(str(jpg),np.vstack([np.hstack(im[i:i+cols]) for i in range(0,len(im),cols)]),[1,88])
if __name__=='__main__':
    if sys.argv[1]=='sheet':      # sheet clip.mp4 out.jpg from to step [width] [columns]
        import numpy as np; a=sys.argv; sheet(a[2],a[3],list(np.arange(float(a[4]),float(a[5])+1e-6,float(a[6]))),int(a[7]) if len(a)>7 else 480,int(a[8]) if len(a)>8 else 5); sys.exit()
    ap=argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('names'); ap.add_argument('--exe',default='Work/autbuild/Windows/DinoHunter.exe'); ap.add_argument('--seconds',default='40'); ap.add_argument('--seed'); ap.add_argument('--res',default='1280x720'); ap.add_argument('--extra',default=''); ap.add_argument('--many',action='store_true'); ap.add_argument('--fps',default='24'); ap.add_argument('--read',action='store_true'); ap.add_argument('--sfps',default='30',help='frames per second of single starts; 60 = the same hunt as a real clip')
    a=ap.parse_args(); o=R/a.out; o.mkdir(parents=True,exist_ok=True)
    if a.many: many(o,a.names.split(','),a); sys.exit()
    for n in a.names.split(','):
        key=n; args=C[n]
        if a.seed: args=re.sub(r'-Seed=\d+',f'-Seed={a.seed}',args); key=f'{n}_{a.seed}'
        if not a.read:
            if 'AutoPlay' not in args: args+=' -AutoPlay=Hunt'
            p=subprocess.run([sys.executable,'Tools/game.py','--packaged','--exe',str(R/a.exe).replace(chr(92),'/'),'--timeout','600','--log','--','-Scene=Hunt']+args.split()+['-Camera=Player','-HUD=0','-AutoLog',f'-Seconds={a.seconds}',f'-Res={a.res}',f'-FPS={a.sfps}',f'-Record={a.out}/{key}']+a.extra.split(),capture_output=True,text=True,errors='replace',creationflags=NW)
            (o/f'{key}.log').write_text(p.stdout+p.stderr,encoding='utf-8')
            if not (o/f'{key}.mp4').exists(): print(key,'FAILED',(p.stdout+p.stderr)[-1500:]); continue
            sheet(o/f'{key}.mp4',o/f'{key}.jpg')
        t=table(o,key,(o/f'{key}.log').read_text(encoding='utf-8')); (o/f'{key}.txt').write_text(t,encoding='utf-8'); print(t,'\n',flush=True)
