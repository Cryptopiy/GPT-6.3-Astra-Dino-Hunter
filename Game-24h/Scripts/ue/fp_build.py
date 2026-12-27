"""First-person kit. Sources are rigged in rifle and hands. See REFERENCE_MAP.md and Docs/FP_ANIM.md."""
import unreal,json,os,matlib,texlib
P="/Game/Rifle"
G="/Game/Rifle/Materials"
EL=unreal.EditorAssetLibrary
L=unreal.DinoEditorLibrary
SLOTS=dict(Wood="rifle/rifle_wood",Metal="rifle/rifle_metal",Scope="rifle/rifle_scope",Glove="hands/T_Glove",Sleeve="hands/T_Sleeve",
    Cartridge="rifle/rifle_cartridge",Case="rifle/rifle_case",Bullet="rifle/rifle_bullet")
def inst(path,parent,**kw): return matlib.instance(path,parent,save=False,**kw)      # flush() writes, a running game may hold the files
def tx(slot,kind):
    return f"{P}/Textures/T_{slot}_{kind}"
def mi(slot):
    return f"{G}/MI_{slot}"

# One angularly lit surface for walnut, blued steel, brass, leather and waxed cotton.
# The drop cell is in UV space to follow hands and moving bolt without swimming.
# tile: the jacket of the still life, a repeating cloth with vertex colours r = rubbed, g = hollow, b = sewing thread.
def surface(wood=False,cloth=False,tile=False):
    m=matlib.Mat(G+("/M_Walnut" if wood else "/M_Jacket" if tile else "/M_LeatherCotton" if cloth else "/M_Field"),shading="ClearCoat",usage=["nanite"] if tile else ["skeletal","morph"])
    sampler=dict(sampler_wrap=tile,view_mip_bias=False)
    if wood:
        def fixed(name,kind):return m.tex(name,kind,default=tx("Wood",kind),lod=0.,**sampler)
        c=fixed("Albedo","C"); k=fixed("Packed","ORM"); n=fixed("NormalMap","N")
    else:
        c=m.tex("Albedo","C",**sampler); k=m.tex("Packed","ORM",**sampler); n=m.tex("NormalMap","N",**sampler)
    h=m.hlsl("""
float wet = saturate(MPC_Wetness*.76 + MPC_Rain*.64);
float3 nm = normalize(N.xyz);
float2 grid = UV0 * Scale; float2 g = floor(grid);
float3 j = frac(float3(g.xyx)*float3(.1031, .11369, .13787));
j += dot(j, j.yzx + 33.33);
j = frac((j.xxy+j.yzz)*j.zyx);
float2 rel = frac(grid)-.5-(j.xy-.5)*.63;
float r = (.024+.122*j.y*j.y);
float edge = max(.006, length(fwidth(grid))*.7);
float drop = (1-smoothstep(r-edge,r+edge,length(rel))) * saturate((j.z+wet-1)*3);
drop *= (1-saturate(edge*2.2))*wet;
// Dry snow as in Style/04: single grains of half a millimetre on what looks up, close together on the crests, a few strays elsewhere. Never a film, never flakes.
float hold=saturate(MPC_Frost*.35+MPC_SnowCover*.65)*Hold; float frost=0, bright=0;
if(hold>.01)
{
    float up=smoothstep(.10,.92,lerp(WNORMAL.z,normalize(mul(nm,Parameters.TangentToWorld)).z,.55));   // the crests of the folds in the normal map hold it too
    float2 fp=UV0*Scale; float cloud=DnFbm2(fp*.33,3)*.55+DnFbm2(fp*1.9+3.1,2)*.45;
    float dens0=hold*(.03+up*up*(.04+.74*smoothstep(.42,.70,cloud+.20*up-.10)));
    for(int o=0;o<3;o++)
    {
        float sa,ca; sincos(o*1.07+.5,sa,ca); float2 sp=float2(fp.x*ca-fp.y*sa,fp.x*sa+fp.y*ca)*(o==0?2.1:o==1?3.7:6.3)+o*7.31;   // turned: no weave of rows
         float2 c0=floor(sp); float3 q=DnHash33(float3(c0,o+3)); float2 f0=frac(sp)-.5-(q.xy-.5)*.62;
        float dens=dens0*(o==2?.5:1.);   // the finest grains only between the others, together they would be a grey film
        float rad=lerp(.16,.46,frac(q.z*7.7)); float px=length(fwidth(sp)); float far=saturate(px*.9-.35);
        float g=(1-smoothstep(rad-px*.6-.05,rad+px*.6+.05,length(f0)*(1+.35*sin(atan2(f0.y,f0.x)*3+q.x*6)))) * step(q.z,dens*1.15);
        g=lerp(g,saturate(dens*.62),far); bright=max(bright,g*(.72+.28*frac(q.x*13.)));  frost=max(frost,g);
    }
    frost*=.95;
}
R = lerp(lerp(K.g,max(.12,K.g*.54),wet),.065,drop);
R=lerp(R,.86,frost);
TNormal=normalize(nm+float3(clamp(rel/r,-1,1)*drop*.56,0));
float3 color = C.rgb*(1-wet*(.035+Cloth*.22));
float reflectivity = saturate(.82+K.r*.18);
#if TILE
float rub=saturate(VCOL.r*(.35+1.3*DnNoise2(UV0*37.))); color=lerp(color,color*1.75+float3(.016,.014,.007),rub*.62); R=lerp(R,.82,rub*.5);
color*=lerp(.30,1.,VCOL.g); color=lerp(color,float3(.30,.185,.075)*(.55+.45*VCOL.g),step(.5,VCOL.b)); if(VCOL.b>.5){R=.7;TNormal=float3(0,0,1);}
#endif
color=DnHueSat(color,1-.26*MPC_SnowCover,1);   // low winter sun on brown leather and walnut would glow orange
return lerp(color*reflectivity,float3(.70,.74,.80)*max(bright,.6),frost);
""",dict(C=c.rgb*m.vector("Tint",(1.,1.,1.,1.)).rgb,K=k.rgb,N=n.rgb,Scale=m.scalar("DropScale",118),Cloth=m.scalar("Fabric",0.),Hold=m.scalar("SnowHold",.85)),outs=dict(R=1,TNormal=3),defines=dict(TILE=int(tile)),name="Rain and frost")
    # Soft light of the open sky and the grass round the hunter: the screen traces of Lumen know nothing of what is behind and below the eye, a hand against the sun was nearly black.
    lamp=lambda d: m.add("SkyLightEnvMapSample",{"Direction":d,"Roughness":1.})
    n=m.hlsl("return PIXN;",{},returns=3,name="Facing")
    glow=m.hlsl("return B*(1-Me)*O*Fill*lerp(Up*float3(.17,.20,.10),Sky,smoothstep(-.7,.45,PIXN.z));",dict(B=h,Me=k.b,O=k.r,Fill=m.scalar("Fill",.35),Sky=lamp(n),Up=lamp((0.,0.,1.))),returns=3,name="Sky and grass")
    vals=dict(BaseColor=h,Normal=h.TNormal,Roughness=h.R,AmbientOcclusion=k.r,EmissiveColor=glow,Specular=m.scalar("Reflectance",.5))
    if wood: vals.update(Metallic=0.,CustomData0=k.b,CustomData1=.22)
    elif cloth: vals.update(Metallic=k.b,CustomData0=m.scalar("Wax",.05),CustomData1=.42)
    else: vals.update(Metallic=k.b,CustomData0=.041,CustomData1=.29)
    m.out(**vals)
    return m

# Dynamic lens. A pre-scope image fed by the same scene capture as the real optical view.
def glass():
    m=matlib.Mat(G+"/M_Lens",shading="DefaultLit",usage=["skeletal"])
    h=m.hlsl("""
float2 d=UV0*2.-1.; float r2=dot(d,d);
float3 v=normalize(CAM-WPOS);
float edge=pow(saturate(1-abs(dot(normalize(WNORMAL),v))),2);
float roll=pow(saturate(r2),3);
float3 color = lerp(float3(.012,.009,.019),float3(.028,.062,.088),saturate(d.y*-.44+.63));
float2 uv=.5+(d+float2(Offset.x, Offset.y)) * float2(.28125,.5) / max(Zoom,1.);
float3 optics = ViewTex.Sample(ViewTexSampler,uv).rgb;
// Too far behind the ocular the eye sees a small bright disc in dark glass; it opens as the cheek comes down.
float disc=lerp(.14,.42,Open);
float2 dp=d+float2(Offset.x,Offset.y)*.35;
float pupil=(1.-smoothstep(disc*.86,disc*1.08,length(dp)))*smoothstep(0.,.25,Open);
// Two weak, off-axis returns from differently coated glass interfaces.
float3 n=normalize(WNORMAL);
float3 ray=reflect(-v,n);
float2 film=d+float2(-.18,.24)*(ray.z+.13);
float2 warm=film-float2(-.61,-.58);
float2 cold=film-float2(.62,.67);
float upper=exp(-6.3*(dot(warm,warm)+1.85*pow(abs(warm.x+warm.y),2.)));
float lower=exp(-7.8*(dot(cold,cold)+2.4*pow(abs(cold.x+cold.y),2.)));
float coat=1.-smoothstep(.88,1.01,r2);
float3 layers=(float3(.136,.068,.018)*upper+float3(.013,.028,.060)*lower)*coat;
float3 sky=float3(.012,.026,.041)*smoothstep(-.4,.74,ray.z)*sqrt(coat);
float3 glasslight=(layers+sky)*(.45+.55*saturate(1.7*abs(dot(n,v))));
Image=(optics*pupil+glasslight*(1.-pupil))*max(.000002,PrimaryView.OneOverPreExposure);
Refl=lerp(.08,.14,edge);
return lerp(color,float3(.055,.027,.014),saturate(edge+roll*.48))*(1-pupil*.95);
""",dict(ViewTex=m.texobj("Sight","C"),Open=m.scalar("Pupil",0.),Zoom=m.scalar("Zoom",4.),Offset=m.vector("EyeOffset",(0.,0.,0.,0.)).rgb),outs=dict(Image=3,Refl=1),includes=(),name="Plano ocular")
    m.out(BaseColor=h,EmissiveColor=h.Image,Roughness=h.Refl,Specular=.73,Metallic=.62)
    return m

def still():
    """what lies on the table in Style/08: Scripts/fp/still_mesh.py"""
    S=P+"/Still"; A="Source_Assets/still/"
    for k in ("C","N","ORM"):
        if EL.does_asset_exist(S+"/T_Jacket_"+k) and "textures" not in ARGS.get("parts",[]): continue
        texlib.tex(A+"T_Jacket_"+k+".png",S+"/T_Jacket_"+k,type=k,address="wrap",**(dict(flip_green=True) if k=="N" else {})); yield
    yield from surface(cloth=True,tile=True).done(save=False)
    inst(S+"/MI_Jacket",G+"/M_Jacket",Albedo=S+"/T_Jacket_C",NormalMap=S+"/T_Jacket_N",Packed=S+"/T_Jacket_ORM",Fabric=1.,DropScale=40.,SnowHold=.95,Reflectance=.35,Tint=ARGS.get("jacket",(1.20,.98,.80,1.)))
    inst(S+"/MI_Stud","/Game/Camp/M_Prop",Color="/Game/Camp/T_steel_C",Normal="/Game/Camp/T_steel_N",ORM="/Game/Camp/T_steel_ORM",Tint=(.95,.90,.80,1.),RoughnessMul=.75,Soot=.4,Snow=.5,NormalStrength=.5)
    inst(S+"/MI_Mug","/Game/Camp/M_Prop",Color="/Game/Camp/T_steel_C",Normal="/Game/Camp/T_steel_N",ORM="/Game/Camp/T_steel_ORM",Tint=(1.75,1.58,1.42,1.),RoughnessMul=1.4,MetallicMul=.72,Soot=.25,Snow=.6,Porosity=.05)
    for f in ("jacket","glove_a","glove_b"):
        if not os.path.exists(f"{texlib.ROOT}/{A}{f}.dmesh"): print("no still mesh",f); continue
        a=L.import_static_mesh(A+f+".dmesh",S+"/SM_"+f.title(),json.dumps(dict(materials=dict(Jacket=S+"/MI_Jacket",Stud=S+"/MI_Stud",Glove=mi("Glove")),nanite=f=="jacket",full_precision_uv=True,collision="none",save=False)))
        print("still",a); yield
    LATE.extend([S+"/"+x for x in ("MI_Jacket","MI_Stud","MI_Mug","SM_Jacket","SM_Glove_A","SM_Glove_B")]+[G+"/M_Jacket"])

LATE=[]
def flush(limit=1500):
    """saves what a running game had locked, tries until it works"""
    import time
    t=time.time(); todo=list(dict.fromkeys(LATE))
    while todo:
        todo=[a for a in todo if not EL.save_loaded_asset(unreal.load_asset(a),False)]
        if todo:
            if time.time()-t>limit: raise RuntimeError("still locked: "+" ".join(todo))
            yield 4.
    print("saved",len(set(LATE)))
def main():
    parts=ARGS.get("parts",["textures","materials","meshes"])
    if "textures" in parts:
        for slot,file in SLOTS.items():
            if slot not in ARGS.get("slots",SLOTS): continue
            for kind in ("C","N","ORM"):
                opts=dict(type=kind,address="clamp")
                if kind=="N": opts.update(flip_green=True)
                # A running game keeps the file open: import now, write as soon as it lets go.
                try: texlib.tex("Source_Assets/"+file+"_"+kind+".png",tx(slot,kind),**opts)
                except RuntimeError as e:
                    if "could not save" not in str(e): raise
                LATE.append(tx(slot,kind))
                yield
            print("texture set",slot)
    if "lens" in parts: yield from glass().done(save=False)
    if "walnut" in parts: yield from surface(True).done(save=False)
    if "materials" in parts:
        for m in (surface(),surface(True),glass()): yield from m.done(save=False)
    if "materials" in parts or "cloth" in parts:
        yield from surface(cloth=True).done(save=False)
        for slot in SLOTS:
            fabric=slot in ("Glove","Sleeve")
            if "materials" not in parts and not fabric: continue
            parent=G+("/M_Walnut" if slot=="Wood" else "/M_LeatherCotton" if fabric else "/M_Field")
            if fabric:
                a=EL.load_asset(tx(slot,"C"))
                print("Fabric",slot,a.get_editor_property("virtual_texture_streaming"),a.get_editor_property("never_stream"),a.get_editor_property("lod_bias"))
            args=dict(Albedo=tx(slot,"C"), NormalMap=tx(slot,"N"),Packed=tx(slot,"ORM"),
                      Fabric=float(slot in ("Glove","Sleeve")),DropScale=dict(Glove=78,Sleeve=135,Wood=138,Scope=57,Metal=81).get(slot,42),
                      Reflectance=.35 if slot in ("Sleeve","Glove") else .5)
            args["SnowHold"]=dict(Glove=.72,Metal=.8,Scope=.8,Sleeve=.50,Wood=.9).get(slot,.3)
            # measured against Style/08, 09 and 01: walnut browner than the scan, blueing nearly neutral
            args["Tint"]=dict(Wood=(1.02,1.30,1.72,1.),Metal=(.80,.76,.70,1.),Glove=(.88,.82,.75,1.),Sleeve=(1.10,1.10,1.02,1.)).get(slot,(1.,1.,1.,1.))
            inst(mi(slot),parent,**args)
    if "still" in parts or "materials" in parts: yield from still()
    if set(parts)&{"materials","cloth","walnut","lens"}: LATE.extend(G+"/"+k for k in ("M_Field","M_Walnut","M_LeatherCotton","M_Lens")); LATE.extend(mi(k) for k in SLOTS)
    if "meshes" not in parts: yield from flush()
    if "meshes" in parts:
        maps={"M_Rifle_"+k:mi(k) for k in ("Wood","Metal","Scope")}
        maps.update(M_Rifle_LensEye=G+"/M_Lens",M_Rifle_LensFront=G+"/M_Lens")
        for src,target,mats in [("rifle/rifle","SK_Rifle",maps),("hands/arms","SK_Arms",dict(M_Glove=mi("Glove"),M_Sleeve=mi("Sleeve")))]:
            a=L.import_skeletal_mesh("Source_Assets/"+src+".dmesh",P+"/"+target,json.dumps(dict(materials=mats,nanite=False,full_precision_uv=True,high_precision_tangents=True,high_precision_weights=True,bounds_extend=55)))
            if not a: raise RuntimeError(target)
            print("rig",a)
            yield
        for slot in ("Cartridge","Case","Bullet"):
            a=L.import_static_mesh("Source_Assets/rifle/"+slot.lower()+".dmesh",P+"/SM_"+slot,json.dumps(dict(materials={"M_Rifle_Brass":mi(slot)},nanite=False,full_precision_uv=True,collision="none",df_scale=0,lumen_cards=0)))
            if not a: raise RuntimeError(slot)
            print("brass",a); yield
        yield from flush()
    yield "shaders"

