"""Ochre crest and flank variants. Amber eyes have round pupils."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from dinos.common.manifest import manifest

manifest("Parasaurolophus",{
    "":([.309,.105,.024,.50],[.129,.048,.009,1.],[.046,.026,.015,1.],[.325,.091,1.06,.93]),
    "_Juvenile":([.478,.207,.037,.45],[.190,.062,.015,1.],[.061,.035,.017,1.],[.36,.097,1.05,1.03])
},colors=[[.94,.697,.492,.96],[.58,.651,.432,.82],[1.21,.911,.68,1.28]],detail=(29,54,.43))
