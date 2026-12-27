"""Writes Assets/rocks/import.json from what exists in Assets/build/rocks. python Assets/rocks/manifest.py"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
B = ROOT / "Assets/build/rocks"
R, W, C = "/Game/Foliage/Rocks/", "/Game/Foliage/Wood/", "/Game/Camp/"
FALLBACK = {"granite": "cliff", "moss": "rotten", "bark": "rotten"}
A = []


def tex(n):
    """Path of a texture set; a missing one falls back to a neighbour so that work can go on."""
    if not (B / f"tex/T_{n}_A.png").exists():
        n = FALLBACK.get(n, n)
    return R + f"T_{n}"


for f in sorted((B / "tex").glob("T_*_A.png")):
    n = f.stem[2:-2]
    A.append({"type": "texture", "src": f"Assets/build/rocks/tex/T_{n}_A.png", "path": R + f"T_{n}_A", "kind": "colora", "max": 2048, **({"wrap": "clamp"} if n == "endgrain" else {})})
    A.append({"type": "texture", "src": f"Assets/build/rocks/tex/T_{n}_N.png", "path": R + f"T_{n}_N", "kind": "normal", "max": 2048})

INC = ["/DinoHunter/DinoRock.ush"]
uv = lambda i: {"class": "TextureCoordinate", "props": {"CoordinateIndex": i}}
T = lambda p, n: {"texture": p, "default": n}
BASE = {"u0": uv(0), "u1": uv(1), "u2": uv(2), "vc": {"class": "VertexColor"}, "wp": {"class": "WorldPosition"},
        "rnd": {"class": "PerInstanceRandom"}, "g": {"mpc": "EnvGround"}, "leaf": {"mpc": "EnvLeaf"},
        "snowadd": {"scalar": "SnowAdd", "default": 0}, "wetadd": {"scalar": "WetAdd", "default": 0},
        "gg": {"custom": "return float4(saturate(G.x + W), G.y, saturate(G.z + S), G.w);", "out": "float4", "in": {"G": "g", "W": "wetadd", "S": "snowadd"}}}
VCF = {"vcf": {"custom": "return float4(C, A);", "out": "float4", "in": {"C": "vc", "A": "vc.A"}}}
USE = ["Nanite", "InstancedStaticMeshes"]
COMMON_IN = {"U0": "u0", "U1": "u1", "U2": "u2", "VC": "vcf", "Rnd": "rnd", "Wp": "wp", "Ground": "gg", "Leaf": "leaf"}


def surface(path, code, nodes, ins, pins=None, props=None, model=None, usage=USE, outs=None):
    n = {**BASE, **VCF, **nodes}
    n["m"] = {"custom": code, "include": INC, "out": "float3", "in": {**COMMON_IN, **ins},
              "outs": outs or {"OutN": "float3", "OutRough": "float", "OutAo": "float"}}
    m = {"type": "material", "path": path, "props": {"bTangentSpaceNormal": False, **(props or {})}, "usage": usage, "nodes": n,
         "pins": pins or {"BaseColor": "m", "Normal": "m.OutN", "Roughness": "m.OutRough", "AmbientOcclusion": "m.OutAo"}}
    if model:
        m["model"] = model
    A.append(m)


V4 = lambda n, d: {"vector": n, "default": d}
# vector parameters give rgb on output 0 and a on output "A"
def vec(nodes, ins, key, name, d):
    nodes[key] = V4(name, d)
    nodes[key + "4"] = {"custom": "return float4(C, A);", "out": "float4", "in": {"C": key, "A": key + ".A"}}
    ins[name] = key + "4"


# ------------------------------------------------------------------ M_Rock
n, i = {}, {}
vec(n, i, "pa", "PA", [0.5, 1.67, 1.0, 1.0])
vec(n, i, "pb", "PB", [0.90, 0.92, 0.94, 5.0])
vec(n, i, "pc", "PC", [0.5, 0.6, 0.80, 0.0])
for k, t in (("RockA", tex("granite") + "_A"), ("RockN", tex("granite") + "_N"), ("MossA", tex("moss") + "_A"), ("MossN", tex("moss") + "_N")):
    n[k.lower()] = T(k, t)
    i[k] = k.lower()
surface(R + "M_Rock", "return DR_Rock(Parameters, U0, U1, U2, VC, Rnd, Wp.xy, Ground, Leaf, PA, PB, PC, RockA, RockN, MossA, MossN, OutN, OutRough, OutAo);", n, i)

inst = lambda path, parent, **kw: A.append({"type": "instance", "path": path, "parent": parent, **kw})
inst(R + "MI_Boulder", R + "M_Rock", vectors={"PA": [0.5, 1.67, 1.0, 1.0]})
inst(R + "MI_Cobble", R + "M_Rock", vectors={"PA": [1.0, 1.67, 0.8, 0.6], "PB": [1.30, 1.27, 1.20, 5.0], "PC": [0.95, 0.2, 0.70, 0.0]})
inst(R + "MI_RiverStone", R + "M_Rock", vectors={"PA": [0.7, 1.67, 0.8, 0.0], "PB": [1.25, 1.23, 1.18, 5.0], "PC": [0.5, 0.35, 0.72, 0.0]})
inst(R + "MI_Cliff", R + "M_Rock", vectors={"PA": [0.27, 1.67, 1.1, 1.0], "PB": [0.80, 0.80, 0.80, 5.0], "PC": [0.5, 0.9, 0.84, 0.0]},
     textures={"RockA": tex("cliff") + "_A", "RockN": tex("cliff") + "_N"})
inst(R + "MI_Soot", R + "M_Rock", vectors={"PA": [0.8, 1.67, 1.0, 0.0], "PB": [0.80, 0.78, 0.76, 5.0], "PC": [0.6, 0.6, 0.82, 1.0]})

# ------------------------------------------------------------------ M_Wood
n, i = {}, {}
vec(n, i, "pa", "PA", [1.0, 1.67, 2.5, 1.67])
vec(n, i, "pb", "PB", [1.0, 1.0, 1.0, 1.0])
vec(n, i, "pc", "PC", [0.5, 1.0, 0.9, 0.9])
for k, t in (("Bark", "bark"), ("Bare", "driftwood"), ("Rot", "rotten"), ("Moss", "moss")):
    for s in "AN":
        n[(k + s).lower()] = T(k + s, tex(t) + "_" + s)
        i[k + s] = (k + s).lower()
surface(W + "M_Wood", "return DR_Wood(Parameters, U0, U1, U2, VC, Rnd, Wp.xy, Ground, Leaf, PA, PB, PC, BarkA, BarkN, BareA, BareN, RotA, RotN, MossA, MossN, "
        "OutN, OutRough, OutAo);", n, i)
inst(W + "MI_LogMossy", W + "M_Wood", vectors={"PB": [0.62, 0.52, 0.44, 1.0], "PC": [0.5, 1.0, 0.95, 1.6]})
inst(W + "MI_Driftwood", W + "M_Wood", vectors={"PB": [1.15, 1.20, 1.26, 1.2], "PC": [0.55, 0.8, 0.9, 1.1]})
inst(W + "MI_Stick", W + "M_Wood", vectors={"PA": [2.0, 2.2, 2.5, 1.67], "PB": [0.60, 0.55, 0.50, 0.8]})

# ------------------------------------------------------------------ M_Moss
n = {"tip": V4("Tip", [0.205, 0.232, 0.030, 1]), "mid": V4("Mid", [0.074, 0.093, 0.012, 1]), "deep": V4("Deep", [0.017, 0.021, 0.004, 1])}
surface(R + "M_Moss", "return DR_Shoot(Parameters, VC, Wp.xy, Ground, Leaf, Tip, Mid, Deep, OutN, OutRough, OutAo, OutSub);", n,
        {"Tip": "tip", "Mid": "mid", "Deep": "deep"},
        pins={"BaseColor": "m", "Normal": "m.OutN", "Roughness": "m.OutRough", "AmbientOcclusion": "m.OutAo", "SubsurfaceColor": "m.OutSub"},
        props={"TwoSided": True}, model="MSM_TwoSidedFoliage", outs={"OutN": "float3", "OutRough": "float", "OutAo": "float", "OutSub": "float3"})

# ------------------------------------------------------------------ M_SnowCap
n = {"off": {"custom": "return DR_CapOffset(U1.y, G.z);", "include": INC, "out": "float3", "in": {"U1": "u1", "G": "gg"}}}
surface(R + "M_SnowCap", "OutAo = 1; return DR_Cap(Parameters, U0, U1, Wp.xy, OutN, OutRough);", n, {},
        pins={"BaseColor": "m", "Normal": "m.OutN", "Roughness": "m.OutRough", "WorldPositionOffset": "off"},
        props={"MaxWorldPositionOffsetDisplacement": 25})

# ------------------------------------------------------------------ meshes
ROCKMAT = [("RiverStone", "MI_RiverStone"), ("Cobble", "MI_Cobble"), ("Gravel", "MI_Cobble"), ("Outcrop", "MI_Boulder"), ("Cliff", "MI_Cliff"), ("", "MI_Boulder")]
WOODMAT = [("Log", "MI_LogMossy"), ("Stump", "MI_LogMossy"), ("RootPlate", "MI_LogMossy"), ("Bark", "MI_LogMossy"), ("Branch", "MI_Stick"), ("", "MI_Driftwood")]
WOOD = ("Log", "Snag", "Drift", "DeadTree", "Stump", "Branch", "RootPlate", "Bark")
NOCOL = ("Gravel", "Cobble", "Branch", "Bark")
for f in sorted((B / "mesh").glob("SM_*.dmesh")):
    n = f.stem
    wood = any(n.startswith("SM_" + w) for w in WOOD)
    D = W if wood else R
    mi = next(m for k, m in (WOODMAT if wood else ROCKMAT) if n.startswith("SM_" + k))
    snow = n.endswith("_Snow")
    e = {"type": "mesh", "src": f"Assets/build/rocks/mesh/{f.name}", "path": D + n, "nanite": {"FallbackPercentTriangles": 0.04 if not snow else 0.2},
         "materials": {"rock": R + mi, "wood": W + mi, "moss": R + "M_Moss", "snow": R + "M_SnowCap"} if not wood else
                      {"wood": W + mi, "rock": R + "MI_Boulder", "moss": R + "M_Moss", "snow": R + "M_SnowCap"},
         "collision": "none" if snow or any(k in n for k in NOCOL) else "complex"}
    if snow or any(k in n for k in NOCOL):
        e["no_df"] = True
    A.append(e)

# ================================================================== camp
def prop(path, parent_name, tex_name, tiles, nstr, r_lo, r_hi, tint, metal=0, wear=1.4, stain=0.4, thin=0):
    inst(C + path, C + parent_name, vectors={"PA": [tiles, nstr, r_lo, r_hi], "PB": [*tint, metal], "PC": [wear, stain, 0, thin]},
         textures={"TA": tex(tex_name) + "_A", "TN": tex(tex_name) + "_N"})


for mname, model, extra in (("M_Prop", None, {}), ("M_Cloth", "MSM_TwoSidedFoliage", {"TwoSided": True})):
    n, i = {}, {}
    vec(n, i, "pa", "PA", [2.0, 1.0, 0.9, 0.7])
    vec(n, i, "pb", "PB", [1, 1, 1, 0])
    vec(n, i, "pc", "PC", [1.4, 0.4, 0, 0])
    for k, t in (("TA", tex("canvas") + "_A"), ("TN", tex("canvas") + "_N")):
        n[k.lower()] = T(k, t)
        i[k] = k.lower()
    pins = {"BaseColor": "m", "Normal": "m.OutN", "Roughness": "m.OutRough", "AmbientOcclusion": "m.OutAo", "Metallic": "m.OutMetal"}
    if model:
        pins.pop("Metallic")
        pins["SubsurfaceColor"] = "m.OutSub"
    surface(C + mname, "return DR_Prop(Parameters, U0, U1, VC, Wp.xy, Ground, PA, PB, PC, TA, TN, OutN, OutRough, OutAo, OutMetal, OutSub);", n, i, pins=pins, props=extra, model=model,
            outs={"OutN": "float3", "OutRough": "float", "OutAo": "float", "OutMetal": "float", "OutSub": "float3"})

prop("MI_Steel", "M_Prop", "steel", 6.7, 0.8, 0.46, 0.24, [1.45, 1.45, 1.45], 1, 1.4, 0.18)
prop("MI_Lantern", "M_Prop", "steel", 6.7, 0.8, 0.50, 0.27, [1.15, 1.10, 1.02], 1, 1.5, 0.35)
prop("MI_Brass", "M_Prop", "steel", 12, 0.6, 0.45, 0.28, [1.5, 1.08, 0.50], 1, 1.3, 0.4)
prop("MI_Leather", "M_Prop", "leather", 4.0, 1.0, 0.62, 0.42, [0.95, 0.80, 0.72], 0, 1.9, 0.5)
prop("MI_Thread", "M_Prop", "canvas", 8, 1.0, 0.9, 0.8, [3.6, 2.9, 3.4], 0, 1.1, 0.3)
prop("MI_Paper", "M_Prop", "paper", 5, 1.0, 0.95, 0.85, [0.78, 0.76, 0.80], 0, 1.0, 0.25)
prop("MI_Rope", "M_Prop", "planks", 9, 1.0, 0.95, 0.85, [1.45, 1.22, 0.86], 0, 1.2, 0.5)
prop("MI_EndOld", "M_Prop", "endgrain", 1, 1.0, 0.95, 0.8, [1.0, 0.98, 0.95], 0, 1.2, 0.3)
prop("MI_EndFresh", "M_Prop", "endgrain", 1, 1.0, 0.9, 0.75, [2.5, 1.9, 1.25], 0, 1.2, 0.3)
prop("MI_Canvas", "M_Cloth", "canvas", 2, 1.0, 0.92, 0.80, [0.80, 0.86, 1.05], 0, 1.7, 0.8, 0.30)
prop("MI_Waxed", "M_Cloth", "waxed", 2.5, 1.0, 0.72, 0.50, [0.72, 0.74, 0.70], 0, 2.1, 0.7, 0.0)

inst(W + "MI_Table", W + "M_Wood", vectors={"PA": [1.0, 2.0, 2.5, 1.67], "PB": [0.98, 0.96, 0.92, 1.0], "PC": [0.55, 0.85, 0.9, 0.9]}, textures={"BareA": tex("planks") + "_A", "BareN": tex("planks") + "_N"})
inst(W + "MI_LogSeat", W + "M_Wood", vectors={"PB": [0.62, 0.55, 0.46, 1.0], "PC": [0.6, 0.8, 0.9, 0.9]})
inst(W + "MI_Firewood", W + "M_Wood", vectors={"PA": [1.4, 2.2, 2.5, 1.67], "PB": [1.45, 1.05, 0.66, 1.0], "PC": [0.5, 0.0, 1.0, 0.9]})

# charred logs, coal and ash glow with custom primitive data 0 ("Glow", 0 = cold .. 1 = a good fire)
GLOW = {"glow": {"scalar": "Glow", "default": 0, "cpd": 0}, "time": {"class": "Time"}}
n, i = dict(GLOW), {}
vec(n, i, "pa", "PA", [2.0, 5.0, 2.5, 1.67])
vec(n, i, "pb", "PB", [1, 1, 1, 1.0])
vec(n, i, "pc", "PC", [0.4, 0.0, 1.0, 1.0])
for k, t in (("Bark", "planks"), ("Bare", "charred"), ("Moss", "moss")):
    for s_ in "AN":
        n[(k + s_).lower()] = T(k + s_, tex(t) + "_" + s_)
        i[k + s_] = (k + s_).lower()
n["em"] = {"custom": "return DR_Ember(Parameters, U0, U1, U2, VC, BareA, BareN, PA.y, Glow, Time);", "include": INC, "out": "float3",
           "in": {"U0": "u0", "U1": "u1", "U2": "u2", "VC": "vcf", "BareA": "barea", "BareN": "baren", "PA": "pa4", "Glow": "glow", "Time": "time"}}
PIN_E = {"BaseColor": "m", "Normal": "m.OutN", "Roughness": "m.OutRough", "AmbientOcclusion": "m.OutAo", "EmissiveColor": "em"}
surface(C + "M_Char", "return DR_Wood(Parameters, U0, U1, U2, float4(0, VC.g, VC.b, 0), Rnd, Wp.xy, Ground, Leaf, PA, PB, PC, BarkA, BarkN, BareA, BareN, BareA, BareN, MossA, MossN, OutN, OutRough, OutAo);", n, i, pins=PIN_E)
n, i = dict(GLOW), {}
vec(n, i, "pa", "PA", [4.0, 1.67, 1.6, 0.0])
vec(n, i, "pb", "PB", [0.40, 0.47, 0.66, 4.0])
vec(n, i, "pc", "PC", [1.1, 0.0, 0.95, 1.0])
for k, t in (("RockA", "paper_A"), ("RockN", "granite_N"), ("MossA", "moss_A"), ("MossN", "moss_N"), ("ChA", "charred_A"), ("ChN", "charred_N")):
    a_, b_ = t.split("_")
    n[k.lower()] = T(k, tex(a_) + "_" + b_)
    if k[:2] != "Ch":
        i[k] = k.lower()
n["em"] = {"custom": "return DR_Ember(Parameters, U0, U1, U2, float4(VC.rgb, VC.a * 0.45), ChA, ChN, 4.0, Glow, Time);", "include": INC, "out": "float3",
           "in": {"U0": "u0", "U1": "u1", "U2": "u2", "VC": "vcf", "ChA": "cha", "ChN": "chn", "Glow": "glow", "Time": "time"}}
surface(C + "M_Ash", "return DR_Rock(Parameters, U0, U1, U2, float4(0, VC.g, VC.b, 0), Rnd, Wp.xy, Ground, Leaf, PA, PB, PC, RockA, RockN, MossA, MossN, OutN, OutRough, OutAo);", n, i, pins=PIN_E)

# pages of the open journal: the game sets "Page" to its own drawing (UV 0..1, U right, V down); it is multiplied with old paper
A.append({"type": "material", "path": C + "M_Page", "usage": ["Nanite"], "nodes": {
    "uv": uv(0), "vc": {"class": "VertexColor"}, "page": T("Page", "/Engine/EngineResources/WhiteSquareTexture.WhiteSquareTexture"), "paper": T("Paper", tex("paper") + "_A"),
    "m": {"custom": "FDHGrad G = DH_UVGrad(Parameters, UV, float2(1, 1)); const float3 P = DH_Tex(Paper, UV * float2(0.74, 1.09), DH_UVGrad(Parameters, UV * float2(0.74, 1.09), float2(0.74, 1.09))).rgb * float3(0.78, 0.76, 0.80); "
                    "return P * DH_TexClamp(Page, UV, G).rgb * lerp(0.35, 1, saturate(V.g));", "include": ["/DinoHunter/DinoCommon.ush"], "out": "float3", "in": {"UV": "uv", "V": "vc", "Page": "page", "Paper": "paper"}},
    "r": {"scalar": "Rough", "default": 0.88}}, "pins": {"BaseColor": "m", "Roughness": "r"}})

A.append({"type": "material", "path": C + "M_Glass", "props": {"BlendMode": "BLEND_Translucent", "TranslucencyLightingMode": "TLM_SurfacePerPixelLighting", "TwoSided": True}, "usage": [], "nodes": {
    "uv": uv(0), "wn": {"class": "PixelNormalWS"}, "cam": {"class": "CameraVectorWS"},
    "o": {"custom": "const float F = pow(1 - saturate(abs(dot(N, V))), 2.5); return saturate(0.05 + 0.55 * F + 0.18 * DH_Fbm2(UV * 30, 3) * smoothstep(0.045, 0.09, UV.y));", "include": ["/DinoHunter/DinoCommon.ush"], "out": "float",
          "in": {"N": "wn", "V": "cam", "UV": "uv"}},
    "c": {"custom": "return lerp(float3(0.55, 0.60, 0.58), float3(0.10, 0.08, 0.06), smoothstep(0.05, 0.095, UV.y));", "out": "float3", "in": {"UV": "uv"}}, "r": {"scalar": "Rough", "default": 0.07}},
    "pins": {"BaseColor": "c", "Opacity": "o", "Roughness": "r"}})
A.append({"type": "material", "path": C + "M_Flame", "model": "MSM_Unlit", "props": {"BlendMode": "BLEND_Additive", "TwoSided": True}, "usage": [], "nodes": {
    "uv": uv(0), "glow": {"scalar": "Glow", "default": 1, "cpd": 0}, "wn": {"class": "VertexNormalWS"}, "cam": {"class": "CameraVectorWS"},
    "e": {"custom": "const float K = pow(saturate(abs(dot(N, V))), 1.4); return lerp(float3(1.0, 0.30, 0.04), float3(1.0, 0.72, 0.30), K) * K * 40.0 * G;", "out": "float3", "in": {"N": "wn", "V": "cam", "G": "glow"}}},
    "pins": {"EmissiveColor": "e"}})

CAMP = {"steel": C + "MI_Steel", "leather": C + "MI_Leather", "paper": C + "MI_Paper", "brass": C + "MI_Brass", "thread": C + "MI_Thread", "PageL": C + "M_Page", "PageR": C + "M_Page",
        "rope": C + "MI_Rope", "end": C + "MI_EndOld", "rock": R + "MI_Soot", "ash": C + "M_Ash", "coal": C + "M_Char", "char": C + "M_Char", "canvas": C + "MI_Canvas", "stick": W + "MI_Stick",
        "waxed": C + "MI_Waxed", "glass": C + "M_Glass", "flame": C + "M_Flame", "wood": W + "MI_Table"}
SPEC = {"SM_LogSeat": {"wood": W + "MI_LogSeat"}, "SM_Firewood": {"wood": W + "MI_Firewood", "end": C + "MI_EndFresh"}, "SM_Lantern": {"steel": C + "MI_Lantern"}}
for f in sorted((ROOT / "Assets/build/camp/mesh").glob("SM_*.dmesh")):
    n = f.stem
    e = {"type": "mesh", "src": f"Assets/build/camp/mesh/{f.name}", "path": C + n, "materials": {**CAMP, **SPEC.get(n, {})},
         "collision": "complex" if n in ("SM_Table", "SM_LogSeat", "SM_Firewood", "SM_Tent", "SM_FireRing") else "none"}
    if n not in ("SM_LanternGlass", "SM_LanternFlame", "SM_Tumbler"):
        e["nanite"] = {"FallbackPercentTriangles": 0.06 if n in ("SM_Table", "SM_Tent", "SM_Firewood") else 0.1}
    else:
        e["no_df"] = True
    if n == "SM_Tent":
        e["df_two_sided"] = True
    A.append(e)

(ROOT / "Assets/rocks/import.json").write_text(json.dumps({"assets": A}, indent=1))
print(len(A), "assets")
