"""Master materials M_Solid and M_Leaf in /Game/Core. python Tools/ued.py --sb <sb> run Scripts/ue/core_materials.py
M_Solid: colour, normal, ORM (+ detail normal, moss on top, snow, wetness, frost). M_Leaf: two sided foliage with transmission, masked or opaque, wind, season, snow, wetness."""
import unreal, matlib

SOLID = """
float3 ng = normalize(WNORMAL);
float3 nt = DnNormalStrength(N, NStr);
if (DetStr > 0.001) nt = DnBlendNormals(nt, DnNormalStrength(Det, DetStr));
float3 nw = normalize(mul(nt, Parameters.TangentToWorld));
float ao = lerp(1, ORM.r, AoStr), rough = saturate(ORM.g * RMul + RAdd), metal = ORM.b * Metal, poro = Porosity;
float3 c = C * Tint * lerp(1, .93 + .14 * RND, Vary);
float cavity = saturate(lerp(.5, dot(C, float3(.35, .5, .15)) * 1.6, .5) * (.4 + .6 * ORM.r) * .5 + nt.z * .5);

#if USE_MOSS
	float grow = DnFbm3(WPOS / 41.0, 3) * .7 + DnNoise3(WPOS / 6.0) * .3;
	float want = saturate((nw.z * .65 + ng.z * .35 - (1 - MossAmount) * 1.25 + .28) * 1.6 + (grow - .5) * 1.5);
	float moss = DnHeightBlend(want, cavity, dot(MossC, float3(.3, .6, .1)) * 2.2, .22);
	float3 mc = DnGrassSeason(MossC * MossTint, grow, .8, MPC_GrassDry * .45 + MPC_AutumnTint * .15);
	c = lerp(c, mc, moss); rough = lerp(rough, .93, moss); metal *= 1 - moss; poro = lerp(poro, 1, moss); ao = lerp(ao, saturate(.45 + dot(MossC, 1) * .9), moss);
	nw = normalize(lerp(nw, DnBumpNormal(WPOS, normalize(lerp(nw, ng, .5)), dot(MossC, float3(.3, .6, .1)) * MossBump), moss));
#endif

float shelter = 1;
FDnWet w = DnWetSurface(c, rough, nw, ng, ao, cavity, WPOS, poro, MPC_Wetness * shelter * WetAmount, MPC_Puddles * WetAmount, MPC_Rain, MPC_GameSeconds);
c = w.Color; rough = w.Rough; nw = w.N; ao = w.AO;
c = DnFrost(c, WPOS, nw, MPC_Frost);

#if USE_SNOW
	float snow = DnSnowMask(WPOS, normalize(nw + ng), MPC_SnowCover * SnowAmount, cavity);
	[branch] if (snow > 0.001)
	{
		FDnSnow s = DnSnowSurface(WPOS);
		float3 sn = DnBumpNormal(WPOS, normalize(lerp(nw, ng, saturate(snow * 1.4) * .85)), s.Height * snow + snow * 1.6 * saturate(1 - snow));
		c = lerp(c, s.Color, snow); rough = lerp(rough, s.Rough, snow); metal *= 1 - snow; ao = lerp(ao, 1, snow * .85); nw = normalize(lerp(nw, sn, saturate(snow * 1.5)));
	}
#endif
Rough = saturate(rough); Metallic = metal; Ao = ao; Nw = nw;
return saturate(c);
"""

LEAF = """
float3 ng = normalize(WNORMAL) * FACE;
float3 nt = DnNormalStrength(N, NStr); nt.z *= FACE;
float3 nw = normalize(mul(nt, Parameters.TangentToWorld));
float rnd = frac(VCOL.g + RND * 7.13);
float3 c = C * Tint * lerp(1, .82 + .36 * rnd, Vary);
c = DnLeafSeason(c, rnd, AutumnKind, MPC_SpringTint * SeasonAmount, MPC_AutumnTint * SeasonAmount);
float rough = saturate(ORM.g * RMul), ao = lerp(1, ORM.r * VCOL.a, AoStr);
float trans = Transmission * ORM.b;
// water: leaves do not soak, they get a film: glossier, a little darker
float wet = saturate(MPC_Wetness * 1.2) * (.55 + .45 * DnNoise3(WPOS / 3.1));
rough = lerp(rough, max(.16, rough * .42), wet); c *= 1 - .22 * wet; trans *= 1 - .15 * wet;
c = DnFrost(c, WPOS, nw, MPC_Frost);
float3 up = ng.z < 0 ? -ng : ng;                              // snow lies on the upper side; from below the leaf only gets darker
float cover = DnSnowMaskLeaf(WPOS, normalize(up + nw * .3 * FACE), MPC_SnowCover * SnowAmount), snow = cover * smoothstep(-.15, .25, ng.z);
FDnSnow s = DnSnowSurface(WPOS);
c = lerp(c, s.Color, snow); rough = lerp(rough, s.Rough, snow);
float3 t = pow(max(c, 0), .82) * TransTint * float3(1.12, 1.18, .55) * trans;      // light that came through: warmer, more saturated
t = lerp(t, 0, snow) * (1 - cover * .75);
Rough = rough; Ao = ao; Sss = saturate(t); Nw = normalize(lerp(nw, ng, snow * .6));
return saturate(c);
"""

LEAF_WPO = """
float rnd = frac(VCOL.g + RND * 7.13);
float3 o = 0;
#if WIND_PLANT
	o = DnGrassWind(WPOS0, OBJPOS, PlantHeight, rnd, Stiffness, Flutter, MPC_WindDir.xy, MPC_WindSpeed, MPC_WindGust, MPC_WindPhase, TRAMPLE, TRAMPLESampler, MPC_TrampleOrigin.xy, MPC_TrampleSize);
#else
	o = DnTreeSway(WPOS0, OBJPOS, PlantHeight, RND, Stiffness, MPC_WindDir.xy, MPC_WindSpeed, MPC_WindGust, MPC_WindPhase);
	o += DnLeafWind(WPOS0, WNORMAL, VCOL.r, VCOL.b, rnd, MPC_WindDir.xy, MPC_WindSpeed, MPC_WindGust, MPC_WindPhase, Flutter);
#endif
o.z -= VCOL.b * MPC_SnowCover * SnowBend;
return o * WindAmount;
"""


def solid():
    m = matlib.Mat("/Game/Core/M_Solid", usage=["nanite", "instanced", "skeletal"], tangent_normal=False)
    uv = m.uv(0) * m.scalar("Tile", 1, "1 Base", 0, 20)
    c, n, orm = m.tex("Color", "C", uv, group="1 Base"), m.tex("Normal", "N", uv, group="1 Base"), m.tex("ORM", "ORM", uv, group="1 Base")
    s = lambda name, d, g="1 Base", hi=2: m.scalar(name, d, g, 0, hi)
    det = m.tex("DetailNormal", "N", m.uv(0) * m.scalar("DetailTile", 8, "2 Detail", 0, 64), group="2 Detail")
    moss = m.tex("MossColor", "C", m.hlsl("float3 n = abs(WNORMAL); return n.z > max(n.x, n.y) ? WPOS.xy / T : (n.x > n.y ? WPOS.yz : WPOS.xz) / T;", dict(T=m.scalar("MossTileCm", 60, "3 Moss", 10, 400)), returns=2, name="MossUV"), group="3 Moss")
    base = dict(C=c.rgb, N=n.rgb, ORM=orm.rgb, Det=det.rgb, Tint=m.vector("Tint", (1, 1, 1, 1), "1 Base").rgb, NStr=s("NormalStrength", 1), DetStr=s("DetailStrength", 0, "2 Detail"), AoStr=s("AoStrength", 1), RMul=s("RoughnessMul", 1), RAdd=m.scalar("RoughnessAdd", 0, "1 Base", -1, 1),
                Metal=s("MetallicMul", 1), Porosity=s("Porosity", .5, "4 Weather", 1), Vary=s("InstanceVariation", 0), WetAmount=s("WetAmount", 1, "4 Weather"), SnowAmount=s("SnowAmount", 1, "4 Weather"))
    mo = dict(MossC=moss.rgb, MossAmount=s("MossAmount", .5, "3 Moss", 1), MossTint=m.vector("MossTint", (1, 1, 1, 1), "3 Moss").rgb, MossBump=s("MossBumpCm", 2, "3 Moss", 8))
    outs = dict(Rough=1, Metallic=1, Ao=1, Nw=3)
    a = m.hlsl(SOLID, {**base, **mo}, outs=outs, defines=dict(USE_MOSS=1, USE_SNOW=1), name="Solid with moss"); b = m.hlsl(SOLID, base, outs=outs, defines=dict(USE_MOSS=0, USE_SNOW=1), name="Solid")
    f = lambda k: m.switch("UseMoss", False, getattr(a, k) if k else a, getattr(b, k) if k else b)
    m.out(BaseColor=f(""), Roughness=f("Rough"), Metallic=f("Metallic"), AmbientOcclusion=f("Ao"), Normal=f("Nw"))
    return m


def leaf(name, blend):
    # Opaque version for modelled leaves (fast Nanite path), masked version for cards.
    m = matlib.Mat("/Game/Core/" + name, shading="TwoSidedFoliage", blend=blend, two_sided=True, tangent_normal=False, usage=["nanite", "instanced", "skeletal", "instanced_skinned"])
    uv = m.uv(0); c, n, orm = m.tex("Color", "C", uv, group="1 Leaf"), m.tex("Normal", "N", uv, group="1 Leaf"), m.tex("ORT", "ORM", uv, default="/Game/Core/Defaults/T_LeafDefault_ORM", group="1 Leaf")
    s = lambda name, d, g="1 Leaf", hi=2: m.scalar(name, d, g, 0, hi)
    h = m.hlsl(LEAF, dict(C=c.rgb, N=n.rgb, ORM=orm.rgb, Tint=m.vector("Tint", (1, 1, 1, 1), "1 Leaf").rgb, TransTint=m.vector("TransmissionTint", (1, 1, 1, 1), "1 Leaf").rgb, NStr=s("NormalStrength", 1), RMul=s("RoughnessMul", 1), AoStr=s("AoStrength", 1), Vary=s("LeafVariation", .5, hi=1),
                          Transmission=s("Transmission", 1), AutumnKind=s("AutumnKind", .5, "2 Season", 1), SeasonAmount=s("SeasonAmount", 1, "2 Season", 1), SnowAmount=s("SnowAmount", 1, "2 Season")), outs=dict(Rough=1, Ao=1, Sss=3, Nw=3), name=name)
    w = dict(PlantHeight=s("PlantHeightCm", 150, "3 Wind", 4000), Stiffness=s("Stiffness", .3, "3 Wind", 1), Flutter=s("FlutterCm", 1, "3 Wind", 5), SnowBend=s("SnowBendCm", 0, "3 Wind", 30), WindAmount=s("WindAmount", 1, "3 Wind", 2))
    m.out(BaseColor=h, Roughness=h.Rough, AmbientOcclusion=h.Ao, SubsurfaceColor=h.Sss, Normal=h.Nw, Specular=.42,
          WorldPositionOffset=m.switch("WindPlant", False, m.hlsl(LEAF_WPO, w, defines=dict(WIND_PLANT=1), name="Plant wind"), m.hlsl(LEAF_WPO, w, defines=dict(WIND_PLANT=0), name="Tree wind"), "3 Wind"))
    if blend == "Masked": m.out(OpacityMask=c.a)
    return m


def main():
    import texlib
    texlib.tex("solid:1,.55,1", "/Game/Core/Defaults/T_LeafDefault_ORM", never_stream=True, mips="none")
    ms = [solid(), leaf("M_Leaf", "Opaque"), leaf("M_LeafMasked", "Masked")]
    for m in ms: yield from m.done()
    EU = unreal.MaterialEditingLibrary
    for m in ms:
        st = EU.get_statistics(m.asset); print(m.path, "PS", st.num_pixel_shader_instructions, "VS", st.num_vertex_shader_instructions, "samplers", st.num_samplers, "textures", st.num_pixel_texture_samples)
