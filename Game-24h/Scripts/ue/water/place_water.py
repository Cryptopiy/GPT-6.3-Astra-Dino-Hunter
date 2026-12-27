"""Import reserve water tiles and save one DinoWater on the requested level."""
import json, unreal
from pathlib import Path
EL = unreal.EditorAssetLibrary
MAP = ARGS.get("map", "/Game/World/L_Reserve")
M = "/Game/Water/M_Water"

def main():
    directory = Path(ROOT) / "Source_Assets/water"
    tiles = []
    meshes = sorted(directory.glob("water_*.dmesh"))
    if not meshes or not (Path(ROOT)/"Content/Data/water.bin").exists():
        raise FileNotFoundError("Run Scripts/water/build_water.py first")
    if not EL.does_asset_exist(MAP): raise FileNotFoundError(MAP)
    material = EL.load_asset(M)
    if not material: raise FileNotFoundError(M)
    for i, f in enumerate(meshes):
        name = f"/Game/Water/Surface/SM_{f.stem}"
        stamp = str(f.stat().st_mtime_ns)
        tile = EL.load_asset(name) if EL.does_asset_exist(name) else None
        if not tile or EL.get_metadata_tag(tile,"WaterSource") != stamp or ARGS.get("reimport"):
            unreal.DinoEditorLibrary.import_static_mesh(f.relative_to(ROOT).as_posix(), name,
                json.dumps({"nanite":False, "collision":"none", "df_scale":0, "lumen_cards":0,
                            "materials":{"Water":M},"full_precision_uv":True,"bounds_extend":35}))
            tile = EL.load_asset(name)
            if not tile: raise RuntimeError(name)
            EL.set_metadata_tag(tile,"WaterSource",stamp)
            EL.save_loaded_asset(tile)
        tiles.append(tile)
        if i%6==0: yield
    yield "shaders"
    les=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    eas=unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if not les.load_level(MAP): raise RuntimeError(MAP)
    yield .4
    existing = [x for x in eas.get_all_level_actors() if isinstance(x,unreal.DinoWater)]
    if len(existing)>1: raise RuntimeError("Multiple water actors")
    w = existing[0] if existing else eas.spawn_actor_from_class(unreal.DinoWater, unreal.Vector(0,0,0))
    w.set_actor_label("Reserve Water")
    w.set_folder_path("World")
    w.set_editor_property("data_file","Data/water.bin")
    w.set_editor_property("meshes",tiles)
    w.set_editor_property("material",material)
    w.rebuild()
    if ARGS.get("forest",True):
        for klass, label in ((unreal.DinoForest, "Forest"),(unreal.DinoGroundCover,"GroundCover")):
            actors=[a for a in eas.get_all_level_actors() if isinstance(a,klass)]
            if len(actors)>1: raise RuntimeError("Duplicates of "+label)
            obj=actors[0] if actors else eas.spawn_actor_from_class(klass,unreal.Vector(0,0,0))
            obj.set_actor_label(label)
            obj.set_folder_path("World")
            if klass == unreal.DinoForest:
                obj.set_editor_property("files",["Data/forest.dfor", "Data/forest_far.dfor"])
                obj.clear()
    yield .5
    if not les.save_current_level(): raise RuntimeError("Save failed")
    print("Saved water in",MAP,len(tiles),"tiles")

