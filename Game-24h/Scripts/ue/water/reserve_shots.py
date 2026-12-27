"""Water of L_Reserve in the editor, many views and variants in one session (~8 s each). The map is never saved.
ARGS: {"jobs": [["name", hour, "Clear", season 1.45, "lake", ["console command", ...]]], "out": "Work/water/ed", "size": [1600,900], "warm": 4, "cmds": [], "recompile": false, "par": {"LakeScatter": [..]}}
views: VIEWS below or "views": {"x": [x m, y m, eye height m, yaw, pitch, fov]}. recompile = reload Shaders/ and rebuild the two materials in memory. """
import unreal, json, shot
W = unreal.DinoWeather if hasattr(unreal, "DinoWeather") else unreal.EDinoWeather
WE = {"Clear": W.CLEAR, "Fog": W.FOG, "Rain": W.RAIN, "Storm": W.STORM, "Snow": W.SNOW}
MAP = "/Game/World/L_Reserve"
VIEWS = {"lake": (-165, -260, 1.7, 199, -2.4, 62), "shore": (-180.2, -265.2, 1.6, 199, -17, 70), "river": (748, 742, 1.7, 230, 0, 89), "riffle": (728, 720, 1.6, 200, -9, 70), "camp": (-113.46, -467.53, 1.7, 200, -6.5, 75), "sunside": (-180.2, -265.2, 1.6, 120, -6, 70)}
def main():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem); eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    w = ues.get_editor_world(); first = False
    if w.get_path_name().split(".")[0] != MAP: les.load_level(MAP); yield 2.0; w = ues.get_editor_world(); first = True
    ex = lambda c: unreal.SystemLibrary.execute_console_command(w, c)
    mats = [unreal.load_asset(f"/Game/Water/{n}") for n in ("M_Water", "M_WaterNear")]
    if ARGS.get("par"):
        for m in mats:
            for k, v in ARGS["par"].items(): unreal.MaterialEditingLibrary.set_material_vector_parameter_default(m, k, unreal.LinearColor(*v)) if hasattr(unreal.MaterialEditingLibrary, "set_material_vector_parameter_default") else print("no parameter call")
    if ARGS.get("recompile"): ex("recompileshaders changed"); yield "shaders"
    ds = [a for a in eas.get_all_level_actors() if isinstance(a, unreal.NatureDirector)]; d = ds[0] if ds else eas.spawn_actor_from_class(unreal.NatureDirector, unreal.Vector(0, 0, 0))   # the game spawns it at the start
    for c in ARGS.get("cmds", []): ex(c)
    V = dict(VIEWS); V.update(ARGS.get("views", {}))
    for j in ARGS["jobs"]:
        name, h, we, s, v = j[:5]; v = V[v]
        d.preview(h, WE[we], s)
        for c in (j[5] if len(j) > 5 else []): ex(c)
        x, y = v[0] * 100, v[1] * 100
        hit = unreal.SystemLibrary.line_trace_single(w, unreal.Vector(x, y, 60000), unreal.Vector(x, y, -5000), unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], unreal.DrawDebugTrace.NONE, True)
        z = max(hit.to_tuple()[4].z if hit else 0.0, ARGS.get("minz", 0.0)) + v[2] * 100
        yield from shot.take(f"{ROOT}/{ARGS.get('out', 'Work/water/ed')}/{name}.png", (x, y, z), rot=(v[4], v[3]), fov=v[5], size=tuple(ARGS.get("size", (1280, 720))), warm=ARGS.get("warm", 4.0) + (6 if first else 0), compile_first=first); first = False
        n = unreal.NatureSubsystem.get(d); print(f"   {name}: z {z:.0f} sun {n.get_sun_elevation():.1f} EV {d.get_target_ev():.1f}")
