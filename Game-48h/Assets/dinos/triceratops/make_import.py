"""Writes import.json for DinoImport: textures, material instances and skeletal meshes of the adult and the variants that exist."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
B = "Assets/build/dinos/triceratops/"
G = "/Game/Dinos/Triceratops/"
C = "/Game/Dinos/Common/"
A = [{"type": "texture", "src": "Assets/build/dinokit/T_HideDetail_N.png", "path": "/Game/Dinos/Common/T_HideDetail_N", "kind": "normal"}]
KIND = {"D": "hero", "N": "normal", "M": "masksbc7", "R": "masksbc7"}
PAR = {"D": "Color", "N": "Normal", "M": "Mask", "R": "Region"}
for tag, mass, iris in (("", 7800, [0.22, 0.088, 0.017, 0.52]), ("_Juvenile", 620, [0.51, 0.219, 0.046, 0.52]), ("_OldBull", 8900, [0.24, 0.102, 0.025, 0.48])):
    if not (ROOT / B / f"SK_Triceratops{tag}_LOD0.dmesh").exists():
        continue
    for s in ("Head", "Body", "Mouth"):
        for k in "DNMR":
            A.append({"type": "texture", "src": f"{B}T_Triceratops{tag}_{s}_{k}.png", "path": f"{G}T_Triceratops{tag}_{s}_{k}", "kind": KIND[k]})
        A.append({"type": "instance", "path": f"{G}MI_Triceratops{tag}_{s}", "parent": C + "M_DinoSkin", "textures": {PAR[k]: f"{G}T_Triceratops{tag}_{s}_{k}" for k in "DNMR"} | {"Detail": C + "T_HideDetail_N"},
                  "vectors": {"Look": [60 if s == "Body" else 40, 0.45, 1.0, 0.2 if s != "Mouth" else 0.6], "Var1": [0.72, 0.42, 0.20, 1.12], "Var2": [0.40, 0.10, 0.06, 0.78], "Var3": [0.85, 0.80, 0.72, 1.55]}})
    A.append({"type": "instance", "path": f"{G}MI_Triceratops{tag}_Eye", "parent": C + "M_DinoEye", "vectors": {"Iris": iris, "IrisInner": [0.106, 0.036, 0.008, 1], "Sclera": [0.037, 0.013, 0.007, 1], "Shape": [0.348, 0.084, 1.16, 0.93] if tag == "_Juvenile" else [0.31, 0.094, 1.94, 0.59]}})
    A.append({"type": "skeletal", "src": f"{B}SK_Triceratops{tag}_LOD0.dmesh", "lods": [f"{B}SK_Triceratops{tag}_LOD{i}.dmesh" for i in (1, 2)], "hit": f"{B}SK_Triceratops{tag}_Hit.dmesh", "mass": mass,
              "path": f"{G}SK_Triceratops{tag}", "nanite": {},
              "materials": {"head": f"{G}MI_Triceratops{tag}_Head", "body": f"{G}MI_Triceratops{tag}_Body", "mouth": f"{G}MI_Triceratops{tag}_Mouth", "eye": f"{G}MI_Triceratops{tag}_Eye"}})
(Path(__file__).parent / "import.json").write_text(json.dumps({"assets": A}, indent=1))
print(len(A), "entries")
