"""Materials of the down: M_Gallimimus_Down over the hide textures of the body and of the head, one pair of instances for each age."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FOLDER = "/Game/Dinos/Gallimimus/"
LOOK = [1.7,.66,1.0,.42]          # strand contrast, dark root, light tip, light through the tips


TINT = [.93,.935,.92]


def coat(colors,base,ages):
    src = json.loads((ROOT/"Assets/dinos/common/import.json").read_text())
    skin = next(a["nodes"] for a in src["assets"] if a["path"].endswith("M_DinoSkin"))
    strands = dict(type="texture",src="Assets/build/dinos/gallimimus/T_Gallimimus_Tufts.png",path=FOLDER+"T_Gallimimus_Tufts",kind="masksbc7",wrap="clamp",coverage=True)
    marks = ["WetLine","RainWet","MudLine","Snow","Dust","Count"]+[k+str(n) for n in range(8) for k in ("W","B")]
    names = ["UV","Flow","Under","Ref","Strand","Hide","Look","Base","Pattern","Var1","Var2","Var3","Variant","Shift","Age"]+marks
    nodes = {k.lower():skin[k.lower()] for k in names if k not in ("Flow","Under","Strand","Hide","Look","Pattern")}
    nodes["pre"] = skin["pre"]
    nodes["flow"] = {"class":"TextureCoordinate","props":{"CoordinateIndex":1}}
    nodes["under"] = {"class":"TextureCoordinate","props":{"CoordinateIndex":2}}
    nodes["strand"] = dict(texture="Strand",default=strands["path"])
    nodes["hide"] = dict(texture="Color",default="/Engine/EngineResources/WhiteSquareTexture.WhiteSquareTexture")
    nodes["look"] = dict(vector="Down",default=LOOK)
    nodes["pattern"] = dict(scalar="Pattern",default=1.5)
    inc = ["/DinoHunter/DinoDown.ush"]
    nodes["alpha"] = {"custom":"return DD_Mask(UV, Flow, Ref, Strand, StrandSampler, WetLine, RainWet);","include":inc,"out":"float",
                      "in":{"UV":"uv","Flow":"flow","Ref":"ref","Strand":"strand","WetLine":"wetline","RainWet":"rainwet"}}
    outs = dict(Trans="float3",Rough="float",Spec="float",Ao="float",Nrm="float3")
    rgba = lambda s: s in marks[6:] or s in ("Var1","Var2","Var3","Look","Base")
    nodes["coat"] = {"custom":"return DD_Down(Parameters, "+", ".join(names+list(outs))+");","include":inc,"out":"float3","outs":outs,
                     "in":{s:s.lower()+(".RGBA" if rgba(s) else "") for s in names}}
    mat = dict(type="material",path=FOLDER+"M_Gallimimus_Down",model="MSM_TwoSidedFoliage",props=dict(TwoSided=True,BlendMode="BLEND_Masked",OpacityMaskClipValue=.40),
               usage=["SkeletalMesh","Nanite"],nodes=nodes,
               pins=dict(BaseColor="coat",SubsurfaceColor="coat.Trans",Roughness="coat.Rough",Specular="coat.Spec",AmbientOcclusion="coat.Ao",Normal="coat.Nrm",OpacityMask="alpha"))
    out,slots = [strands,mat],{}
    for tag in ages:
        for part,slot in (("Body","feathers"),("Head","coverts")):
            path = f"{FOLDER}MI_Gallimimus{tag}_Down{part}"
            out.append(dict(type="instance",path=path,parent=mat["path"],vectors=dict({f"Var{i+1}":c for i,c in enumerate(colors)},Base=[TINT[k]*(.90 if part=="Head" else 1.) for k in range(3)]+[0.],Down=LOOK),
                            textures={"Strand":strands["path"],"Color":f"{FOLDER}T_Gallimimus{tag}_{part}_D"}))
            slots.setdefault(tag,{})[slot] = path
    return out,slots
