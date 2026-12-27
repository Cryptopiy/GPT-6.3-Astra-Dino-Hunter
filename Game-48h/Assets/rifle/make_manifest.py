"""Writes Assets/rifle/import.json (textures, materials, instances, meshes)."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
G = "/Game/Rifle/"
INC = ["/DinoHunter/DinoRifle.ush"]
B = "Assets/build/rifle/"
A = []


def tex(name, src, kind, **kw):
    A.append(dict(type="texture", src=B + src + ".png", path=G + "T_" + name, kind=kind, props={"NeverStream": True}, **kw))


tex("Walnut_C", "walnut_c", "hero")
tex("Walnut_M", "walnut_m", "masksbc7")
tex("Walnut_N", "walnut_n", "normal")
tex("Metal_M", "metal_m", "masksbc7")

COMMON = {
    "uv1": {"class": "TextureCoordinate", "props": {"CoordinateIndex": 1}}, "uv2": {"class": "TextureCoordinate", "props": {"CoordinateIndex": 2}},
    "uv3": {"class": "TextureCoordinate", "props": {"CoordinateIndex": 3}},
    "vn": {"class": "VertexNormalWS"}, "vt": {"class": "VertexTangentWS"},
    "nl": {"class": "Transform", "props": {"TransformSourceType": "TRANSFORMSOURCE_World", "TransformType": "TRANSFORM_Local"}, "in": {"": "vn"}},
    "upw": {"class": "Constant3Vector", "props": {"Constant": "(R=0,G=0,B=1,A=0)"}},
    "up": {"class": "Transform", "props": {"TransformSourceType": "TRANSFORMSOURCE_World", "TransformType": "TRANSFORM_Local"}, "in": {"": "upw"}},
    "pos": {"custom": "return float3(A.xy, B.x);", "out": "float3", "in": {"A": "uv1", "B": "uv2"}},
    "wa": {"custom": "return float2(B.y, C.x);", "out": "float2", "in": {"B": "uv2", "C": "uv3"}},
    "wz": {"custom": "return N.z;", "out": "float1", "in": {"N": "vn"}},
    "ground": {"mpc": "EnvGround"}, "misc": {"mpc": "EnvMisc"},
    "tint": {"vector": "Tint", "default": [1, 1, 1, 1]}, "kind": {"scalar": "Kind", "default": 0},
}
BASE_IN = {"P": "pos", "N": "nl", "Up": "up", "WorldUpN": "wz", "WearAo": "wa", "Ground": "ground", "Misc": "misc", "Kind": "kind", "Tint": "tint"}


def to_world(src):
    return {"class": "Transform", "props": {"TransformSourceType": "TRANSFORMSOURCE_Local", "TransformType": "TRANSFORM_World"}, "in": {"": src}}


A.append(dict(type="material", path=G + "M_RifleWood", model="MSM_ClearCoat", props={"bTangentSpaceNormal": False}, nodes={
    **COMMON,
    "c": {"texture": "WoodColor", "default": G + "T_Walnut_C"}, "m": {"texture": "WoodMasks", "default": G + "T_Walnut_M"},
    "n": {"texture": "WoodNormal", "default": G + "T_Walnut_N"}, "t": {"texture": "MetalMasks", "default": G + "T_Metal_M"},
    "s": {"custom": "return DHR_Wood(Parameters, P, N, Up, WorldUpN, WearAo, Ground, Misc, Kind, Tint, ColT, MskT, NrmT, MetT, OutNormal, OutBottom, OutRough, OutCoat, OutCoatRough, OutSpec, OutAO);",
          "include": INC, "out": "float3", "in": {**BASE_IN, "Tint": "tint", "ColT": "c", "MskT": "m", "NrmT": "n", "MetT": "t"},
          "outs": {"OutNormal": "float3", "OutBottom": "float3", "OutRough": "float1", "OutCoat": "float1", "OutCoatRough": "float1", "OutSpec": "float1", "OutAO": "float1"}},
    "nw": to_world("s.OutNormal"), "bw": to_world("s.OutBottom"),
    "bottom": {"class": "ClearCoatNormalCustomOutput", "in": {"": "bw"}},
}, pins={"BaseColor": "s", "Normal": "nw", "Roughness": "s.OutRough", "ClearCoat": "s.OutCoat", "ClearCoatRoughness": "s.OutCoatRough", "Specular": "s.OutSpec", "AmbientOcclusion": "s.OutAO"}))

A.append(dict(type="material", path=G + "M_RifleMetal", model="MSM_DefaultLit", props={"bTangentSpaceNormal": False}, nodes={
    **COMMON, "t": {"texture": "MetalMasks", "default": G + "T_Metal_M"}, "rs": {"scalar": "RoughScale", "default": 1},
    "s": {"custom": "return DHR_Metal(Parameters, P, N, Up, WorldUpN, WearAo, Ground, Misc, Kind, Tint, RoughScale, MetT, OutNormal, OutMetal, OutRough, OutAniso, OutSpec, OutAO);",
          "include": INC, "out": "float3", "in": {**BASE_IN, "RoughScale": "rs", "MetT": "t"},
          "outs": {"OutNormal": "float3", "OutMetal": "float1", "OutRough": "float1", "OutAniso": "float1", "OutSpec": "float1", "OutAO": "float1"}},
    "nw": to_world("s.OutNormal"),
}, pins={"BaseColor": "s", "Normal": "nw", "Tangent": "vt", "Metallic": "s.OutMetal", "Roughness": "s.OutRough", "Anisotropy": "s.OutAniso", "Specular": "s.OutSpec", "AmbientOcclusion": "s.OutAO"}))

A.append(dict(type="material", path=G + "M_RifleLens", model="MSM_DefaultLit", props={"bTangentSpaceNormal": False}, nodes={
    **{k: COMMON[k] for k in ("uv1", "uv2", "vn", "nl", "pos", "ground")},
    "cam": {"class": "CameraVectorWS"}, "cl": {"class": "Transform", "props": {"TransformSourceType": "TRANSFORMSOURCE_World", "TransformType": "TRANSFORM_Local"}, "in": {"": "cam"}},
    "t0": {"vector": "TintCentre", "default": [0.018, 0.034, 0.052, 1]}, "t1": {"vector": "TintRim", "default": [0.046, 0.034, 0.022, 1]},
    "rad": {"scalar": "Radius", "default": 1.735}, "az": {"scalar": "AxisZ", "default": 10.15}, "on": {"scalar": "ScopeOn", "default": 0}, "gain": {"scalar": "ScopeGain", "default": 1},
    "pic": {"texture": "ScopePicture", "default": "/Engine/EngineResources/Black"}, "t": {"texture": "MetalMasks", "default": G + "T_Metal_M"},
    "one": {"class": "Constant", "props": {"R": 1.0}},
    "s": {"custom": "return DHR_Lens(Parameters, P, N, V, Tint0, Tint1, Radius, AxisZ, Ground, On, Gain, PicT, MetT, OutNormal, OutRough, OutEmissive);", "include": INC, "out": "float3",
          "in": {"P": "pos", "N": "nl", "V": "cl", "Tint0": "t0", "Tint1": "t1", "Radius": "rad", "AxisZ": "az", "Ground": "ground", "On": "on", "Gain": "gain", "PicT": "pic", "MetT": "t"},
          "outs": {"OutNormal": "float3", "OutRough": "float1", "OutEmissive": "float3"}},
    "nw": to_world("s.OutNormal"),
}, pins={"BaseColor": "s", "Normal": "nw", "Roughness": "s.OutRough", "Metallic": "one", "EmissiveColor": "s.OutEmissive"}))


A.append(dict(type="material", path=G + "M_ScopeThrough", props={"MaterialDomain": "MD_PostProcess", "BlendableLocation": "BL_SceneColorBeforeBloom"}, nodes={
    "uv": {"class": "ScreenPosition"}, "scene": {"class": "SceneTexture", "props": {"SceneTextureId": "PPI_PostProcessInput0"}}, "depth": {"class": "SceneTexture", "props": {"SceneTextureId": "PPI_SceneDepth"}},
    "around": {"texture": "Around", "default": "/Engine/EngineResources/Black"}, "pic": {"texture": "Picture", "default": "/Engine/EngineResources/Black"},
    "lens": {"vector": "Lens", "default": [0.5, 0.5, 0.46, 1.7778]}, "mix": {"vector": "Mix", "default": [1, 0, 1, 1]}, "eye": {"vector": "Eye", "default": [0, 0, 0, 0]},
    "s": {"custom": "return DHR_Through(Scene.rgb, Depth.r, Uv, Around, Pic, Lens, Mix, Eye);", "include": INC, "out": "float3",
          "in": {"Scene": "scene.Color", "Depth": "depth.Color", "Uv": "uv.ViewportUV", "Around": "around", "Pic": "pic", "Lens": "lens.RGBA", "Mix": "mix.RGBA", "Eye": "eye.RGBA"}},
}, pins={"EmissiveColor": "s"}))


def inst(name, parent, scalars=None, vectors=None):
    A.append(dict(type="instance", path=G + "MI_Rifle" + name, parent=G + parent, scalars=scalars or {}, vectors=vectors or {}))


WOOD = [1.14, 1.18, 1.10, 1]
inst("Wood", "M_RifleWood", {"Kind": 0}, {"Tint": WOOD})
inst("Checker", "M_RifleWood", {"Kind": 1}, {"Tint": WOOD})
KINDS = dict(Blued=0, Matte=1, Bright=2, Bolt=3, Brass=4, Copper=5, Lead=6, Rubber=7, Inside=8, FiredBrass=9, Spacer=10, Bore=11)
for k, v in KINDS.items():
    inst(k, "M_RifleMetal", {"Kind": v})
inst("LensRear", "M_RifleLens", {"Radius": 1.735})
inst("LensFront", "M_RifleLens", {"Radius": 2.115}, {"TintCentre": [0.030, 0.022, 0.060, 1], "TintRim": [0.020, 0.065, 0.050, 1]})

SLOT = dict(wood="Wood", checker="Checker", rubber="Rubber", spacer="Spacer", blued="Blued", bore="Bore", bright="Bright", bolt="Bolt", matte="Matte", brass="Brass", inside="Inside",
            brass_case="Brass", primer="Brass", copper="Copper", lead="Lead", case_fired="FiredBrass")
MESH = {k: G + "MI_Rifle" + v for k, v in SLOT.items()}
for n in ("Stock", "Receiver", "Barrel", "BottomMetal", "Floorplate", "Follower", "MagSpring", "Trigger", "Safety", "CockingPiece", "Shroud", "Bolt", "ScopeMount", "Scope", "ScopeMagRing",
          "ScopeTurretTop", "ScopeTurretSide", "ScopeLensRear", "ScopeLensFront", "Cartridge", "CaseFired", "Bullet"):
    m = dict(MESH, glass=G + ("MI_RifleLensRear" if n.endswith("Rear") else "MI_RifleLensFront"))
    import sys
    sys.path.insert(0, str(HERE.parents[1] / "Tools"))
    A.append(dict(type="mesh", src=B + f"SM_{n}.dmesh", path=G + "SM_" + n, materials=m, full_uv=True, collision="none", no_df=True))
(HERE / "import.json").write_text(json.dumps({"assets": A}, indent=1))
print(len(A), "assets")
