"""Down of Gallimimus -> /Game/Dinos/Gallimimus/M_DinoDown. Tufts made by Scripts/dinokit/down.py: Color = grey detail (0.5 linear = neutral) + coverage,
the colour of the coat travels in UV1 = (r, g) and UV2 = (b, distance from the root). Coat, wounds, water and snow parameters are those of M_DinoSkin / M_DinoFeather.
    python Tools/ued.py --sb gal run Scripts/ue/dino_down.py
"""
import unreal, matlib, importlib
import dino_materials as DM

CODE = '''
float3 c0 = float3(T1.x, 1 - T1.y, T2.x); float t = saturate(1 - T2.y);          // the importer turns v of every uv set
const float lum = dot(c0, float3(.2126, .7152, .0722));
float3 c = max(0, lerp(CoatMean, c0, CoatContrast)); c = DsHsvShift(c, CoatHue, CoatSaturation, CoatValue);
c = lerp(c, c * CoatTint.rgb * 1.25, CoatTint.a * (1 - .85 * smoothstep(.26, .46, lum)));
// the bib is black in every coat (References/dino_body/coats_gall.png), softer in the young (gall_young.png)
float bib = smoothstep(.115, .045, lum) * smoothstep(82, 112, QB.x) * (BodyScale < .55 ? .45 : 1); c = lerp(c, min(c, c0 * .62), bib);
c *= 1 + (DnFbm3(QB / 46 + Individual * 91, 3) - .5) * .30;
// strands keep their own light and dark only while they are wider than a pixel or two
float px = length(fwidth(QB)); float det = lerp(1, 2 * D, Strands * (1 - .6 * smoothstep(.12, .7, px)));
c *= det * lerp(RootShade, 1.06, smoothstep(0, .75, t));
float a = DnNoise3(QB / 7 + 3); c = lerp(c, DustColor * (.8 + .4 * a), Dirt * .20 * smoothstep(.45, .8, a) * saturate(NBIND.z + .3));
float WL = WetLine > 1 ? WetLine : -99;
float w = saturate(max(Wet, WetLineAmount * (1 - smoothstep(-3, 4, QB.z - WL - (a - .5) * 9)))); c *= lerp(1, float3(.50, .44, .39), w);
if (WoundCount > .5) { FDsBlood B = (FDsBlood)0; float4 WP[4] = {Wound0P, Wound1P, Wound2P, Wound3P}, WN[4] = {Wound0N, Wound1N, Wound2N, Wound3N}, WD[4] = {Wound0D, Wound1D, Wound2D, Wound3D};
  for (int i = 0; i < min(4, (int)WoundCount); i++) { float4 p = WP[i]; p.w *= 1.35; DsWound(QB, NBIND, p, WN[i], WD[i], i * .37 + .1, .3, B); }
  float th = saturate(max(B.Thick, max(B.Smear, B.Hole))); c = lerp(c, lerp(float3(.075, .004, .003), float3(.03, .010, .007), B.Dry) * (.6 + .8 * D), th * .9); w = max(w, th * (1 - B.Dry) * .8); }
float cold = saturate(max(MPC_Frost, MPC_SnowCover)); c = lerp(c, float3(.62, .66, .70), cold * .55 * smoothstep(.0, .9, NBIND.z) * smoothstep(.25, 1, t) * (.4 + .6 * a));      // rime on the tips, gall_winter.png
float snow = saturate(SnowOnBack * smoothstep(.3, .88, NBIND.z) * (.33 + .71 * DnNoise3(QB / 2.2)) * smoothstep(.25, .9, t)); c = lerp(c, float3(.73, .79, .84), snow * (1 - .83 * w));
Rgh = lerp(R.g + .08, .54, w); Trans = c * float3(1, .84, .66) * .42 * (1 - w * .5); return saturate(c);'''


def main():
    m = matlib.Mat("/Game/Dinos/Gallimimus/M_DinoDown", shading="TwoSidedFoliage", blend="Masked", two_sided=True, usage=["skeletal", "nanite"], clip=.38)
    q, nb = DM.bind_space(m); uv = m.uv(0); c, n, orm = m.tex("Color", "C", uv), m.tex("Normal", "N", uv), m.tex("ORM", "ORM", uv); S = lambda k, v, g="Coat": m.scalar(k, v, g)
    o = m.hlsl(CODE, dict(QB=q, NBIND=nb, D=c.r, T1=m.uv(1), T2=m.uv(2), R=orm.rgb, Strands=S("Strands", 1.0), RootShade=S("RootShade", .42), SnowOnBack=S("SnowOnBack", 0, "World"), CoatMean=m.vector("CoatMean", (.18, .13, .10, 1), "Coat"), CoatTint=m.vector("CoatTint", (1, 1, 1, 0), "Coat").rgba,
             CoatHue=S("CoatHue", 0), CoatSaturation=S("CoatSaturation", 1), CoatValue=S("CoatValue", 1), CoatContrast=S("CoatContrast", 1), DustColor=m.vector("DustColor", (.27, .225, .17, 1), "World"), Dirt=S("Dirt", .3, "World"), Wet=S("Wet", 0, "World"), WetLine=S("WetLine", 0, "World"),
             WetLineAmount=S("WetLineAmount", 1, "World"), Individual=S("Individual", .37), BodyScale=S("BodyScale", 1, "Individual"), WoundCount=S("WoundCount", 0, "Wounds"),
             **{f"Wound{i}{k}": m.vector(f"Wound{i}{k}", d, "Wounds").rgba for i in range(4) for k, d in (("P", (0, 0, 0, 1)), ("N", (0, -1, 0, 0)), ("D", (0, 0, 0, 0)))}),
        returns=3, outs=dict(Rgh=1, Trans=3), includes=("/Dino/Nature.ush", "/Dino/DinoSkin.ush"), name="down")
    breeze = m.hlsl('''
float2 W = MPC_WindDir.xy; float speed = DnWindStrength(WPOS0.xy, W, MPC_WindSpeed, MPC_WindGust, MPC_WindPhase);
float a = dot(WPOS0.xy, W) * .019 + VCOL.a * 4.9, ripple = .65 * sin(a - MPC_WindPhase * 5.44) + .35 * sin(.54 * a - MPC_WindPhase * 9.17);
float wet = saturate(Wet), soft = VCOL.g * (.31 + .69 * VCOL.b), air = saturate(speed * .12) * (1 - .91 * wet); float cold = saturate(max(MPC_Frost, MPC_SnowCover)); float3 dir = float3(W, 0), lateral = dir - WNORMAL * dot(dir, WNORMAL);
return WNORMAL * VCOL.g * cold * (1 - wet) * .4 + soft * (air * (lateral * (.34 + .14 * ripple) + WNORMAL * (.10 + .30 * ripple)) - WNORMAL * .45 * wet);''', dict(Wet=S("Wet", 0, "World")), returns=3, includes=("/Dino/Nature.ush",), name="Down in the wind")
    m.out(BaseColor=o, Roughness=o.Rgh, Specular=.18, Normal=n.rgb, AmbientOcclusion=orm.r, SubsurfaceColor=o.Trans, OpacityMask=m.hlsl("return A - .30 * saturate(Wet) * smoothstep(.15, .7, 1 - T.y);", dict(A=c.a, T=m.uv(2), Wet=S("Wet", 0, "World")), returns=1, name="wet strands"), WorldPositionOffset=breeze)
    yield from m.done()
    print("M_DinoDown saved")
