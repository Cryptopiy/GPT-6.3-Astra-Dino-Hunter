"""Editor: all ground materials.  python Tools/ued.py --sb gro run Scripts/ground/ue_materials.py [--args '{"only":["M_Reserve"]}']"""
import unreal, sys
sys.path.insert(0, ROOT + "/Scripts/ground"); sys.modules.pop("gmat", None)
import gmat
from gmat import Mat, MP, EAL, instance
G = "/Game/Ground"; ARR = lambda k: unreal.load_asset(f"{G}/Textures/TA_Ground_{k}")
TEX = "GTex T; T.CH = CH; T.NRO = NRO; T.S = CHSampler;\n"
NATC = "GNat K = gNat(float4(kSnow, kFrost, kWet, kPud), float4(kRain, kAut, kFall, kDry), kTime);\n"
def nat(m): return {"kSnow": m.nature("SnowCover"), "kFrost": m.nature("Frost"), "kWet": m.nature("Wetness"), "kPud": m.nature("Puddles"), "kRain": m.nature("Rain"), "kAut": m.nature("AutumnTint"), "kFall": m.nature("LeafFall"), "kDry": m.nature("GrassDry"), "kTime": m.nature("GameSeconds") if False else m.node("Time")}
def base(m, water=True):
    d = {"CH": m.texobj("GroundCH", ARR("CH")), "NRO": m.texobj("GroundNRO", ARR("NRO")), "PW": m.node("WorldPosition"), "NW": m.node("VertexNormalWS"), "CamW": m.node("CameraPositionWS")}
    d.update(nat(m)); return d
OUTS = [("oN", 3), ("oR", 1), ("oAO", 1), ("oSp", 1)]
TAIL = "oN = O.N; oR = O.R; oAO = O.AO; oSp = O.Sp; return max(O.C, 0.001);"
def surface(m, n):
    m.out(n, "return", MP.MP_BASE_COLOR) if False else m.out(n, "", MP.MP_BASE_COLOR)
    for o, p in (("oN", MP.MP_NORMAL), ("oR", MP.MP_ROUGHNESS), ("oAO", MP.MP_AMBIENT_OCCLUSION), ("oSp", MP.MP_SPECULAR)): m.out(n, o, p)
    m.set(tangent_space_normal=False)
WORLDMAP = """float2 uvW = (LWCToFloat(PW).xy + 151200.0) / 302400.0; float4 ma = MapA.SampleLevel(MapASampler, uvW, 0), mb = MapB.SampleLevel(MapBSampler, uvW, 0);
I.Shore = (ma.r * 4.0 - 1.0) * 100; I.Canopy = ma.g; I.Moist = ma.b; I.Aspen = mb.r; I.River = mb.g; I.Trail = mb.b * 400;
"""
IN = "GIn I; I.P = LWCToFloat(PW); I.N = normalize(NW); I.Cam = LWCToFloat(CamW); I.K = K;\n"
DISP = 24.0
def ground(path, landscape):
    m = Mat(path); d = base(m)
    if landscape:
        code = IN
        for i, l in enumerate(("ForestFloor", "Mud", "Moss", "Grass", "Gravel", "Rock", "LakeBed")):
            d[f"W{i}"] = m.node("LandscapeLayerSample", parameter_name=l, preview_weight=1.0 if i == 0 else 0.0); code += f"I.W[{i}] = W{i};\n"
        wa, wb = unreal.load_asset(f"{G}/Textures/T_WorldA"), unreal.load_asset(f"{G}/Textures/T_WorldB")
        if not wa or not wb: raise RuntimeError("run ue_textures.py first: without T_WorldA/B the whole ground counts as lake bed (always wet, dark, no trails)")
        d["MapA"] = m.texobj("MapA", wa); d["MapB"] = m.texobj("MapB", wb); code += WORLDMAP
    else:   # test patches: everything in vertex data
        vc = m.node("VertexColor"); d["Vc"] = (vc, "RGB") if False else vc; d["Va"] = (vc, "A"); 
        for i in (1, 2, 3): d[f"U{i}"] = m.node("TextureCoordinate", coordinate_index=i)
        code = IN + "I.W[0] = Vc.r; I.W[1] = Vc.g; I.W[2] = Vc.b; I.W[3] = Va; I.W[4] = U1.x; I.W[5] = 1 - U1.y; I.W[6] = U2.x; I.Aspen = 1 - U2.y; I.Shore = (U3.x * 4 - 1) * 100; I.Canopy = 1 - U3.y; I.Moist = .5; I.River = 0; I.Trail = 999;\n"
    n = m.custom(TEX + NATC + code + "GOut O = GroundSurf(T, I); " + TAIL, d, OUTS, name="GroundSurf"); m.set(tangent_space_normal=False)
    h = m.custom(TEX + NATC + code + f"return saturate(0.5 + GroundDisp(T, I) / {DISP});", d, [], ret=1, name="GroundDisp")
    m.attributes(BaseColor=(n, ""), Normal=(n, "oN"), Roughness=(n, "oR"), AmbientOcclusion=(n, "oAO"), Specular=(n, "oSp"), Displacement=(h, ""))
    s = unreal.DisplacementScaling(); s.set_editor_property("magnitude", DISP); s.set_editor_property("center", .5)
    f = unreal.DisplacementFadeRange(); f.set_editor_property("start_size_pixels", 6.0); f.set_editor_property("end_size_pixels", 2.0)
    m.set(enable_tessellation=True, displacement_scaling=s, enable_displacement_fade=True, displacement_fade_range=f); m.finish(); return m.m
def common(m, d):
    d["Vc"] = (m.node("VertexColor"), ""); d["Va"] = (m.node("VertexColor"), "A"); d["Rnd"] = m.node("PerInstanceRandom"); d["WaterZ"] = m.scalar("WaterZ", -100000)
def rock(path):
    m = Mat(path); d = base(m); common(m, d); d["Kind"] = m.scalar("Kind", 0); d["MossUp"] = m.scalar("MossUp", 0)
    n = m.custom(TEX + NATC + "ROut O = RockSurf(T, LWCToFloat(PW), normalize(NW), LWCToFloat(CamW), float4(Vc.rgb, Va), K, (int)round(Kind), MossUp, WaterZ, Rnd, 0); " + TAIL, d, OUTS, name="RockSurf"); surface(m, n); m.finish(); return m.m
def wood(path):
    m = Mat(path); d = base(m); common(m, d); d["Kind"] = m.scalar("Kind", 0); d["MossUp"] = m.scalar("MossUp", 0); d["uv"] = m.node("TextureCoordinate")
    d["Tu"] = m.node("VertexTangentWS"); 
    n = m.custom(TEX + NATC + "float3 Nn = normalize(NW), t1 = normalize(Tu - Nn * dot(Tu, Nn)); float3 t2 = cross(Nn, t1) * Sg; ROut O = WoodSurf(T, float2(uv.x, 1 - uv.y), LWCToFloat(PW), Nn, t1, t2, LWCToFloat(CamW), float4(Vc.rgb, Va), K, (int)round(Kind), MossUp, WaterZ, Rnd); " + TAIL, dict(d, Sg=m.scalar("TangentSign", -1)), OUTS, name="WoodSurf"); surface(m, n); m.finish(); return m.m
def sprig(path):
    m = Mat(path); d = {"PW": m.node("WorldPosition"), "NW": m.node("VertexNormalWS")}; d.update(nat(m)); common(m, d); d.pop("Rnd")
    n = m.custom(NATC + "ROut O = SprigSurf(LWCToFloat(PW), normalize(NW), float4(Vc.rgb, Va), K, WaterZ); " + TAIL, d, OUTS, name="SprigSurf"); surface(m, n); m.set(two_sided=True); m.finish(); return m.m
def snow(path):
    m = Mat(path); d = base(m)
    n = m.custom(TEX + "float3 P = LWCToFloat(PW), N = normalize(NW), dx, dy, D; gDeriv(P, N, LWCToFloat(CamW), dx, dy); GSurf q = gTri(T, P, N, dx, dy, G_SNOW, 150, D); oN = gBend(N, D * .55 + (float3(gN3(P / 9), gN3(P / 9 + 40), 0) - .5) * .12); oR = q.R; oAO = lerp(1, q.AO, .6); oSp = .3; return q.C;", {k: d[k] for k in ("CH", "NRO", "PW", "NW", "CamW")}, OUTS, name="Snow"); surface(m, n); m.finish(); return m.m
def litter(path):
    m = Mat(path); t = unreal.load_asset(f"{G}/Textures/T_Litter_C") or unreal.load_asset(f"{G}/Textures/T_lake_silt_CH"); s = m.node("TextureSampleParameter2D", parameter_name="Atlas"); s.set_editor_property("texture", t)
    d = {"Tx": (s, "RGB"), "PW": m.node("WorldPosition"), "NW": m.node("VertexNormalWS")}; d.update(nat(m)); common(m, d); d.pop("Rnd")
    n = m.custom(NATC + "ROut O; float3 P = LWCToFloat(PW); O.C = Tx * lerp(.65, 1.25, Va); O.N = normalize(NW); O.R = .75; O.AO = Vc.r; O.Sp = .35; gWet(O.C, O.R, max(K.Wet, gStep(34, 6, P.z - WaterZ)), .6, .5); float s = gSnowOn(P, O.N, O.N, K.Snow, .4, 1); O.C = lerp(O.C, .82, s); O.C = lerp(O.C, .6, K.Frost * .45); " + TAIL, d, OUTS, name="Litter"); surface(m, n); m.set(two_sided=True); m.finish(); return m.m
def backdrop(path):
    m = Mat(path); d = base(m); d["TreeLine"] = m.scalar("TreeLine", 62000); d["Vc"] = m.node("VertexColor"); d["Va"] = (d["Vc"], "A")
    n = m.custom(TEX + NATC + "ROut O = BackdropSurf(T, LWCToFloat(PW), normalize(NW), LWCToFloat(CamW), float4(Vc.rgb, Va), K, TreeLine); " + TAIL, d, OUTS, name="Backdrop"); surface(m, n); m.finish(); return m.m
def water(path):   # stand-in for pictures only
    m = Mat(path); m.set(blend_mode=unreal.BlendMode.BLEND_TRANSLUCENT, translucency_lighting_mode=unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING); 
    d = {"PW": m.node("WorldPosition"), "Dp": m.node("DepthFade", fade_distance_default=60.0), "Tm": m.node("Time")}
    n = m.custom("float2 P = LWCToFloat(PW).xy; float e = 1.5; float a = gFbm(P / 42 + Tm * .15), b = gFbm((P + float2(e, 0)) / 42 + Tm * .15), c = gFbm((P + float2(0, e)) / 42 + Tm * .15); oN = normalize(float3((a - b) * .9, (a - c) * .9, 1)); oA = lerp(.04, .80, saturate(Dp)); return float3(.012, .020, .016);", d, [("oN", 3), ("oA", 1)], name="W")
    m.out(n, "", MP.MP_BASE_COLOR); m.out(n, "oN", MP.MP_NORMAL); m.out(n, "oA", MP.MP_OPACITY); r = m.scalar("R", .04); m.out(r, "", MP.MP_ROUGHNESS); m.set(tangent_space_normal=False); m.finish(); return m.m
def sky(path):   # dome for look-dev pictures: soft light of a forest or an overcast sky
    m = Mat(path); m.set(shading_model=unreal.MaterialShadingModel.MSM_UNLIT, two_sided=True, is_sky=True); d = {"V": m.node("CameraVectorWS"), "Hor": m.vector("Horizon", (.10, .14, .07, 1)), "Zen": m.vector("Zenith", (1.0, 1.05, 1.0, 1)), "Glow": m.vector("Glow", (0, 0, 0, 1)), "GDir": m.vector("GlowDir", (1, 0, .3, 1)), "K": m.scalar("Gain", 1), "Pat": m.scalar("Leaves", 1)}
    n = m.custom("float3 v = -normalize(V); float n = gFbm3(v * 7) * .7 + gFbm3(v * 22) * .3; float h = saturate(v.z * 1.25 + .12 + Pat * (n - .5) * 1.1); float3 c = lerp(Hor.rgb, Zen.rgb, h * h * (3 - 2 * h)); c *= lerp(1, .35 + 1.3 * n, Pat); c += Glow.rgb * pow(saturate(dot(v, normalize(GDir.rgb))), 24); return c * K * (v.z < -.02 ? .35 : 1);", d, [], name="Sky"); m.out(n, "", MP.MP_EMISSIVE_COLOR); m.finish(); return m.m
def main():
    only = ARGS.get("only"); w = lambda n: not only or n in only; M = {}
    B = {"M_Reserve": lambda p: ground(p, True), "M_GroundPatch": lambda p: ground(p, False), "M_Rock": rock, "M_Wood": wood, "M_MossSprig": sprig, "M_SnowCap": snow, "M_Litter": litter, "M_Backdrop": backdrop, "Test/M_TestWater": water, "Test/M_TestSky": sky}
    for n, f in B.items():
        if w(n): M[n] = f(f"{G}/{n}"); yield
    R, W = f"{G}/M_Rock", f"{G}/M_Wood"
    if w("M_Rock"):
        for n, k, mo in (("MI_Granite", 0, 0), ("MI_GraniteMossy", 0, .62), ("MI_Cliff", 1, 0), ("MI_CliffMossy", 1, .5), ("MI_Cobble", 2, 0), ("MI_Soil", 3, 0)): instance(f"{G}/{n}", R, {"Kind": k, "MossUp": mo})
    if w("M_Wood"):
        for n, k, mo in (("MI_DeadBark", 0, 0), ("MI_WoodSilver", 1, 0), ("MI_WoodRotten", 2, 0), ("MI_Twig", 3, 0)): instance(f"{G}/{n}", W, {"Kind": k, "MossUp": mo})
    yield "shaders"
    bad = sum(len(gmat.errors(m)) for m in M.values()); print("materials", list(M), "errors", bad)
