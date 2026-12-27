"""Hand mixed patches of undergrowth to prove the plants together. args {"patch":"forest|meadow","light":..,"nature":{..},"out":"Work/plants/p_{}.png","cams":["low","eye"],"frames":0}
Instances through InstancedStaticMesh, soil from /Game/Ground if it is there, otherwise a rough earth material."""
import math, random, os
import unreal, shot, plants_lib as pl
exec(open(ROOT + "/Scripts/ue/plants_stage.py", encoding="utf-8").read().split("def main():")[0])
R = random.Random(ARGS.get("seed", 5))

from plants_ground import noise, hill, trail, W, z_forest, z_meadow
INST = {}
def put(names, x, y, z=0., s=1., yaw=None, tilt=4):
    n = names if isinstance(names, str) else R.choice(names)
    INST.setdefault(n, []).append(unreal.Transform(unreal.Vector(x * 100, y * 100, z * 100), unreal.Rotator(roll=R.gauss(0, tilt), pitch=R.gauss(0, tilt), yaw=R.uniform(0, 360) if yaw is None else yaw), unreal.Vector(s, s, s)))
def flush():
    tot = 0
    for n, T in INST.items():
        m = EAL.load_asset("/Game/Plants/Meshes/" + n)
        if not m: print("no mesh", n); continue
        a = spawn(unreal.Actor); c = a.add_component_by_class(unreal.InstancedStaticMeshComponent, False, unreal.Transform(), False) if hasattr(a, "add_component_by_class") else None
        if c is None:
            sub = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem); h = sub.k2_gather_subobject_data_for_instance(a)[0]
            p = unreal.AddNewSubobjectParams(parent_handle=h, new_class=unreal.InstancedStaticMeshComponent, blueprint_context=None); nh, err = sub.add_new_subobject(p); c = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(sub.k2_find_subobject_data_from_handle(nh))
        c.set_static_mesh(m); c.set_editor_property("shadow_cache_invalidation_behavior", unreal.ShadowCacheInvalidationBehavior.RIGID); c.add_instances(T, False, True); tot += len(T)
    print("instances", tot, "types", len(INST))

def soil(name):
    import json
    unreal.DinoEditorLibrary.import_static_mesh(ROOT + f"/Work/plants/soil_{name}.dmesh", f"/Game/Plants/Dev/SM_Soil_{name}", json.dumps({"nanite": False, "collision": "none"})); act = spawn(unreal.StaticMeshActor, (0, 0, 0)); act.static_mesh_component.set_static_mesh(EAL.load_asset(f"/Game/Plants/Dev/SM_Soil_{name}"))
    g = ARGS.get("ground_mat", "")
    if g and EAL.does_asset_exist(g): act.static_mesh_component.set_material(0, EAL.load_asset(g)); return
    t = ROOT + "/References/textures/" + ARGS.get("soil", "forest_floor") + ".png"; m = "/Game/Plants/Dev/M_Soil"
    if os.path.exists(t):
        k = unreal.AssetImportTask(); k.filename = t; k.destination_path = "/Game/Plants/Dev"; k.destination_name = "T_Soil"; k.automated = True; k.replace_existing = True; k.save = True; pl.TOOLS.import_asset_tasks([k])
        mm = EAL.load_asset(m) if EAL.does_asset_exist(m) else pl.TOOLS.create_asset("M_Soil", "/Game/Plants/Dev", unreal.Material, unreal.MaterialFactoryNew()); pl.MEL.delete_all_material_expressions(mm); b = pl.B(mm); x = b.e("TextureSample", texture=EAL.load_asset("/Game/Plants/Dev/T_Soil")); s = b.custom("return C * .8;", [("C", (x, "RGB"))], "CMOT_FLOAT3"); pl.MEL.connect_material_property(s, "", unreal.MaterialProperty.MP_BASE_COLOR); r = b.e("Constant", r=.8); pl.MEL.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS); pl.MEL.recompile_material(mm)
        act.static_mesh_component.set_material(0, mm)
    else: act.static_mesh_component.set_material(0, EAL.load_asset("/Game/Plants/Dev/M_Ground"))

def forest():
    """a trail winding away between ferns, sorrel, moss, blueberry; camera looks along +X"""
    z = z_forest; soil("forest"); d = lambda x, y: abs(y - trail(x)) - W
    def scatter(n, fn):
        for _ in range(n): x, y = R.uniform(-6, 8), R.uniform(-6, 6); fn(x, y, d(x, y))
    occ = []
    def free(x, y, r):
        if any((x - a) ** 2 + (y - b) ** 2 < (r + c) ** 2 for a, b, c in occ): return False
        occ.append((x, y, r)); return True
    for x, y, s in ((-1.6, -1.35, 1.0), (-.2, -1.9, 1.05), (1.6, -1.6, .9), (.6, 1.75, .95), (2.9, 1.5, 1.05), (4.4, -1.3, 1)): occ.append((x, y, .42)); put(["SM_SwordFern_Large_A", "SM_SwordFern_Large_B", "SM_SwordFern_Large_C"], x, y, z(x, y) - .02, s)
    scatter(260, lambda x, y, e: e > .25 and free(x, y, .40) and (put(["SM_SwordFern_Large_A", "SM_SwordFern_Large_B", "SM_SwordFern_Large_C", "SM_SwordFern_Med_A", "SM_SwordFern_Med_B"], x, y, z(x, y) - .02, R.uniform(.75, 1.1)) if noise(x, y, 2.2, 7) > .42 else put(["SM_Blueberry_A", "SM_Blueberry_B", "SM_LadyFern_A", "SM_LadyFern_B", "SM_Salal_B", "SM_Salal_C"], x, y, z(x, y) - .02, R.uniform(.8, 1.2))))
    scatter(1500, lambda x, y, e: e > .0 and noise(x, y, .8, 11) > .50 and put(["SM_Sorrel_A", "SM_Sorrel_B", "SM_Sorrel_C"], x, y, z(x, y) - .012, R.uniform(.8, 1.25)))
    scatter(900, lambda x, y, e: e > .05 and noise(x, y, 1.1, 13) > .46 and put(["SM_MossCarpet_A", "SM_MossCarpet_B", "SM_MossCarpet_C", "SM_MossCushion_A", "SM_MossCushion_B"], x, y, z(x, y) - .012, R.uniform(.8, 1.4), tilt=5))
    scatter(1100, lambda x, y, e: -.12 < e and (noise(x, y, .9, 17) > .60 or -.1 < e < .25 and R.random() < .55) and put(["SM_GrassForest_A", "SM_GrassForest_B", "SM_GrassForest_C"], x, y, z(x, y) - .012, R.uniform(.6, 1.15)))
    scatter(60, lambda x, y, e: e > .05 and noise(x, y, 1.4, 19) > .5 and put(["SM_WhiteFlowers_A", "SM_WhiteFlowers_B", "SM_Fiddleheads_A", "SM_Fiddleheads_B", "SM_Horsetail_A", "SM_SwordFern_Small_A"], x, y, z(x, y) - .01, R.uniform(.8, 1.15)))
    scatter(420, lambda x, y, e: put(["SM_Litter_Conifer_A", "SM_Litter_Conifer_B", "SM_Litter_Conifer_B", "SM_Litter_Twigs_A", "SM_Litter_Leaves_B"], x, y, z(x, y) + .001, R.uniform(.8, 1.2), tilt=2))
    for x, y in ((-2.2, .75), (-1.6, -.85), (-.4, .95)): put(["SM_Fiddleheads_A"], x, y, z(x, y) - .01, 1.0); put(["SM_Sorrel_A"], x + .22, y - .1, z(x, y) - .01, 1.1)
    for i in range(7): x, y = R.uniform(4, 9), R.choice([-1, 1]) * R.uniform(2.2, 5); put(["SM_VineMaple_A", "SM_VineMaple_B", "SM_Hazel_A"], x, y, 0.05, R.uniform(.85, 1.1))
    return {"low": ((-3.6, trail(-3.6), .85), (0.2, trail(.4) - .1, .0), 62), "eye": ((-4.2, .2, 1.6), (2.2, .1, .35), 72), "macro": ((-2.95, .15, .5), (-1.75, -.95, .16), 50), "left": ((-2.6, .1, .95), (-.6, -1.75, .3), 55)}

def meadow():
    z = z_meadow; soil("meadow")
    def scatter(n, fn, a=-6, b=12, c=8):
        for _ in range(n): x, y = R.uniform(a, b), R.uniform(-c, c); fn(x, y)
    scatter(5200, lambda x, y: noise(x, y, 1.6, 3) > .33 and put(["SM_MeadowBlades_A", "SM_MeadowBlades_B", "SM_MeadowFine_A", "SM_MeadowFine_B", "SM_MeadowFine_C"], x, y, z(x, y) - .01, R.uniform(.75, 1.15)))
    scatter(1500, lambda x, y: noise(x, y, 2.3, 5) > .50 and put(["SM_MeadowPlume_A", "SM_MeadowPlume_B", "SM_MeadowPlume_C"], x, y, z(x, y) - .01, R.uniform(.7, 1.05)))
    scatter(1800, lambda x, y: put(["SM_GrassShort_A", "SM_GrassShort_B", "SM_GrassForest_C"], x, y, z(x, y) - .008, R.uniform(.9, 1.3)))
    scatter(190, lambda x, y: noise(x, y, 2.0, 8) > .55 and put(["SM_Umbel_A", "SM_Umbel_B", "SM_Umbel_C"], x, y, z(x, y) - .01, R.uniform(.8, 1.1)))
    scatter(330, lambda x, y: noise(x, y, 1.5, 9) > .55 and put(["SM_Harebell_A", "SM_Harebell_B", "SM_Daisy_A", "SM_Daisy_B", "SM_Aster_A", "SM_Aster_B"], x, y, z(x, y) - .01, R.uniform(.9, 1.2)))
    scatter(60, lambda x, y: noise(x, y, 2.8, 12) > .58 and put(["SM_Bracken_A", "SM_Bracken_B", "SM_Bracken_C", "SM_Bracken_Group"], x, y, z(x, y) - .01, R.uniform(.8, 1.1)))
    for x, y, n in ((6.5, -4.5, "SM_Willow_A"), (9, 3.5, "SM_Willow_B"), (10, -1, "SM_WildRose_A"), (7.5, 5.5, "SM_WildRose_Hips")): put(n, x, y, z(x, y) - .02, 1.0)
    return {"low": ((-3.6, 0, .85), (0, .2, .45), 62), "eye": ((-4, 0, 1.6), (3, .3, .45), 72), "macro": ((-2.0, 0, .75), (-.9, .3, .5), 45), "sun": ((-3.5, 1.0, 1.0), (1, -.5, .7), 60)}

def main():
    fresh(); light(ARGS.get("light", "over")); nat = dict(WindSpeed=2.5, WindPhase=10.0); nat.update(ARGS.get("nature", {})); pl.set_nature(**nat)
    cams = {"forest": forest, "meadow": meadow}[ARGS["patch"]](); flush(); yield "shaders"; yield 2.0; size = tuple(ARGS.get("size", (1672, 941)))
    for c in ARGS.get("cams", list(cams)):
        l, t, f = cams[c]; m = lambda p: tuple(100 * v for v in p)
        for k in range(max(1, ARGS.get("frames", 0))):
            if ARGS.get("frames"): pl.set_nature(WindPhase=10 + k * ARGS.get("dt", .4))
            yield from shot.take(ROOT + "/" + ARGS["out"].format(c + (f"_{k:02d}" if ARGS.get("frames") else "")), m(l), look_at=m(t), fov=f, size=size, warm=2.5 if k == 0 else .6)
