"""Card and material of the camp fire.   python Assets/game/build.py   then DinoImport -Manifest=Assets/game/import.json"""
import json
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
from dmesh import save

# A card 1.7 m wide and 1.9 m tall, normal +X, foot at the origin.
W, H = 170.0, 190.0
pos = np.array([[0, -W / 2, 0], [0, W / 2, 0], [0, W / 2, H], [0, -W / 2, H]], np.float32)
uv = np.array([[0, 1], [1, 1], [1, 0], [0, 0]], np.float32)
save(ROOT / "Assets/build/game/fire_card.dmesh", pos=pos, nrm=np.tile([1, 0, 0], (4, 1)).astype(np.float32), uv0=uv, tri=np.array([[0, 1, 2], [0, 2, 3]], np.uint32), mat=np.zeros(2, np.uint16), slots=["fire"])
M = {"assets": [
    {"type": "material", "path": "/Game/Camp/Fire/M_CampFire", "model": "MSM_Unlit",
     "props": {"BlendMode": "BLEND_AlphaComposite", "TwoSided": True, "bEnableResponsiveAA": True, "bUseEmissiveForDynamicAreaLighting": False},
     "nodes": {
         "uv": {"class": "TextureCoordinate", "props": {"CoordinateIndex": 0}},
         "time": {"class": "Time"},
         "level": {"scalar": "Level", "default": 1.0},
         "glow": {"scalar": "Glow", "default": 40.0},
         "smoke": {"scalar": "SmokeLight", "default": 1.0},
         "wind": {"scalar": "WindSide", "default": 0.0},
         "phase": {"scalar": "Phase", "default": 0.0},
         "fire": {"custom": "float4 F = DinoCampFire(UV, Time, Level, float2(Wind, 0), Phase); OutA = F.a; return F.rgb * Glow + F.a * Smoke;",
                  "include": ["/DinoHunter/DinoCampFire.ush"], "out": "float3", "outs": {"OutA": "float"},
                  "in": {"UV": "uv", "Time": "time", "Level": "level", "Glow": "glow", "Smoke": "smoke", "Wind": "wind", "Phase": "phase"}}},
     "pins": {"EmissiveColor": "fire", "Opacity": "fire.OutA"}},
    {"type": "mesh", "src": "Assets/build/game/fire_card.dmesh", "path": "/Game/Camp/Fire/SM_FireCard", "materials": {"fire": "/Game/Camp/Fire/M_CampFire"}, "collision": "none"},
]}
(ROOT / "Assets/game/import.json").write_text(json.dumps(M, indent=1), encoding="utf-8")
print("ok")
