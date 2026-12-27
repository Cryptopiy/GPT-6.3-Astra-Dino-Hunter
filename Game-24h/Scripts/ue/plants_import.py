"""python Tools/ued.py --sb pla run Scripts/ue/plants_import.py --args '{"material":1,"mesh":"SM_*"}'"""
import plants_lib as pl
def main():
    if ARGS.get("material"):
        m = pl.master(); yield "shaders"
        e = unreal.DinoEditorLibrary.get_material_errors(m); print("material errors:", list(e)[:6])
    pl.instances(ARGS.get("only")); yield "shaders"; yield from pl.meshes(ARGS.get("mesh", "SM_*")); yield "shaders"
