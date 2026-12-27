"""Everything under /Game/Fx: textures, meshes, materials, test map. python Tools/ued.py --sb fx run Scripts/ue/fx_assets.py --args '{"only":["sprite","debris","tracks","blood","map"]}'
Sources: Scripts/fx/fluid.py, debris.py, tiles.py, prints.py, blood.py, tex.py -> Source_Assets/fx
"""
import unreal, json, os, importlib
import matlib, texlib
L = unreal.DinoEditorLibrary; EAL = unreal.EditorAssetLibrary
S = "Source_Assets/fx/"; G = "/Game/Fx/"
def has(f): return os.path.exists(ROOT + "/" + S + f)

def T(f, dst, **o):
    return texlib.tex(S + f, G + dst, **o)

LIN = dict(type="M", srgb=False, compression="BC7")

def sprite():
    names = {}
    for n in ("Burst", "Puff", "Breath", "Muzzle"):
        for k in "AB": names[n + k] = T(f"T_{n}_{k}.png", f"Sprites/T_{n}_{k}", **LIN)
    names["Flame"] = T("T_Flame_M.png", "Sprites/T_Flame_M", **LIN)
    # premultiplied: smoke covers, flames add
    m = matlib.Mat(G + "Sprites/M_FxSprite", blend="AlphaComposite", usage=(), two_sided=True, translucency_lighting_mode=unreal.TranslucencyLightingMode.TLM_VOLUMETRIC_DIRECTIONAL,
                   translucency_directional_lighting_intensity=1.0, use_translucency_vertex_fog=True, tangent_space_normal=False, disable_depth_test=False)
    m.scalar("FlameNits", 1.0)
    inp = {k: m.texobj(k, "M", v) for k, v in names.items()}
    uv2, uv1, uv3 = m.uv(2), m.uv(1), m.uv(3)
    df = m.add("DepthFade", {"FadeDistance": uv2.r, "Opacity": 1.0})
    pd = m.add("PixelDepth")
    inp.update(FADE=df, PD=pd, FS=uv1, HS=uv3, CF=uv2.g, NITS=m.scalar("FlameNits", 1.0))
    h = m.hlsl('''
float3 R = Parameters.TangentToWorld[0], U = Parameters.TangentToWorld[1], V = Parameters.CameraVector;
FFxSprite s = FxSpriteShade(UV0, FS, HS, VCOL, R, U, V, normalize(MPC_SunDir.xyz), MPC_Daylight, BurstA, BurstB, PuffA, PuffB, BreathA, BreathB, MuzzleA, MuzzleB, Flame, FlameSampler, NITS);
float near = saturate((PD - 3) / max(CF, 1)); float a = saturate(s.Alpha) * FADE * near;
Em = s.Emissive * FADE * near; Al = a;
float3 sun = normalize(MPC_SunDir.xyz); Nn = normalize(lerp(V, sun, .7 * saturate(MPC_Daylight * 2)));
return s.Color * a;''', inp, returns=3, outs=dict(Em=3, Al=1, Nn=3), includes=("/Dino/FxSprite.ush",), name="sprite")
    m.out(BaseColor=h, EmissiveColor=h.Em, Opacity=h.Al, Normal=h.Nn, Roughness=1.0, Specular=0.0)
    yield from m.done()

def debris():
    M = G + "Debris/"
    clod = T("T_Clod_C.png", "Debris/T_Clod_C", type="C") if has("T_Clod_C.png") else None
    bark = "References/textures/bark_douglasfir.png"
    def cd(m): return [m.add("PerInstanceCustomData", const_default_value=1.0, data_index=i) for i in range(4)]
    tile = unreal.load_asset(G + "Tracks/TA_Ground")
    # earth, stone, snow, wood: from the ground tiles, sampled in object space
    def solid(name, slice_, size, rough, tint=(1, 1, 1), wet=1.0, sss=0.0):
        m = matlib.Mat(M + "M_FxP_" + name, usage=("instanced",)); c = cd(m)
        t = m.node("TextureObjectParameter", parameter_name="Tiles"); t.set_editor_property("texture", tile); t = matlib.Pin(m, t)
        h = m.hlsl(f'''
float3 lp = LP * {1/size:.5f} * 10.0 + CX.w * 7.3; float3 n = abs(LN) + .01; n = pow(n, 4); n /= n.x + n.y + n.z; float sl = {slice_};
float4 a = Tiles.Sample(TilesSampler, float3(lp.yz, sl)) * n.x + Tiles.Sample(TilesSampler, float3(lp.xz, sl)) * n.y + Tiles.Sample(TilesSampler, float3(lp.xy, sl)) * n.z;
float w = saturate(MPC_Wetness * 1.2) * {wet}; float3 c = a.rgb * CX.rgb * float3{tint}; c = lerp(c, pow(max(c, 0), 1.15) * .68, w); Ro = lerp({rough}, {rough} * .45, w); Ao = saturate(.45 + a.a * .8); return c * lerp(.75, 1.05, a.a);''',
            dict(Tiles=t, LP=m.add("LocalPosition"), LN=m.transform(m.wnormal(), "TRANSFORMSOURCE_WORLD", "TRANSFORM_INSTANCE"), CX=m.add("AppendVector", {"A": m.add("AppendVector", {"A": m.add("AppendVector", {"A": c[0], "B": c[1]}), "B": c[2]}), "B": c[3]})), returns=3, outs=dict(Ro=1, Ao=1))
        m.out(BaseColor=h, Roughness=h.Ro, AmbientOcclusion=h.Ao); return m
    for a in (("Clod", 1, 60, .85, (1, 1, 1)), ("Pebble", 4, 260, .6, (1.05, 1.03, 1)), ("Snow", 6, 60, .8, (1.02, 1.03, 1.05), 0.0), ("Splinter", 9, 40, .8, (1, 1, 1)), ("Bark", 10, 50, .9, (1, 1, 1)), ("Twig", 10, 60, .9, (.75, .72, .7))):
        yield from solid(*a).done()
    # needles, grass bits: plain colours, two sided light
    m = matlib.Mat(M + "M_FxP_Needle", usage=("instanced",)); m.out(BaseColor=m.hlsl("float r = frac(CX * 7.31); return lerp(float3(.105,.042,.016), float3(.17,.085,.035), r) * lerp(1,.6,MPC_Wetness);", dict(CX=cd(m)[3] + m.random())), Roughness=.6); yield from m.done()
    m = matlib.Mat(M + "M_FxP_Grass", usage=("instanced",), two_sided=True, shading="TwoSidedFoliage"); c = m.hlsl("float r = RND; float3 g = lerp(float3(.075,.13,.025), float3(.11,.17,.04), r), s = lerp(float3(.52,.40,.20), float3(.70,.58,.34), r); return lerp(g, s, saturate(CX * 1.2 - r * .15));", dict(CX=cd(m)[3])); m.out(BaseColor=c, Roughness=.55, SubsurfaceColor=c * .55); yield from m.done()
    # leaves: 4 x 3 sheet, 100+ = autumn sheet
    if has("T_LeafG_C.png"):
        g_, y_ = T("T_LeafG_C.png", "Debris/T_LeafG_C", type="C", coverage=0.35), T("T_LeafY_C.png", "Debris/T_LeafY_C", type="C", coverage=0.35)
        m = matlib.Mat(M + "M_FxP_Leaf", usage=("instanced",), two_sided=True, shading="TwoSidedFoliage", blend="Masked")
        h = m.hlsl('''float i = fmod(CX, 100); float2 c = float2(fmod(i, 4), floor(i / 4)); float2 u = (c + clamp(UV0, .01, .99)) / float2(4, 3); float4 t = CX >= 100 ? Texture2DSampleBias(Y, YSampler, u, -.5) : Texture2DSampleBias(Gr, GrSampler, u, -.5); A = t.a; return t.rgb;''', dict(CX=cd(m)[3], Gr=m.texobj("Green", "C", g_), Y=m.texobj("Yellow", "C", y_)), returns=3, outs=dict(A=1))
        m.out(BaseColor=h, OpacityMask=h.A, Roughness=.55, SubsurfaceColor=h * .7); yield from m.done()
    # drops: water is mostly a lens, small enough for a thin translucent shell; blood is dark and glossy
    m = matlib.Mat(M + "M_FxP_Drop", usage=("instanced",), blend="Translucent", translucency_lighting_mode=unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
    c = cd(m); fr = m.add("Fresnel", exponent=3.0, base_reflect_fraction=.06)
    m.out(BaseColor=m.hlsl("return lerp(float3(.55,.6,.62), float3(.13,.095,.06), CX);", dict(CX=c[3])), Opacity=m.hlsl("return saturate(lerp(.16 + F * .75, .85, CX));", dict(F=fr, CX=c[3]), returns=1), Roughness=.05, Specular=.6); yield from m.done()
    m = matlib.Mat(M + "M_FxP_Blood", usage=("instanced",)); m.out(BaseColor=(.11, .004, .004), Roughness=.12, Specular=.5); yield from m.done()
    m = matlib.Mat(M + "M_FxP_Fly", usage=("instanced",), two_sided=True, blend="Masked")
    h = m.hlsl('''float wing = VCOL.r; float d = frac(sin(dot(floor(SVP.xy), float2(12.99, 78.23))) * 43758.5); A = wing > .5 ? step(d, .30) : 1; Ro = .25; return wing > .5 ? float3(.10,.10,.105) : (VCOL.g > .5 ? float3(.10,.028,.018) : lerp(float3(.012,.014,.016), float3(.012,.03,.022), VCOL.b * 2));''', dict(SVP=m.add("PixelDepth")), returns=3, outs=dict(A=1, Ro=1))
    h.node.set_editor_property("code", str(h.node.get_editor_property("code")).replace("SVP.xy", "Parameters.SvPosition.xy")); m.out(BaseColor=h, OpacityMask=h.A, Roughness=h.Ro, Metallic=0.0); yield from m.done()
    for n in ("Clod", "Pebble", "Snow", "Splinter", "Bark", "Leaf", "Needle", "Grass", "Twig", "Drop", "Blood", "Fly"):
        if not EAL.does_asset_exist(M + "M_FxP_" + n): print("no material for", n); continue
        L.import_static_mesh(S + f"SM_Fx_{n}.dmesh", M + "SM_Fx_" + n, json.dumps({"materials": {"*": M + "M_FxP_" + n}, "nanite": False, "collision": "none"}))
    print("meshes ok")

DEC = dict(domain="DeferredDecal", blend="Translucent", usage=(), tangent_normal=False)
PIX = "float dist = length(CAM - WPOS); float pix = dist * View.ClipToView[0][0] * View.ViewSizeAndInvSize.z * 2;"

def arr(m): x = m.node("TextureObjectParameter", parameter_name="Tiles"); x.set_editor_property("texture", unreal.load_asset(G + "Tracks/TA_Ground")); return matlib.Pin(m, x)

def tracks():
    n = 11; tl = []
    for i in range(n): tl.append(unreal.load_asset(T(f"tile_{i:02d}.png", f"Tracks/Src/T_Tile_{i:02d}", type="C", srgb=True, compression="BC7")))
    yield 0.5
    pa = G + "Tracks/TA_Ground"; ta = unreal.load_asset(pa) if EAL.does_asset_exist(pa) else unreal.AssetToolsHelpers.get_asset_tools().create_asset("TA_Ground", G + "Tracks", unreal.Texture2DArray, unreal.Texture2DArrayFactory())
    ta.set_editor_property("source_textures", []); ta.set_editor_property("source_textures", tl)
    for k, v in dict(address_x=unreal.TextureAddress.TA_WRAP, address_y=unreal.TextureAddress.TA_WRAP, srgb=True, compression_settings=unreal.TextureCompressionSettings.TC_BC7).items(): ta.set_editor_property(k, v)
    EAL.save_loaded_asset(ta, False); print("array", ta.get_editor_property("source_textures").__len__())
    pr = T("T_Prints_H.png", "Tracks/T_Prints_H", type="H", srgb=False, compression="r16f", address="clamp")
    nz = T("T_FxNoise_M.png", "Tracks/T_FxNoise_M", **LIN)
    c = G + "MPC_Fx"
    m = matlib.Mat(G + "Tracks/M_FxTrack", **DEC)
    h = m.hlsl(PIX + '''float dz = .5;
#if defined(DECAL_PRIMITIVE) && DECAL_PRIMITIVE
dz = Parameters.LightVector.z;
#endif
FFxDecal d = FxTrack(UV0, dz, Parameters.CameraVector, WPOS, dist, pix, Prints, PrintsSampler, Tiles, TilesSampler, Noise, NoiseSampler, normalize(MPC_SunDir.xyz), MPC_Daylight, MPC_Wetness, MPC_Rain, MPC_SnowCover, TIME, TREM);
Nn = d.N; Ro = d.Rough; Sp = d.Spec; Al = d.Alpha; return d.Color;''', dict(Prints=m.texobj("Prints", "H", pr), Tiles=arr(m), Noise=m.texobj("Noise", "M", nz), TREM=m.mpc("Tremor", c)), returns=3, outs=dict(Nn=3, Ro=1, Sp=1, Al=1), includes=("/Dino/FxDecals.ush",), name="track")
    m.out(BaseColor=h, Normal=h.Nn, Roughness=h.Ro, Specular=h.Sp, Opacity=h.Al); yield from m.done()
    m = matlib.Mat(G + "Tracks/M_FxBeaten", **DEC)
    h = m.hlsl(PIX + '''FFxDecal d = FxBeaten(UV0, Parameters.CameraVector, WPOS, dist, pix, Tiles, TilesSampler, Noise, NoiseSampler, MPC_Wetness, MPC_SnowCover);
Nn = d.N; Ro = d.Rough; Al = d.Alpha; return d.Color;''', dict(Tiles=arr(m), Noise=m.texobj("Noise", "M", nz)), returns=3, outs=dict(Nn=3, Ro=1, Al=1), includes=("/Dino/FxDecals.ush",), name="beaten")
    m.out(BaseColor=h, Normal=h.Nn, Roughness=h.Ro, Opacity=h.Al); yield from m.done()

def blood():
    a = T("T_Blood_M.png", "Blood/T_Blood_M", type="M", srgb=False, compression="BC7", address="clamp")
    m = matlib.Mat(G + "Blood/M_FxBlood", **DEC)
    h = m.hlsl(PIX + '''FFxDecal d = FxBlood(UV0, WPOS, dist, pix, Atlas, AtlasSampler, Tiles, TilesSampler, MPC_Wetness); Nn = d.N; Ro = d.Rough; Sp = d.Spec; Al = d.Alpha; return d.Color;''', dict(Atlas=m.texobj("Atlas", "M", a), Tiles=arr(m)), returns=3, outs=dict(Nn=3, Ro=1, Sp=1, Al=1), includes=("/Dino/FxDecals.ush",), name="blood")
    m.out(BaseColor=h, Normal=h.Nn, Roughness=h.Ro, Specular=h.Sp, Opacity=h.Al); yield from m.done()

def mpc():
    p = G + "MPC_Fx"
    c = unreal.load_asset(p) if EAL.does_asset_exist(p) else unreal.AssetToolsHelpers.get_asset_tools().create_asset("MPC_Fx", "/Game/Fx", unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    if not c.get_editor_property("vector_parameters"):
        v = unreal.CollectionVectorParameter(); v.set_editor_property("parameter_name", "Tremor"); v.set_editor_property("default_value", unreal.LinearColor(0, 0, 0, 10)); c.set_editor_property("vector_parameters", [v])
        EAL.save_loaded_asset(c, False)
    yield 0.1

def ground():
    """flat test grounds with the same tiles"""
    ta = unreal.load_asset(G + "Tracks/TA_Ground"); m = matlib.Mat(G + "Test/M_TestGround", usage=("nanite",))
    x = m.node("TextureObjectParameter", parameter_name="Tiles"); x.set_editor_property("texture", ta)
    h = m.hlsl('''float4 t = Tiles.Sample(TilesSampler, float3(WPOS.xy / Size, Slice)); float e = .8; float hx = Tiles.Sample(TilesSampler, float3((WPOS.xy + float2(e, 0)) / Size, Slice)).a, hy = Tiles.Sample(TilesSampler, float3((WPOS.xy + float2(0, e)) / Size, Slice)).a;
float2 g = float2(hx - t.a, hy - t.a) * Relief / e; g /= 1 + .35 * length(g); float w = saturate(MPC_Wetness * 1.2); float3 n = normalize(float3(-g, 1)); float3 c = lerp(t.rgb, pow(max(t.rgb, 0), 1.18) * .66, w); float r = lerp(Rough, Rough * .5, w);
float s = DnSnowMask(WPOS, n, MPC_SnowCover, t.a); FDnSnow q = DnSnowSurface(WPOS); Nn = normalize(lerp(n, float3(0, 0, 1), s)); Ro = lerp(r, q.Rough, s); return lerp(c, q.Color, s);''',
        dict(Tiles=matlib.Pin(m, x), Size=m.scalar("Size", 120), Slice=m.scalar("Slice", 1), Relief=m.scalar("Relief", 1), Rough=m.scalar("Rough", .8)), returns=3, outs=dict(Nn=3, Ro=1))
    m.asset.set_editor_property("tangent_space_normal", False); m.out(BaseColor=h, Normal=h.Nn, Roughness=h.Ro); yield from m.done()
    for n, s, z, r, o in (("Forest", 0, 150, 1.7, .9), ("Mud", 1, 120, 1.0, .7), ("Moss", 2, 50, 1.6, .92), ("Grass", 3, 80, 1.7, .75), ("Gravel", 4, 80, 2.4, .8), ("LakeBed", 5, 120, .4, .6), ("Snow", 6, 60, .4, .8)):
        matlib.instance(G + f"Test/MI_Test{n}", m, Slice=s, Size=z, Relief=r, Rough=o)

def main():
    only = ARGS.get("only") or ["mpc", "sprite", "tracks", "blood", "debris", "ground"]
    for n in only: print("--", n); yield from globals()[n]()
