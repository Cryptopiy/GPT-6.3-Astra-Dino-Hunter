"""Everything that depends on the grove, in the right order. Run it after a change of reserve.py, of the trails or of the terrain masks.

    python Assets/trees/replant.py
Then import T_SplatD:  python Tools/ue.py cmdlet DinoImport --gpu -Manifest=Assets/ground/import.json -Only=T_SplatD
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for step in (["Assets/ground/paths.py"], ["Assets/trees/reserve.py"], ["Assets/rocks/trace.py"], ["Assets/ground/paths.py", "--splat"]):
    print(">", *step, flush=True)
    subprocess.run([sys.executable, "Tools/guard.py", "1.6", "--", sys.executable, *step], cwd=ROOT, check=True)
