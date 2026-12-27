"""Interface: pictures, UI materials, organ meshes -> /Game/UI.  python Tools/ued.py --sb ui run Scripts/ue/ui_build.py [--args '{"parts":["tex","mats","organs"]}']"""
import unreal, json, os, glob, matlib, texlib
L = unreal.DinoEditorLibrary; SRC = "Source_Assets/ui"; G = "/Game/UI"

def plate():
    m = matlib.Mat(f"{G}/M_UI_Plate", domain="UI", shading="Unlit", blend="Translucent", usage=())
    s = m.scalar; uv = m.uv(0)
    w = m.tex("Wash", "C", uv, sampler_wrap=False); k = m.tex("Layers", "M", uv, sampler_wrap=False)
    # everything is a multiplication of the paper: colour C and alpha A so that  paper * f = C * A + paper * (1 - A)
    h = m.hlsl("""float ink = saturate((Ink * 1.18 - K.r) / .12), ws = saturate((WashT * 1.20 - K.g) / .16);
float edge = ws * (1 - ws) * 4;                                   // wet rim of the colour while it runs
float3 f = lerp(1, W.rgb, ws * (1 - .25 * edge)) * (1 - .10 * edge * (1 - W.g));
f *= lerp(1, W.a, ink); f *= lerp(1, K.b, saturate(Pencil));
f = saturate(f); float lo = min(f.r, min(f.g, f.b)); A = saturate(1 - lo) ; return A < .003 ? Paper : Paper * (f - lo) / max(A, .003);""",
        dict(W=w.rgba, K=k.rgb, Ink=s("Ink", 1), WashT=s("WashT", 1), Pencil=s("Pencil", 1), Paper=m.vector("Paper", (.74, .64, .45, 1)).rgb), outs=dict(A=1), includes=(), name="Plate")
    m.out(EmissiveColor=h, Opacity=h.A); return m

def organ(name, soft):
    m = matlib.Mat(f"{G}/Organs/{name}", shading="Unlit", blend="Translucent" if soft else "Opaque", usage=())
    h = m.hlsl("""float3 n = normalize(WNORMAL), v = normalize(CAM - WPOS); float d = saturate(dot(n, v)), rim = pow(1 - d, 2.2); float up = n.z * .5 + .5;
float3 c = Color * (.23 + .60 * d + .26 * up * d); c += Color * rim * .27 + rim * .04;
c *= lerp(.68, 1.08, Hit);
A = saturate(Opacity * (.62 + .38 * rim) * lerp(.85, 1.25, Hit)); return c;""", dict(Color=m.vector("Color", (.8, .7, .5, 1)).rgb, Opacity=m.scalar("Opacity", 1), Hit=m.scalar("Hit", 0)), outs=dict(A=1), includes=(), name="Organ")
    m.out(EmissiveColor=h)
    if soft: m.out(Opacity=h.A)
    return m

def bullet():
    m = matlib.Mat(f"{G}/Organs/M_BulletLine", shading="Unlit", blend="Masked", usage=(), clip=.5)
    m.out(EmissiveColor=(12.0, 9.2, 6.0), OpacityMask=m.hlsl("return distance(WPOS, Start) <= Grow * Length + .5 ? 1 : 0;", dict(Start=m.vector("Start", (0, 0, 0, 0)).rgb, Grow=m.scalar("Grow", 1), Length=m.scalar("Length", 1e6)), returns=1, includes=())); return m

def post():
    m = matlib.Mat(f"{G}/Organs/M_TrophyPost", domain="PostProcess", shading="Unlit", usage=(), blendable_location=unreal.BlendableLocation.BL_SCENE_COLOR_AFTER_TONEMAPPING)
    st = lambda i: m.add("SceneTexture", scene_texture_id=getattr(unreal.SceneTextureId, i))
    col, dep, cus = st("PPI_POST_PROCESS_INPUT0"), st("PPI_SCENE_DEPTH"), st("PPI_CUSTOM_DEPTH"); one = lambda p, k: matlib.Pin(m, p.node, "Color") if k == 4 else matlib.Pin(m, p.node, "Color")
    h = m.hlsl("""float2 uv = GetViewportUV(Parameters); float3 scene = Scene.rgb;
float body = (Cus.r < 1e7 && abs(Cus.r - Dep.r) < 14 + Dep.r * .01) ? 1 : 0;
float3 ray = normalize(WPOS - CAM); float off = length(cross(ray, Focus - CAM)); float win = smoothstep(Radius, Radius * .42, off) * Show;
float2 px = View.ViewSizeAndInvSize.zw;
float4 I = Texture2DSampleLevel(Inside, InsideSampler, uv, 0) * .52;
[unroll] for (int j=0; j<4; ++j) {
    float2 delta = float2(j==0 ? 1 : (j==1 ? -1 : 0), j==2 ? 1 : (j==3 ? -1 : 0));
    I += Texture2DSampleLevel(Inside, InsideSampler, uv+px*delta*.82, 0)*.12;
}
float op = saturate(1 - I.a); float3 inn = I.rgb / max(op, .05);
float isLine = smoothstep(1.05, 6., max(I.r, I.g));
// the rest of the world steps back a little
float3 c = lerp(scene, dot(scene, float3(.3, .59, .11)) * .25 + scene * .50, Show * (1 - body) * .55);
// skin turns into dark glass around the wound channel
float m1 = win * body; float g = dot(scene, float3(.3, .59, .11)); c = lerp(c, lerp(g.xxx, scene, .6) * .48, m1 * .75);
c = lerp(c, saturate(inn), op * m1 * .77 * (1 - isLine));
// the path: a thin warm line with a soft glow
float glow = 0; [loop] for (int i = 0; i < 24; i++) { float a = i * 2.39996, r = 1.6 + sqrt(i + .5) * 3.1; float3 s = Texture2DSampleLevel(Inside, InsideSampler, uv + float2(cos(a), sin(a)) * r * px, 0).rgb; glow += saturate((max(s.r, s.g) - 2.5) * .5) * exp(-r * .16); }
c += float3(1, .66, .32) * glow * .066 * Show; c = lerp(c, float3(1, .91, .76), isLine * Show * .93);
return c;""", dict(Scene=one(col, 4), Dep=one(dep, 1), Cus=one(cus, 1), Inside=m.texobj("Inside", "C"), Show=m.scalar("Show", 0), Focus=m.vector("Focus", (0, 0, 0, 0)).rgb, Radius=m.scalar("Radius", 200)), returns=3, includes=(), name="TrophyPost")
    m.out(EmissiveColor=h); return m

def main():
    P = ARGS.get("parts") or ["tex", "mats", "organs"]
    if "tex" in P:
        for f in sorted(glob.glob(f"{ROOT}/{SRC}/*.png")):
            n = os.path.basename(f)[:-4]; o = dict(never_stream=True, mips="none")
            if n.startswith("T_Plate") and n.endswith("_M"): o.update(type="M")
            else: o.update(type="C")
            o.update(address="clamp")
            texlib.tex(f"{SRC}/{n}.png", f"{G}/{n}", **o); print("tex", n)
            yield
    if "mats" in P or "trophy_mats" in P:
        ms = ([plate()] if "mats" in P else []) + [ organ("M_Organ", False), organ("M_OrganSoft", True), bullet(), post()]
        for m in ms: yield from m.done()
    if "organs" in P:
        species = {s.lower() for s in ARGS.get("species", [])}
        with open(f"{ROOT}/Content/Data/organ_meshes.json",encoding="utf-8") as j:
            table = json.load(j)
        names = {item["mesh"] for key, group in table.items() if not species or key.split("_")[0].lower() in species for item in group}
        if not names: raise RuntimeError("no organ meshes selected")
        print("organs",len(names),"meshes")
        for f in sorted(glob.glob(f"{ROOT}/{SRC}/organs/*.dmesh")):
            if os.path.basename(f)[:-6] not in names: continue
            n = os.path.basename(f)[:-6]; L.import_static_mesh(f"{SRC}/organs/{n}.dmesh", f"{G}/Organs/{n}", json.dumps(dict(materials={"Organ": f"{G}/Organs/M_Organ"}, nanite=False, collision="none"))); yield
        print("organs done")
