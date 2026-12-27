"""Writes Assets/understory/import.json from the built meshes. Import:

    python Tools/ue.py --project _wt/tools/DinoHunter --gpu cmdlet DinoImport -Manifest=Assets/understory/import.json
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILD = HERE.parent / "build/understory"
U = "/Game/Foliage/Under/"
INC = ["/DinoHunter/DinoPlant.ush"]


def coord(i):
    return {"class": "TextureCoordinate", "props": {"CoordinateIndex": i}}


def mask(ch, src):
    return {"class": "ComponentMask", "props": {c: c == ch for c in "RGBA"}, "in": {"": src}}


def material(path, wind):
    n = {
        "uv0": coord(0), "uv1": coord(1), "uv2": coord(2), "uv3": coord(3), "vc": {"class": "VertexColor"},
        "ground": {"mpc": "EnvGround"}, "leaf": {"mpc": "EnvLeaf"}, "misc": {"mpc": "EnvMisc"},
        "rnd": {"class": "PerInstanceRandom"},
        "cd0": {"class": "PerInstanceCustomData", "props": {"DataIndex": 0, "ConstDefaultValue": 0}},
        "cd1": {"class": "PerInstanceCustomData", "props": {"DataIndex": 1, "ConstDefaultValue": 0}},
        "colT": {"texture": "FreshT", "default": U + "T_Under_C"}, "dryT": {"texture": "DryT", "default": U + "T_Under_D"}, "nrmT": {"texture": "NormalT", "default": U + "T_Under_N"},
        "season": {"vector": "Season", "default": [0, 1, 0, 0]}, "look": {"vector": "Look", "default": [1, 1, 1, 1]},
        "cmul": {"vector": "ColorMul", "default": [1, 1, 1, 1]}, "dmul": {"vector": "DryMul", "default": [1, 1, 1, 1]},
        "surf": {"custom": "return DP_Surface(Parameters, UV, U1, U2, float4(Col.rgb, 1), Rnd, Tint, Health, Ground, Leaf, Misc, Season, Look, CMul, DMul, ColT, DryT, NrmT, OutNormal, OutRough, OutSpec, OutThrough, OutAO);",
                 "include": INC, "out": "float3",
                 "in": {"UV": "uv0", "U1": "uv1", "U2": "uv2", "Col": "vc", "Rnd": "rnd", "Tint": "cd0", "Health": "cd1", "Ground": "ground", "Leaf": "leaf", "Misc": "misc",
                        "Season": "season.RGBA", "Look": "look.RGBA", "CMul": "cmul.RGBA", "DMul": "dmul.RGBA", "ColT": "colT", "DryT": "dryT", "NrmT": "nrmT"},
                 "outs": {"OutNormal": "float3", "OutRough": "float1", "OutSpec": "float1", "OutThrough": "float3", "OutAO": "float1"}},
    }
    pins = {"BaseColor": "surf", "Normal": "surf.OutNormal", "Roughness": "surf.OutRough", "Specular": "surf.OutSpec", "SubsurfaceColor": "surf.OutThrough", "AmbientOcclusion": "surf.OutAO"}
    if wind:
        n.update({
            "wind": {"mpc": "EnvWind"}, "phase": {"mpc": "EnvWindPhase"}, "win": {"mpc": "TrackWin"},
            "f1": mask("R", "phase"), "f0": mask("G", "phase"), "s1": mask("B", "phase"), "s0": mask("A", "phase"),
            "flow": {"class": "PreviousFrameSwitch", "in": {"Current Frame": "f1", "Previous Frame": "f0"}},
            "sway": {"class": "PreviousFrameSwitch", "in": {"Current Frame": "s1", "Previous Frame": "s0"}},
            "tracks": {"texture": "TracksT", "default": "/Game/World/RT_Tracks"},
            "motion": {"vector": "Motion", "default": [1, 1, 0, 0]},
            "wpo": {"custom": "return DP_Offset(Parameters, U1, U2, U3, float4(Col.rgb, 1), Wind, Flow, Sway, Ground, Leaf, Misc, Win, Tracks, Motion);", "include": INC, "out": "float3",
                    "in": {"U1": "uv1", "U2": "uv2", "U3": "uv3", "Col": "vc", "Wind": "wind", "Flow": "flow", "Sway": "sway", "Ground": "ground", "Leaf": "leaf", "Misc": "misc", "Win": "win",
                           "Tracks": "tracks", "Motion": "motion.RGBA"}},
        })
        pins["WorldPositionOffset"] = "wpo"
    return {"type": "material", "path": path, "model": "MSM_TwoSidedFoliage",
            "props": {"TwoSided": True, "MaterialDecalResponse": "MDR_None", **({"MaxWorldPositionOffsetDisplacement": 60} if wind else {})},
            "usage": ["Nanite", "Voxels", "InstancedStaticMeshes"], "nodes": n, "pins": pins}


# name: parent, season (FernAge, LeafAge-1, GrassDry, always), motion (flutter, trample, sink, leaf fall), look (roughness, light through, variation, snow), colour, dry colour
MI = {
    "MI_U_SwordFern": ("M_Plant", (.55, 0, 0, 0), (.5, 1, .45, 0), (1.0, .85, 1.0, 1), (1, 1, 1), (1, 1, 1)),
    "MI_U_Fern": ("M_Plant", (1, 0, 0, 0), (.7, 1, .5, 0), (1, 1.1, 1.0, 1), (1, 1, 1), (1.05, 1.18, 1.1)),
    "MI_U_Dead": ("M_Plant", (0, 0, 0, 1), (.4, 1, 0, 0), (1, .8, 1.1, .75), (1, 1, 1), (1.95, 1.62, 1.35)),
    "MI_U_Shrub": ("M_Plant", (0, 1, 0, 0), (1, .5, 0, 1), (1, 1.15, 1.0, 1), (1, 1, 1), (1, 1, 1)),
    "MI_U_Grass": ("M_Plant", (0, 0, .95, 0), (0, 1, 0, 0), (1, 1.0, 1.2, .8), (1, 1, 1), (1, 1, 1)),
    "MI_U_Sward": ("M_Plant", (0, 0, .95, 0), (-1, 1, 0, 0), (1, 1.15, 1.25, .45), (1.12, .93, .66), (1.12, 1.03, .84)),
    "MI_U_SwardDead": ("M_Plant", (0, 0, 0, 1), (-1, 1, 0, 0), (1, .9, 1.2, .40), (1, 1, 1), (1.05, .98, .84)),
    "MI_U_Bunch": ("M_Plant", (0, 0, .75, .30), (0, 1, 0, 0), (1, 1.0, 1.1, .8), (1, 1, 1), (1.02, 1, .92)),
    "MI_U_Straw": ("M_Plant", (0, 0, 0, 1), (0, 1, 0, 0), (1, .9, 1.2, .9), (1, 1, 1), (1.12, 1.14, 1.10)),
    "MI_U_Herb": ("M_Plant", (0, .75, .15, 0), (.6, 1, 0, 0), (1, 1.0, 1.0, 1), (1, 1, 1), (1, 1, 1)),
    "MI_U_Moss": ("M_PlantStatic", (0, 0, 0, .10), None, (1, .65, 1.2, 1), (.74, .80, .72), (1, 1, 1)),
    "MI_U_Litter": ("M_PlantStatic", (0, 0, 0, 0), None, (1, .6, 1.0, 1), (1, 1, 1), (1, 1, 1)),
}


def mi_for(n):
    k = n[3:]
    if k.startswith("SwordFernDead") or k.startswith(("LadyFernDead", "BrackenDead")):
        return "MI_U_Dead"
    if k.startswith(("SwardDead", "TurfDead", "MeadowGrassDead", "SedgeDead", "ReedDead")):
        return "MI_U_SwardDead"
    if "Dead_" in k:
        return "MI_U_Straw"
    for a, b in (("Sward", "MI_U_Sward"), ("Turf", "MI_U_Sward"), ("MeadowGrass", "MI_U_Sward"), ("SwordFern", "MI_U_SwordFern"), ("LadyFern", "MI_U_Fern"), ("Bracken", "MI_U_Fern"), ("Crozier", "MI_U_Fern"), ("Huckle", "MI_U_Shrub"), ("VineMaple", "MI_U_Shrub"), ("Blueberry", "MI_U_Shrub"),
                 ("Willow", "MI_U_Shrub"), ("Moss", "MI_U_Moss"), ("BunchGrass", "MI_U_Bunch"), ("Grass", "MI_U_Grass"), ("Sedge", "MI_U_Grass"), ("MeadowGrass", "MI_U_Grass"), ("Reed", "MI_U_Grass"),
                 ("Aspen", "MI_U_Litter"), ("Brown", "MI_U_Litter"), ("Litter", "MI_U_Litter"), ("Cone", "MI_U_Litter"), ("DeadBranch", "MI_U_Litter")):
        if k.startswith(a):
            return b
    return "MI_U_Herb"


def main():
    A = []
    A.append({"type": "object", "class": "TextureRenderTarget2D", "path": "/Game/World/RT_Tracks",
              "props": {"SizeX": 2048, "SizeY": 2048, "RenderTargetFormat": "RTF_RGBA16f", "AddressX": "TA_Clamp", "AddressY": "TA_Clamp", "ClearColor": "(R=0,G=0,B=0,A=0)"}})
    for n, k in (("T_Under_C", "hero"), ("T_Under_D", "hero"), ("T_Under_N", "masksbc7")):
        A.append({"type": "texture", "src": f"Assets/build/understory/{n}.png", "path": U + n, "kind": k, "wrap": "clamp"})
    A.append(material(U + "M_Plant", True))
    A.append(material(U + "M_PlantStatic", False))
    for n, (parent, season, motion, look, c, d) in MI.items():
        v = {"Season": list(season), "Look": list(look), "ColorMul": [*c, 1], "DryMul": [*d, 1]}
        if motion:
            v["Motion"] = list(motion)
        A.append({"type": "instance", "path": U + n, "parent": U + parent, "vectors": v})
    k = 0
    for f in sorted(BUILD.glob("SM_*.dmesh")):
        n = f.stem
        A.append({"type": "mesh", "src": f"Assets/build/understory/{n}.dmesh", "path": U + n, "materials": {"*": U + mi_for(n)}, "nanite": {"ShapePreservation": "Voxelize"}, "full_uv": 1, "no_df": True})
        k += 1
    (HERE / "import.json").write_text(json.dumps({"assets": A}, indent=1), encoding="utf-8")
    print(len(A), "entries,", k, "meshes")


if __name__ == "__main__":
    main()
