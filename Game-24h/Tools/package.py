"""Package the integrated project into Build/Windows using local UE caches.
    python Tools/package.py [--no-build] [--iterate] [--config Development]
    Use --folder Work/testbuild for a separate staged build.
"""
import argparse, sys, os, shutil, datetime, hashlib, time
from pathlib import Path
from localbuild import A, U, D, ROOT, P, env, run, resources, Slot, build

def shader_stamp():
    # UE legacy iteration can retain an old material shader when the external
    # .ush included through its Custom expression changes without a new .uasset.
    h=hashlib.sha256()
    for f in sorted((ROOT/'Shaders').rglob('*')):
        if f.is_file() and f.suffix.lower() in ('.ush','.usf'):
            h.update(str(f.relative_to(ROOT)).encode())
            h.update(f.read_bytes())
    return h.hexdigest()

def preserve_player_saves(stage,backup=False,items=None):
    target=(stage/'Windows/DinoHunter/Saved').resolve()
    if not target.is_relative_to(stage): raise ValueError(target)
    result=[]
    if backup:
        stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        for f in (target/'SaveGames').rglob('*.sav'):
            if not f.resolve().is_relative_to(target): raise ValueError(f)
            copy=D/'player_backups'/stamp/f.relative_to(target)
            copy.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(f,copy)
            if copy.read_bytes()!=f.read_bytes(): raise OSError('save backup verification failed')
            result.append((f,copy))
    else:
        for f,copy in (items or []):
            if not f.exists():
                f.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(copy,f)
    return result

def package(cfg, out, iterate, skipcook=False):
    stage=(ROOT/out).resolve()
    if not stage.is_relative_to(ROOT.resolve()) or stage.resolve()==ROOT.resolve(): raise ValueError(stage)
    with Slot("ue","Cook and stage "+cfg):
        for left in range(90,-1,-1):   # the cook grows to about 11 GB: wait for the memory, keep the place in the queue
            try: resources(required=11, free=24); break
            except SystemExit:
                if not left: raise
                time.sleep(8)
        stamp=D/('cooked_'+cfg+'.sha256')
        value=shader_stamp()
        if iterate and (not stamp.exists() or stamp.read_text()!=value):
            print('Custom shaders changed since last verified cook, running full cook',flush=True)
            iterate=False
        from localstage import stage_scripts
        e=env()
        e["DINO_STAGE_SCRIPTS"]=str(stage_scripts())
        cache=(ROOT/"DDC").as_posix()
        e["UE-LocalDataCachePath"]=cache
        opts=f'-WaitMutex -DDC=InstalledNoZenLocalFallback -LocalDataCachePath="{cache}" -corelimit=9 -NoZenAutoLaunch -NoLiveCoding -NoSplash -NoP4'
        if iterate: opts+=' -legacyiterative'
        args=[A,'-noCompile','-WaitForUATMutex','BuildCookRun',f'-project={P}','-noP4','-platform=Win64',f'-clientconfig={cfg}',
              '-skipbuild', '-skipcook' if skipcook else '-cook','-stage',f'-stagingdirectory={stage}', '-pak', '-iostore', '-compressed',
              '-nodebuginfo','-unattended','-utf8output','-NoSubmit','-map=/Game/World/L_Reserve',f'-AdditionalCookerOptions={opts}']
        if iterate: args += ['-iterate','-legacyiterative']
        print('Staging at',stage,flush=True)
        existing=D/'package.txt'
        if existing.is_file():
            shutil.copyfile(existing,D/datetime.datetime.now().strftime('package_%m%d_%H%M%S.txt'))
        saves=preserve_player_saves(stage,True)
        try:
            rc=run(args,'package',e)
        finally:
            preserve_player_saves(stage,items=saves)
        if rc: return rc
        if not skipcook:stamp.write_text(value)
        exe=stage/'Windows/DinoHunter.exe'
        if not exe.is_file() or exe.stat().st_size==0: print('Bootstrap game executable missing:',exe); return 1
        print('Ready',exe,'%.3f GiB'%(sum(x.stat().st_size for x in exe.parent.rglob('*') if x.is_file())/2**30))
        return 0
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',choices=['Development','Shipping'],default='Development')
    parser.add_argument('--folder',default='Build')
    parser.add_argument('--iterate', action='store_true')
    parser.add_argument('--skipcook', action='store_true')
    parser.add_argument('--no-build',action='store_true')
    args=parser.parse_args()
    if not args.no_build:
        for target in ['editor','game']:
            rc=build(target,'Development' if target=='editor' else args.config)
            if rc: sys.exit(rc)
    sys.exit(package(args.config,args.folder,args.iterate,args.skipcook))
