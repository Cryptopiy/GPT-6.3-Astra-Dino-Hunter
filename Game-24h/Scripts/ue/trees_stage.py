"""Look-dev pictures of trees. args: {"light": over|morning|against|side|dusk|noon, "nature": {...}, "trees": [["SM_FirEdgeA", x, y, yaw, scale], ...] (metres) or "stand": file.json,
 "shots": [{"out": "Work/trees/x.png", "cam": [x,y,z], "look": [x,y,z], "fov": 40, "size": [w,h]}], "ground": "forest|meadow", "keep": false}"""
import json, math, random
import importlib, unreal, shot, trees_lib as tl; importlib.reload(tl)
EAL = unreal.EditorAssetLibrary; LV = "/Game/Trees/Dev/L_Stage"; eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem); les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
CV = ["r.Shadow.Virtual.ResolutionLodBiasDirectional 0", "r.Lumen.TraceMeshSDFs 1", "r.ScreenPercentage 100"]
L = {"over": dict(lux=5000, pitch=-55, yaw=200, sky=2.6, ang=20, fog=.012, col=(1, .97, .92), ev=10.2), "gray": dict(lux=9000, pitch=-45, yaw=20, sky=2.6, ang=12, fog=.004, col=(1, .98, .95), ev=10.8),
     "morning": dict(lux=38000, pitch=-16, yaw=-70, sky=1.4, ang=.7, fog=.02, col=(1, .84, .62), ev=11.0), "against": dict(lux=38000, pitch=-17, yaw=180, sky=1.4, ang=.7, fog=.02, col=(1, .84, .62), ev=11.0),
     "side": dict(lux=60000, pitch=-32, yaw=60, sky=1.2, ang=.55, fog=.006, col=(1, .95, .88), ev=12.4), "noon": dict(lux=95000, pitch=-55, yaw=40, sky=1.1, ang=.55, fog=.004, col=(1, .97, .92), ev=13.0),
     "dusk": dict(lux=900, pitch=-12, yaw=150, sky=2.4, ang=20, fog=.02, col=(1, .7, .6), ev=7.6), "winter": dict(lux=1600, pitch=-8, yaw=60, sky=2.6, ang=8, fog=.012, col=(1, .72, .62), ev=8.6)}


def spawn(cls, loc=(0, 0, 0), rot=(0, 0, 0)): return eas.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(roll=rot[2], pitch=rot[0], yaw=rot[1]))


def light(kind):
    K = dict(L[kind]); K.update(ARGS.get("lightset", {})); c = spawn(unreal.DirectionalLight, (0, 0, 500), (K["pitch"], K["yaw"], 0)).light_component; c.set_mobility(unreal.ComponentMobility.MOVABLE); c.set_intensity(K["lux"]); c.set_light_color(unreal.LinearColor(*K["col"], 1)); c.set_editor_property("light_source_angle", K["ang"]); c.set_editor_property("atmosphere_sun_light", True); c.set_editor_property("volumetric_scattering_intensity", 1.5)
    spawn(unreal.SkyAtmosphere); k = spawn(unreal.SkyLight).light_component; k.set_mobility(unreal.ComponentMobility.MOVABLE); k.set_editor_property("real_time_capture", True); k.set_intensity(K["sky"])
    if K["fog"]:
        f = spawn(unreal.ExponentialHeightFog).component; f.set_editor_property("fog_density", K["fog"]); f.set_editor_property("enable_volumetric_fog", True); f.set_editor_property("volumetric_fog_scattering_distribution", .6)
    p = spawn(unreal.PostProcessVolume); p.set_editor_property("unbound", True); q = p.get_editor_property("settings")
    for n, v in (("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM), ("auto_exposure_min_brightness", K["ev"]), ("auto_exposure_max_brightness", K["ev"]), ("auto_exposure_bias", ARGS.get("ev", 0.)), ("motion_blur_amount", 0.), ("vignette_intensity", .2)): q.set_editor_property("override_" + n, True); q.set_editor_property(n, v)
    p.set_editor_property("settings", q)


def ground():
    p = "/Game/Trees/Dev/M_Ground"; m = EAL.load_asset(p) if EAL.does_asset_exist(p) else None
    if not m:
        m = tl.TOOLS.create_asset("M_Ground", "/Game/Trees/Dev", unreal.Material, unreal.MaterialFactoryNew()); b = tl.B(m); w = b.e("WorldPosition"); t = b.e("TruncateLWC"); b.link(w, t, ""); n = b.e("VertexNormalWS")
        c = b.custom("float a = DnFbm2(P.xy / 260, 4), d = DnFbm2(P.xy / 14, 4); float3 c = lerp(A.rgb, B.rgb, smoothstep(.35, .65, a)) * (.55 + .9 * d); float s = DnSnowMask(P, float3(0, 0, 1), Snow, d); return lerp(c, .82, s);", {"P": t, "A": b.e("VectorParameter", parameter_name="A", default_value=unreal.LinearColor(.040, .055, .016, 1)), "B": b.e("VectorParameter", parameter_name="B", default_value=unreal.LinearColor(.050, .034, .020, 1)), "Snow": b.e("CollectionParameter", collection=tl.mpc(), parameter_name="SnowCover")}, "CMOT_FLOAT3")
        b.out(c, "", tl.MP.MP_BASE_COLOR); b.out(b.e("Constant", r=.92), "", tl.MP.MP_ROUGHNESS); tl.MEL.recompile_material(m); EAL.save_loaded_asset(m)
    a = spawn(unreal.StaticMeshActor); a.static_mesh_component.set_static_mesh(EAL.load_asset("/Engine/BasicShapes/Plane")); a.set_actor_scale3d(unreal.Vector(4000, 4000, 1)); a.static_mesh_component.set_material(0, m)


def main():
    les.load_level(LV) if EAL.does_asset_exist(LV) else les.new_level(LV); [eas.destroy_actor(a) for a in eas.get_all_level_actors()]
    for c in CV: unreal.SystemLibrary.execute_console_command(None, c)
    light(ARGS.get("light", "gray")); ground(); tl.nature(**dict(dict(WindSpeed=1.5, WindPhase=10.), **ARGS.get("nature", {}))); T = ARGS.get("trees") or json.load(open(tl.ROOT + "/" + ARGS["stand"])); by = {}
    for t in T: by.setdefault(t[0], []).append(t)
    for n, l in by.items():
        if n.startswith("loose:"):
            from collections import defaultdict
            t, ps, inst, mats = tl.loose(n[6:]); g = defaultdict(list)
            for i in inst: g[i[0]].append(i)
            for q in l:
                base = unreal.Transform(unreal.Vector(q[1] * 100, q[2] * 100, 0), unreal.Rotator(0, 0, q[3]), unreal.Vector(q[4], q[4], q[4])); a = spawn(unreal.StaticMeshActor, (q[1] * 100, q[2] * 100, 0), (0, q[3], 0)); a.set_actor_scale3d(unreal.Vector(q[4], q[4], q[4])); a.static_mesh_component.set_static_mesh(EAL.load_asset(t)); sub = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
                for k, v in g.items():
                    h = sub.k2_gather_subobject_data_for_instance(a)[0]; r, _ = sub.add_new_subobject(unreal.AddNewSubobjectParams(parent_handle=h, new_class=unreal.InstancedStaticMeshComponent)); c = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(r)); m = EAL.load_asset(ps[k]); c.set_static_mesh(m)
                    for mi, sm in enumerate(m.get_editor_property("static_materials")): c.set_material(mi, EAL.load_asset(mats[str(sm.get_editor_property("material_slot_name"))]))
                    c.add_instances([unreal.Transform(unreal.Vector(i[1] * 100, -i[2] * 100, i[3] * 100), unreal.Quat(-i[5], i[6], -i[7], i[4]).rotator(), unreal.Vector(i[8], i[8], i[8])) for i in v], False, False)
            continue
        m = EAL.load_asset("/Game/Trees/" + n)
        if not m: print("no mesh", n); continue
        a = spawn(unreal.Actor); c = a.add_component_by_class(unreal.InstancedStaticMeshComponent, False, unreal.Transform(), False) if hasattr(a, "add_component_by_class") else None
        if c:
            c.set_static_mesh(m); c.set_editor_property("shadow_cache_invalidation_behavior", unreal.ShadowCacheInvalidationBehavior.RIGID)
            c.add_instances([unreal.Transform(unreal.Vector(q[1] * 100, q[2] * 100, (q[5] if len(q) > 5 else 0) * 100), unreal.Rotator(0, 0, q[3]), unreal.Vector(q[4], q[4], q[4])) for q in l], False, True)
        else:
            for q in l: a = spawn(unreal.StaticMeshActor, (q[1] * 100, q[2] * 100, 0), (0, q[3], 0)); a.static_mesh_component.set_static_mesh(m); a.set_actor_scale3d(unreal.Vector(q[4], q[4], q[4]))
    yield "shaders"
    for s in ARGS["shots"]: yield from shot.take(tl.ROOT + "/" + s["out"], [v * 100 for v in s["cam"]], look_at=[v * 100 for v in s["look"]], fov=s.get("fov", 40), size=tuple(s.get("size", (1600, 900))), warm=s.get("warm", 3.))
