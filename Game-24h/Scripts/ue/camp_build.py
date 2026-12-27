"""Camp: textures, materials, meshes -> /Game/Camp.  python Tools/ued.py --sb ui run Scripts/ue/camp_build.py [--args '{"only":["SM_Tent"],"mats":false}']"""
import unreal, json, os, matlib, texlib
L = unreal.DinoEditorLibrary; SA = "Source_Assets/camp"; G = "/Game/Camp"

PROP = """
float3 ng = normalize(WNORMAL) * FACE; float3 nt = DnNormalStrength(N, NStr); nt.z *= FACE; float3 nw = normalize(mul(nt, Parameters.TangentToWorld));
#if TRI
	float3 lp = (WPOS - OBJPOS) / TriCm + VCOL.g * 7.3; float3 tw = DnTriWeights(ng, 6);
	float3 C2 = DnTriplanar(TC, TCSampler, lp, ng, 6).rgb; float3 O2 = DnTriplanar(TO, TOSampler, lp, ng, 6).rgb; nw = DnTriplanarNormal(TN, TNSampler, lp, ng, 6, NStr);
#else
	float3 C2 = C, O2 = ORM;
#endif
float vary = frac(VCOL.g * 13.7); float ao = lerp(1, O2.r, .9), rough = saturate(O2.g * RMul), metal = O2.b * Metal;
float3 c = C2 * Tint * lerp(1, .78 + .44 * vary, Vary);
// dirt and soot: soot is matt and swallows the pattern
float dirt = saturate(VCOL.r * SootAmount); float dn = DnFbm3(WPOS / 5.0, 3); dirt = saturate(dirt * (.75 + .6 * dn)); c = lerp(c, c * SootColor + SootColor * .010, dirt); rough = lerp(rough, max(rough, .82), dirt); metal *= 1 - .7 * dirt;
#if WORN
	float worn = saturate(VCOL.a * (.5 + dn)) * .8; c = lerp(c, c * 1.9 + .015, worn); rough = saturate(rough - .1 * worn);
#endif
#if MOSS
	float ms = saturate(VCOL.a * 1.5 - .15 + (dn - .5) * .8) * MossAmount; c = lerp(c, float3(.055, .075, .018) * (.6 + .9 * dn), ms); rough = lerp(rough, .95, ms);
#endif
float cav = saturate(O2.r * .6 + nt.z * .4);
FDnWet w = DnWetSurface(c, rough, nw, ng, ao, cav, WPOS, Porosity, MPC_Wetness * Wet, MPC_Puddles * .5 * Wet, MPC_Rain * Wet, MPC_GameSeconds); c = w.Color; rough = w.Rough; nw = w.N; ao = w.AO;
c = DnFrost(c, WPOS, nw, MPC_Frost * Snow);
float hot = saturate(VCOL.b) ;
float snow = DnSnowMask(WPOS, normalize(nw + ng), MPC_SnowCover * Snow, cav) * saturate(1 - hot * 4) * saturate(1 - HeatMelt);
[branch] if (snow > .001) { FDnSnow s = DnSnowSurface(WPOS); c = lerp(c, s.Color, snow); rough = lerp(rough, s.Rough, snow); metal *= 1 - snow; nw = normalize(lerp(nw, ng, snow * .7)); }
// embers: black body between dark red and orange, breathing
float br = .72 + .28 * sin(TIME * (1.1 + 2 * vary) + dn * 9) ; float t = saturate(hot * (.55 + .65 * Fire) * (.65 + .7 * DnFbm3(WPOS / 1.9 + float3(0, 0, -TIME * .12), 2)) * br);
Glow = Embers * pow(t, 2.2) * float3(1, .10 + .30 * t * t, .008 + .05 * t * t * t); c = lerp(c, c * .4, hot);
Rough = saturate(rough); Metallic = metal; Ao = ao; Nw = nw; Sss = Trans * c * (1 - snow);
return saturate(c);
"""

def prop(name, tri=False, moss=False, worn=False, cloth=False, usage=("nanite", "instanced")):
    m = matlib.Mat(f"{G}/{name}", shading="TwoSidedFoliage" if cloth else "DefaultLit", two_sided=cloth, tangent_normal=False, usage=usage); s = m.scalar
    uv = m.uv(0) * s("Tile", 1.0); inp = dict(Tint=m.vector("Tint", (1, 1, 1, 1)).rgb, NStr=s("NormalStrength", 1), RMul=s("RoughnessMul", 1), Metal=s("MetallicMul", 1), Vary=s("Vary", .25), SootAmount=s("Soot", 1), SootColor=m.vector("SootColor", (.035, .032, .030, 1)).rgb, Porosity=s("Porosity", .6), Wet=s("Wet", 1), Snow=s("Snow", 1), HeatMelt=s("HeatMelt", 0), Fire=s("Fire", 1), Embers=s("Embers", 0), Trans=s("Transmission", .0), MossAmount=s("Moss", 1), TriCm=s("TriCm", 50))
    if tri: inp.update(TC=m.texobj("Color", "C"), TN=m.texobj("Normal", "N"), TO=m.texobj("ORM", "ORM"), N=(0, 0, 1), C=(1, 1, 1), ORM=(1, 1, 0))
    else: inp.update(C=m.tex("Color", "C", uv).rgb, N=m.tex("Normal", "N", uv).rgb, ORM=m.tex("ORM", "ORM", uv).rgb)
    h = m.hlsl(PROP, inp, outs=dict(Rough=1, Metallic=1, Ao=1, Nw=3, Glow=3, Sss=3), defines=dict(TRI=int(tri), MOSS=int(moss), WORN=int(worn)), name=name)
    m.out(BaseColor=h, Roughness=h.Rough, Metallic=h.Metallic, AmbientOcclusion=h.Ao, Normal=h.Nw, EmissiveColor=h.Glow); 
    if cloth: m.out(SubsurfaceColor=h.Sss)
    return m

# The open book is read in dapples, in shade and at night: most of its brightness is tied to the exposure of the picture, a third is the real light.
READ = "return C * float3(1, .955, .88) * %s / max(View.PreExposure, 1e-7);"
def page(name, leaf):
    m = matlib.Mat(f"{G}/{name}", two_sided=leaf, tangent_normal=not leaf, usage=("nanite",) if not leaf else ()); uv = m.uv(0)
    if leaf:
        F = m.scalar("Flip", 0, hi=1); W = m.scalar("PageWCm", 17.2)
        off = m.hlsl("""float s = UV0.x, k = 1.5 * sin(6.2831853 * F), a = 3.14159265 * F - .35 * k, X, Z;
if (abs(k) < .02) { X = s * cos(a); Z = s * sin(a); } else { X = (sin(a + k * s) - sin(a)) / k; Z = (cos(a) - cos(a + k * s)) / k; }
return float3(0, X * W - s * W, max(Z, 0) * W + .12);""", dict(F=F, W=W), returns=3, name="Turn")
        m.out(WorldPositionOffset=m.transform(off, "TRANSFORMSOURCE_LOCAL", "TRANSFORM_WORLD"))
        # the picture of the spread: v runs down in Unreal, page height is uv0.y
        c = m.hlsl("float2 q = float2(FACE > 0 ? .5 + .5 * UV0.x : .5 - .5 * UV0.x, UV0.y); return FACE > 0 ? Texture2DSample(A, ASampler, q).rgb : Texture2DSample(B, BSampler, q).rgb;", dict(A=m.texobj("Page", "C"), B=m.texobj("Back", "C")), returns=3, name="LeafPicture")
        n = m.hlsl("float3 d = cross(ddx(WPOS), ddy(WPOS)); float3 n = normalize(d); float3 v = normalize(CAM - WPOS); return dot(n, v) < 0 ? -n : n;", returns=3, name="LeafNormal"); m.out(BaseColor=c * .34, Roughness=.88, Specular=.15, Normal=n, EmissiveColor=m.hlsl(READ % "Read * lerp(.62, 1, saturate(dot(N, float3(0, 0, 1))))", dict(C=c, N=n, Read=m.scalar("Read", .60)), returns=3, name="Read"))
    else:
        c = m.tex("Page", "C", uv); m.out(BaseColor=m.hlsl("return C * .34 * (1 - .55 * VCOL.r);", dict(C=c.rgb), returns=3), EmissiveColor=m.hlsl(READ % "Read * (1 - .60 * VCOL.r)", dict(C=c.rgb, Read=m.scalar("Read", .60)), returns=3, name="Read"), Roughness=.88, Specular=.15, AmbientOcclusion=m.hlsl("return 1 - .6 * VCOL.r;", returns=1))
    return m

def glass():
    m = matlib.Mat(f"{G}/M_LanternGlass", blend="Translucent", usage=(), two_sided=False, translucency_lighting_mode=unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
    h = m.hlsl("""float3 v = normalize(CAM - WPOS); float f = pow(1 - saturate(abs(dot(normalize(WNORMAL), v))), 3); float soot = VCOL.r * (.5 + .8 * DnFbm3(WPOS / 2.0, 3)); Op = saturate(.05 + .45 * f + .55 * soot);
Glow = Lantern * Nits * float3(1, .50, .14) * (.5 + .5 * f) * (1 - .7 * soot); return lerp(float3(.55, .54, .50), float3(.03, .02, .012), saturate(soot * 1.5));""", dict(Lantern=m.scalar("Lantern", 0), Nits=m.scalar("Nits", 2.5)), outs=dict(Op=1, Glow=3))
    m.out(BaseColor=h, Opacity=h.Op, EmissiveColor=h.Glow, Roughness=.06, Specular=.5); return m

def flame():
    m = matlib.Mat(f"{G}/M_LanternFlame", shading="Unlit", blend="Additive", usage=())
    m.out(EmissiveColor=m.hlsl("""float3 v = normalize(CAM - WPOS); float d = pow(saturate(abs(dot(normalize(WNORMAL), v))), 1.4), h = 1 - UV0.y; float body = smoothstep(0, .12, h) * (1 - .4 * h);
return Lantern * Nits * d * lerp(float3(.12, .22, 1) * .25, lerp(float3(1, .62, .20), float3(1, .45, .10), h), saturate(h * 5)) * body;""", dict(Lantern=m.scalar("Lantern", 1), Nits=m.scalar("Nits", 900)), returns=3),
          WorldPositionOffset=m.hlsl("float h = saturate((WPOS0.z - OBJPOS.z - 10.5) / 3.6); return float3(sin(TIME * 7.3) + .5 * sin(TIME * 17.1), cos(TIME * 6.1) + .5 * sin(TIME * 13.7), 1.2 * sin(TIME * 9.7)) * .10 * h * h;", returns=3)); return m

TILE = dict(boards="boards", wood="wood", bark="bark", split="split", logends="logends", char="char", ash="ash", stone="stone", steel="steel", brass="brass", canvas="canvas", wool="wool", waxed="waxed", card="card", leather="leather")
#      slot: (master, texture, params)
SL = {"Boards": ("M_Prop", "boards", dict(Vary=.35, Soot=.8)), "Wood": ("M_Prop", "wood", dict(Vary=.2)), "Bark": ("M_Prop", "bark", dict(Embers=110.0, HeatMelt=0)), "SplitWood": ("M_Prop", "split", dict(Embers=110.0, Tint=(.92, .88, .82))), "LogEnd": ("M_Prop", "logends", dict(Embers=110.0)),
      "Char": ("M_PropTri", "char", dict(TriCm=18.0, Tint=(.42, .42, .43), Embers=170.0, Soot=0.0, HeatMelt=1.0, Vary=.5)), "Ash": ("M_Prop", "ash", dict(Embers=80.0, Soot=.12, HeatMelt=1.0, Tint=(1.2, 1.17, 1.12))), "Stone": ("M_StoneTri", "stone", dict(TriCm=55.0, Vary=.5, Soot=1.1)), "Steel": ("M_Prop", "steel", dict(Porosity=.05, Soot=.55, Snow=.6)), "Coffee": ("M_Prop", None, dict(Tint=(.012, .005, .002), RoughnessMul=.06, Wet=0.0, Snow=0.0, Porosity=0.0)),
      "Brass": ("M_Prop", "brass", dict(Porosity=.05, Soot=.7, Snow=.6, Tint=(.95, 1.06, .95))), "Copper": ("M_Prop", None, dict(Tint=(.62, .27, .14), RoughnessMul=.42, MetalFlat=1.0, Porosity=0.0, Snow=.4)), "Card": ("M_Prop", "card", dict(Snow=.6)), "CardIn": ("M_Prop", None, dict(Tint=(.24, .17, .10), RoughnessMul=1.35, Snow=.6)),
      "Leather": ("M_PropWorn", "leather", dict(Porosity=.35, Soot=.6, Snow=.5, Tint=(1.45, 1.25, 1.1), NormalStrength=.6)), "Strap": ("M_PropWorn", "leather", dict(Porosity=.35, Tint=(2.1, 1.75, 1.45), Soot=.5, Snow=.5)), "PageEdge": ("M_Prop", None, dict(Tint=(.50, .39, .23), RoughnessMul=1.35, Soot=.55, SootColor=(.42, .36, .27), Snow=.4)), "Pencil": ("M_Prop", None, dict(Tint=(.30, .10, .035), RoughnessMul=.75, Snow=.4)),
      "Canvas": ("M_PropCloth", "canvas", dict(Transmission=.55, Soot=.35, Porosity=.35, Snow=.75, Tint=(.80, .79, .76))), "Wool": ("M_PropCloth", "wool", dict(Transmission=.0, Soot=.4, Wet=.1, Snow=0.0)), "Rope": ("M_Prop", None, dict(Tint=(.34, .26, .15), RoughnessMul=1.35, Soot=.4)), "Waxed": ("M_PropCloth", "waxed", dict(Transmission=.0, Soot=.3, Porosity=.2)), "Button": ("M_Prop", "brass", dict(Tint=(.8, .85, .95), Soot=.3, Snow=.4)),
      "Wick": ("M_Prop", None, dict(Tint=(.02, .02, .02), Embers=1.0))}
ME = {"SM_Table": "table", "SM_Bench": "bench", "SM_Seat": "seat", "SM_FireStones": "fire_stones", "SM_FireBed": "fire_bed", "SM_Firewood": "firewood", "SM_Mug": "mug", "SM_Lantern": "lantern", "SM_LanternGlass": "lantern_glass", "SM_LanternFlame": "lantern_flame", "SM_AmmoBox": "ammo_box", "SM_AmmoLid": "ammo_lid", "SM_Cartridges": "cartridges",
      "SM_BookHalfR": "book_half_r", "SM_BookHalfL": "book_half_l", "SM_BookPageR": "book_page_r", "SM_BookPageL": "book_page_l", "SM_BookLeaf": "book_leaf", "SM_BookSpine": "book_spine", "SM_BookStrap": "book_strap", "SM_Tent": "tent", "SM_Bedroll": "bedroll", "SM_Jacket": "jacket"}

def save_dirty():
    """matlib does not notice when a file is held by another editor or game (saving fails silently): save again until nothing of ours is left"""
    U = unreal.EditorLoadingAndSavingUtils
    for k in range(120):
        left = [p for p in U.get_dirty_content_packages() if str(p.get_name()).startswith(G + "/")]
        if not left: print("all saved"); return
        if k % 10 == 0: print("still to save", len(left), [str(p.get_name()).split("/")[-1] for p in left[:6]])
        for p in left: U.save_packages([p], True)
        yield 4.0
    raise RuntimeError("files stay locked")

def main():
    only = ARGS.get("only"); T = {}
    if ARGS.get("tex", True):
        for n in TILE:
            if not os.path.exists(f"{ROOT}/{SA}/tex/{n}_C.png"): print("no texture", n); continue
            T[n] = {}
            for s in ("C", "N", "ORM"):
                src, dst = f"{ROOT}/{SA}/tex/{n}_{s}.png", f"{ROOT}/Content/Camp/T_{n}_{s}.uasset"
                if os.path.exists(dst) and os.path.getmtime(dst) > os.path.getmtime(src): T[n][s] = f"{G}/T_{n}_{s}"; continue      # nothing new
                T[n][s] = f"{G}/T_{n}_{s}"
                try: texlib.tex(f"{SA}/tex/{n}_{s}.png", T[n][s]); yield; continue
                except RuntimeError as e: print("again", e)
                for k in range(40):                # another editor or game holds the file for a while
                    yield 5.0
                    if unreal.EditorAssetLibrary.save_loaded_asset(unreal.load_asset(T[n][s]), False): break
                else: raise RuntimeError(f"file stays locked: T_{n}_{s}")
                yield
        texlib.tex("solid:1,1,1", f"{G}/T_flat_metal_ORM", type="ORM", never_stream=True, mips="none")
    if ARGS.get("mats", True):
        ms = [prop("M_Prop"), prop("M_PropTri", tri=True), prop("M_StoneTri", tri=True, moss=True), prop("M_PropWorn", worn=True), prop("M_PropCloth", cloth=True), page("M_BookPage", False), page("M_BookLeaf", True), glass(), flame()]
        for m in ms: yield from m.done()
        for k, (ma, t, p) in SL.items():
            p = dict(p); metal = p.pop("MetalFlat", 0)
            if t and t in T: p.update(Color=T[t]["C"], Normal=T[t]["N"], ORM=T[t]["ORM"])
            if metal: p["ORM"] = f"{G}/T_flat_metal_ORM"
            matlib.instance(f"{G}/MI_{k}", f"{G}/{ma}", **p)
    names = {"Page": f"{G}/M_BookPage", "Glass": f"{G}/M_LanternGlass", "Flame": f"{G}/M_LanternFlame"}; names.update({k: f"{G}/MI_{k}" for k in SL})
    for a, f in ME.items():
        if only and a not in only: continue
        src = f"{ROOT}/{SA}/{f}.dmesh"
        if not os.path.exists(src): print("no mesh", f); continue
        with open(src, "rb") as fh: import struct; fh.read(8); n = struct.unpack("<I", fh.read(4))[0]; slots = json.loads(fh.read(n))["materials"]
        o = dict(materials={s: names[s] for s in slots}, collision="none" if any(x in a for x in ("Book", "Glass", "Flame", "Mug", "Cartridges", "Ammo", "Lantern", "Jacket")) else "complex")
        if a in ("SM_LanternGlass", "SM_LanternFlame", "SM_BookLeaf", "SM_BookPageL", "SM_BookPageR"): o["nanite"] = False
        if a == "SM_BookLeaf": o["materials"] = {"Page": f"{G}/M_BookLeaf"}; o["bounds_extend"] = 25
        if a in ("SM_Tent", "SM_Bedroll", "SM_Jacket"): o["df_two_sided"] = True
        for k in range(60):
            try: L.import_static_mesh(f"{SA}/{f}.dmesh", f"{G}/{a}", json.dumps(o)); print("mesh", a); break
            except RuntimeError as e:
                if "could not save" not in str(e) or k == 59: raise
                if not k: print("again", a)
                yield 5.0
        yield
    yield from save_dirty()
