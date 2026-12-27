"""Meshes, textures and the import manifest of water and of the test stage.
    python Assets/water/build.py
    python Tools/ue.py --project _wt/<me>/DinoHunter --gpu cmdlet DinoImport -Manifest=Assets/water/import.json
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as nd

sys.path.insert(0, "Tools")
import dmesh  # noqa: E402

OUT = Path("Assets/build/water")
OUT.mkdir(parents=True, exist_ok=True)
T = Path("References/textures")

# ---------------------------------------------------------------- water tiles, 32 m, cells 25 cm .. 8 m
for lod, cell in enumerate([25, 50, 100, 200, 400, 800]):
    n = 3200 // cell
    y, x = np.mgrid[0:n + 1, 0:n + 1]
    pos = np.dstack([x * cell - 1600.0, y * cell - 1600.0, 0.0 * x]).reshape(-1, 3)
    k = (np.arange(n)[:, None] * (n + 1) + np.arange(n)[None, :]).ravel()
    tri = np.concatenate([np.stack([k, k + n + 1, k + n + 2], 1), np.stack([k, k + n + 2, k + 1], 1)])
    dmesh.save(OUT / f"tile{lod}.dmesh", pos=pos, nrm=np.tile([0, 0, 1.0], (len(pos), 1)), tan=np.tile([1, 0, 0, 1.0], (len(pos), 1)),
               uv0=pos[:, :2] / 3200 + 0.5, tri=tri, slots=["water"])

# ---------------------------------------------------------------- a dummy leg for tests: a column with toes
a = np.linspace(0, 2 * np.pi, 33)
prof = [(0, 24), (6, 27), (14, 24), (30, 17.5), (60, 16.5), (90, 19), (120, 25), (170, 33)]
v, u = np.meshgrid(np.arange(len(prof)), a, indexing="ij")
r = np.array([p[1] for p in prof])[v] * (1 + 0.05 * np.cos(u * 3) * (v < 3))
z = np.array([p[0] for p in prof], float)[v]
pos = np.dstack([r * np.cos(u) + (v < 3) * 5, r * np.sin(u), z]).reshape(-1, 3)
nrm = np.dstack([np.cos(u), np.sin(u), 0 * u]).reshape(-1, 3)
m = len(a)
k = (np.arange(len(prof) - 1)[:, None] * m + np.arange(m - 1)[None, :]).ravel()
tri = np.concatenate([np.stack([k, k + m, k + m + 1], 1), np.stack([k, k + m + 1, k + 1], 1)])
dmesh.save(OUT / "leg.dmesh", pos=pos, nrm=nrm, uv0=np.dstack([u, v]).reshape(-1, 2), tri=tri, slots=["leg"])


# ---------------------------------------------------------------- tileable textures
def tile(im, blend=0.16):
    """Cross-fades opposite borders."""
    n = im.shape[0]
    w = int(n * blend)
    ramp = np.linspace(0, 1, w)[None, :, None]
    im = im.copy()
    for _ in range(2):
        a, b = im[:, :w].copy(), im[:, n - w:].copy()
        im = im[:, : n - w].copy()
        im[:, :w] = a * np.sqrt(ramp) + b * np.sqrt(1 - ramp) if False else a * ramp + b * (1 - ramp)
        im = np.swapaxes(im, 0, 1)
    return im


def read(name):
    return np.asarray(Image.open(T / name).convert("RGB"), np.float32) / 255


def write(name, im, size):
    Image.fromarray((np.clip(im, 0, 1) * 255 + 0.5).astype(np.uint8)).resize((size, size), Image.LANCZOS).save(OUT / name)


f = tile(read("river_foam.png"))
f = np.clip(f.mean(2) * 1.25, 0, 1)
# rank transform: the threshold in the material then equals the covered area
soft = nd.gaussian_filter(f, 10, mode="wrap") * 0.55 + f * 0.45
rank = np.argsort(np.argsort(soft.ravel(), kind="stable"), kind="stable").reshape(soft.shape) / soft.size
write("foam.png", np.dstack([rank] * 3), 1024)
i = tile(read("lake_ice.png")).mean(2)
i = (i - nd.gaussian_filter(i, 60, mode="wrap")) * 1.9 + 0.32
write("ice.png", np.dstack([i] * 3), 1024)

# ---------------------------------------------------------------- manifest
MPC = ["EnvGround", "EnvLeaf", "EnvMisc", "EnvWind", "EnvWindPhase", "EnvSun", "EnvSky", "TrackWin", "RippleWin"]
USH = ["/DinoHunter/DinoWater.ush"]
RT = "/Game/World/RT_"
S = "/Game/World/"


def rt(name, size, wrap, mips):
    p = {"SizeX": size, "SizeY": size, "RenderTargetFormat": "RTF_RGBA16f", "AddressX": "TA_Wrap" if wrap else "TA_Clamp", "AddressY": "TA_Wrap" if wrap else "TA_Clamp",
         "ClearColor": "(R=0,G=0,B=0,A=0)", "LODGroup": "TEXTUREGROUP_World", "Filter": "TF_Default" if mips else "TF_Bilinear"}
    if mips:
        p |= {"bAutoGenerateMips": True, "bSupportsUAV": True, "MipsAddressU": "TA_Wrap", "MipsAddressV": "TA_Wrap"}
    return {"type": "object", "class": "TextureRenderTarget2D", "path": RT + name, "props": p}


def mpc(*names):
    return {n: {"mpc": n} for n in names}


def tex(**kw):
    return {k: {"texture": k, "default": v} for k, v in kw.items()}


wp = {"class": "WorldPosition"}
wpn = {"class": "WorldPosition", "props": {"WorldPositionShaderOffset": "WPT_ExcludeAllShaderOffsets"}}
maps = tex(Level=RT + "Ripples", Flow=RT + "Ripples", Misc=RT + "Ripples")
waves = tex(WL=RT + "WaveL", WS=RT + "WaveS", WR=RT + "WaveR", Rip=RT + "Ripples")
MAPV = {"Map": {"vector": "Map", "default": [203200, 200, 2033, 0]}}

water = {
    "type": "material", "path": S + "M_Water", "model": "MSM_SingleLayerWater",
    "props": {"TwoSided": True, "bTangentSpaceNormal": False, "RefractionMethod": "RM_PixelNormalOffset"},
    "usage": ["InstancedStaticMeshes"],
    "nodes": {
        **maps, **waves, **MAPV, **mpc("EnvGround", "EnvMisc", "EnvWind", "EnvWindPhase", "EnvSun", "EnvSky", "RippleWin"),
        **tex(Foam=S + "T_WaterFoam", Ice=S + "T_WaterIce", Stones=RT + "Ripples"), "StoneWin": {"vector": "StoneWin", "default": [0, 0, 1, 0]},
        "P": wp, "P0": wpn, "Cam": {"class": "CameraVectorWS"}, "CamPos": {"class": "CameraPositionWS"}, "Time": {"class": "Time"},
        "Pix": {"class": "PixelDepth"}, "Bottom": {"class": "SceneDepthWithoutWater"},
        "Tint": {"vector": "Tint", "default": [0.40, 0.095, 0.115, 1.0]}, "Tune": {"vector": "Tune", "default": [1, 1, 1, 1]},
        "Spec": {"scalar": "Specular", "default": 0.255}, "PhaseG": {"scalar": "PhaseG", "default": 0.35}, "Ior": {"scalar": "Refraction", "default": 1.22},
        "Vert": {"custom": "return DW_Vertex(P, Level, Flow, Misc, WL, WLSampler, WR, WRSampler, Rip, Map, RippleWin, EnvWind, EnvWindPhase, EnvGround, Time, CamPos);",
                 "include": USH, "out": "float3",
                 "in": {"P": "P0", "Level": "Level", "Flow": "Flow", "Misc": "Misc", "WL": "WL", "WR": "WR", "Rip": "Rip", "Map": "Map.RGBA", "RippleWin": "RippleWin",
                        "EnvWind": "EnvWind", "EnvWindPhase": "EnvWindPhase", "EnvGround": "EnvGround", "Time": "Time", "CamPos": "CamPos"}},
        "Surf": {"custom": "FDWOut O = DW_Surface(Parameters, P, Cam, Pix, Bottom, Time, Flow, Misc, WL, WLSampler, WS, WSSampler, WR, WRSampler, Rip, Foam, FoamSampler, Ice, IceSampler, Stones, StoneWin, "
                           "Map, RippleWin, EnvGround, EnvMisc, EnvWind, EnvWindPhase, EnvSun, EnvSky, Tint, Tune);\n"
                           "N = O.N; Rough = O.Rough; Opac = O.Opacity; Scat = O.Scatter; Absorb = O.Absorb; Behind = O.Behind; SpecOut = O.Spec * Spec; return O.Base;",
                 "include": USH, "out": "float3",
                 "outs": {"N": "float3", "Rough": "float", "Opac": "float", "Scat": "float3", "Absorb": "float3", "Behind": "float3", "SpecOut": "float"},
                 "in": {"P": "P", "Cam": "Cam", "Pix": "Pix", "Bottom": "Bottom", "Time": "Time", "Flow": "Flow", "Misc": "Misc", "WL": "WL", "WS": "WS", "WR": "WR", "Rip": "Rip",
                        "Foam": "Foam", "Ice": "Ice", "Stones": "Stones", "StoneWin": "StoneWin.RGBA", "Map": "Map.RGBA", "RippleWin": "RippleWin", "EnvGround": "EnvGround", "EnvMisc": "EnvMisc", "EnvWind": "EnvWind",
                        "EnvWindPhase": "EnvWindPhase", "EnvSun": "EnvSun", "EnvSky": "EnvSky", "Tint": "Tint.RGBA", "Tune": "Tune.RGBA", "Spec": "Spec"}},
        "Slw": {"class": "SingleLayerWaterMaterialOutput", "in": {"ScatteringCoefficients": "Surf.Scat", "AbsorptionCoefficients": "Surf.Absorb", "PhaseG": "PhaseG",
                                                                  "ColorScaleBehindWater": "Surf.Behind"}}},
    "pins": {"BaseColor": "Surf", "Normal": "Surf.N", "Roughness": "Surf.Rough", "Opacity": "Surf.Opac", "Specular": "Surf.SpecOut", "Refraction": "Ior", "WorldPositionOffset": "Vert"}}

shore = {
    "type": "material", "path": S + "M_WetShore", "props": {"MaterialDomain": "MD_DeferredDecal", "BlendMode": "BLEND_Translucent"},
    "nodes": {**tex(Level=RT + "Ripples", Flow=RT + "Ripples"), **MAPV, **mpc("EnvGround", "EnvWind"), "P": wp, "Time": {"class": "Time"}, "Box": {"vector": "Box", "default": [0, 0, 0, 1000]},
              "Black": {"class": "Constant3Vector", "props": {"Constant": "(R=0.004,G=0.004,B=0.003,A=1)"}},
              "Wet": {"custom": "return DW_WetShore(P, Level, Flow, Map, EnvWind, EnvGround, Time, Box.xyz, Box.w, Rough);", "include": USH, "out": "float", "outs": {"Rough": "float"},
                      "in": {"P": "P", "Level": "Level", "Flow": "Flow", "Map": "Map.RGBA", "EnvWind": "EnvWind", "EnvGround": "EnvGround", "Time": "Time", "Box": "Box.RGBA"}}},
    "pins": {"BaseColor": "Black", "Roughness": "Wet.Rough", "Opacity": "Wet"}}

below = {
    "type": "material", "path": S + "M_Underwater", "props": {"MaterialDomain": "MD_PostProcess", "BlendableLocation": "BL_SceneColorBeforeDOF"},
    "nodes": {**mpc("EnvSun", "EnvSky"), "P": wp, "CamPos": {"class": "CameraPositionWS"}, "Time": {"class": "Time"}, "SurfaceZ": {"scalar": "SurfaceZ", "default": 0},
              "Light": {"scalar": "Light", "default": 0.35}, "Uv": {"class": "ScreenPosition"},
              "Wob": {"custom": "return Uv + float2(sin(Uv.y * 23 + Time * 1.7), cos(Uv.x * 19 + Time * 1.3)) * 0.0022;", "out": "float2", "in": {"Uv": "Uv.ViewportUV", "Time": "Time"}},
              "Scene": {"class": "SceneTexture", "props": {"SceneTextureId": "PPI_PostProcessInput0"}, "in": {"UVs": "Wob"}},
              "Out": {"custom": "float3 D = P - CamPos; float L = length(D); float M; float3 C = DW_Underwater(Scene.rgb, CamPos, D / max(L, 1), L, SurfaceZ, float3(0.40, 0.095, 0.115) * 0.01, "
                                "float3(0.05, 0.13, 0.115) * 0.01, EnvSun.xyz, Light * EnvSun.w * (1 - 0.5 * EnvSky.x) * float3(0.55, 0.9, 0.85), M); return lerp(Scene.rgb, C, M);",
                      "include": USH, "out": "float3", "in": {"P": "P", "CamPos": "CamPos", "Scene": "Scene.Color", "SurfaceZ": "SurfaceZ", "Light": "Light", "EnvSun": "EnvSun", "EnvSky": "EnvSky"}}},
    "pins": {"EmissiveColor": "Out"}}

D = "/Game/Dev/water/"
ground = {
    "type": "material", "path": D + "M_TestGround", "props": {"bTangentSpaceNormal": False},
    "nodes": {**mpc("EnvGround", "TrackWin"), **tex(Trk=RT + "Tracks"), "P": wp, "Nv": {"class": "VertexNormalWS"},
              "G": {"custom": "return DT_Ground(P, Nv, Trk, TrackWin, EnvGround, N, Rough);", "include": ["/DinoHunter/DinoWaterTest.ush"], "out": "float3", "outs": {"N": "float3", "Rough": "float"},
                    "in": {"P": "P", "Nv": "Nv", "Trk": "Trk", "TrackWin": "TrackWin", "EnvGround": "EnvGround"}}},
    "pins": {"BaseColor": "G", "Normal": "G.N", "Roughness": "G.Rough"}}
far = {
    "type": "material", "path": D + "M_TestFar",
    "nodes": {"P": wp, "Nv": {"class": "VertexNormalWS"}, "R": {"scalar": "Rough", "default": 0.9},
              "G": {"custom": "return DT_Far(P, Nv);", "include": ["/DinoHunter/DinoWaterTest.ush"], "out": "float3", "in": {"P": "P", "Nv": "Nv"}}},
    "pins": {"BaseColor": "G", "Roughness": "R"}}
leg = {
    "type": "material", "path": D + "M_TestLeg", "props": {},
    "nodes": {"C": {"class": "Constant3Vector", "props": {"Constant": "(R=0.075,G=0.062,B=0.05,A=1)"}}, "R": {"scalar": "Rough", "default": 0.45}},
    "pins": {"BaseColor": "C", "Roughness": "R"}}

assets = [rt("Tracks", 2048, False, False), rt("Ripples", 1024, False, False), rt("WaveL", 256, True, True), rt("WaveS", 512, True, True), rt("WaveR", 512, True, True),
          {"type": "texture", "src": "Assets/build/water/foam.png", "path": S + "T_WaterFoam", "kind": "gray"},
          {"type": "texture", "src": "Assets/build/water/ice.png", "path": S + "T_WaterIce", "kind": "gray"},
          water, shore, below, ground, far, leg,
          {"type": "mesh", "src": "Assets/build/water/leg.dmesh", "path": D + "SM_TestLeg", "materials": {"*": D + "M_TestLeg"}}]
for lod in range(6):
    assets.append({"type": "mesh", "src": f"Assets/build/water/tile{lod}.dmesh", "path": S + f"SM_WaterTile{lod}", "materials": {"*": S + "M_Water"}, "no_df": True,
                   "props": {"PositiveBoundsExtension": "(X=50,Y=50,Z=500)", "NegativeBoundsExtension": "(X=50,Y=50,Z=500)"}})
Path("Assets/water/import.json").write_text(json.dumps({"assets": assets}, indent=1))
print(len(assets), "assets")
