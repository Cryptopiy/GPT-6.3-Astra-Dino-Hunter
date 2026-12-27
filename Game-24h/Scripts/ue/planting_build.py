"""Puts ADinoForest and ADinoGroundCover into /Game/World/L_Reserve (nothing else in the map is touched) and takes the pictures of the named views.
ARGS: save (true = add the two actors and save the map, default false), views [names] ([] = none), out (folder in Work/planting/shots), season, map, stats
The instance components are made at run time (BeginPlay); in the editor the forest is loaded only for the pictures and cleared before anything is saved."""
import unreal, json
import shot
MAP = ARGS.get("map", "/Game/World/L_Reserve")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem); les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)


def one(cls, label):
    a = [x for x in eas.get_all_level_actors() if isinstance(x, cls)]
    for x in a[1:]: eas.destroy_actor(x)
    if a: return a[0], False
    x = eas.spawn_actor_from_class(cls, unreal.Vector(0, 0, 0)); x.set_actor_label(label); return x, True


def main():
    if not unreal.EditorAssetLibrary.does_asset_exist(MAP): raise RuntimeError(f"{MAP} does not exist yet (terrain team)")
    les.load_level(MAP); yield 1.0
    F, n1 = one(unreal.DinoForest, "Forest"); C, n2 = one(unreal.DinoGroundCover, "GroundCover")
    F.set_editor_property("files", ["Data/forest.dfor", "Data/forest_far.dfor"])
    if ARGS.get("save"): F.clear(); les.save_current_level(); print("saved", MAP, "new actors:", n1, n2)
    V = json.load(open(ROOT + "/Content/Data/views.json")); names = ARGS.get("views", list(V))
    if not names: return
    for f in ("forest.dfor", "forest_far.dfor"): F.load_list("Data/" + f)
    print(F.describe()); C.set_editor_property("season_override", float(ARGS.get("season", -1)))
    for n in names:
        v = V[n]; loc = unreal.Vector(v["x"] * 100, v["y"] * 100, v["z"] * 100); C.set_editor_property("camera_override", loc); C.flush_at(loc); yield .5
        yield from shot.take(f"{ROOT}/Work/planting/shots/{ARGS.get('out', 'reserve')}/{n}.png", (loc.x, loc.y, loc.z), rot=(v["pitch"], v["yaw"]), fov=v["hfov"], size=(1672, 941), warm=ARGS.get("warm", 4))
        if ARGS.get("stats"): print(n, C.get_stats())
    F.clear(); C.set_editor_property("camera_override", unreal.Vector(0, 0, 0)); C.set_editor_property("season_override", -1.0)
