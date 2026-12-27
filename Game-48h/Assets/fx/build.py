"""Quad meshes and the import manifest of particles and decals. Run Assets/fx/textures.py first.
    python Assets/fx/build.py
    python Tools/ue.py --project _wt/<me>/DinoHunter --gpu cmdlet DinoImport -Manifest=Assets/fx/import.json
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, "Tools")
import dmesh  # noqa: E402

OUT = Path("Assets/build/fx")
OUT.mkdir(parents=True, exist_ok=True)


def quads(name, n):
    i = np.repeat(np.arange(n), 4)
    c = np.tile(np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]], float), (n, 1))
    pos = np.stack([(i % 64) + c[:, 0] * 0.4, (i // 64) + c[:, 1] * 0.4, 0 * i], 1)
    b = np.arange(n)[:, None] * 4
    tri = np.concatenate([b + [0, 2, 1], b + [0, 3, 2]])
    dmesh.save(OUT / f"{name}.dmesh", pos=pos, nrm=np.tile([0, 0, 1.0], (len(pos), 1)), tan=np.tile([1, 0, 0, 1.0], (len(pos), 1)), uv0=c,
               uv1=np.stack([i, 0 * i], 1).astype(float), tri=tri, slots=["fx"])


quads("quads", 4096)
quads("air", 700)

U = ["/DinoHunter/DinoFx.ush"]
G = "/Game/FX/"
RT = "/Game/World/RT_Ripples"


def mpc(*names):
    return {n: {"mpc": n} for n in names}


BASE = {"Corner": {"class": "TextureCoordinate", "props": {"CoordinateIndex": 0}}, "Idx": {"class": "TextureCoordinate", "props": {"CoordinateIndex": 1}}, "Time": {"class": "Time"},
        "P0": {"class": "WorldPosition", "props": {"WorldPositionShaderOffset": "WPT_ExcludeAllShaderOffsets"}}, "Pix": {"class": "PixelDepth"}, "Scene": {"class": "SceneDepth"}}
DATA = {"Data": {"texture": "Data", "default": RT}}


def vert(mode):
    return {"custom": f"return DF_Vertex(Data, Idx.x, Corner, Time, {mode}, P0);", "include": U, "out": "float3", "in": {"Data": "Data", "Idx": "Idx", "Corner": "Corner", "Time": "Time", "P0": "P0"}}


def soft(name, mode, sheet, light):
    return {"type": "material", "path": G + name,
            "props": {"BlendMode": "BLEND_Translucent", "TwoSided": True, "TranslucencyLightingMode": light, "bEnableResponsiveAA": True, "TranslucencyDirectionalLightingIntensity": 1.0},
            "nodes": {**BASE, **DATA, "Sheet": {"texture": "Sheet", "default": sheet}, "Rough": {"scalar": "Rough", "default": 0.6}, "Vert": vert(mode),
                      "Px": {"custom": f"float4 C = DF_Pixel(Data, Sheet, SheetSampler, Idx.x, Corner, Time, {mode}, Scene, Pix); A = C.a; return C.rgb;", "include": U, "out": "float3", "outs": {"A": "float"},
                             "in": {"Data": "Data", "Sheet": "Sheet", "Idx": "Idx", "Corner": "Corner", "Time": "Time", "Scene": "Scene", "Pix": "Pix"}}},
            "pins": {"BaseColor": "Px", "Opacity": "Px.A", "Roughness": "Rough", "WorldPositionOffset": "Vert"}}


debris = {
    "type": "material", "path": G + "M_FxDebris", "props": {"BlendMode": "BLEND_Masked", "TwoSided": True, "OpacityMaskClipValue": 0.4},
    "nodes": {**{k: v for k, v in BASE.items() if k not in ("Pix", "Scene")}, **DATA, "Sheet": {"texture": "Sheet", "default": G + "T_FxDebris"}, "Rough": {"scalar": "Rough", "default": 0.75}, "Vert": vert(2),
              "Px": {"custom": "FDFParticle P = DF_Load(Data, Idx.x); float4 T = Sheet.Sample(SheetSampler, DF_SheetUV(Corner, P.Cell)); A = T.a; return P.Tint > 4.5 && P.Tint < 5.5 ? lerp(DF_Tint(5), T.rgb, 0.15) : T.rgb * 0.75;",
                     "include": U, "out": "float3", "outs": {"A": "float"}, "in": {"Data": "Data", "Sheet": "Sheet", "Idx": "Idx", "Corner": "Corner"}}},
    "pins": {"BaseColor": "Px", "OpacityMask": "Px.A", "Roughness": "Rough", "WorldPositionOffset": "Vert"}}

leaves = {
    "type": "material", "path": G + "M_FxLeaves", "model": "MSM_TwoSidedFoliage", "props": {"BlendMode": "BLEND_Masked", "TwoSided": True, "OpacityMaskClipValue": 0.35},
    "nodes": {**{k: v for k, v in BASE.items() if k not in ("Pix", "Scene")}, **mpc("EnvLeaf", "EnvWind", "EnvMisc"), "CamPos": {"class": "CameraPositionWS"},
              "Canopy": {"texture": "Canopy", "default": RT}, "Map": {"vector": "Map", "default": [203200, 200, 2033, 0]},
              "Sheet": {"texture": "Sheet", "default": G + "T_FxDebris"}, "Rough": {"scalar": "Rough", "default": 0.6},
              "Vert": {"custom": "return DF_LeafVertex(Idx.x, Corner, Time, CamPos, Canopy, Map, EnvWind, EnvLeaf, EnvMisc, P0);", "include": U, "out": "float3",
                       "in": {"Idx": "Idx", "Corner": "Corner", "Time": "Time", "CamPos": "CamPos", "Canopy": "Canopy", "Map": "Map.RGBA", "EnvWind": "EnvWind", "EnvLeaf": "EnvLeaf", "EnvMisc": "EnvMisc", "P0": "P0"}},
              "Px": {"custom": "float4 T = Sheet.Sample(SheetSampler, DF_SheetUV(Corner, DF_LeafCell(Idx.x, EnvLeaf))); A = T.a; Sub = T.rgb * 0.45; return T.rgb * 0.62;", "include": U, "out": "float3",
                     "outs": {"A": "float", "Sub": "float3"}, "in": {"Sheet": "Sheet", "Idx": "Idx", "Corner": "Corner", "EnvLeaf": "EnvLeaf"}}},
    "pins": {"BaseColor": "Px", "OpacityMask": "Px.A", "SubsurfaceColor": "Px.Sub", "Roughness": "Rough", "WorldPositionOffset": "Vert"}}

blood = {
    "type": "material", "path": G + "M_BloodDecal", "props": {"MaterialDomain": "MD_DeferredDecal", "BlendMode": "BLEND_Translucent"},
    "nodes": {"Uv": {"class": "TextureCoordinate"}, "Info": {"class": "DecalColor"}, "Sheet": {"texture": "Sheet", "default": G + "T_FxBlood"},
              "Px": {"custom": "float4 C = DF_Blood(Sheet, SheetSampler, Uv.xy, float4(Info.rgb, 1.0), 1.0, Rough); A = C.a; return C.rgb;", "include": U, "out": "float3", "outs": {"A": "float", "Rough": "float"},
                     "in": {"Sheet": "Sheet", "Uv": "Uv", "Info": "Info"}}},
    "pins": {"BaseColor": "Px", "Opacity": "Px.A", "Roughness": "Px.Rough"}}

BIG = {"PositiveBoundsExtension": "(X=400000,Y=400000,Z=100000)", "NegativeBoundsExtension": "(X=400000,Y=400000,Z=100000)"}
assets = [
    {"type": "texture", "src": "Assets/build/fx/splash.png", "path": G + "T_FxSplash", "kind": "gray", "wrap": "clamp"},
    {"type": "texture", "src": "Assets/build/fx/puff.png", "path": G + "T_FxPuff", "kind": "gray", "wrap": "clamp"},
    {"type": "texture", "src": "Assets/build/fx/debris.png", "path": G + "T_FxDebris", "kind": "colora", "wrap": "clamp"},
    {"type": "texture", "src": "Assets/build/fx/blood.png", "path": G + "T_FxBlood", "kind": "colora", "wrap": "clamp"},
    {"type": "texture", "src": "Assets/build/fx/prints.png", "path": G + "T_PrintAtlas", "kind": "masksbc7", "wrap": "clamp", "nomips": True, "props": {"NeverStream": True}},
    soft("M_FxSpray", 0, G + "T_FxSplash", "TLM_VolumetricNonDirectional"), soft("M_FxPuff", 1, G + "T_FxPuff", "TLM_VolumetricNonDirectional"), debris, leaves, blood,
    {"type": "mesh", "src": "Assets/build/fx/quads.dmesh", "path": G + "SM_FxQuads", "materials": {"*": G + "M_FxPuff"}, "no_df": True, "full_uv": True, "props": BIG},
    {"type": "mesh", "src": "Assets/build/fx/air.dmesh", "path": G + "SM_FxAir", "materials": {"*": G + "M_FxLeaves"}, "no_df": True, "full_uv": True, "props": BIG}]
Path("Assets/fx/import.json").write_text(json.dumps({"assets": assets}, indent=1))
print(len(assets), "assets")
