"""Audit material bindings and force both morph and ordinary skinned draw support on the gloves."""
import unreal as u
def main():
    el=u.EditorAssetLibrary
    ml=u.MaterialEditingLibrary
    for name in ("Rifle/SK_Rifle","Rifle/SK_Arms","Dinos/Triceratops/SK_Triceratops"):
        a=el.load_asset("/Game/"+name)
        print(name)
        if not a:
            continue
        for slot in a.get_editor_property("materials"):
            m=slot.get_editor_property("material_interface")
            if not m:
                print("MISSING",slot.get_editor_property("material_slot_name"))
                continue
            p=m
            while isinstance(p,u.MaterialInstance):
                p=p.get_editor_property("parent")
            uses=[k for k in ("SKELETAL_MESH","MORPH_TARGETS","CLOTHING","NANITE","MESH_DEFORMER") if ml.has_material_usage(p,getattr(u.MaterialUsage,"MATUSAGE_"+k))]
            print("  ",slot.get_editor_property("material_slot_name"),m.get_name(),p.get_name(),uses)
            if name=="Rifle/SK_Arms" and ARGS.get("fix"):
                changed=False
                for flag in ("SKELETAL_MESH","MORPH_TARGETS"):
                    if flag not in uses:
                        print("set usage",p.get_path_name(),flag)
                        ml.set_base_material_usage(p,getattr(u.MaterialUsage,"MATUSAGE_"+flag),True)
                        changed=True
                if changed:
                    ml.recompile_material(p)
                    el.save_loaded_asset(p,False)
        yield
    for s in ("Wood","Metal","Sleeve","Glove"):
        for suffix in ("C","N","ORM"):
            t=el.load_asset("/Game/Rifle/Textures/T_"+s+"_"+suffix)
            print(t.get_name(),t.blueprint_get_size_x(),t.blueprint_get_size_y(),
                  *[t.get_editor_property(k) for k in ("virtual_texture_streaming","never_stream","lod_bias","compression_settings")])
    yield "shaders"
