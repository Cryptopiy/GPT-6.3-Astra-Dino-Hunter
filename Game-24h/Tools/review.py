"""Quick review of a real run. Gives the first occurrence of project-specific problems.
    python Tools/review.py [main | packaged | editor | package | relative/path.log]
"""
import re,sys
from pathlib import Path
from collections import Counter
import json
root=Path(__file__).absolute().parents[1]
def inspect(which,lines=6):
    file=root/({'main':'Work/logs/game_main.log','packaged':'Work/logs/game_packaged.log',
               'package':'Work/build/package.txt','editor':'Work/ued/editor.log'}.get(which,which))
    if not file.resolve().is_relative_to(root):raise ValueError(file)
    if not file.is_file():print('No log',file);return
    s=file.read_text(encoding="utf-8",errors="replace").splitlines()
    anomalies=Counter(); activity=[]
    for x in s:
        y=re.sub(r'^(\[[^]]*\]){1,2}','',x)
        if re.search(r'LogAutomationTest|LogHttp:|Missing cached shadermap|LogTemp: Error (test|with)|LogSlate:.*font|LogInit:.*Engine Version',y):continue
        if re.search(r': Error:|Fatal error|Unhandled Exception|Assertion failed|Ensure condition|would form a cycle|[Ff]ailed to compile|[Cc]an.t find file|[Mm]issing.*(/Game/|.uasset)|Failed to load.*/Game|LogDino\w*: Warning:',y):
            anomalies[y[:200]]+=1
        if re.search(r'LogDino(:|\w+:)|LogDinoImport: Display: created|Compilation|Cooked packages|ExitCode|AutomationTool exiting|CompilationResult|LogMaterial: Warning:',y):
            activity.append(y[:172])
    print(' '.join([file.name,str(len(s))+' lines',str(sum(anomalies.values()))+' issues.']))
    for k,n in anomalies.most_common(7):print(n,k)
    print(*(activity[-lines:]),sep='\n')
    if s:print(s[-1][:160])
if __name__=="__main__":
    print('Left',json.loads((root/'ASTRA_STATUS.json').read_text(encoding='utf-8-sig'))['remaining'])
    inspect(sys.argv[1] if len(sys.argv)>1 else 'main',int(sys.argv[2]) if len(sys.argv)>2 else 6)
    from slot import our_gb,commit_free_gb
    print('commit used %.2f of 20, free %.2f'%(our_gb(),commit_free_gb()))
