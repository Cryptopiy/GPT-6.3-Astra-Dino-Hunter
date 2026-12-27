"""Imports Work/planting/meshes/*.dmesh (Scripts/planting/standins.py) as /Game/Planting/Standin/SM_<name> with one vertex colour material.
ARGS: only (prefix), ground (bool: also the test ground meshes of Work/planting/meshes_ground)"""
import unreal, json, os, glob
A = unreal.AssetToolsHelpers.get_asset_tools(); E = unreal.EditorAssetLibrary; ME = unreal.MaterialEditingLibrary; L = unreal.DinoEditorLibrary; D = "/Game/Planting/Standin"


def material(name, two, water=False):
    p = f"{D}/{name}"
    if E.does_asset_exist(p): return p
    m = A.create_asset(name, D, unreal.Material, unreal.MaterialFactoryNew())
    if water:
        c = ME.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, -400, 0); c.set_editor_property("constant", unreal.LinearColor(.012, .022, .026, 1)); ME.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR); r = .04
    else:
        v = ME.create_material_expression(m, unreal.MaterialExpressionVertexColor, -600, 0); ME.connect_material_property(v, "", unreal.MaterialProperty.MP_BASE_COLOR); r = .82
        if two: m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE); m.set_editor_property("two_sided", True); ME.connect_material_property(v, "", unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    k = ME.create_material_expression(m, unreal.MaterialExpressionConstant, -400, 300); k.set_editor_property("r", r); ME.connect_material_property(k, "", unreal.MaterialProperty.MP_ROUGHNESS)
    for f in ("used_with_nanite", "used_with_instanced_static_meshes", "used_with_voxels"):
        try: m.set_editor_property(f, True)
        except Exception as e: print(f, e)
    ME.recompile_material(m); E.save_asset(p); return p


def main():
    leaf, solid, water = material("M_Leaf", True), material("M_Solid", False), material("M_Water", False, True); n = 0
    fs = sorted(glob.glob(ROOT + "/Work/planting/meshes/*.dmesh"))
    if ARGS.get("ground"): fs = sorted(glob.glob(ROOT + "/Work/planting/meshes_ground/*.dmesh")) + (fs if ARGS.get("all") else [])
    for f in fs:
        b = os.path.basename(f)[:-6]
        if ARGS.get("only") and not b.startswith(ARGS["only"]): continue
        ro = b.startswith(("ground", "boulder", "giant", "ledge", "stone", "cobble", "pebble", "log", "drift", "branch", "stump", "snag", "moss", "twigs")); w = b == "water"
        o = {"materials": {"*": water if w else solid if ro else leaf}, "nanite": not w, "collision": "none", "nanite_shape": "none" if ro or w else "voxel" if b.startswith(("fir", "cedar", "aspen")) else "area"}
        L.import_static_mesh(f, f"{D}/SM_{b}", json.dumps(o)); n += 1
        if n % 4 == 0: yield
    print(n, "meshes imported")
