"""Builds everything of /Game/Nature: noise textures, particle meshes, materials. Idempotent.
    python Tools/ued.py --sb nat run Scripts/ue/nature_build.py [--args '{"only":["M_NatRain"]}']
HLSL lives in Shaders/NatureFX.ush; the graphs here only feed parameters into it."""
import unreal, os, json
ONLY = ARGS.get("only")
D = "/Game/Nature"
MEL = unreal.MaterialEditingLibrary; EAL = unreal.EditorAssetLibrary; AT = unreal.AssetToolsHelpers.get_asset_tools()
P = unreal.MaterialProperty; SRC = ROOT + "/Source_Assets/nature/"


def want(n): return not ONLY or n in ONLY


def imp(name, folder=SRC, **props):
    t = unreal.AssetImportTask(); t.filename = folder + name + ".png"; t.destination_path = D; t.destination_name = name
    t.automated = True; t.replace_existing = True; t.save = False
    AT.import_asset_tasks([t]); x = unreal.load_asset(f"{D}/{name}")
    for k, v in props.items(): x.set_editor_property(k, v)
    EAL.save_loaded_asset(x); return x


def textures():
    TC = unreal.TextureCompressionSettings; TA = unreal.TextureAddress; G = unreal.TextureGroup
    if want("T_NatWeather"):
        imp("T_NatWeather_M", srgb=False, compression_settings=TC.TC_VECTOR_DISPLACEMENTMAP, lod_group=G.TEXTUREGROUP_WORLD, never_stream=True)
    if want("T_NatShape"):
        a = imp("T_NatShape_M", srgb=False, compression_settings=TC.TC_VECTOR_DISPLACEMENTMAP, mip_gen_settings=unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS, never_stream=True)
        path = f"{D}/VT_NatShape"
        v = unreal.load_asset(path) if EAL.does_asset_exist(path) else AT.create_asset("VT_NatShape", D, unreal.VolumeTexture, unreal.VolumeTextureFactory())
        v.set_editor_property("source2d_texture", a); v.set_editor_property("source2d_tile_size_x", 128); v.set_editor_property("source2d_tile_size_y", 128)
        v.set_editor_property("srgb", False); v.set_editor_property("compression_settings", TC.TC_VECTOR_DISPLACEMENTMAP); v.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_SIMPLE_AVERAGE)
        v.set_editor_property("source2d_texture", a); EAL.save_loaded_asset(v); print("VT_NatShape", v.blueprint_get_size_x() if hasattr(v, "blueprint_get_size_x") else "")
    if want("T_NatMoon") and os.path.exists(SRC + "T_NatMoon_C.png"):
        imp("T_NatMoon_C", srgb=True, address_x=TA.TA_CLAMP, address_y=TA.TA_CLAMP, never_stream=True)


def meshes():
    for n in ("SM_FxQuads", "SM_FxQuadsSmall"):
        if want(n): unreal.DinoEditorLibrary.import_static_mesh(f"Source_Assets/nature/{n}.dmesh", f"{D}/{n}", json.dumps({"nanite": False, "collision": "none", "df_scale": 0, "full_precision_uv": True, "lumen_cards": 0}))


class Mat:
    def __init__(s, name, **props):
        s.name = name; path = f"{D}/{name}"
        s.m = unreal.load_asset(path) if EAL.does_asset_exist(path) else AT.create_asset(name, D, unreal.Material, unreal.MaterialFactoryNew())
        from mat_clear import clear_graph; clear_graph(s.m); s.y = -600
        for k, v in props.items(): s.m.set_editor_property(k, v)

    def ex(s, cls, x=-900, **props):
        e = MEL.create_material_expression(s.m, cls, x, s.y); s.y += 90
        for k, v in props.items(): e.set_editor_property(k, v)
        return e

    def sc(s, name, v=0.0): return s.ex(unreal.MaterialExpressionScalarParameter, parameter_name=name, default_value=v)

    def vec(s, name, v=(0, 0, 0, 0)):
        e = s.ex(unreal.MaterialExpressionVectorParameter, parameter_name=name, default_value=unreal.LinearColor(*v)); return (e, "RGBA4")

    def vec3(s, name, v=(0, 0, 0, 0)): return (s.ex(unreal.MaterialExpressionVectorParameter, parameter_name=name, default_value=unreal.LinearColor(*v)), "")

    def tex(s, name, asset): return s.ex(unreal.MaterialExpressionTextureObjectParameter, parameter_name=name, texture=unreal.load_asset(asset), sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)

    def texc(s, asset): return s.ex(unreal.MaterialExpressionTextureObject, texture=unreal.load_asset(asset), sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)

    def uv(s, i): return s.ex(unreal.MaterialExpressionTextureCoordinate, coordinate_index=i)

    def link(s, a, b, pin):
        e, o = a if isinstance(a, tuple) else (a, "")
        if MEL.connect_material_expressions(e, o, b, pin): return
        names = [str(n) for n in MEL.get_material_expression_input_names(b)]; key = pin.replace(" ", "").lower()
        for n in names:  # display names differ from property names for some nodes
            if key in n.replace(" ", "").lower() or (key == "worldposition" and "position" in n.lower()) or len(names) == 1:
                if MEL.connect_material_expressions(e, o, b, n): return
        print("  LINK FAILED", s.name, pin, names)

    def rgba(s, v):  # vector parameter as float4
        e, o = v
        if o != "RGBA4": return v
        a = s.ex(unreal.MaterialExpressionAppendVector, -700); s.link((e, ""), a, "A"); s.link((e, "A"), a, "B"); return a

    def code(s, code, out=3, extra=(), **inputs):
        T = {1: unreal.CustomMaterialOutputType.CMOT_FLOAT1, 2: unreal.CustomMaterialOutputType.CMOT_FLOAT2, 3: unreal.CustomMaterialOutputType.CMOT_FLOAT3, 4: unreal.CustomMaterialOutputType.CMOT_FLOAT4}
        c = s.ex(unreal.MaterialExpressionCustom, -400, code=code, output_type=T[out], include_file_paths=["/Dino/NatureFX.ush"])
        ins = []
        for k in inputs:
            i = unreal.CustomInput(); i.set_editor_property("input_name", k); ins.append(i)
        c.set_editor_property("inputs", ins)
        ex = []
        for n, w in extra:
            o = unreal.CustomOutput(); o.set_editor_property("output_name", n); o.set_editor_property("output_type", T[w]); ex.append(o)
        if ex: c.set_editor_property("additional_outputs", ex)
        for k, v in inputs.items(): s.link(s.rgba(v) if isinstance(v, tuple) else v, c, k)
        return c

    def out(s, e, prop, pin=""):
        if isinstance(e, tuple): e, pin = e
        if not MEL.connect_material_property(e, pin, prop): print("  OUT FAILED", s.name, prop, pin)

    def interp(s, e, pin=""):
        v = s.ex(unreal.MaterialExpressionVertexInterpolator, -200); s.link((e, pin), v, ""); return v

    def done(s): 
        MEL.layout_material_expressions(s.m); MEL.recompile_material(s.m); DONE.append(s.m)


DONE = []
E = unreal
WEATHER, SHAPE = f"{D}/T_NatWeather_M", f"{D}/VT_NatShape"
BM, SM, DOM = unreal.BlendMode, unreal.MaterialShadingModel, unreal.MaterialDomain


def cam_rel(s): return s.ex(E.MaterialExpressionWorldPosition, world_position_shader_offset=E.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE)


def m_clouds():
    s = Mat("M_NatClouds", material_domain=DOM.MD_VOLUME, used_with_volumetric_cloud=True, blend_mode=BM.BLEND_ADDITIVE, two_sided=False)
    wp = cam_rel(s); att = s.ex(E.MaterialExpressionCloudSampleAttribute)
    par = dict(Cover=s.sc("Cover", .35), Density=s.sc("Density", 1), Type=s.sc("Type", 1), Erosion=s.sc("Erosion", .55), Dark=s.sc("Dark", 0), HeightKm=s.sc("HeightKm", 1.7), Air=s.vec3("Air"))
    fill = "FNfxCloud C; C.Cover=Cover; C.Dens=Density; C.Type=Type; C.Erosion=Erosion; C.Dark=Dark; C.HeightKm=HeightKm; C.Air=Air; float3 W = Rel - NfxPreView();\n"
    w = s.tex("Weather", WEATHER)
    col = s.code(fill + "return NfxCloudColumn(C, W, Hn, Weather, WeatherSampler);", 3, Rel=wp, Hn=(att, "NormAltitudeInLayer"), Weather=w, **par)
    back = s.ex(E.MaterialExpressionVolumetricAdvancedMaterialInput)
    strike = s.vec("Strike")
    dens = s.code(fill + """float3 Col = NfxCloudColumn(C, W, Hn, Weather, WeatherSampler);
float D = NfxCloudDensity(C, W, Col.z, Sh, Col, Shape, ShapeSampler);
Glow = 0; Albedo = 1 - Dark * 0.035;
if (Strike.w > 0 && ResolvedView.RenderingReflectionCaptureMask == 0) { float3 Q = W * 1e-5 - Strike.xyz; Q.z *= 1.6; float R2 = dot(Q, Q); Glow = float3(0.70, 0.77, 1.0) * Strike.w * D * (exp(-R2 * 1.1) * 0.02 + exp(-R2 * 0.12) * 0.0022); }
AO = lerp(1, saturate(0.35 + Hn * 1.3), 0.55);
return D * 0.052;""", 1, [("Glow", 3), ("Albedo", 1), ("AO", 1)], Rel=wp, Hn=(att, "NormAltitudeInLayer"), Sh=(att, "ShadowSampleDistance"), Weather=w, Shape=s.tex("Shape", SHAPE), Strike=strike, **par)
    s.out(dens, P.MP_SUBSURFACE_COLOR, "return"); s.out(dens, P.MP_EMISSIVE_COLOR, "Glow"); s.out(dens, P.MP_BASE_COLOR, "Albedo"); s.out(dens, P.MP_AMBIENT_OCCLUSION, "AO")
    a = s.ex(E.MaterialExpressionVolumetricAdvancedMaterialOutput, const_phase_g=0.72, const_phase_g2=-0.18, const_phase_blend=0.42, multi_scattering_approximation_octave_count=1,
             const_multi_scattering_contribution=0.72, const_multi_scattering_occlusion=0.20, const_multi_scattering_eccentricity=0.45, ground_contribution=True, gray_scale_material=True, ray_march_volume_shadow=True)
    s.link(col, a, "Conservative Density")
    s.done()


def m_sky():
    s = Mat("M_NatSky", shading_model=SM.MSM_UNLIT, blend_mode=BM.BLEND_OPAQUE, two_sided=True, is_sky=True)
    wp = cam_rel(s); view = s.ex(E.MaterialExpressionSkyAtmosphereViewLuminance); disk = s.ex(E.MaterialExpressionSkyAtmosphereLightDiskLuminance, light_index=0)
    hi = s.code("float3 D = normalize(Rel); return NfxCamera() + D * (900000.0 / max(D.z + 0.055, 0.055));", 3, Rel=wp)
    sun = s.ex(E.MaterialExpressionSkyAtmosphereLightIlluminance, light_index=0); s.link(hi, sun, "WorldPosition")
    moon = s.ex(E.MaterialExpressionSkyAtmosphereLightIlluminance, light_index=1); s.link(hi, moon, "WorldPosition")
    amb = s.ex(E.MaterialExpressionSkyAtmosphereDistantLightScatteredLuminance)
    moont = f"{D}/T_NatMoon_C" if EAL.does_asset_exist(f"{D}/T_NatMoon_C") else "/Engine/EngineResources/WhiteSquareTexture"
    c = s.code("return NfxSky(normalize(Rel), ViewLum, Disk, SunIll, MoonIll, Amb, SunDir, MoonDir, Night, Cirrus, Alto, StarAngle, Air, MoonTex, MoonTexSampler, Weather, WeatherSampler, ResolvedView.RenderingReflectionCaptureMask > 0);", 3,
               Rel=wp, ViewLum=view, Disk=disk, SunIll=sun, MoonIll=moon, Amb=amb, SunDir=s.vec("SunDir", (0, 0, 1, 0)), MoonDir=s.vec("MoonDir", (0, 0, 1, 0)), Night=s.sc("Night"), Cirrus=s.sc("Cirrus", .3), Alto=s.sc("Alto", .3), StarAngle=s.sc("StarAngle"), Air=s.vec3("Air"),
               MoonTex=s.texc(moont), Weather=s.tex("Weather", WEATHER))
    s.out(c, P.MP_EMISSIVE_COLOR); s.done()


def light_params(s): return dict(SunCol=s.vec3("SunCol"), SunDir=s.vec3("SunDir", (0, 0, 1, 0)), MoonCol=s.vec3("MoonCol"), MoonDir=s.vec3("MoonDir", (0, 0, 1, 0)), FlashCol=s.vec3("FlashCol"), FlashDir=s.vec3("FlashDir", (0, 0, 1, 0)))


def m_mist():
    s = Mat("M_NatMist", shading_model=SM.MSM_UNLIT, blend_mode=BM.BLEND_ALPHA_COMPOSITE, two_sided=True, disable_depth_test=True, use_translucency_vertex_fog=False, translucency_pass=E.MaterialTranslucencyPass.MTP_BEFORE_DOF)
    wp = cam_rel(s); sd = s.ex(E.MaterialExpressionSceneDepth)
    amb = s.ex(E.MaterialExpressionSkyAtmosphereDistantLightScatteredLuminance)
    c = s.code("float3 Dn = normalize(Rel); float Dep = SD / max(0.05, dot(Dn, ResolvedView.ViewForward)); float4 M = NfxMist(Dn, Dep, Parameters.SvPosition.xy, SunCol, SunDir, MoonCol, MoonDir, FlashCol, FlashDir, Amb * Dim, Amount, Slope, Air, MapHalf, NatureMap, NatureMapSampler, Shape, ShapeSampler); Alpha = M.a; return M.rgb;",
               3, [("Alpha", 1)], Rel=wp, SD=sd, Amb=amb, Dim=s.sc("Dim", 1), Amount=s.sc("Amount"), Slope=s.sc("Slope"), Air=s.vec("Air"), MapHalf=s.sc("MapHalf"), NatureMap=s.tex("NatureMap", "/Engine/EngineResources/Black"), Shape=s.tex("Shape", SHAPE), **light_params(s))
    s.out(c, P.MP_EMISSIVE_COLOR, "return"); s.out(c, P.MP_OPACITY, "Alpha"); s.done()


def fx_common(s):
    d = dict(Corner=s.uv(0), UV1=s.uv(1), UV2=s.uv(2), Travel=s.vec3("Travel"), Vel=s.vec3("Velocity"), Box=s.vec3("Box", (1500, 1500, 1200, 0)), Centre=s.vec3("Centre"), Amount=s.sc("Amount"), Size=s.sc("Size", 1), Time=s.sc("Time"),
             MapHalf=s.sc("MapHalf"), NatureMap=s.tex("NatureMap", "/Engine/EngineResources/Black"), Rel=s.ex(E.MaterialExpressionWorldPosition, world_position_shader_offset=E.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE_NO_OFFSETS))
    return d


# the quad file holds: uv0 corner, uv1 = (rnd x, rnd y), uv2 = (rnd z, r1), and r2 = frac of a hash
HEAD = "float3 Rnd = float3(UV1.x, UV1.y, UV2.x); float2 R2 = float2(UV2.y, frac(UV2.y * 97.31 + UV1.x * 13.7)); "
LIT = dict(blend_mode=BM.BLEND_TRANSLUCENT, shading_model=SM.MSM_DEFAULT_LIT, translucency_lighting_mode=E.TranslucencyLightingMode.TLM_VOLUMETRIC_NON_DIRECTIONAL, two_sided=True, use_translucency_vertex_fog=True)


def m_rain():
    s = Mat("M_NatRain", **LIT); f = fx_common(s)
    v = s.code(HEAD + "float A; float2 C = (Corner - .5) * float2(1.47, 1.18) + .5; float3 O = NfxRain(C, Rnd, R2, Travel, Vel, Box, Centre, Amount, Size, MapHalf, NatureMap, NatureMapSampler, A); Alpha = A; return O - Rel;", 3, [("Alpha", 1)], **f)
    s.out(v, P.MP_WORLD_POSITION_OFFSET, "return"); a = s.interp(v, "Alpha")
    g = s.code("float x = 1 - abs(UV.x * 2 - 1); float y = saturate(UV.y * 3) * saturate((1 - UV.y) * 3); return A * smoothstep(0, 0.9, x) * y * 0.47;", 1, UV=s.uv(0), A=a)
    s.out(s.vec3("SkyGlint", (.0, .0, .0, 0)), P.MP_EMISSIVE_COLOR)
    s.out(g, P.MP_OPACITY); s.out(s.ex(E.MaterialExpressionConstant3Vector, constant=E.LinearColor(.95, .97, 1, 1)), P.MP_BASE_COLOR); s.out(s.ex(E.MaterialExpressionConstant, r=1.0), P.MP_ROUGHNESS); s.done()


def m_snow():
    s = Mat("M_NatSnow", **LIT); f = fx_common(s)
    v = s.code(HEAD + "float A; float3 O = NfxSnow(Corner, Rnd, R2, Travel, Vel, Box, Centre, Amount, Size, Time, MapHalf, NatureMap, NatureMapSampler, A); Alpha = A; return O - Rel;", 3, [("Alpha", 1)], **f)
    s.out(v, P.MP_WORLD_POSITION_OFFSET, "return"); a = s.interp(v, "Alpha")
    g = s.code("float2 P = UV * 2 - 1; float r = length(P); float t = atan2(P.y, P.x); r *= 1 + 0.16 * sin(t * 3 + R.y * 40) + 0.10 * sin(t * 5 + R.y * 90); return A * smoothstep(1.0, 0.25, r) * 0.92;", 1, UV=s.uv(0), R=s.uv(2), A=a)
    s.out(g, P.MP_OPACITY); s.out(s.ex(E.MaterialExpressionConstant3Vector, constant=E.LinearColor(.97, .98, 1, 1)), P.MP_BASE_COLOR); s.out(s.ex(E.MaterialExpressionConstant, r=1.0), P.MP_ROUGHNESS); s.done()


def m_splash():
    s = Mat("M_NatSplash", **LIT); f = fx_common(s)
    sd = s.ex(E.MaterialExpressionSceneDepth)
    v = s.code(HEAD + "float A, G; float3 O = NfxSplash(Corner, Rnd, R2, Time, Amount, A, G) + Keep * 1e-12; Alpha = A; Age = G; return O - Rel;", 3, [("Alpha", 1), ("Age", 1)], Keep=sd, **f)
    s.out(v, P.MP_WORLD_POSITION_OFFSET, "return"); a = s.interp(v, "Alpha"); g = s.interp(v, "Age")
    o = s.code("return A * NfxSplashMask(UV, G, R.y) * 0.55;", 1, UV=s.uv(0), R=s.uv(2), A=a, G=g)
    s.out(o, P.MP_OPACITY); s.out(s.ex(E.MaterialExpressionConstant3Vector, constant=E.LinearColor(.95, .97, 1, 1)), P.MP_BASE_COLOR); s.out(s.ex(E.MaterialExpressionConstant, r=1.0), P.MP_ROUGHNESS); s.done()


def m_motes():
    s = Mat("M_NatMotes", **LIT); f = fx_common(s)
    v = s.code(HEAD + "float A; float3 O = NfxMotes(Corner, Rnd, R2, Travel, Box, Centre, Amount, Size, Time, A); Alpha = A; return O - Rel;", 3, [("Alpha", 1)], **f)
    s.out(v, P.MP_WORLD_POSITION_OFFSET, "return"); a = s.interp(v, "Alpha")
    g = s.code("float r = length(UV * 2 - 1); return A * smoothstep(1.0, 0.1, r) * 0.85;", 1, UV=s.uv(0), A=a)
    s.out(g, P.MP_OPACITY); s.out(s.ex(E.MaterialExpressionConstant3Vector, constant=E.LinearColor(.95, .90, .74, 1)), P.MP_BASE_COLOR); s.out(s.ex(E.MaterialExpressionConstant, r=1.0), P.MP_ROUGHNESS); s.done()


def m_leaf():
    s = Mat("M_NatLeaf", blend_mode=BM.BLEND_MASKED, shading_model=SM.MSM_TWO_SIDED_FOLIAGE, two_sided=True, tangent_space_normal=False); f = fx_common(s)
    v = s.code(HEAD + "float3 N; float3 O = NfxLeaf(Corner, Rnd, R2, Travel, Box, Centre, Amount, Time, MapHalf, NatureMap, NatureMapSampler, N); Nrm = N; return O - Rel;", 3, [("Nrm", 3)], **f)
    s.out(v, P.MP_WORLD_POSITION_OFFSET, "return"); n = s.interp(v, "Nrm"); s.out(n, P.MP_NORMAL)
    c = s.code("float4 C = NfxLeafColour(UV, R.y); Mask = C.a; return C.rgb;", 3, [("Mask", 1)], UV=s.uv(0), R=s.uv(2))
    s.out(c, P.MP_BASE_COLOR, "return"); s.out(c, P.MP_OPACITY_MASK, "Mask"); s.out(c, P.MP_SUBSURFACE_COLOR, "return"); s.out(s.ex(E.MaterialExpressionConstant, r=.6), P.MP_ROUGHNESS); s.done()


def m_bolt():
    s = Mat("M_NatBolt", shading_model=SM.MSM_UNLIT, blend_mode=BM.BLEND_OPAQUE, used_with_instanced_static_meshes=True)
    s.out(s.code("return float3(0.80, 0.86, 1.0) * Glow;", 3, Glow=s.sc("Glow", 1000)), P.MP_EMISSIVE_COLOR); s.done()


def main():
    textures(); meshes()
    for f in (m_clouds, m_sky, m_mist, m_rain, m_snow, m_splash, m_motes, m_leaf, m_bolt):
        n = {"m_clouds": "M_NatClouds", "m_sky": "M_NatSky", "m_mist": "M_NatMist", "m_rain": "M_NatRain", "m_snow": "M_NatSnow", "m_splash": "M_NatSplash", "m_motes": "M_NatMotes", "m_leaf": "M_NatLeaf", "m_bolt": "M_NatBolt"}[f.__name__]
        if want(n): f(); yield 0.1
    yield "shaders"
    for m in DONE:
        e = unreal.DinoEditorLibrary.get_material_errors(m); print(m.get_name(), "OK" if not e else "\n   ".join(["ERRORS"] + list(e)[:6]))
        if not e: yield from save_when_free(m)


def save_when_free(m, minutes=9):
    """A running uncooked game keeps the .uasset open and the editor's save then fails without a word. Wait for the file, save, look at its date."""
    import time
    f = f"{ROOT}/Content/Nature/{m.get_name()}.uasset"; end = time.time() + minutes * 60; told = False
    while time.time() < end:
        t = time.time(); EAL.save_loaded_asset(m, False)
        if os.path.exists(f) and os.path.getmtime(f) >= t - 2: print("  saved", m.get_name()); return
        if not told: print("  waiting for a game that reads", m.get_name()); told = True
        yield 4.0
    print("  NOT SAVED", m.get_name())
