"""Rebuild just the parent. Do not disturb imported mesh and atlas overrides."""
import unreal, plants_lib as pl
def main():
    source=pl.mpc()
    if not source or not source.get_path_name().startswith("/Game/Core/MPC_Nature."):
        raise RuntimeError("The live weather parameters are not loaded")
    print("Source",source.get_path_name())
    mat=pl.master()
    yield "shaders"
    errors=unreal.DinoEditorLibrary.get_material_errors(mat)
    if errors: raise RuntimeError(list(errors)[:8])
    print("Saved",mat.get_path_name())

