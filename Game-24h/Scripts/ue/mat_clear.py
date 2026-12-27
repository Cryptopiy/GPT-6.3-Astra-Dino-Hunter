"""Rebuild existing materials without leaving orphaned output nodes in UE 5.8."""
import unreal
def clear_graph(m):
    lib = unreal.MaterialEditingLibrary
    # In 5.8 a single call deletes only alternating elements of an existing graph.
    while lib.get_num_material_expressions(m):
        before = lib.get_num_material_expressions(m)
        lib.delete_all_material_expressions(m)
        if lib.get_num_material_expressions(m) >= before:
            raise RuntimeError("Could not clear the material graph "+m.get_path_name())
