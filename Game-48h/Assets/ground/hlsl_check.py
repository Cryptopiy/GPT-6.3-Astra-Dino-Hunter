"""Fast syntax check and instruction statistics of the ground shader with the dxc of the Windows SDK, without Unreal.
    python Assets/ground/hlsl_check.py
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
O = ROOT / "_scratch/ground/hlsl"
O.mkdir(parents=True, exist_ok=True)
DXC = sorted(Path("C:/Program Files (x86)/Windows Kits/10/bin").glob("*/x64/dxc.exe"))[-1]


def inline(f, seen):
    p = ROOT / "DinoHunter/Shaders" / Path(f).name
    if p in seen: return ""
    seen.add(p)
    return re.sub(r'#include "([^"]+)"', lambda m: inline(m[1], seen), p.read_text(encoding="utf-8").replace("#pragma once", "")) + "\n"


HEAD = """
#define IS_NANITE_PASS 1
#define NUM_TEX_COORD_INTERPOLATORS 1
struct FMaterialPixelParameters { float3 WorldPosition_DDX, WorldPosition_DDY; float2 TexCoords_DDX[1], TexCoords_DDY[1]; };
struct FV { SamplerState MaterialTextureBilinearWrapedSampler, MaterialTextureBilinearClampedSampler; };
SamplerState W_ : register(s0), C_ : register(s1);
static const FV View = { W_, C_ };
float2 DDX(float2 a) { return ddx(a); } float2 DDY(float2 a) { return ddy(a); } float3 DDX(float3 a) { return ddx(a); } float3 DDY(float3 a) { return ddy(a); }
float4 UnpackNormalMap(float4 t) { return t; }
"""
ARGS = "Texture2D SA, SB, SC, SD, NT, HT, TR, RP; Texture2DArray HA, CA, NA;\ncbuffer B { float4 Map, Env, Leaf, Misc, Win, Tune, Tune2, RipWin; float3 Cam; float Time; };\n"
C = "P, VN, Cam, Map, Env, Leaf, Misc, Win, SA, SB, SC, SD, NT, HT, HA, TR, Tune, Tune2"
MAIN = f"""
struct OO {{ float4 A : SV_Target0; float4 B : SV_Target1; float4 C : SV_Target2; }};
OO MainPS(float3 P : A0, float3 VN : A1, float3 X : A2, float3 Y : A3) {{
 FMaterialPixelParameters Px = (FMaterialPixelParameters)0; Px.WorldPosition_DDX = X; Px.WorldPosition_DDY = Y;
 float3 N = 0; float R = 0, Ao = 0, S = 0; OO O;
 O.A = float4(DHG_Surface(Px, {C}, CA, NA, RP, RipWin, Time, N, R, Ao, S), 1); O.B = float4(N, R); O.C = float4(Ao, S, 0, 0); return O; }}
float4 MainD(float3 P : A0, float3 VN : A1) : SV_Target {{ return DHG_Displacement({C}); }}
float4 MainF(float3 P : A0, float3 VN : A1, float3 X : A2, float3 Y : A3, float2 UV : A4) : SV_Target {{
 FMaterialPixelParameters Px = (FMaterialPixelParameters)0; Px.WorldPosition_DDX = X; Px.WorldPosition_DDY = Y; float3 N = 0; float R = 0, Ao = 0, S = 0;
 return float4(DHF_Surface(Px, P, UV, Cam, Env, Leaf, Tune, SA, SB, CA, NA, NT, N, R, Ao, S), R) + float4(N, Ao + S); }}
"""
f = O / "t.hlsl"
SEEN = set()
f.write_text(HEAD + inline("DinoGround.ush", SEEN) + inline("DinoFar.ush", SEEN) + ARGS + MAIN, encoding="utf-8")
for e in ("MainPS", "MainD", "MainF"):
    p = subprocess.run([str(DXC), "-T", "ps_6_6", "-E", e, "-HV", "2021", str(f), "-Fc", str(O / f"{e}.txt")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(e, "OK" if p.returncode == 0 else "FAILED")
    print((p.stdout + p.stderr)[:3000])
    if p.returncode == 0:
        t = (O / f"{e}.txt").read_text()
        print("  lines", t.count("\n"), "samples", {k: len(re.findall(r"@dx\.op\." + k + r"\.", t)) for k in ("sampleLevel", "sampleGrad", "sample")})
