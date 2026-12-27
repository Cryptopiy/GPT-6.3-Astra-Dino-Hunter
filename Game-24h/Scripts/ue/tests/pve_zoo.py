import unreal, time, os
def main():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ok = les.load_level("/ProceduralVegetationEditor/SampleAssets/Maps/Asset_Zoo")
    print("loaded", ok)
    yield 2
    yield "shaders"
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        o, e = a.get_actor_bounds(False)
        comps = [c.get_class().get_name() + ":" + (str(c.get_editor_property("skeletal_mesh_asset").get_name()) if hasattr(c, "get_skeletal_mesh_asset") and c.get_skeletal_mesh_asset() else (c.static_mesh.get_name() if hasattr(c, "static_mesh") and c.static_mesh else "")) for c in a.get_components_by_class(unreal.PrimitiveComponent)][:4]
        print(a.get_class().get_name(), a.get_actor_label(), [round(v) for v in a.get_actor_location().to_tuple()], [round(v) for v in e.to_tuple()], comps)
