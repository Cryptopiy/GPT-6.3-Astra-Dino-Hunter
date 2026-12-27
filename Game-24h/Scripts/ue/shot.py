"""Editor look-dev pictures: `yield from shot.take("Work/shots/x.png", loc=(x,y,z), look_at=(x,y,z), fov=60)`.
Uses the level viewport high-res screenshot, i.e. the real renderer (Lumen, VSM, TSR)."""
import unreal, os, time, math

def _abs(p):
    r = os.path.abspath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
    return p if os.path.isabs(p) else os.path.join(r, p)

def rot_to(a, b):
    dx, dy, dz = b[0]-a[0], b[1]-a[1], b[2]-a[2]
    return unreal.Rotator(roll=0, pitch=math.degrees(math.atan2(dz, math.hypot(dx, dy))), yaw=math.degrees(math.atan2(dy, dx)))

def take(path, loc, look_at=None, rot=None, fov=60, size=(1600, 900), warm=1.5, compile_first=True):
    path = _abs(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path): os.remove(path)
    r = rot_to(loc, look_at) if look_at is not None else unreal.Rotator(roll=rot[2] if rot and len(rot) > 2 else 0, pitch=rot[0], yaw=rot[1])
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    cam = eas.spawn_actor_from_class(unreal.CameraActor, unreal.Vector(*loc), r)
    c = cam.camera_component
    c.set_editor_property("field_of_view", fov)
    c.set_editor_property("constrain_aspect_ratio", False)
    ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    ues.set_level_viewport_camera_info(unreal.Vector(*loc), r)
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.pilot_level_actor(cam)
    les.editor_set_game_view(True)
    if compile_first:
        yield "shaders"
    yield warm
    t = unreal.AutomationLibrary.take_high_res_screenshot(size[0], size[1], path, camera=cam, mask_enabled=False, capture_hdr=False, delay=0.2, force_game_view=True)
    t0 = time.time()
    while not (os.path.exists(path) and os.path.getsize(path) > 0) and time.time() - t0 < 90:
        yield 0.1
    yield 0.2
    les.eject_pilot_level_actor()
    eas.destroy_actor(cam)
    print("shot", path, "ok" if os.path.exists(path) else "MISSING")
