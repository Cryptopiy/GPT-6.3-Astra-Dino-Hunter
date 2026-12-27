"""Writes Assets/sky/import.json. Run after make_noise.py and make_meshes.py."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = "/Game/World/Sky/"
INC = ["/DinoHunter/DinoSky.ush"]
A = []


def tex(name, src, kind, **k):
    A.append({"type": "texture", "src": f"Assets/build/sky/{src}", "path": S + name, "kind": kind, **k})


def vol(name, sheet, n):
    A.append({"type": "object", "class": "VolumeTexture", "path": S + name, "props": {
        "Source2DTexture": f"{S}{sheet}.{sheet}", "Source2DTileSizeX": n, "Source2DTileSizeY": n, "SRGB": False,
        "CompressionSettings": "TC_Grayscale", "MipGenSettings": "TMGS_SimpleAverage", "LODGroup": "TEXTUREGROUP_World", "NeverStream": True}})


tex("T_CloudShape2D", "cloud_shape.png", "gray", nomips=True, props={"NeverStream": True})
tex("T_CloudDetail2D", "cloud_detail.png", "gray", nomips=True, props={"NeverStream": True})
tex("T_CloudWeather", "cloud_weather.png", "data", props={"NeverStream": True})
tex("T_Moon", "moon.png", "gray", wrap="clamp", props={"NeverStream": True})
vol("VT_CloudShape", "T_CloudShape2D", 128)
vol("VT_CloudDetail", "T_CloudDetail2D", 64)


def custom(code, out, ins, outs=None):
    n = {"custom": code, "include": INC, "out": out, "in": ins}
    if outs:
        n["outs"] = outs
    return n


def cloud(name, march):
    A.append({"type": "material", "path": S + name, "model": "MSM_DefaultLit",
              "props": {"MaterialDomain": "MD_Volume", "BlendMode": "BLEND_Additive"}, "usage": ["VolumetricCloud"],
              "nodes": {
        "wp": {"class": "WorldPosition"},
        "at": {"class": "CloudSampleAttribute"},
        "weather": {"texture": "Weather", "default": S + "T_CloudWeather"},
        "shapeT": {"texture": "ShapeT", "default": S + "VT_CloudShape"},
        "detailT": {"texture": "DetailT", "default": S + "VT_CloudDetail"},
        "shape": {"vector": "Shape", "default": [0.4, 1, 0, 0.35]},
        "wind": {"vector": "Wind", "default": [0, 0, 0, 1]},
        "erode": {"vector": "Erode", "default": [0.6, 0.3, 2.4, 0.62]},
        "look": {"vector": "Look", "default": [0.05, 0.98, 0.45, 0.6]},     # extinction 1/m, albedo, ambient at the base, ambient gradient height
        "tile": {"vector": "Form", "default": [20, 0.6, 0.12, 0]},
        "flash": {"vector": "FlashPos", "default": [0, 0, 0, 0]},
        "mistL": {"vector": "MistLight", "default": [0, 0, 0, 0]},      # nits of the scud and valley mist under a storm deck
        "form": custom("return DS_CloudForm(P, H, W, WSampler, Shape, Wind, Form);", "float",
                       {"P": "wp", "H": "at.NormAltitudeInLayer", "W": "weather", "Shape": "shape.RGBA", "Wind": "wind.RGBA", "Form": "tile.RGBA"}),
        "dens": custom("float D = DS_CloudDensity(P, H, W, WSampler, ST, STSampler, DT, DTSampler, Shape, Wind, Erode, Form);\n"
                       "Alb = Look.y; Ao = saturate(lerp(Look.z, 1.0, saturate(H / Look.w))); Em = (DS_CloudFlash(P, Flash, D) + MistL.rgb * DS_MistShare(P, H, Form, D)) * Look.x;\nreturn D * Look.x;", "float",
                       {"P": "wp", "H": "at.NormAltitudeInLayer", "W": "weather", "ST": "shapeT", "DT": "detailT", "Shape": "shape.RGBA", "Wind": "wind.RGBA",
                        "Erode": "erode.RGBA", "Form": "tile.RGBA", "Look": "look.RGBA", "Flash": "flash.RGBA", "MistL": "mistL.RGBA"}, {"Alb": "float", "Ao": "float", "Em": "float3"}),
        "adv": {"class": "VolumetricAdvancedMaterialOutput", "props": {
            "ConstPhaseG": 0.62, "ConstPhaseG2": -0.18, "ConstPhaseBlend": 0.42, "MultiScatteringApproximationOctaveCount": 1,
            "ConstMultiScatteringContribution": 0.62, "ConstMultiScatteringOcclusion": 0.28, "ConstMultiScatteringEccentricity": 0.45,
            "bGroundContribution": False, "bGrayScaleMaterial": True, "bRayMarchVolumeShadow": march}, "in": {"ConservativeDensity": "form"}},
    }, "pins": {"SubsurfaceColor": "dens", "BaseColor": "dens.Alb", "AmbientOcclusion": "dens.Ao", "EmissiveColor": "dens.Em"}})


cloud("M_Cloud", True)
cloud("M_CloudFast", False)

A.append({"type": "material", "path": S + "M_SkyDome", "model": "MSM_Unlit", "props": {"bIsSky": True, "TwoSided": True}, "nodes": {
    "sky": {"class": "SkyAtmosphereViewLuminance"},
    "disk": {"class": "SkyAtmosphereLightDiskLuminance", "props": {"LightIndex": 0}},
    "weather": {"texture": "Weather", "default": S + "T_CloudWeather"},
    "moonT": {"texture": "MoonT", "default": S + "T_Moon"},
    "moonD": {"vector": "MoonD", "default": [0, 0, 1, 0.01]},
    "night": {"vector": "Night", "default": [0, 0, 0, 0]},
    "cirrus": {"vector": "Cirrus", "default": [0.3, 1, 0, 0]},
    "dome": custom("return DS_Dome(Parameters, Sky, Disk, W, WSampler, M, MSampler, MoonD, Night, Cirrus);", "float3",
                   {"Sky": "sky", "Disk": "disk", "W": "weather", "M": "moonT", "MoonD": "moonD.RGBA", "Night": "night.RGBA", "Cirrus": "cirrus.RGBA"}),
}, "pins": {"EmissiveColor": "dome"}})


def air(name, props, model, pixel, pins):
    nodes = {
        "uv0": {"class": "TextureCoordinate", "props": {"CoordinateIndex": 0}},
        "uv1": {"class": "TextureCoordinate", "props": {"CoordinateIndex": 1}},
        "uv2": {"class": "TextureCoordinate", "props": {"CoordinateIndex": 2}},
        "local": {"class": "LocalPosition"},
        "cover": {"texture": "Cover", "default": S + "T_CloudWeather"},
        "cam": {"vector": "Cam", "default": [0, 0, 0, 0]},
        "box": {"vector": "Box", "default": [2000, 2000, 1500, 0]},
        "off0": {"vector": "Off0", "default": [0, 0, 0, 0]}, "off1": {"vector": "Off1", "default": [0, 0, 0, 0]},
        "off2": {"vector": "Off2", "default": [0, 0, 0, 0]}, "off3": {"vector": "Off3", "default": [0, 0, 0, 0]},
        "size": {"vector": "Size", "default": [0.3, 30, 1, 0]},
        "vel": {"vector": "Vel", "default": [0, 0, -900, 0]},
        "win": {"vector": "Win", "default": [0, 0, 1, 0]},
        "light": {"vector": "Light", "default": [1, 1, 1, 0.2]},
        "vert": custom("FDSAir A = DS_Air(Uv0, float4(R0, R1), Local, Cam, Box, O0, O1, O2, O3, Size, Vel, Cover, CoverSampler, Win);\n"
                       "OUv = A.Uv; OFade = A.Fade; return A.Offset;", "float3",
                       {"Uv0": "uv0", "R0": "uv1", "R1": "uv2", "Local": "local", "Cam": "cam", "Box": "box", "O0": "off0", "O1": "off1", "O2": "off2", "O3": "off3",
                        "Size": "size.RGBA", "Vel": "vel.RGBA", "Cover": "cover", "Win": "win.RGBA"}, {"OUv": "float2", "OFade": "float2"}),
        **pixel}
    A.append({"type": "material", "path": S + name, "model": model, "props": {"TwoSided": True, "NumCustomizedUVs": 2, **props}, "nodes": nodes,
              "pins": {"WorldPositionOffset": "vert", "CustomizedUVs0": "vert.OUv", "CustomizedUVs1": "vert.OFade", **pins}})


TR = {"BlendMode": "BLEND_Translucent", "bDisableDepthTest": False, "bUseTranslucencyVertexFog": True}
for nm, shape in (("M_Rain", "DS_RainShape(Uv, F.y)"), ("M_Snowfall", "DS_FlakeShape(Uv, F.y)"), ("M_Splash", "DS_SplashShape(Uv, F.y)")):
    # The splashes look for the leaf or stone that the camera sees (DS_OnSurface): the node switches the scene textures on.
    extra = {"scene": {"class": "SceneDepth"}} if nm == "M_Splash" else {}
    air(nm, TR, "MSM_Unlit", {**extra, "px": custom(f"Op = saturate({shape} * F.x * L.w){' * step(0, Z)' if extra else ''}; return L.rgb;", "float3",
        {"Uv": "uv0", "F": "uv1", "L": "light.RGBA", **({"Z": "scene"} if extra else {})}, {"Op": "float"})},
        {"EmissiveColor": "px", "Opacity": "px.Op"})
air("M_FallingLeaf", {"BlendMode": "BLEND_Masked"}, "MSM_TwoSidedFoliage", {
    "px": custom("Op = F.x > 0.2 ? DS_LeafShape(Uv) + 0.5 : 0; float3 C = lerp(float3(0.62, 0.30, 0.025), float3(0.36, 0.13, 0.02), saturate(F.y * 1.6 - 0.6));\n"
                 "C *= 0.8 + 0.4 * abs(Uv.x * 2 - 1); Sub = C * 0.8; return C;", "float3", {"Uv": "uv0", "F": "uv1"}, {"Op": "float", "Sub": "float3"}),
    "ro": {"class": "Constant", "props": {"R": 0.55}}}, {"BaseColor": "px", "OpacityMask": "px.Op", "SubsurfaceColor": "px.Sub", "Roughness": "ro"})

A.append({"type": "material", "path": S + "M_Bolt", "model": "MSM_Unlit", "props": {"BlendMode": "BLEND_Opaque"}, "usage": ["InstancedStaticMeshes"], "nodes": {
    "col": {"vector": "Color", "default": [0.75, 0.84, 1.0, 1]}, "nits": {"scalar": "Nits", "default": 1000},
    "br": {"class": "PerInstanceCustomData", "props": {"DataIndex": 0, "ConstDefaultValue": 1}},
    "e": {"custom": "return C * N * B;", "out": "float3", "in": {"C": "col", "N": "nits", "B": "br"}}}, "pins": {"EmissiveColor": "e"}})
A.append({"type": "material", "path": S + "M_GlowMask", "model": "MSM_Unlit", "props": {"MaterialDomain": "MD_LightFunction"}, "nodes": {
    "wp": {"class": "WorldPosition"}, "lo": {"scalar": "Low", "default": 40000}, "hi": {"scalar": "High", "default": 80000},
    "e": {"custom": "float N = sin(P.x * 3.1e-5 + sin(P.y * 4.7e-5) * 2) * 0.12; return smoothstep(L, H, P.z + N * (H - L));", "out": "float", "in": {"P": "wp", "L": "lo", "H": "hi"}}},
    "pins": {"EmissiveColor": "e"}})

A.append({"type": "mesh", "src": "Assets/build/sky/air_quads.dmesh", "path": S + "SM_AirQuads", "materials": {"*": S + "M_Rain"}, "full_uv": True, "no_df": True, "collision": "none"})
A.append({"type": "mesh", "src": "Assets/build/sky/air_few.dmesh", "path": S + "SM_AirFew", "materials": {"*": S + "M_Splash"}, "full_uv": True, "no_df": True, "collision": "none"})
A.append({"type": "mesh", "src": "Assets/build/sky/dome.dmesh", "path": S + "SM_SkyDome", "materials": {"*": S + "M_SkyDome"}, "no_df": True, "collision": "none"})
# Keeps invalid numbers out of the bloom: always on, before every other effect of the finished picture.
A.append({"type": "material", "path": S + "M_Clean", "props": {"MaterialDomain": "MD_PostProcess", "BlendableLocation": "BL_SceneColorBeforeBloom", "BlendablePriority": -10},
          "nodes": {"uv": {"class": "ScreenPosition"}, "scene": {"class": "SceneTexture", "props": {"SceneTextureId": "PPI_PostProcessInput0"}},
                    "c": {"custom": "return DH_Clean(Scene.rgb, GetDefaultSceneTextureUV(Parameters, 14));", "include": ["/DinoHunter/DinoClean.ush"], "out": "float3", "in": {"Scene": "scene.Color"}}},
          "pins": {"EmissiveColor": "c"}})

(HERE / "import.json").write_text(json.dumps({"assets": A}, indent=1), encoding="utf-8")
print(len(A), "assets")
