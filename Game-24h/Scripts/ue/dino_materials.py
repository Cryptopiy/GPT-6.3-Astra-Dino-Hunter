"""Master materials of the animals -> /Game/Dinos/Core. Docs/DINO_BODY.md
    python Tools/ued.py --sb bod run Scripts/ue/dino_materials.py [--args '{"only":["skin","eye","horn","feather"]}']
"""
import unreal, matlib, texlib, os
if not hasattr(unreal.DinoEditorLibrary, 'import_texture'): exec(open(ROOT + '/Work/body/compat.py').read())  # compat, goes away
G = "/Game/Dinos/Core"; EAL = unreal.EditorAssetLibrary
SRC = "Source_Assets/dinos/_core"

SKIN = '''
FDinoSkinIn I = (FDinoSkinIn)0;
I.Q = QB; I.NB = NBIND; I.P = WPOS; I.NW = normalize(WNORMAL); I.T2W = Parameters.TangentToWorld; I.UV = UV0; I.Kind = Kind; I.Keratin = Kera;
I.DetailTile = DetailTile; I.DetailAmount = DetailAmount; I.WrinkleMix = WrinkleMix; I.NormalAmount = NormalAmount;
I.CoatMean = CoatMean; I.CoatTint = CoatTint; I.CoatHue = CoatHue; I.CoatSat = CoatSaturation; I.CoatVal = CoatValue; I.CoatContrast = CoatContrast; I.Pattern = Pattern; I.PatternScale = PatternScale;
I.Dirt = Dirt; I.DustColor = DustColor; I.MudColor = MudColor; I.Wet = Wet; I.WetLine = WetLine; I.WetLineAmount = WetLineAmount; I.Scars = Scars; I.Individual = Individual; I.BodyScale = BodyScale;
I.Nostril = Nostril; I.SnowOnBack = SnowOnBack; I.Time = TIME; I.WoundCount = (int)(WoundCount + .5); I.Hip = Hip; I.Sheen = Sheen; I.Dust = DustAmount;
%s
FDinoSkinOut O = DinoSkin(I, C, N, R, SH, DetPebble, DetPebbleSampler, DetWrinkle, DetWrinkleSampler);
Nrm = O.Normal; Rgh = O.Rough; Spc = O.Spec; Ao = O.AO; Sss = O.SSS;
return O.Color;
''' % "\n".join(f"I.W[{i*3}] = Wound{i}P; I.W[{i*3+1}] = Wound{i}N; I.W[{i*3+2}] = Wound{i}D;" for i in range(8))


def bind_space(m):
    """position and normal of the bind pose in the pixel shader"""
    out = []
    for cls in ("PreSkinnedPosition", "PreSkinnedNormal"):
        p = m.add(cls); out.append(m.add("VertexInterpolator", {"": p}))
    return out


def detail_textures():
    d = {}
    for n in ("Pebble", "Wrinkle", "HornGrain"):
        f = f"{SRC}/T_Det{n}_M.png"
        if not os.path.exists(ROOT + "/" + f): raise RuntimeError("missing " + f + ", run Scripts/dino/detail_tiles.py")
        d[n] = texlib.tex(f, f"{G}/T_Det{n}", type="M")
    return d


def black():
    return "/Game/Core/Defaults/T_Black_M"


def profile():
    p = f"{G}/SSP_Hide"
    a = unreal.load_asset(p) if EAL.does_asset_exist(p) else unreal.AssetToolsHelpers.get_asset_tools().create_asset("SSP_Hide", G, unreal.SubsurfaceProfile, unreal.SubsurfaceProfileFactory())
    s = a.get_editor_property("settings")
    s.set_editor_property("surface_albedo", unreal.LinearColor(.30, .22, .17)); # scaly hide lets little light through: a longer, redder path gave every leaf shadow a blood red rim (Pairs/pachy_dome of build 12b)
    s.set_editor_property("mean_free_path_color", unreal.LinearColor(.60, .40, .30)); s.set_editor_property("mean_free_path_distance", .06)
    s.set_editor_property("world_unit_scale", 1.0); s.set_editor_property("enable_burley", True)
    s.set_editor_property("roughness0", .85); s.set_editor_property("roughness1", 1.15); s.set_editor_property("lobe_mix", .8)
    a.set_editor_property("settings", s); EAL.save_loaded_asset(a, False); return a


def skin(det, kind=0, name="M_DinoSkin"):
    m = matlib.Mat(f"{G}/{name}", shading="SubsurfaceProfile", usage=["skeletal", "nanite"], tangent_normal=False, subsurface_profile=profile())
    q, nb = bind_space(m); uv = m.uv(0)
    c, n, orm, h = m.tex("Color", "C", uv), m.tex("Normal", "N", uv), m.tex("ORM", "ORM", uv), m.tex("Height", "H", uv)
    S = lambda k, v, g="Body": m.scalar(k, v, g)
    inp = dict(QB=q, NBIND=nb, Kera=m.tex("KeratinMask", "M", uv, default=black()).r, C=c.rgb, N=n.rgb, R=orm.rgb, SH=h.r, DetPebble=m.texobj("DetailPebble", "M", det["Pebble" if kind != 1 else "HornGrain"]), DetWrinkle=m.texobj("DetailWrinkle", "M", det["Wrinkle" if kind != 1 else "HornGrain"]))
    for k, v in dict(Kind=kind, DetailTile=30 if kind != 1 else 24, DetailAmount=.75 if kind != 1 else .6, WrinkleMix=.42, NormalAmount=1, Sheen=.26).items(): inp[k] = S(k, v, "Surface")
    for k, v in dict(CoatHue=0, CoatSaturation=1, CoatValue=1, CoatContrast=1, Pattern=.06, PatternScale=75).items(): inp[k] = S(k, v, "Coat")
    inp["CoatMean"] = m.vector("CoatMean", (.10, .082, .062, 1), "Coat"); inp["CoatTint"] = m.vector("CoatTint", (1, 1, 1, 0), "Coat").rgba
    inp["DustColor"] = m.vector("DustColor", (.27, .225, .17, 1), "World"); inp["MudColor"] = m.vector("MudColor", (.125, .098, .070, 1), "World")
    for k, v in dict(Dirt=.35, DustAmount=.42, Wet=0, WetLine=0, WetLineAmount=1, SnowOnBack=0).items(): inp[k] = S(k, v, "World")
    for k, v in dict(Scars=0, Individual=.37, BodyScale=1, Hip=240).items(): inp[k] = S(k, v, "Individual")
    inp["Nostril"] = m.vector("Nostril", (0, 0, 0, 0), "Individual").rgba; inp["WoundCount"] = S("WoundCount", 0, "Wounds")
    for i in range(8):
        for k, d in (("P", (0, 0, 0, 1)), ("N", (0, -1, 0, 0)), ("D", (0, 0, 0, 0))): inp[f"Wound{i}{k}"] = m.vector(f"Wound{i}{k}", d, "Wounds").rgba
    o = m.hlsl(SKIN, inp, returns=3, outs=dict(Nrm=3, Rgh=1, Spc=1, Ao=1, Sss=1), includes=("/Dino/Nature.ush", "/Dino/DinoSkin.ush"), name=name)
    m.out(BaseColor=o, Roughness=o.Rgh, Specular=o.Spc, Normal=o.Nrm, AmbientOcclusion=o.Ao, Opacity=o.Sss)
    yield from m.done()


def eye():
    m = matlib.Mat(f"{G}/M_DinoEye", shading="ClearCoat", usage=["skeletal", "nanite"], tangent_normal=False)
    q, nb = bind_space(m)
    # view direction in the bind pose: the eye bone turns, so take it through the tangent frames: world -> tangent -> bind is not available; the ball is round,
    # so the angle between view and normal and the direction of the surface are enough
    iris = m.texobj("Iris", "C", texlib.tex(f"{SRC}/T_Iris_C.png", f"{G}/T_Iris_C", type="C"))
    o = m.hlsl('''
float3 Nb = normalize(QB - EyeCenter * float3(1, sign(QB.y) * sign(EyeCenter.y + 1e-3), 1)), Nw = normalize(WNORMAL), Vw = normalize(CAM - WPOS);
float3 Ct = EyeCenter * float3(1, sign(QB.y) * sign(EyeCenter.y + 1e-3), 1), Ax = EyeAxis * float3(1, sign(QB.y) * sign(EyeAxis.y + 1e-3), 1);
// screen derivatives give the rotation from the world to the bind pose on this small ball
float3 wx = ddx(WPOS), wy = ddy(WPOS), bx = ddx(QB), by = ddy(QB); float3 vt = Vw - Nw * dot(Vw, Nw);
float a11 = dot(wx, wx), a12 = dot(wx, wy), a22 = dot(wy, wy), b1 = dot(vt, wx), b2 = dot(vt, wy), det = a11 * a22 - a12 * a12;
float2 k = abs(det) > 1e-18 ? float2(b1 * a22 - b2 * a12, b2 * a11 - b1 * a12) / det : 0; float3 tb = bx * k.x + by * k.y; float s = length(vt) / max(length(tb), 1e-5);
float3 Vb = normalize(Nb * max(.05, dot(Vw, Nw)) + tb * s);
FDinoEyeOut E = DinoEye(QB, Ct, Ax, EyeRadius, Vb, Nb, Iris, IrisSampler, IrisSize, Pupil, Slit, IrisTint, Shade);
float top = saturate(dot(Nw, float3(0, 0, 1)) * .5 + .5); E.Color *= lerp(1, .42, smoothstep(.55, .85, top)) ;       // shadow of the upper lid
// The brow masks the sky. A small mobile upper reflection keeps the
// dark pupil readable even in the middle of a bright river clearing.
float sky = reflect(-Vw,Nw).z;
float arc = smoothstep(.26,.65,sky)*(1-smoothstep(.86,1.,sky));
Cornea = (.105 + .75 * arc) * (1-.8*Dead);
Rgh = E.Rough + .021; Nrm = Nw; return E.Color * (1 - .25 * Dead);''',
        dict(QB=q, EyeCenter=m.vector("EyeCenter", (412, -40, 227, 1), "Eye"), EyeAxis=m.vector("EyeAxis", (.25, -.96, .05, 1), "Eye"), EyeRadius=m.scalar("EyeRadius", 5, "Eye"), Iris=iris, IrisSize=m.scalar("IrisSize", .80, "Eye"), Pupil=m.scalar("Pupil", .27, "Eye"),
             Slit=m.scalar("Slit", 1, "Eye"), IrisTint=m.vector("IrisTint", (1, 1, 1, 1), "Eye"), Shade=m.scalar("Shade", 1, "Eye"), Dead=m.scalar("Dead", 0, "Eye")),
        returns=3, outs=dict(Rgh=1, Nrm=3, Cornea=1), includes=("/Dino/Nature.ush", "/Dino/DinoSkin.ush"), name="eye")
    rough = m.hlsl("return lerp(R, .30, Dead * .8);", dict(R=o.Rgh, Dead=m.scalar("Dead")), returns=1)
    m.out(BaseColor=o, Roughness=.54, Specular=.073, Normal=o.Nrm, CustomData0=o.Cornea, CustomData1=rough)
    yield from m.done()


def feather():
    m = matlib.Mat(f"{G}/M_DinoFeather", shading="TwoSidedFoliage", blend="Masked", two_sided=True, usage=["skeletal", "nanite"], clip=.38)
    q, nb = bind_space(m); uv = m.uv(0); c, n, orm = m.tex("Color", "C", uv), m.tex("Normal", "N", uv), m.tex("ORM", "ORM", uv); S = lambda k, v, g="Coat": m.scalar(k, v, g)
    o = m.hlsl('''
// The large pattern comes from the painted skin under the plumage (Scripts/dino/feather_tone.py), the vanes from the atlas:
// far mip = mean of the feather, so C / mean keeps only barbs, shaft and edge.
float3 base = C, tone = Texture2DSampleLevel(Tone, ToneSampler, saturate(float2(QB.x - ToneRect.x, ToneRect.y - QB.z) * ToneRect.zw), 0).rgb;
const float3 LW = float3(.2126, .7152, .0722); const float tl = max(dot(tone, LW), .01);
base = lerp(base, tone * 1.1 * clamp(pow(tl / .11, .85), .42, 2.3) * clamp(pow(max(C / max(Cm, .02), 1e-3), 1.2), .38, 3), ToneAmount);
float3 c = DsContrast(base, CoatMean, CoatContrast); c = DsHsvShift(c, CoatHue, CoatSaturation, CoatValue); c = lerp(c, c * CoatTint.rgb * 1.25, CoatTint.a);
c *= 1 + (DnFbm3(QB / 9 + Individual * 91, 3) - .5) * .32;
// The markings extend over neighbouring vanes. The reference has a
// 14 cm period here, measured between barring centres on the long tail.
float distal = TailBars * smoothstep(19, 40, -QB.x);
float band = cos((-QB.x - 35.8 + (QB.z - 82) * .12) * .4504 + .29 + .61*(DnNoise3(QB/6)-.5));
c *= lerp(1, lerp(.54, 1.49, smoothstep(-.46,.65,band)),distal);
c *= .79 + .21 * VCOL.r;
float a = DnNoise3(QB / 7 + 3); c = lerp(c, DustColor, Dirt * .35 * smoothstep(.45, .8, a));
float w = saturate(max(Wet, step(1, WetLine) * WetLineAmount * (1 - smoothstep(-2, 3, QB.z - WetLine)))); c *= 1 - .5 * w;
// down soaks up blood
if (WoundCount > .5) { FDsBlood B = (FDsBlood)0; float4 WP[3] = {Wound0P, Wound1P, Wound2P}, WN[3] = {Wound0N, Wound1N, Wound2N}, WD[3] = {Wound0D, Wound1D, Wound2D};
  for (int i = 0; i < min(3, (int)WoundCount); i++) { float4 p = WP[i]; p.w *= 1.6; DsWound(QB, NBIND, p, WN[i], WD[i], i * .37 + .1, .3, B); } float th = saturate(max(B.Thick, max(B.Smear, B.Hole))); c = lerp(c, lerp(float3(.075, .004, .003), float3(.03, .010, .007), B.Dry), th * .9); w = max(w, th * (1 - B.Dry) * .8); }
float snow = saturate(SnowOnBack * smoothstep(.3,.88,NBIND.z) * (.33+.71*DnNoise3(QB/2.2)));
c = lerp(c,float3(.73,.79,.84),snow*(1-.83*w));
Rgh = lerp(R.g, .38, w); Trans = c * float3(1, .82, .62) * .45 * (1 - w * .5); return c;''',
        dict(QB=q, NBIND=nb, C=c.rgb, Cm=m.tex("Color", "C", uv, lod=6.0).rgb, Tone=m.texobj("Tone", "C"), ToneRect=m.vector("ToneRect", (0, 0, .01, .01), "Coat").rgba, ToneAmount=S("ToneAmount", 0), R=orm.rgb, TailBars=S("TailBars",0), SnowOnBack=S("SnowOnBack",0,"World"), CoatMean=m.vector("CoatMean", (.10, .082, .062, 1), "Coat"), CoatTint=m.vector("CoatTint", (1, 1, 1, 0), "Coat").rgba, CoatHue=S("CoatHue", 0), CoatSaturation=S("CoatSaturation", 1), CoatValue=S("CoatValue", 1), CoatContrast=S("CoatContrast", 1),
             DustColor=m.vector("DustColor", (.27, .225, .17, 1), "World"), Dirt=S("Dirt", .3), Wet=S("Wet", 0), WetLine=S("WetLine", 0), WetLineAmount=S("WetLineAmount", 1), Individual=S("Individual", .37), WoundCount=S("WoundCount", 0, "Wounds"),
             **{f"Wound{i}{k}": m.vector(f"Wound{i}{k}", d, "Wounds").rgba for i in range(3) for k, d in (("P", (0, 0, 0, 1)), ("N", (0, -1, 0, 0)), ("D", (0, 0, 0, 0)))}),
        returns=3, outs=dict(Rgh=1, Trans=3), includes=("/Dino/Nature.ush", "/Dino/DinoSkin.ush"), name="feather")
    breeze=m.hlsl('''
// G and B are the square of the distance from the follicle and vane
// length, A decorrelates adjacent shafts. Weather and game pause use
// exactly the same integrated wind phase as the surrounding trees.
float2 D = MPC_WindDir.xy;
float speed = DnWindStrength(WPOS0.xy, D, MPC_WindSpeed, MPC_WindGust, MPC_WindPhase);
float a = dot(WPOS0.xy,D)*.019 + VCOL.a*4.9;
float ripple = .65*sin(a - MPC_WindPhase*5.44)+.35*sin(.54*a-MPC_WindPhase*9.17);
float wet = saturate(Wet);
float softness = VCOL.g * (.31 + .69*VCOL.b);
float air = saturate(speed*.168) * (1.-.91*wet);
float3 dir = float3(D,0);
float3 lateral = dir - WNORMAL * dot(dir, WNORMAL);
return softness * (air*(lateral*(.48+.18*ripple)+WNORMAL*(.17+.55*ripple))-WNORMAL*.36*wet);
''',dict(Wet=S("Wet",0,"World")),returns=3,includes=("/Dino/Nature.ush",),name="Vane wind")
    m.out(BaseColor=o, Roughness=o.Rgh, Specular=.3, Normal=n.rgb, AmbientOcclusion=orm.r, SubsurfaceColor=o.Trans,
          OpacityMask=c.a, WorldPositionOffset=breeze)
    yield from m.done()


def main():
    only = ARGS.get("only") or ["skin", "horn", "eye", "feather"]; det = detail_textures() if set(only) & {"skin","horn"} else {}
    if "skin" in only: yield from skin(det)
    if "horn" in only: yield from skin(det, 1, "M_DinoHorn")
    if "eye" in only: yield from eye()
    if "feather" in only: yield from feather()
