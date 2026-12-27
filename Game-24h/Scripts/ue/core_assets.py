"""/Game/Core: default textures, MPC_Nature, RT_Trample, RT_Ripples. Safe to run again: everything is updated in place, parameter ids stay.
python Tools/ued.py --sb <sb> run Scripts/ue/core_assets.py"""
import unreal, math, texlib
EAL = unreal.EditorAssetLibrary; AT = unreal.AssetToolsHelpers.get_asset_tools()

# Clear summer morning. Names: Docs/NATURE_PARAMS.md
SCALARS = dict(Season=1.35, SpringTint=0, AutumnTint=0, LeafFall=0, GrassDry=.12, FernDead=0, SnowCover=0, Frost=0, IceCover=0, Wetness=0, Puddles=0, Rain=0, SnowFall=0,
               WindSpeed=2.5, WindGust=.25, WindPhase=0, Daylight=1, SunElevation=25, GameSeconds=0, TrampleSize=6144)
_e, _y = math.radians(25), math.radians(120)
VECTORS = dict(WindDir=(.8, .6, 0, 0), SunDir=(math.cos(_e) * math.cos(_y), math.cos(_e) * math.sin(_y), math.sin(_e), 0), CameraPos=(0, 0, 170, 0), TrampleOrigin=(0, 0, 0, 0))


def asset(path, cls, factory):
    a = unreal.load_asset(path) if EAL.does_asset_exist(path) else None
    return a or AT.create_asset(path.rsplit("/", 1)[1], path.rsplit("/", 1)[0], cls, factory)


def collection():
    c = asset("/Game/Core/MPC_Nature", unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    for prop, want, struct in (("scalar_parameters", SCALARS, unreal.CollectionScalarParameter), ("vector_parameters", VECTORS, unreal.CollectionVectorParameter)):
        have = {str(p.get_editor_property("parameter_name")): p for p in c.get_editor_property(prop)}; out = []
        for k in list(have) + [k for k in want if k not in have]:  # keep the order and the ids of existing ones
            p = have.get(k) or struct(); p.set_editor_property("parameter_name", k)
            if k in want: p.set_editor_property("default_value", float(want[k]) if prop[0] == "s" else unreal.LinearColor(*map(float, want[k])))
            out.append(p)
        c.set_editor_property(prop, out)
    EAL.save_loaded_asset(c, False); return c


def target(name, fmt, size=1024):
    t = asset("/Game/Core/" + name, unreal.TextureRenderTarget2D, unreal.TextureRenderTargetFactoryNew())
    for k, v in dict(render_target_format=fmt, size_x=size, size_y=size, clear_color=unreal.LinearColor(0, 0, 0, 0), auto_generate_mips=False, address_x=unreal.TextureAddress.TA_CLAMP, address_y=unreal.TextureAddress.TA_CLAMP).items():
        if t.get_editor_property(k) != v: t.set_editor_property(k, v)
    EAL.save_loaded_asset(t, False); return t


def main():
    print(texlib.defaults())
    c = collection()
    print("MPC", len(c.get_editor_property("scalar_parameters")), "scalars", len(c.get_editor_property("vector_parameters")), "vectors")
    F = unreal.TextureRenderTargetFormat
    for t in (target("RT_Trample", F.RTF_RGBA16F), target("RT_Ripples", F.RTF_RG16F)): print(t.get_name(), t.get_editor_property("size_x"), t.get_editor_property("render_target_format"))
