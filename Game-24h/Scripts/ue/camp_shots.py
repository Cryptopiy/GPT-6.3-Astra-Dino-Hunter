"""Look-dev pictures of the camp in the nature test map. ARGS: shots [[name, hour, weather, season 0..4, from [x,y,z] m, at [x,y,z] m, fov]], size, out
python Tools/ued.py --sb ui run Scripts/ue/camp_shots.py --args '{"shots":[["a",7,"Clear",1.45,[-5.3,0.5,1.5],[6,0.1,1.4],58]]}'"""
import unreal, shot, math
MAP = ARGS.get("map", "/Game/Nature/L_NatureTest"); OUT = ROOT + "/Work/camp/" + ARGS.get("out", "s"); W = unreal.DinoWeather
WE = {"Clear": W.CLEAR, "Fog": W.FOG, "Rain": W.RAIN, "Storm": W.STORM, "Snow": W.SNOW}; YAW = 200.0
DEF = [["morning", 6.6, "Clear", 1.45, [-5.3, .55, 1.42], [6, .15, 1.45], 58], ["table", 8.5, "Clear", 1.45, [-.9, 1.9, 1.45], [.75, 3.05, .76], 45], ["tent", 9, "Clear", 1.45, [3.2, -.6, 1.6], [-.6, -3.5, .7], 45], ["fire", 19.5, "Clear", 1.45, [-1.5, -.9, .85], [0, 0, .12], 45], ["night", 23, "Clear", 1.45, [-5.3, .55, 1.42], [6, .15, 1.45], 58]]

def main():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem); eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    keep = [unreal.load_asset('/Game/Nature/' + n) for n in ('M_NatClouds', 'M_NatSky', 'M_NatMist', 'M_NatRain', 'M_NatSnow')]; yield "shaders"
    if ues.get_editor_world().get_path_name().split(".")[0] != MAP: les.load_level(MAP); yield 1.0
    w = ues.get_editor_world(); d = next((a for a in eas.get_all_level_actors() if isinstance(a, unreal.NatureDirector)), None) or eas.spawn_actor_from_class(unreal.NatureDirector, unreal.Vector(0, 0, 0))
    for a in eas.get_all_level_actors():
        if isinstance(a, unreal.DinoCamp): eas.destroy_actor(a)
    P = unreal.Vector(-12000, -47000, 0); h = unreal.SystemLibrary.line_trace_single(w, P + unreal.Vector(0, 0, 9000), P - unreal.Vector(0, 0, 9000), unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, [], unreal.DrawDebugTrace.NONE, True)
    z = h.to_tuple()[4].z if h else ARGS.get("z", 200.0); print("ground", z); c = eas.spawn_actor_from_class(unreal.DinoCamp, unreal.Vector(P.x, P.y, z), unreal.Rotator(roll=0, pitch=0, yaw=YAW)); yield "shaders"; yield 1.0
    print("parts", len(c.get_components_by_class(unreal.StaticMeshComponent))); t = c.get_actor_transform(); first = True
    for n, hour, we, s, a, b, fov in ARGS.get("shots", DEF):
        d.preview(hour, WE[we], s); q = [unreal.MathLibrary.transform_location(t, unreal.Vector(*[v * 100 for v in p])) for p in (a, b)]
        yield from shot.take(f"{OUT}/{n}.png", (q[0].x, q[0].y, q[0].z), look_at=(q[1].x, q[1].y, q[1].z), fov=fov, size=tuple(ARGS.get("size", (1600, 900))), warm=ARGS.get("warm", 5) + (5 if first else 0), compile_first=first); first = False
    eas.destroy_actor(c)
