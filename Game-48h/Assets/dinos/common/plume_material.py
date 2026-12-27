"""Build the material from the skin's parameter layout to keep per-animal
weather response, pigment, age and marks consistent across the two layers."""
import json
from pathlib import Path


def plumage(species,colors):
    root = Path(__file__).resolve().parents[3]
    src = json.loads((root/"Assets/dinos/common/import.json").read_text())
    skin = next(a["nodes"] for a in src["assets"] if a["path"].endswith("M_DinoSkin"))
    folder = "/Game/Dinos/"+species+"/"
    f = species.lower()
    ref = f"References/dinos/{f}/{f}_vanes.png"
    assert (root/ref).is_file()
    tex = dict(type="texture",src=ref,path=folder+"T_"+species+"_Vanes",
               kind="hero",wrap="clamp",coverage=True)
    fx = ["WetLine","RainWet","MudLine","Snow","Dust","Count"]
    wounds = [k+str(n) for n in range(8) for k in ("W","B")]
    names = ["UV","Flow","Ref","Vanes","Var1","Var2","Var3","Variant","Shift","Age"]+fx+wounds
    nodes = {a:skin[a] for a in [k.lower() for k in names if k not in ("Flow","Vanes")]+["pre"]}
    nodes["flow"] = {"class":"TextureCoordinate","props":{"CoordinateIndex":1}}
    nodes["vanes"] = dict(texture="Plumage",default=tex["path"])
    nodes["alpha"] = {"custom":"return Vanes.Sample(VanesSampler, UV).a;",
                      "out":"float","in":{"Vanes":"vanes","UV":"uv"}}
    outs = dict(Trans="float3",Rough="float",Spec="float",Ao="float")
    nodes["coat"] = {
        "custom":"return DV_Color(Parameters, "+", ".join(names+list(outs))+");",
        "include":["/DinoHunter/DinoFeathers.ush"],"out":"float3","outs":outs,
        "in":{s:s.lower()+(".RGBA" if s in wounds or s.startswith("Var") and s!="Variant" else "") for s in names}}
    mat = dict(type="material",path=folder+"M_"+species+"_Plumage",model="MSM_TwoSidedFoliage",
               props=dict(TwoSided=True,BlendMode="BLEND_Masked",OpacityMaskClipValue=.41),
               usage=["SkeletalMesh","Nanite"],nodes=nodes,
               pins=dict(BaseColor="coat",SubsurfaceColor="coat.Trans",Roughness="coat.Rough",
                         Specular="coat.Spec",AmbientOcclusion="coat.Ao",OpacityMask="alpha"))
    inst = dict(type="instance",path=folder+"MI_"+species+"_Plumage",parent=mat["path"],
                vectors={f"Var{i+1}":c for i,c in enumerate(colors)},textures={"Plumage":tex["path"]})
    cover = root/f"References/dinos/{f}/{f}_coverts.png"
    if not cover.exists():
        return [tex,mat,inst]
    tex2 = dict(tex,src=cover.relative_to(root).as_posix(),path=folder+"T_"+species+"_Coverts")
    inst2 = dict(inst,path=folder+"MI_"+species+"_Coverts",textures={"Plumage":tex2["path"]})
    return [tex,tex2,mat,inst,inst2]
