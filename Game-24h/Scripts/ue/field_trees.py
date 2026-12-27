"""Fused tree meshes from Scripts/trees/field_model.py. The far stand uses the original FarFir meshes."""
from pathlib import Path
import unreal, importlib, trees_lib as tl, json
importlib.reload(tl)
EL=unreal.EditorAssetLibrary
def main():
    for n in ARGS["trees"]:
        src="Work/trees/field/"+n+".dmesh"
        stem=n.removesuffix('_Bare')
        meta=json.loads((Path(ROOT)/'Source_Assets/trees'/stem/'tree.json').read_text())['meta']
        target="/Game/Trees/SM_"+n
        mats={k:tl.instance(k,meta["height"]*100,meta["reach"]*100,stem) for k in meta["slots"]}
        options=dict(materials=mats,nanite=True,nanite_shape=ARGS.get("shape","voxel"),collision="none",df_scale=.52,
            fallback_error=2.75, bounds_extend=35, lumen_cards=4)
        result=unreal.DinoEditorLibrary.import_static_mesh(src,target,json.dumps(options))
        if not result: raise RuntimeError(target)
        yield "shaders"
        m=EL.load_asset(target)
        if not m: raise RuntimeError(target)
        wrong=[str(s.get_editor_property("material_slot_name")) for s in m.get_editor_property("static_materials") if not s.get_editor_property("material_interface") or s.get_editor_property("material_interface").get_name().startswith("WorldGrid")]
        print(n,unreal.DinoFoliageLibrary.describe_mesh(target).strip()[-320:])
        if wrong: raise RuntimeError("Missing mats "+str(wrong))
