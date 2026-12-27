"""Textures: import by suffix, update in place. Docs/IMPORT.md, part "texlib".

    import texlib
    t = texlib.tex("Source_Assets/bark/fir_C.png", "/Game/Trees/T_Fir_C")                 # _C _N _ORM _H _M decide everything
    d = texlib.folder("Source_Assets/bark", "/Game/Trees", max_size=2048)                  # {"fir_C": "/Game/Trees/T_fir_C", ...}
    o = texlib.pack("/Game/Trees/T_Fir_ORM", ao="a.png", rough="r.png", metal=0.0)         # separate pictures (or numbers) into one ORM
Unchanged files are skipped (hash of the file and the options), so scripts can be run again for free; force=True imports anyway.
"""
import unreal, json, os, hashlib

L = unreal.DinoEditorLibrary
ROOT = os.path.abspath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())).replace("\\", "/").split("/Work/sb/")[0]
SUFFIX = ("C", "N", "ORM", "H", "M")
TAG = "DinoSource"


def _abs(f): return f if os.path.isabs(f) else ROOT + "/" + f


def _stamp(files, opts):
    h = hashlib.sha1(json.dumps(opts, sort_keys=True).encode())
    for f in files:
        if str(f).startswith("solid:"): h.update(f.encode()); continue
        with open(_abs(f), "rb") as r: h.update(r.read())
    return h.hexdigest()


def tex(png, asset, force=False, **opts):
    """opts: type "C|N|ORM|H|M" (else from the name), compression, srgb, flip_green, max_size, resize, vt, coverage, bleed, address, mips, composite_normal, composite_power, never_stream"""
    asset = asset.split(".")[0]
    files = [png] if png else [v.rsplit(":", 1)[0] if v[-2:-1] == ":" else v for v in opts.get("channels", {}).values() if isinstance(v, str)]
    st = _stamp(files, opts)
    EAL = unreal.EditorAssetLibrary
    if not force and EAL.does_asset_exist(asset):
        a = unreal.load_asset(asset)
        if a and str(EAL.get_metadata_tag(a, TAG)) == st: return asset
    L.import_texture(png or "", asset, json.dumps({**opts, "save": False}))
    a = unreal.load_asset(asset); EAL.set_metadata_tag(a, TAG, st)
    if not EAL.save_loaded_asset(a, False): raise RuntimeError("could not save " + asset)
    return asset


def folder(src, dst, prefix="T_", only=None, **opts):
    """Every png of a folder whose name ends with a known suffix. only = list of names without .png"""
    out = {}
    for f in sorted(os.listdir(_abs(src))):
        n, e = os.path.splitext(f)
        if e.lower() != ".png" or n.rsplit("_", 1)[-1].upper() not in SUFFIX or (only and n not in only): continue
        out[n] = tex(f"{src}/{f}", f"{dst}/{prefix}{n}", **opts)
    if not out: raise RuntimeError(f"no pictures with the suffixes {SUFFIX} in {src}")
    return out


def pack(asset, ao=1.0, rough=0.7, metal=0.0, a=None, type="ORM", **opts):
    """ao, rough, metal (or height), a: picture path, "path:g" for another channel than red, or a number"""
    ch = {"r": ao, "g": rough, "b": metal}
    if a is not None: ch["a"] = a
    if not any(isinstance(v, str) for v in ch.values()): return tex("solid:" + ",".join(str(v) for v in ch.values()), asset, type=type, **opts)
    return tex(None, asset, channels=ch, type=type, **opts)


def defaults():
    """/Game/Core/Defaults: neutral 8x8 textures, the default values of texture parameters."""
    D = "/Game/Core/Defaults/T_"
    k = dict(never_stream=True, mips="none")
    return {"white": tex("solid:1,1,1", D + "White_C", **k), "grey": tex("solid:.5,.5,.5", D + "Grey_C", **k), "normal": tex("solid:.5,.5,1", D + "Flat_N", **k),
            "orm": tex("solid:1,.7,0", D + "Default_ORM", **k), "height": tex("solid:.5,.5,.5", D + "Mid_H", **k), "mask": tex("solid:1,1,1", D + "White_M", **k), "black": tex("solid:0,0,0", D + "Black_M", **k)}
