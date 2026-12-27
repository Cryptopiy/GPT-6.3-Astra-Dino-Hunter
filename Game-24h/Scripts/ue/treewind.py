"""Adds the tree wind to a material: `treewind.connect(material, height_m=38, reach_m=5)`. Owner: foliage team, Docs/FOLIAGE_TECH.md.
Reads MPC_Nature when it exists (WindDir, WindSpeed, WindGust, WindPhase, SnowCover, CameraPos), else Time and constants. No wind in the shadow pass."""
import unreal
mel = unreal.MaterialEditingLibrary
MPC = "/Game/Core/MPC_Nature"
INPUTS = ["P", "Pivot", "Up", "Col", "WindDir", "WindSpeed", "WindGust", "WindPhase", "SnowCover", "Height", "Reach", "Sway", "Bough", "Twig", "Flutter", "SnowLoad", "On", "Cam", "FadeStart", "FadeEnd"]


def node(m, cls, x, y, **kw):
    e = mel.create_material_expression(m, cls, x, y)
    for k, v in kw.items(): e.set_editor_property(k, v)
    return e


def connect(m, height_m=38, reach_m=5, sway=1.0, bough=1.0, twig=1.0, flutter=1.0, snow_load=1.0, fade_m=(110, 140), usage=True):
    """All numbers become scalar parameters of the material (group TreeWind), so instances can change them. fade end must be below wind_dist of the forest type."""
    if usage:
        for u in ("used_with_nanite", "used_with_instanced_static_meshes", "used_with_voxels"): m.set_editor_property(u, True)
    x = -1500; mpc = unreal.load_asset(MPC) if unreal.EditorAssetLibrary.does_asset_exist(MPC) else None
    names = set(str(p.get_editor_property("parameter_name")) for k in ("scalar_parameters", "vector_parameters") for p in mpc.get_editor_property(k)) if mpc else set()
    def par(name, v): return node(m, unreal.MaterialExpressionScalarParameter, x, 0, parameter_name="TW_" + name, default_value=float(v), group="TreeWind")
    def col(name, default, vec=False):
        if name in names: return node(m, unreal.MaterialExpressionCollectionParameter, x, 0, collection=mpc, parameter_name=name)
        if vec: return node(m, unreal.MaterialExpressionConstant4Vector, x, 0, constant=unreal.LinearColor(*default))
        return par(name, default)
    one = node(m, unreal.MaterialExpressionConstant, x, 0, r=1.0); zero = node(m, unreal.MaterialExpressionScalarParameter, x, 0, parameter_name="TW_ShadowWind", default_value=0.0, group="TreeWind", use_custom_primitive_data=True, primitive_data_index=7)
    on = node(m, unreal.MaterialExpressionShadowReplace, x + 200, 0); mel.connect_material_expressions(one, "", on, "Default"); mel.connect_material_expressions(zero, "", on, "Shadow")
    up = node(m, unreal.MaterialExpressionTransform, x + 200, 0, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL, transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    mel.connect_material_expressions(node(m, unreal.MaterialExpressionConstant3Vector, x, 0, constant=unreal.LinearColor(0, 0, 1, 1)), "", up, "")
    vc = node(m, unreal.MaterialExpressionVertexColor, x, 0); col4 = node(m, unreal.MaterialExpressionAppendVector, x + 200, 0)   # the default pin of vertex colour is rgb only
    mel.connect_material_expressions(vc, "", col4, "A"); mel.connect_material_expressions(vc, "A", col4, "B")
    src = {"P": (node(m, unreal.MaterialExpressionWorldPosition, x, 0, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS), ""),
           "Pivot": (node(m, unreal.MaterialExpressionObjectPositionWS, x, 0), ""), "Up": (up, ""), "Col": (col4, ""),
           "WindDir": (col("WindDir", (.8, .6, 0, 0), True), ""), "WindSpeed": (col("WindSpeed", 7), ""), "WindGust": (col("WindGust", .4), ""),
           "WindPhase": (col("WindPhase", 0) if "WindPhase" in names else node(m, unreal.MaterialExpressionTime, x, 0), ""), "SnowCover": (col("SnowCover", 0), ""),
           "Height": (par("Height", height_m * 100), ""), "Reach": (par("Reach", reach_m * 100), ""), "Sway": (par("Sway", sway), ""), "Bough": (par("Bough", bough), ""), "Twig": (par("Twig", twig), ""),
           "Flutter": (par("Flutter", flutter), ""), "SnowLoad": (par("SnowLoad", snow_load), ""), "On": (on, ""),
           "Cam": (node(m, unreal.MaterialExpressionCameraPositionWS, x, 0), ""), "FadeStart": (par("FadeStart", fade_m[0] * 100), ""), "FadeEnd": (par("FadeEnd", fade_m[1] * 100), "")}
    ins = []
    for n in INPUTS: i = unreal.CustomInput(); i.set_editor_property("input_name", n); ins.append(i)
    c = node(m, unreal.MaterialExpressionCustom, -700, 900, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, description="TreeWind", inputs=ins, include_file_paths=["/Dino/TreeWind.ush"],
             code="return FTreeWind::Offset(P, Pivot, Up, Col, WindDir.xy, WindSpeed, WindGust, WindPhase, SnowCover, Height, Reach, Sway, Bough, Twig, Flutter, SnowLoad, On, Cam, FadeStart, FadeEnd);")
    for k, n in enumerate(INPUTS):
        e, out = src[n]; e.set_editor_property("material_expression_editor_y", 700 + k * 60)
        if not mel.connect_material_expressions(e, out, c, n): raise RuntimeError("treewind: cannot connect " + n)
    mel.connect_material_property(c, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    m.set_editor_property("max_world_position_offset_displacement", 150.0)
    return c
