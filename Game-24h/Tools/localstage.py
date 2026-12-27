"""Build the installed staging scripts with the scratch ini under ProjectRoot.
The installed engine is read only. The local assembly is used only by this project's UAT process.
All intermediate files stay in Work/build/stage.
"""
from pathlib import Path
import os,subprocess
from localbuild import A,D,DOT,ENG,ROOT,base_env
SRC=ENG/'Source/Programs/AutomationTool/Scripts'
OUT=D/'stage'
TARGET=OUT/'AutomationScripts.Automation.dll'
def stage_scripts():
    OUT.mkdir(exist_ok=True,parents=True)
    inputs=sorted(p for p in SRC.rglob('*.cs') if not any(k in ('bin','obj') for k in p.parts))
    if TARGET.is_file() and all(p.stat().st_mtime < TARGET.stat().st_mtime for p in inputs+[Path(__file__)]):
        return TARGET
    csc=next(DOT.glob('sdk/10.*/Roslyn/bincore/csc.dll'))
    framework=next(DOT.glob('packs/Microsoft.NETCore.App.Ref/10.*/ref/net10.0'))
    # Compile against the exact runtime modules installed next to this engine distribution.
    refs={p.stem:p for p in framework.glob('*.dll')}
    for k in ['EpicGames.Core','EpicGames.Build','EpicGames.ProjectStore','EpicGames.Serialization',
              'EpicGames.UHT','EpicGames.OIDC','UnrealBuildTool','AutomationUtils.Automation',
              'Localization.Automation','Microsoft.VisualStudio.OLE.Interop','AWSSDK.S3','AWSSDK.Core',
              'Microsoft.Extensions.Logging','Microsoft.Extensions.Logging.Abstractions',
              'Microsoft.Extensions.Configuration.Abstractions','Microsoft.Extensions.DependencyInjection.Abstractions',
              'Newtonsoft.Json','Ionic.Zip.Reduced','Ionic.Zip','System.IO.Hashing','System.IO.Ports',
              'OneSky','System.Management','System.Drawing.Common','System.Security.Cryptography.Pkcs']:
        hits=list(A.parent.rglob(k+'.dll'))
        if not hits and k=='OneSky':hits=list((ENG/'Binaries/DotNET').glob(k+'.dll'))
        if hits:refs[k]=min(hits,key=lambda p:len(str(p)))
    import json
    manifest=json.loads(next(A.parent.rglob("AutomationScripts.Automation.deps.json")).read_text(encoding="utf-8-sig"))
    deps=manifest["targets"][manifest["runtimeTarget"]["name"]]
    wanted={Path(k).stem for x in deps.values() for k in x.get("runtime",{})}
    for path in sorted(A.parent.rglob("*.dll"),key=lambda p:len(str(p))):
        if path.stem in wanted and path.stem!="AutomationScripts.Automation":
            refs.setdefault(path.stem,path)
    for name in ['Microsoft.Build','Microsoft.Build.Framework','Microsoft.Build.Utilities.Core']:
        refs[name]=next(DOT.glob('sdk/10.*/'+name+'.dll'))
    info=OUT/'LocalInfo.cs'
    info.write_text('[assembly:System.Reflection.AssemblyVersion("5.8.0.0")]',encoding='utf-8')
    inputs.append(info)
    f=next(p for p in inputs if p.name=='CopyBuildToStagingDirectory.Automation.cs')
    tmp=OUT/f.name
    orig=f.read_text(encoding="utf-8-sig")
    look='DirectoryReference IntermediateDir = DirectoryReference.Combine(SC.EngineRoot, "Intermediate", "Build", "BuildCookRun");'
    if orig.count(look)!=1: raise RuntimeError("UE staging method changed. Check project staging location.")
    tmp.write_text(orig.replace(look,look.replace("SC.EngineRoot","SC.ProjectRoot")),encoding='utf-8')
    args=['-nologo','-t:library','-langversion:latest','-optimize+','-unsafe','-nullable:enable','-warn:0',
          '-out:'+str(TARGET)]
    args+=['-r:'+str(p) for p in refs.values()]
    args.extend(str(tmp if p==f else p) for p in inputs)
    rsp=OUT/'stage.rsp';rsp.write_text('\n'.join('"'+x+'"' for x in args),encoding='utf-8-sig')
    try:
        log=OUT/'compile.log'
        with log.open('wb') as l:
            r=subprocess.run([DOT/'dotnet.exe',csc,'@'+str(rsp)],cwd=ROOT,env=base_env(),stdout=l,stderr=subprocess.STDOUT)
        if r.returncode:
            print('\n'.join(log.read_text(encoding='utf-8',errors='replace').splitlines()[:8]))
            r.check_returncode()
    finally:
        tmp.unlink(missing_ok=True)
    print("Staging scripts",TARGET)
    return TARGET
if __name__=='__main__':stage_scripts()
