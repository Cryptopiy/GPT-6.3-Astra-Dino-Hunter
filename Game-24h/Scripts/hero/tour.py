"""python Scripts/hero/tour.py <out> <v1|v2..> [step] [res]: tour of a variant list in the packaged game"""
import sys,json,subprocess,shutil,re,copy; from pathlib import Path
sys.path[:0]=['Scripts/hero','Work/hero/f']; import b_sets as B, a_sets as A, importlib
R=Path('.').resolve()
def ready(S,still=True):
    S=json.loads(json.dumps(S)); S['forest']=str(R/'Content'/S['forest']).replace('\\','/')
    if still and 'camera' in S: S['camera']['keys']=S['camera']['keys'][:1]; S['camera']['handheld']=0
    for q in S['animals']: q.pop('_z',None)
    return S
def run(L,out,step=4.,res='1920x1080',exe='Work/autbuild/Windows/DinoHunter.exe',extra=()):
    """L = [(name, set, number of pictures)]"""
    out=(R/out); out.mkdir(parents=True,exist_ok=True); p=lambda n:str(out/n).replace('\\','/')
    for f in out.glob('_s_*'): f.unlink()
    (out/'_sets.json').write_text(json.dumps({n:ready(s) for n,s,_ in L}),encoding='utf-8')
    S=[dict(name=n if k==0 else f'{n}_{k}',cmd=['dino.Set '+n] if k==0 else []) for n,_,c in L for k in range(c)]; (out/'_tour.json').write_text(json.dumps(dict(shots=S)))
    sb=__import__('os').environ.get('SB'); who=['--sb',sb] if sb else ['--packaged','--exe',str(R/exe)]
    cmd=[sys.executable,'Tools/game.py',*who,'--timeout','1200','--show','12','--','-Scene=Showcase','-Set='+L[0][0],'-SetFile='+p('_sets.json'),'-LookTour='+p('_tour.json'),'-Seed=7','-HUD=0','-Res='+res,'-FPS=30','-Warmup=5','-ShotEvery=%g'%step,'-Seconds=%.2f'%(step*(len(S)-1)+.1),'-Shot='+p('_s.png'),*extra]
    r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace'); print(r.stdout[-2500:]); F=[]
    for i,s in enumerate(S):
        f=out/f'_s_{i:03d}.png'
        if f.exists(): shutil.move(f,out/(s['name']+'.png')); F.append(str(out/(s['name']+'.png')))
        else: print('missing',s['name'])
    if F: subprocess.run([sys.executable,'Tools/sheet.py',str(out/'sheet.png'),'--w','900','--cols','3']+F)
if __name__=='__main__':
    V=importlib.import_module('variants'); run(getattr(V,sys.argv[2])(),sys.argv[1],float(sys.argv[3]) if len(sys.argv)>3 else 4.,sys.argv[4] if len(sys.argv)>4 else '1920x1080')
