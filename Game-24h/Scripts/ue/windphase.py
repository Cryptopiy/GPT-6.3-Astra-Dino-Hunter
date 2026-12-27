"""WindPhase of MPC_Nature with a correct previous frame. A collection has no old values, so a plain CollectionParameter gives wrong motion vectors
(TSR smears swaying leaves). In the previous-frame evaluation the Time node is View.PrevFrameGameTime: the phase goes back by one frame of wind.
Every material whose World Position Offset uses the wind must take WindPhase from here. The rate is that of UNatureSubsystem::Step."""
import unreal
MEL = unreal.MaterialEditingLibrary
CODE = "// DN_PREV\nreturn Ph + (Now - View.GameTime) * (0.35 + Sp * (1 + 0.8 * Gu) * 0.16);"


def wind_phase(m, collection):
    def par(p):
        e = MEL.create_material_expression(m, unreal.MaterialExpressionCollectionParameter, -2200, 0); e.set_editor_property("collection", collection); e.set_editor_property("parameter_name", p); return e
    c = MEL.create_material_expression(m, unreal.MaterialExpressionCustom, -1900, 0); c.set_editor_property("code", CODE); c.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1); c.set_editor_property("description", "WindPhase with previous frame"); L = []
    for k in ("Ph", "Now", "Sp", "Gu"): i = unreal.CustomInput(); i.set_editor_property("input_name", k); L.append(i)
    c.set_editor_property("inputs", L)
    for k, x in (("Ph", par("WindPhase")), ("Now", MEL.create_material_expression(m, unreal.MaterialExpressionTime, -2200, 200)), ("Sp", par("WindSpeed")), ("Gu", par("WindGust"))):
        if not MEL.connect_material_expressions(x, "", c, k): raise RuntimeError("wind_phase: link " + k)
    return c
