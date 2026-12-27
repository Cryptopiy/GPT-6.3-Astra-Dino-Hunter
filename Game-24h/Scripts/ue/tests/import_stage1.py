"""Proof of Tools/dmesh -> Unreal: handedness, winding, uv, normal map, vertex colours, skin, animation, morph, physics. Pictures in Work/import/."""
import unreal, shot, json, texlib, matlib
L = unreal.DinoEditorLibrary; S = "Source_Assets/coretest/"; A = "/Game/Core/Test/"

def colour(name, rgb):
    m = matlib.Mat(A + name, usage=["nanite", "skeletal", "morph"]); m.out(BaseColor=rgb, Roughness=.55); m.compile(); return m

def main():
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Engine/Maps/Entry")
    for a in eas.get_all_level_actors():
        if a.get_actor_label().startswith("T_"): eas.destroy_actor(a)
    white, red, blue, grey = colour("M_White", (.7, .7, .7)), colour("M_Red", (.7, .03, .02)), colour("M_Blue", (.02, .06, .7)), colour("M_Grey", (.5, .5, .5))
    text = matlib.Mat(A + "M_Text"); text.out(BaseColor=text.tex(None, "C", default=texlib.tex(S + "text_C.png", A + "T_Text_C"))); text.compile()
    dome = matlib.Mat(A + "M_DomeN"); dome.out(BaseColor=(.5, .5, .5), Roughness=.55, Normal=dome.tex(None, "N", default=texlib.tex(S + "dome_N.png", A + "T_Dome_N"))); dome.compile()
    vcol = matlib.Mat(A + "M_VCol", shading="Unlit")   # green where vertex colour and uv1..3 equal the file, red/yellow where not
    vcol.out(EmissiveColor=vcol.hlsl("""float v[7]={0,.1,.25,.5,.75,.9,1}; float e=9; for(int i=0;i<7;i++) e=min(e,abs(VCOL.r-v[i])+abs(VCOL.g-(1-v[i]))+abs(VCOL.b-v[i]*.5)+abs(VCOL.a-v[i]));
        float eu=length(UV1-float2(.3,.2))+length(UV2-float2(2.5,2))+length(UV3-float2(7,.875)); return e<0.012 && eu<0.01 ? float3(0,frac(VCOL.r)*.5+.2,0) : float3(1,eu<0.01?0:1,0);"""))
    vcol.compile(); every = [white, red, blue, grey, text, dome, vcol]
    white, red, blue, grey, text, dome, vcol = [m.path for m in every]
    mats = {"White": white, "Red": red, "Blue": blue, "Text": text, "Back": white, "Front": red}
    o = lambda **k: json.dumps(k)
    p1 = L.import_static_mesh(S + "f_test.dmesh", A + "SM_F", o(materials=mats, collision="convex:4")); print(p1)
    p1b = L.import_static_mesh(S + "f_test.dmesh", A + "SM_F_raw", o(materials=mats, nanite=False, collision="box", lods=[{"percent": 50, "screen": .2}]))
    p2 = L.import_static_mesh(S + "dome_geo.dmesh", A + "SM_DomeGeo", o(materials={"M": grey})); p3 = L.import_static_mesh(S + "dome_flat.dmesh", A + "SM_DomeFlat", o(materials={"M": dome}))
    p3b = L.import_static_mesh(S + "dome_flat.dmesh", A + "SM_DomeFlat_raw", o(materials={"*": dome}, nanite=False))
    p4 = L.import_static_mesh(S + "vcol.dmesh", A + "SM_VCol", o(materials={"M": vcol})); p5 = L.import_static_mesh(S + "vcol.dmesh", A + "SM_VCol_raw", o(materials={"M": vcol}, nanite=False))
    k1 = L.import_skeletal_mesh(S + "post.dmesh", A + "SK_Post", o(materials=mats)); k2 = L.import_skeletal_mesh(S + "post.dmesh", A + "SK_Post_nanite", o(materials=mats, nanite=True, max_edge_factor=.02, skeleton=A + "SK_Post_Skeleton"))
    an = L.import_animations(S + "post.dmesh", A + "SK_Post_Skeleton", A[:-1]); print(k1, k2, list(an))
    print(L.create_physics_asset(A + "SK_Post", S + "post_physics.json"))
    for bad in (lambda: L.import_static_mesh("nope.dmesh", A + "x", "{}"), lambda: L.import_static_mesh(S + "post.dmesh", A + "x", '{"nanit":1}'), lambda: L.import_static_mesh(S + "post.dmesh", A + "SK_Post", '{}')):
        try: bad(); print("NO ERROR RAISED")
        except Exception as e: print("error raised:", str(e)[:140])
    yield "shaders"
    matlib.check(*every)
    # a broken node must be reported with the compiler's words
    bad = matlib.Mat(A + "M_Broken"); bad.out(BaseColor=bad.hlsl("return notThere(1) * float3(1,1,1);"))
    try: yield from bad.done(save=False); print("BROKEN MATERIAL WAS NOT REPORTED")
    except RuntimeError as e: print("broken material reported:", str(e)[:300])
    unreal.EditorAssetLibrary.delete_asset(A + "M_Broken")
    def put(path, loc, label, yaw=0):
        a = eas.spawn_actor_from_object(unreal.load_asset(path), unreal.Vector(*loc), unreal.Rotator(yaw=yaw)); a.set_actor_label("T_" + label); return a
    fl = put("/Engine/BasicShapes/Plane", (0, 0, 0), "floor"); fl.set_actor_scale3d(unreal.Vector(60, 60, 1)); fl.static_mesh_component.set_material(0, unreal.load_asset(grey))
    put(p1, (0, 0, 0), "f"); put(p1b, (0, 350, 0), "fraw")
    put(p2, (0, 1000, 0), "d1"); put(p3, (0, 1220, 0), "d2"); put(p3b, (0, 1440, 0), "d3")
    put(p4, (0, 1000, 260), "v1"); put(p5, (0, 1260, 260), "v2")
    seq = unreal.load_asset(an[0])
    for i, (k, t, mo) in enumerate(((k1, 0, 0), (k1, .5, 0), (k1, 1, 0), (k1, 0, 1), (k2, 1, 0), (k2, 0, 1))):
        a = put(k, (0, 2000 + i * 160, 0), "k%d" % i); c = a.skeletal_mesh_component
        c.set_update_animation_in_editor(True); c.override_animation_data(seq, False, False, t, 1.0); c.set_morph_target("belly", float(mo), False)
        print(t, "socket high", c.get_socket_location("high").to_tuple(), "bounds", [round(x, 1) for x in a.get_actor_bounds(False)[1].to_tuple()])
    sun = eas.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 500), unreal.Rotator(roll=0, pitch=-40, yaw=50)); sun.set_actor_label("T_sun"); sun.light_component.set_intensity(6)  # shines to +X +Y and down: light comes from screen left, above
    sky = eas.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 500)); sky.set_actor_label("T_sky"); sky.light_component.set_editor_property("source_type", unreal.SkyLightSourceType.SLS_SPECIFIED_CUBEMAP); sky.light_component.set_editor_property("cubemap", unreal.load_asset("/Engine/EngineResources/GrayLightTextureCube")); sky.light_component.set_intensity(.6)
    pp = eas.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector()); pp.set_actor_label("T_pp"); pp.unbound = True
    s = pp.settings; s.override_auto_exposure_method = True; s.auto_exposure_method = unreal.AutoExposureMethod.AEM_MANUAL; s.override_auto_exposure_apply_physical_camera_exposure = True; s.auto_exposure_apply_physical_camera_exposure = False; s.override_auto_exposure_bias = True; s.auto_exposure_bias = 0; pp.settings = s
    yield 2
    # import again over assets that are in use: the actors must keep pointing at the same, now updated object
    f1 = [a for a in eas.get_all_level_actors() if a.get_actor_label() == "T_f"][0]; before = f1.static_mesh_component.static_mesh
    L.import_static_mesh(S + "f_test.dmesh", A + "SM_F", o(collision="box")); now = f1.static_mesh_component.static_mesh
    print("re-import keeps references:", now == before, "slots kept:", [str(m.material_interface.get_name()) for m in now.static_materials])
    yield "shaders"; yield 1
    yield from shot.take(ROOT + "/Work/import/s1_f.png", (-900, 200, 220), look_at=(0, 200, 150), fov=60)
    yield from shot.take(ROOT + "/Work/import/s1_f_front.png", (800, -500, 500), look_at=(0, 100, 130), fov=60)
    yield from shot.take(ROOT + "/Work/import/s1_dome.png", (-900, 1220, 160), look_at=(0, 1220, 160), fov=50)
    yield from shot.take(ROOT + "/Work/import/s1_post.png", (-1100, 2400, 160), look_at=(0, 2400, 110), fov=55)
    yield from shot.take(ROOT + "/Work/import/s1_post_side.png", (-300, 1400, 260), look_at=(50, 2300, 80), fov=50)
