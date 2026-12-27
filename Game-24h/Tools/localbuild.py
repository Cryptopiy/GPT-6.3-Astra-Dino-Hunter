"""Build the main project using the installed UnrealBuildTool, keeping build logs in Work.
Usage: python Tools/localbuild.py editor|game [Development|Shipping]"""
import sys, os, subprocess as sp, shutil, json, time, argparse, datetime
from pathlib import Path
from slot import ROOT, Slot, commit_free_gb, our_gb

ENG = (Path(__import__('os').environ.get('UE_ROOT', 'C:/Program Files/Epic Games/UE_5.8')) / 'Engine')
DOT = ENG/'Binaries/ThirdParty/DotNet/10.0/win-x64'
U = ENG/'Binaries/DotNET/UnrealBuildTool/UnrealBuildTool.exe'
A = ENG/'Binaries/DotNET/AutomationTool/AutomationTool.exe'
D = ROOT/'Work/build'
P = ROOT/'DinoHunter.uproject'
local = ROOT/'Tools/LocalBuildPaths.cs'
dll = D/'LocalBuildPaths.dll'
def resources(required=7, vram=1024, disk=16, free=8):
    t = json.loads((ROOT/'ASTRA_STATUS.json').read_text(encoding='utf-8-sig')) if (ROOT/'ASTRA_STATUS.json').exists() else {}
    v = int(sp.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits']).strip())
    avail,our,w = commit_free_gb(),our_gb(fresh=True),shutil.disk_usage(ROOT).free/2**30
    print('Timer',t.get('remaining'),f'VRAM {v} MiB free, commit available {avail:.2f} GiB, project {our:.2f} GiB, disk free {w:.2f} GiB',flush=True)
    if v < vram or w < disk: raise SystemExit('Not enough resources.')   # memory is booked by slot.py at the shared desk
def base_env():
    for d in (D, D/'tmp',D/'Saved',D/'Logs',D/'UBA'): d.mkdir(exist_ok=True,parents=True)
    return dict(os.environ, TEMP=str(D/'tmp'), TMP=str(D/'tmp'), UBA_ROOT=str(D/'UBA'),
        MSYS_NO_PATHCONV='1', VSLANG='1033', DOTNET_NOLOGO='1', DOTNET_CLI_HOME=str(D),
        DOTNET_CLI_TELEMETRY_OPTOUT='1', uebp_LogFolder=str(D/'Logs'), uebp_EngineSavedFolder=str(D/'Saved'), OMP_NUM_THREADS='4', OPENBLAS_NUM_THREADS='4')
def env():
    e=base_env()
    if not dll.is_file() or dll.stat().st_mtime < local.stat().st_mtime:
        csc=next(DOT.glob('sdk/10.*/Roslyn/bincore/csc.dll'))
        framework=next(DOT.glob('packs/Microsoft.NETCore.App.Ref/10.*/ref/net10.0'))
        args=[DOT/'dotnet.exe',csc,'-nologo','-t:library','-out:'+str(dll),local]
        args+=['-r:'+str(framework/(x+'.dll')) for x in ('System.Runtime','System.Reflection','System.Reflection.Extensions','System.Console','System.IO.FileSystem','System.Collections')]
        sp.run(args,env=e,check=True)
    e.update(DOTNET_STARTUP_HOOKS=str(dll), DINO_BUILD_SAVED=str(D/'Saved'))
    return e
def run(args,log,e):
    start=time.monotonic()
    with (D/(log+'.txt')).open('wb') as l:
        proc=sp.Popen(list(map(str,args)),cwd=ROOT,env=e,stdout=sp.PIPE,stderr=sp.STDOUT,stdin=sp.DEVNULL,creationflags=sp.CREATE_NO_WINDOW)
        for line in proc.stdout:
            l.write(line); l.flush(); print(line.decode('utf-8',errors='replace').rstrip(),flush=True)
        rc=proc.wait()
    print(f'{log} exit {rc}, {time.monotonic()-start:.1f} s',flush=True)
    return rc
def build(target,conf='Development',extra=()):
    name='DinoHunterEditor' if target=='editor' else 'DinoHunter'
    with Slot('build',name):
        for left in range(60,-1,-1):   # a compile needs 1.3 GB per action; wait for that much instead of giving up
            try: resources(required=4); break
            except SystemExit:
                if not left: raise
                time.sleep(8)
        args=[U,name,'Win64',conf,'-Project='+str(P),'-WaitMutex','-NoHotReload','-NoUBA',f'-MaxParallelActions={max(3,min(8,int((commit_free_gb()-8)/1.3)))}','-Log='+str(D/(name+'.log')),*extra]
        import pch_store
        if conf=='Development': pch_store.before(target)
        rc=run(args,target,env())
        if rc==0 and conf=='Development': pch_store.after(target)
        return rc
if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('target',choices=['editor','game'])
    args.add_argument('config',nargs='?',default='Development')
    a=args.parse_args()
    sys.exit(build(a.target,a.config))

