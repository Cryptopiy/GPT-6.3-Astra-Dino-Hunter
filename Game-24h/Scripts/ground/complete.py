"""Resume the ground kit on the shared machine. One measured process at a time."""
from pathlib import Path
import sys, subprocess, os
ROOT=Path(__file__).absolute().parents[2]
sys.path.insert(0,str(ROOT/"Tools"))
from localbuild import Slot, resources, base_env
targets=["Giant_A","Ledge_A","Drift_A","Boulder_D","FallenTrunk_B","RotLog_B","Stone_B","Stone_C"]
for name in sys.argv[1:] or targets:
    code='rocks' if name.split('_')[0] in ('Boulder','Giant','Ledge','Stone','Cobbles') else 'wood'
    with Slot("gpu","ground "+name):
        resources(required=6.5,vram=4550,disk=18)
        print(name,flush=True)
        rc=subprocess.run([sys.executable,'Scripts/ground/'+code+'.py',name],cwd=ROOT,env=base_env()).returncode
        if rc: sys.exit(rc)
