"""Pictures of weather and hours. ARGS: map, jobs [[name, hour, weather, season, (mix weather, alpha), view]], out (folder under Work/nature), size, warm, cmds [console commands]
python Tools/ued.py --sb nat run Scripts/ue/nature_shots.py --args '{"jobs":[["a",8,"Clear",1.45]],"out":"s1"}'"""
import unreal, json, os, shot
MAP = ARGS.get("map", "/Game/Nature/L_NatureTest"); OUT = ROOT + "/Work/nature/" + ARGS.get("out", "s"); SIZE = tuple(ARGS.get("size", (1280, 720)))
W = unreal.DinoWeather if hasattr(unreal, "DinoWeather") else unreal.EDinoWeather
WE = {"Clear": W.CLEAR, "Fog": W.FOG, "Rain": W.RAIN, "Storm": W.STORM, "Snow": W.SNOW}


def main():
    J = json.load(open(ROOT + "/Source_Assets/nature/test_scatter.json"))
    def cm(p, h): return (p[0] * 100, p[1] * 100, p[2] * 100 + h)
    # name: position, yaw, pitch, fov
    VIEWS = {"lake": (cm(J["cam"], 170), 197, 3, 75), "lakesun": (cm(J["cam"], 170), 125, 6, 75), "west": (cm(J["cam"], 170), 243, 7, 75), "river": (cm(J["river"], 900), 228, 1, 70), "forest": (cm((J["cam"][0] + 25, J["cam"][1] + 20, J["cam"][2] + 1.5), 170), 110, 4, 80), "up": (cm(J["cam"], 170), 197, 28, 90), "moon": (cm(J["cam"], 170), 190, 26, 80), "down": (cm(J["cam"], 170), 197, -24, 75)}
    VIEWS.update({k: (tuple(v[0]), v[1], v[2], v[3]) for k, v in ARGS.get("views", {}).items()})
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem); eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    w = ues.get_editor_world()
    keep = [unreal.load_asset('/Game/Nature/' + n) for n in ('M_NatClouds', 'M_NatSky', 'M_NatMist', 'M_NatRain', 'M_NatSnow', 'M_NatSplash', 'M_NatMotes', 'M_NatLeaf')]; yield 'shaders'  # never show a cloud material without its shaders
    if w.get_path_name().split(".")[0] != MAP: les.load_level(MAP); yield 1.0; w = ues.get_editor_world()
    ds = [a for a in eas.get_all_level_actors() if isinstance(a, unreal.NatureDirector)]
    d = ds[0] if ds else eas.spawn_actor_from_class(unreal.NatureDirector, unreal.Vector(0, 0, 0))
    for c in ARGS.get("cmds", []): unreal.SystemLibrary.execute_console_command(w, c)
    first = True
    for j in ARGS["jobs"]:
        name, h, we, s = j[:4]; mix = j[4] if len(j) > 4 else None; v = VIEWS[j[5] if len(j) > 5 else ARGS.get("view", "lake")]
        d.preview(h, WE[we], s)
        n = unreal.NatureSubsystem.get(d)
        if mix: n.set_weather_mix(WE[we], WE[mix[0]], mix[1])
        if len(j) > 6:
            for c in j[6]: unreal.SystemLibrary.execute_console_command(w, c)
        yield from shot.take(f"{OUT}/{name}.png", v[0], rot=(v[2], v[1]), fov=v[3], size=SIZE, warm=ARGS.get("warm", 4.0) + (4 if first else 0), compile_first=first); first = False
        print(f"   {name}: sun {n.get_sun_elevation():.1f} EV {d.get_target_ev():.1f} T {n.get_temperature():.0f}")
