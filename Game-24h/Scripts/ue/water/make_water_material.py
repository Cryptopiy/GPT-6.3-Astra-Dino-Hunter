"""M_Water (single layer water), M_WaterDrop, M_WaterSpray. Look = Shaders/Water.ush. ARGS: {"only": ["M_Water"]}"""
import unreal
AT = unreal.AssetToolsHelpers.get_asset_tools(); EL = unreal.EditorAssetLibrary; ML = unreal.MaterialEditingLibrary; P = "/Game/Water"
MP = unreal.MaterialProperty; CT = unreal.CustomMaterialOutputType

def mat(name):
    path = f"{P}/{name}"
    m = unreal.load_asset(path) if EL.does_asset_exist(path) else AT.create_asset(name, P, unreal.Material, unreal.MaterialFactoryNew())
    # UE 5.8 removes alternating nodes on each pass through the mutating array.
    while ML.get_num_material_expressions(m):
        n = ML.get_num_material_expressions(m)
        ML.delete_all_material_expressions(m)
        if ML.get_num_material_expressions(m) >= n: raise RuntimeError("Cannot clear "+path)
    return m

class G:
    def __init__(s, m): s.m = m; s.y = 0
    def n(s, cls, **kw):
        s.y += 90; e = ML.create_material_expression(s.m, cls, -1400, s.y)
        for k, v in kw.items(): e.set_editor_property(k, v)
        return e
    def mpc(s, coll, name, default=0.0, vec=False):
        c = unreal.load_asset(coll) if EL.does_asset_exist(coll) else None
        names = [str(q.get_editor_property("parameter_name")) for q in (c.get_editor_property("vector_parameters" if vec else "scalar_parameters") if c else [])]
        if name in names: return s.n(unreal.MaterialExpressionCollectionParameter, collection=c, parameter_name=name)
        print("  parameter", name, "is not in", coll, "-> own parameter")
        if vec: return s.n(unreal.MaterialExpressionVectorParameter, parameter_name=name, default_value=unreal.LinearColor(*default))
        return s.n(unreal.MaterialExpressionScalarParameter, parameter_name=name, default_value=default)
    def tex(s, path, st=None):
        e = s.n(unreal.MaterialExpressionTextureObject, texture=unreal.load_asset(path))
        if st is not None: e.set_editor_property("sampler_type", st)
        return e
    def custom(s, code, inputs, outs, ret, includes):
        c = s.n(unreal.MaterialExpressionCustom, code=code, output_type=ret, description="Dino"); I = []
        for k in inputs: q = unreal.CustomInput(); q.set_editor_property("input_name", k); I.append(q)
        c.set_editor_property("inputs", I); O = []
        for k, t in outs: q = unreal.CustomOutput(); q.set_editor_property("output_name", k); q.set_editor_property("output_type", t); O.append(q)
        c.set_editor_property("additional_outputs", O); c.set_editor_property("include_file_paths", includes)
        for k, e in inputs.items():
            e, pin = e if isinstance(e, tuple) else (e, "")
            if not ML.connect_material_expressions(e, pin, c, k): print("  NOT CONNECTED", k)
        return c

F1, F2, F3, F4 = CT.CMOT_FLOAT1, CT.CMOT_FLOAT2, CT.CMOT_FLOAT3, CT.CMOT_FLOAT4
NAT, WAT = "/Game/Core/MPC_Nature", f"{P}/MPC_Water"

CODE = r"""
FDWIn I = (FDWIn)0;
const float3 W = LWCHackToFloat(GetWorldPosition(Parameters));
I.WPos = W * 0.01; I.V = Parameters.CameraVector;
I.PixelDepth = Parameters.ScreenPosition.w * 0.01;
I.Dx = ddx(I.WPos.xy); I.Dy = ddy(I.WPos.xy);
const float3 Cam = LWCHackToFloat(PrimaryView.WorldCameraOrigin);
const float k = max(BedDepth, Parameters.ScreenPosition.w) / max(Parameters.ScreenPosition.w, 1.0);
I.Bed = (Cam + (W - Cam) * k) * 0.01;
I.ViewPath = length(I.Bed - I.WPos);
I.Time = Time; I.Wind = Wind; I.Rain = Rain; I.Snow = Snow; I.Ice = Ice; I.Wet = Wet; I.Daylight = Daylight; I.Frost = Frost;
I.WindDir = normalize(WindDir.xy + float2(1e-4, 0)); I.Sun = SunDir.xyz; I.RippleC = float3(RippleC.xy, RippleC.w); I.Map = MapP;
I.ST = GetTranslatedWorldPosition(Parameters) * 0.01; I.UV = ScreenAlignedPosition(GetScreenPosition(Parameters)); I.ViewZ = BedDepth * 0.01;
FDWater o = DWaterShade(I, W0, W0Sampler, W1, W1Sampler, WR, WRSampler, CL, CLSampler, CR, CRSampler, RP, RPSampler, MA, MASampler, MB, MBSampler, FoamT, FoamTSampler, IceT, IceTSampler, BedT, BedTSampler, float4(LakeAbs.rgb, 0), float4(LakeSca.rgb, 0), float4(RivAbs.rgb, 0), float4(RivSca.rgb, 0));
Rough = o.Roughness; Spec = o.Specular; Base = o.BaseColor; Opac = o.Opacity; Scat = o.Scatter; Absb = o.Absorb; Behind = o.Behind; Refr = o.Refract;
return o.Normal;
"""

WPO = r"""
const float3 W = LWCHackToFloat(GetWorldPosition(Parameters)); const float2 P = W.xy * 0.01;
const float Zr = MZ.SampleLevel(MZSampler, (P - MapP.x) * MapP.y, 0).x;
if (Zr < -500 || MapP.w < 0.5) return float3(0, 0, -4000);
const float h = DWaterHeight(P, VC.r, Time, Wind, normalize(WindDir.xy + float2(1e-4, 0)), float3(RippleC.xy, RippleC.w), MapP, Ice, W0, W0Sampler, WR, WRSampler, RP, RPSampler, MA, MASampler, MB, MBSampler);
return float3(0, 0, (Zr + h * VC.g) * 100 - W.z);
"""
HOLE = "const float2 d = abs(LWCHackToFloat(GetWorldPosition(Parameters)).xy * 0.01 - Near.xy); return (Near.w > 0.5 && max(d.x, d.y) < Near.z - 0.04) ? 0.0 : 1.0;"

def water(name="M_Water", near=False):
    m = mat(name); g = G(m)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE if near else unreal.BlendMode.BLEND_MASKED)
    m.set_editor_property("tangent_space_normal", False)
    try: m.set_editor_property("has_pixel_animation", True)      # the picture moves though the mesh stands: TSR must not smear rings and glitter
    except Exception as e: print("  has_pixel_animation:", str(e)[:90])
    m.set_editor_property("refraction_method", unreal.RefractionMode.RM_2D_OFFSET)
    L = unreal.MaterialSamplerType
    sc = lambda n, d=0.0: g.mpc(NAT, n, d)
    vp = lambda n, v: g.n(unreal.MaterialExpressionVectorParameter, parameter_name=n, default_value=unreal.LinearColor(*v))
    I = {
        "BedDepth": g.n(unreal.MaterialExpressionSceneDepthWithoutWater, fallback_depth=100000.0),
        "Time": g.mpc(WAT, "WaterTime"), "Wind": g.mpc(WAT, "WaveWind", 2.0), "RippleC": g.mpc(WAT, "RippleCenter", (0, 0, 0, 0), True), "MapP": g.mpc(WAT, "WaterMap", (0, 0, 0, 0), True),
        "Rain": sc("Rain"), "Snow": sc("SnowCover"), "Ice": sc("IceCover"), "Wet": sc("Wetness"), "Daylight": sc("Daylight", 1.0), "Frost": sc("Frost"),
        "WindDir": g.mpc(NAT, "WindDir", (0.8, 0.6, 0, 0), True), "SunDir": g.mpc(NAT, "SunDir", (0.3, 0.7, 0.6, 0), True),
        "W0": g.tex(f"{P}/RT_Wave0", L.SAMPLERTYPE_LINEAR_COLOR), "W1": g.tex(f"{P}/RT_Wave1", L.SAMPLERTYPE_LINEAR_COLOR), "WR": g.tex(f"{P}/RT_WaveRiver", L.SAMPLERTYPE_LINEAR_COLOR),
        "CL": g.tex(f"{P}/RT_CausticLake", L.SAMPLERTYPE_LINEAR_COLOR), "CR": g.tex(f"{P}/RT_CausticRiver", L.SAMPLERTYPE_LINEAR_COLOR), "RP": g.tex(f"{P}/RT_WaterRipple", L.SAMPLERTYPE_LINEAR_COLOR),
        "MA": g.tex(f"{P}/RT_WaterMapA", L.SAMPLERTYPE_LINEAR_COLOR), "MB": g.tex(f"{P}/RT_WaterMapB", L.SAMPLERTYPE_LINEAR_COLOR),
        "FoamT": g.tex(f"{P}/T_WaterFoam_M", L.SAMPLERTYPE_MASKS), "IceT": g.tex(f"{P}/T_WaterIce_C", L.SAMPLERTYPE_COLOR), "BedT": g.tex("/Game/Ground/Textures/T_riverbed_CH", L.SAMPLERTYPE_COLOR),
        "LakeAbs": vp("LakeAbsorb", (0.50, 0.17, 0.24, 0)), "LakeSca": vp("LakeScatter", (0.0050, 0.0090, 0.0100, 0)),      # per metre
        "RivAbs": vp("RiverAbsorb", (0.38, 0.31, 0.60, 0)), "RivSca": vp("RiverScatter", (0.012, 0.012, 0.008, 0)),
    }
    O = [("Rough", F1), ("Spec", F1), ("Base", F3), ("Opac", F1), ("Scat", F3), ("Absb", F3), ("Behind", F3), ("Refr", F2)]
    c = g.custom(CODE, I, O, F3, ["/Dino/Water.ush"])
    for pin, p in (("return", MP.MP_NORMAL), ("Rough", MP.MP_ROUGHNESS), ("Spec", MP.MP_SPECULAR), ("Base", MP.MP_BASE_COLOR), ("Opac", MP.MP_OPACITY), ("Refr", MP.MP_REFRACTION)):
        if not ML.connect_material_property(c, pin, p): print("  NOT CONNECTED out", pin)
    if near:
        J = {k: I[k] for k in ("Time", "Wind", "WindDir", "RippleC", "MapP", "Ice", "W0", "WR", "RP", "MA", "MB")}
        J["MZ"] = g.tex(f"{P}/RT_WaterMapZ", L.SAMPLERTYPE_LINEAR_COLOR); J["VC"] = g.n(unreal.MaterialExpressionVertexColor)
        d = g.custom(WPO, J, [], F3, ["/Dino/Water.ush"]); ML.connect_material_property(d, "", MP.MP_WORLD_POSITION_OFFSET)
    else:
        d = g.custom(HOLE, {"Near": g.mpc(WAT, "NearSheet", (0, 0, 0, 0), True)}, [], F1, []); ML.connect_material_property(d, "", MP.MP_OPACITY_MASK)
    w = g.n(unreal.MaterialExpressionSingleLayerWaterMaterialOutput)
    ph = g.n(unreal.MaterialExpressionConstant, r=0.2)
    for e, pin, dst in ((c, "Scat", "ScatteringCoefficients"), (c, "Absb", "AbsorptionCoefficients"), (ph, "", "PhaseG"), (c, "Behind", "ColorScaleBehindWater")):
        if not ML.connect_material_expressions(e, pin, w, dst): print("  NOT CONNECTED", dst, ML.get_material_expression_input_names(w))
    return m

FX = r"""
const float fr = D.x; const float age = D.y;
const float2 cell = float2(fmod(fr, 4), floor(fr / 4));
float2 uv = (cell + saturate(UV)) * 0.25;
float4 t = Tex.Sample(TexSampler, uv);
"""
def fx(name, code, texture, opacity_scale):
    m = mat(name); g = G(m)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT); m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("two_sided", True); m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_VOLUMETRIC_NON_DIRECTIONAL)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    ds = [g.n(unreal.MaterialExpressionPerInstanceCustomData, data_index=i) for i in range(4)]
    a = g.n(unreal.MaterialExpressionAppendVector); ML.connect_material_expressions(ds[0], "", a, "A"); ML.connect_material_expressions(ds[1], "", a, "B")
    b = g.n(unreal.MaterialExpressionAppendVector); ML.connect_material_expressions(ds[2], "", b, "A"); ML.connect_material_expressions(ds[3], "", b, "B")
    d = g.n(unreal.MaterialExpressionAppendVector); ML.connect_material_expressions(a, "", d, "A"); ML.connect_material_expressions(b, "", d, "B")
    I = {"D": d, "UV": g.n(unreal.MaterialExpressionTextureCoordinate), "Tex": g.tex(texture, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR),
         "SunDir": g.mpc(NAT, "SunDir", (0.3, 0.7, 0.6, 0), True)}
    c = g.custom(FX + code, I, [("Alpha", F1)], F3, [])
    ML.connect_material_property(c, "return", MP.MP_BASE_COLOR); ML.connect_material_property(c, "Alpha", MP.MP_OPACITY)
    r = g.n(unreal.MaterialExpressionConstant, r=0.25); ML.connect_material_property(r, "", MP.MP_ROUGHNESS)
    df = g.n(unreal.MaterialExpressionDepthFade, fade_distance_default=6.0) if False else None
    return m

def main():
    only = ARGS.get("only") or ["M_Water", "M_WaterNear", "M_WaterDrop", "M_WaterSpray"]; done = []
    if "M_Water" in only: done.append(water())
    if "M_WaterNear" in only:
        done.append(water("M_WaterNear", True)); sm = unreal.load_asset(f"{P}/SM_WaterNear")
        if sm: sm.set_material(0, done[-1]); EL.save_loaded_asset(sm)
    if "M_WaterDrop" in only: done.append(fx("M_WaterDrop", "Alpha = t.a * 0.9; return saturate(t.rgb * 1.5 + 0.10);", f"{P}/T_WaterDrops_C", 1))
    if "M_WaterSpray" in only and EL.does_asset_exist(f"{P}/T_WaterSpray_C"): done.append(fx("M_WaterSpray", "const float er = lerp(0.02, 0.75, age * age); Alpha = saturate((t.a - er) / max(0.35, 1 - er)) * (D.w > 1.5 ? 0.35 : 0.85) * smoothstep(1.0, 0.55, age); return saturate(0.55 + t.rgb * 0.4);", f"{P}/T_WaterSpray_C", 1))
    for m in done: ML.recompile_material(m)
    yield "shaders"
    for m in done:
        print(m.get_name(), "errors:", list(unreal.DinoEditorLibrary.get_material_errors(m)) or "none"); EL.save_loaded_asset(m)
