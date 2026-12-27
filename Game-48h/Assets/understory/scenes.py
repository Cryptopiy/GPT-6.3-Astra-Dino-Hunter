"""Test arrangements of the understory in one level /Game/Dev/understory/T_Under (instanced, with custom data and own light).

    python Tools/ue.py --project _wt/tools/DinoHunter py Assets/understory/scenes.py

Forest at Y = 0, autumn at Y = 600 m, winter at 1200 m, every plant alone in front of grey at 1800 m (600 cm apart, order of LINE).
The light of each picture is set by the shots file through the console command SET.

The ground plane and the light are simple stand-ins; the real terrain, scatter and sky belong to other workers.
"""
import math
import random
import sys

import unreal

U = "/Game/Foliage/Under/"
D = "/Game/Dev/understory/"
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
sub = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)


def spawn(cls, pos=(0, 0, 0), rot=(0, 0, 0)):
    return eas.spawn_actor_from_class(cls, unreal.Vector(*pos), unreal.Rotator(roll=rot[2], pitch=rot[0], yaw=rot[1]))


def add_component(actor, cls):
    root = sub.k2_gather_subobject_data_for_instance(actor)[0]
    before = set(actor.get_components_by_class(cls))
    sub.add_new_subobject(unreal.AddNewSubobjectParams(parent_handle=root, new_class=cls))
    return [c for c in actor.get_components_by_class(cls) if c not in before][0]


class Bed:
    """Collects instances: name -> list of (x, y, z, yaw, scale, pitch, roll, tint, dryness)."""

    def __init__(self, seed, oy, ground=None):
        self.oy = oy
        self.r = random.Random(seed)
        self.i = {}
        self.g = ground or (lambda x, y: 0.0)

    def put(self, name, x, y, yaw=None, s=1.0, tint=None, dry=0.0, z=0.0, tilt=3.0):
        r = self.r
        self.i.setdefault(name, []).append((x, y + self.oy, self.g(x, y) + z, r.uniform(0, 360) if yaw is None else yaw, s, r.gauss(0, tilt), r.gauss(0, tilt), r.gauss(0, .30) if tint is None else tint, dry))

    def scatter(self, names, n, box, keep=lambda x, y: True, s=(.8, 1.2), gap=0.0, dry=(0, 0), yaw=None, tilt=4.0, z=0.0):
        r = self.r
        names = [names] if isinstance(names, str) else names
        done, tries, P = 0, 0, []
        while done < n and tries < n * 40:
            tries += 1
            x, y = r.uniform(box[0], box[2]), r.uniform(box[1], box[3])
            if not keep(x, y) or (gap and any((x - a) ** 2 + (y - b) ** 2 < gap * gap for a, b in P)):
                continue
            P.append((x, y))
            self.put(r.choice(names), x, y, None if yaw is None else r.gauss(*yaw), r.uniform(*s), dry=max(0, r.uniform(*dry)), tilt=tilt, z=z)
            done += 1

    def build(self):
        n = 0
        for name, L in self.i.items():
            mesh = unreal.load_asset(U + name)
            if not mesh:
                unreal.log_warning("no mesh " + name)
                continue
            a = spawn(unreal.StaticMeshActor)
            a.set_actor_label(name)
            c = add_component(a, unreal.InstancedStaticMeshComponent)
            c.set_editor_property("static_mesh", mesh)
            c.set_num_custom_data_floats(2)
            c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            c.set_world_position_offset_disable_distance(4000)
            for x, y, z, yaw, s, p, q, tint, dry in L:
                k = c.add_instance(unreal.Transform(unreal.Vector(x, y, z), unreal.Rotator(roll=q, pitch=p, yaw=yaw), unreal.Vector(s, s, s)), True)
                c.set_custom_data_value(k, 0, tint)
                c.set_custom_data_value(k, 1, dry)
                n += 1
        print("instances", n)


def light(sun_rot, sun, color, sky, fog, fog_color, sky_tint=(1, 1, 1), angle=1.0, bias=0.0, volumetric=False):
    s = spawn(unreal.DirectionalLight, (0, 0, 500), sun_rot)
    c = s.get_component_by_class(unreal.DirectionalLightComponent)
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    c.set_editor_property("intensity", sun)
    c.set_editor_property("light_color", unreal.Color(*[int(255 * v) for v in color]))
    c.set_editor_property("light_source_angle", angle)
    c.set_editor_property("atmosphere_sun_light", False)
    k = spawn(unreal.SkyLight)
    c = k.get_component_by_class(unreal.SkyLightComponent)
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    c.set_editor_property("source_type", unreal.SkyLightSourceType.SLS_SPECIFIED_CUBEMAP)
    c.set_editor_property("cubemap", unreal.load_asset("/Engine/EngineResources/GrayLightTextureCube"))
    c.set_editor_property("intensity", sky)
    c.set_editor_property("light_color", unreal.Color(*[int(255 * v) for v in sky_tint]))
    c.set_editor_property("lower_hemisphere_is_black", False)
    f = spawn(unreal.ExponentialHeightFog, (0, 0, 0))
    c = f.get_component_by_class(unreal.ExponentialHeightFogComponent)
    c.set_editor_property("fog_density", fog)
    c.set_editor_property("fog_height_falloff", 0.02)
    c.set_editor_property("fog_inscattering_luminance", unreal.LinearColor(*fog_color, 1))
    c.set_editor_property("sky_atmosphere_ambient_contribution_color_scale", unreal.LinearColor(0, 0, 0, 1))
    p = spawn(unreal.PostProcessVolume)
    p.set_editor_property("unbound", True)
    st = p.get_editor_property("settings")
    for n, v in (("auto_exposure_method", unreal.AutoExposureMethod.AEM_MANUAL), ("auto_exposure_apply_physical_camera_exposure", False), ("auto_exposure_bias", bias), ("vignette_intensity", 0.2)):
        st.set_editor_property("override_" + n, True)
        st.set_editor_property(n, v)
    p.set_editor_property("settings", st)


def plane(mat, size=60, pos=(0, 0, 0)):
    a = spawn(unreal.StaticMeshActor, pos)
    c = a.static_mesh_component
    c.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Plane"))
    a.set_actor_scale3d(unreal.Vector(size, size, 1))
    m = unreal.load_asset(mat)
    if m:
        c.set_material(0, m)
    return a


def dome(y):
    a = spawn(unreal.StaticMeshActor, (0, y, 0))
    c = a.static_mesh_component
    c.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Sphere"))
    a.set_actor_scale3d(unreal.Vector(130, 130, 130))
    c.set_material(0, unreal.load_asset(D + "M_Dome"))
    for k in ("cast_shadow", "affect_distance_field_lighting", "affect_dynamic_indirect_lighting"):
        c.set_editor_property(k, False)


def box(mat, pos, scale, rot=(0, 0, 0), mesh="Cylinder"):
    a = spawn(unreal.StaticMeshActor, pos, rot)
    a.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/" + mesh))
    a.set_actor_scale3d(unreal.Vector(*scale))
    m = unreal.load_asset(mat)
    if m:
        a.static_mesh_component.set_material(0, m)


# Camera of the pictures: at (0, 0, 95), looks to +X. The trail runs from the camera away and bends to the right as in Style 02.
def trail(x):
    return 12 + 0.00016 * x * x * 1.6


def forest():
    b = Bed(5, 0)
    off = lambda x, y: abs(y - trail(x)) > 62 + 14 * math.sin(x * .021) - .02 * x
    left = lambda x, y: y < trail(x) - 75
    # foreground left: hero ferns, croziers, sorrel, moss
    b.put("SM_SwordFern_A", 235, -150, 40, 1.0, 0)
    b.put("SM_SwordFern_A", 330, -245, 160, 1.1, -.2)
    b.put("SM_SwordFern_B", 190, -215, 250, 1.0, .1)
    b.put("SM_SwordFern_D", 400, -140, 80, .9, 0)
    b.put("SM_SwordFern_B", 540, -150, 80, 1.0, 0)
    b.put("SM_Crozier_A", 150, -92, 30, 1.25, 0)
    b.put("SM_Crozier_B", 163, -80, 200, 1.1, 0)
    for x, y, n in ((120, -66, "A"), (140, -52, "B"), (165, -45, "A"), (195, -62, "A"), (210, -40, "B"), (105, -95, "A"), (260, -62, "A"), (300, -55, "B"), (125, 95, "B"), (330, 110, "A"), (300, 128, "B")):
        b.put("SM_Sorrel_" + n, x, y, s=b.r.uniform(.8, 1.1))
    for x, y, n in ((108, -58, "A"), (95, -78, "A"), (130, -112, "A"), (180, -120, "C"), (300, -100, "A"), (365, -90, "A"), (420, -100, "C"), (170, 105, "A"), (230, 120, "B"), (280, 150, "C"), (430, 160, "A")):
        b.put("SM_Moss_" + n, x, y, s=b.r.uniform(.8, 1.2))
    b.scatter(["SM_Sorrel_A", "SM_Sorrel_B", "SM_Bunchberry_A", "SM_Herb_C", "SM_Sorrel_A"], 330, (90, -480, 1100, 480), off, (.8, 1.2), 24)
    b.scatter(["SM_Moss_A", "SM_Moss_B", "SM_Moss_C"], 90, (90, -480, 1100, 480), off, (.7, 1.3), 40)
    b.scatter(["SM_GrassTuft_A", "SM_GrassTuft_B", "SM_GrassTuft_C"], 330, (170, -420, 1700, 520), lambda x, y: off(x, y) and abs(y - trail(x)) < 330, (.7, 1.2), 14)
    b.scatter(["SM_SwordFern_A", "SM_SwordFern_B", "SM_SwordFern_C", "SM_LadyFern_B", "SM_LadyFern_C"], 130, (450, -900, 2600, 900), lambda x, y: abs(y - trail(x)) > 120, (.8, 1.2), 75)
    b.scatter(["SM_Huckleberry_A", "SM_Huckleberry_B", "SM_Blueberry_A"], 85, (520, -1000, 3000, 1000), lambda x, y: abs(y - trail(x)) > 150, (.8, 1.25), 95)
    for x, y in ((1500, -420), (1750, 420), (2100, -250), (2300, 600), (2600, 80), (1450, 700), (1900, -800), (2900, -400), (2900, 500)):
        b.put("SM_VineMaple_A", x, y, s=b.r.uniform(1.0, 1.4), tint=.3)
    b.put("SM_VineMaple_A", 760, -330, 20, 1.15, .3)
    b.put("SM_VineMaple_A", 1250, -260, 140, 1.2, .4)
    b.put("SM_VineMaple_A", 1100, 420, 250, 1.1, .2)
    b.put("SM_Huckleberry_B", 640, -170, 100, 1.0, .4)
    b.put("SM_Huckleberry_A", 420, 190, 100, 1.0, .3)
    b.put("SM_LadyFern_A", 760, 210, 10, 1.0, 0)
    b.scatter(["SM_Litter_A", "SM_Litter_B"], 300, (60, -330, 1500, 330), s=(.8, 1.2), gap=30)
    b.scatter(["SM_BrownLeaves_A"], 26, (70, -200, 900, 250), s=(.6, .9), gap=50)
    b.scatter(["SM_DeadBranch_C", "SM_DeadBranch_B"], 30, (120, -260, 1100, 300), s=(.7, 1.1), gap=55)
    b.scatter(["SM_Cone_A"], 14, (90, -150, 500, 150), s=(.9, 1.1), gap=30)
    b.build()
    dome(0)
    plane(D + "MI_Ground")
    for x, y, r in ((480, -300, 1.7), (1500, -420, 1.3), (1250, 120 + 240, 1.2), (1900, 620, 1.2), (2100, -150, 1.0), (1700, -800, 1.0), (2400, 300, 1.0), (2600, -500, 1.1), (2300, 900, 1.1), (900, -800, 1.2), (3000, 100, 1.2), (3100, 700, 1.2)):
        box(D + "MI_Trunk", (x, y, 900), (r, r, 20))


def autumn():
    g = lambda x, y: -max(0, x - 420) * .30 - max(0, y - 100) * .08
    b = Bed(8, 60000, g)
    b.scatter(["SM_MeadowGrass_A", "SM_MeadowGrass_B", "SM_MeadowGrass_C", "SM_MeadowGrass_C", "SM_MeadowGrass_C", "SM_MeadowGrass_D", "SM_BunchGrass_B"], 190, (110, -330, 620, 420), lambda x, y: x + .25 * abs(y) > 150 and not (170 < x < 300 and -130 < y < 70), (.65, .95), 17, yaw=(75, 28))
    b.scatter(["SM_GrassTuft_B", "SM_GrassTuft_A", "SM_MeadowGrass_C"], 120, (60, -330, 520, 420), None or (lambda x, y: True), (.8, 1.2), 14)
    for x, y, n in ((230, -105, "A"), (215, -60, "B"), (240, -35, "A"), (200, -20, "B"), (250, 15, "B"), (212, 45, "C"), (270, -80, "C"), (330, -190, "A"), (350, -225, "B"), (185, 20, "C"), (300, -140, "B")):
        b.put("SM_Bracken_" + n, x, y, s=b.r.uniform(.8, 1.0))
    b.put("SM_Willow_B", 400, -330, 0, .8, .2)
    b.put("SM_Huckleberry_A", 330, -250, 0, .9, .2)
    b.scatter(["SM_AspenLeaves_B"], 10, (100, -200, 400, 300), s=(.8, 1), gap=60)
    b.build()
    dome(60000)
    a = plane(D + "MI_Ground", 30, (-1080, 60000, 0))
    a = plane(D + "MI_Ground", 60, (420 + 2873, 60000, -862))
    a.set_actor_rotation(unreal.Rotator(roll=0, pitch=-16.7, yaw=0), False)


def winter():
    b = Bed(11, 120000)
    b.scatter(["SM_SwordFernDead_A", "SM_SwordFernDead_B", "SM_BrackenDead_A"], 30, (110, -350, 520, -30), s=(.8, 1.05), gap=48)
    b.scatter(["SM_MeadowGrassDead_A", "SM_MeadowGrassDead_B", "SM_SedgeDead_A", "SM_GrassTuftDead_A", "SM_BunchGrass_A"], 420, (120, -380, 1000, 460), lambda x, y: y > -60 or x > 380, (.7, 1.05), 15, yaw=(40, 60))
    b.scatter(["SM_ReedDead_A", "SM_ReedDead_B"], 40, (800, -420, 1050, 380), s=(.7, 1.0), gap=30)
    b.scatter(["SM_HuckleberryBare_A", "SM_BlueberryBare_A", "SM_HuckleberryBare_B"], 16, (300, -450, 900, 450), lambda x, y: abs(y) > 130, (.8, 1.1), 70)
    b.put("SM_WillowBare_B", 620, -330, 0, 1.0)
    b.put("SM_WillowBare_A", 900, 360, 0, .8)
    b.put("SM_DeadBranch_A", 380, 120, 60, 1.1, z=4)
    b.scatter(["SM_Moss_A", "SM_BrownLeaves_A"], 14, (110, -200, 500, 250), s=(.8, 1.1), gap=60)
    b.build()
    dome(120000)
    plane(D + "MI_GroundSnow", 60, (0, 120000, 0))


LINE = ["SwordFern_A", "SwordFern_B", "SwordFern_C", "SwordFern_D", "SwordFernDead_A", "LadyFern_A", "Bracken_A", "BrackenDead_A", "Crozier_A", "Huckleberry_A", "Huckleberry_B", "VineMaple_A", "Blueberry_A",
        "Willow_A", "Willow_B", "WillowBare_A", "HuckleberryBare_B", "Sorrel_A", "Bunchberry_A", "Moss_A", "GrassTuft_B", "Sedge_A", "MeadowGrass_A", "MeadowGrass_D", "BunchGrass_A", "Reed_A", "ReedDead_A",
        "Yarrow_A", "Lupine_A", "Buttercup_A", "Daisy_A", "Clover_A", "Herb_A", "Herb_B", "AspenLeaves_A", "Litter_A", "DeadBranch_A", "Cone_A", "MeadowGrassDead_A", "LadyFernDead_A"]


def line():
    b = Bed(1, 180000)
    for i, n in enumerate(LINE):
        b.put("SM_" + n, 0, i * 600, 30 if "MeadowGrass" not in n else 90, 1.0, 0, tilt=0)
    b.build()
    plane(D + "MI_Grey", 400, (0, 180000 + 12000, 0))
    box(D + "MI_Grey", (900, 180000 + 12000, 0), (4, 400, 60), mesh="Cube")


def main():
    path = D + "T_Under"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        les.load_level(path)
        for a in eas.get_all_level_actors():
            if not isinstance(a, unreal.WorldSettings):
                eas.destroy_actor(a)
    elif not les.new_level(path):
        unreal.log_error("cannot make level " + path)
        return
    light((-34, 158, 0), 7.0, (1, .90, .70), 1.35, .035, (.16, .21, .12), (.92, 1.0, .95), 2.0, 0.2)
    forest()
    autumn()
    winter()
    line()
    print("saved", path, les.save_current_level())


main()
