"""Trees in plain editor Python: `import treebuild; paths = treebuild.build("Source_Assets/trees/FirOldA.json", "/Game/Trees/SM_FirOldA")`.
Same json and same result as the C++ twin unreal.DinoFoliageLibrary.build_tree (Docs/FOLIAGE_TECH.md); needs only the Import library and the engine's NaniteAssemblyEditorUtils.
Raises on error, updates in place, skips parts whose file and options did not change."""
import hashlib, json, os, time
import unreal
L, EAL = unreal.DinoEditorLibrary, unreal.EditorAssetLibrary
KNOWN = {"trunk", "parts", "instances", "materials", "variants", "df_proxy", "part_folder", "name", "meta", "near"}


def _root(): return os.path.abspath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())).replace("\\", "/").split("/Work/sb/")[0]


def _xf(r):
    """file space (m, right handed, quat wxyz) -> Unreal transform"""
    s = unreal.Vector(r[8], r[8], r[8]) if len(r) == 9 else unreal.Vector(r[8], r[9], r[10])
    q = unreal.Quat(-r[5], r[6], -r[7], r[4]); q.normalize()
    return unreal.Transform(location=unreal.Vector(r[1] * 100, -r[2] * 100, r[3] * 100), rotation=q.rotator(), scale=s)




def part(file, path, opt):
    """Imports a .dmesh unless the asset already comes from this file with these options."""
    o = json.dumps(opt, sort_keys=True); key = hashlib.md5(open(file, "rb").read() + o.encode() + b"v1").hexdigest()
    a = unreal.load_asset(path) if EAL.does_asset_exist(path) else None
    if a and EAL.get_metadata_tag(a, "DinoSource") == key: return a
    L.import_static_mesh(file, path, o); a = unreal.load_asset(path); EAL.set_metadata_tag(a, "DinoSource", key); EAL.save_loaded_asset(a); return a


def build(json_file, asset_path):
    root = _root(); jp = json_file if os.path.isabs(json_file) else root + "/" + json_file; here = os.path.dirname(jp)
    R = json.load(open(jp, encoding="utf-8")); bad = set(R) - KNOWN
    if bad: raise ValueError(f"unknown keys in {jp}: {bad}")
    find = lambda f: here + "/" + f if os.path.exists(here + "/" + f) else (f if os.path.isabs(f) else root + "/" + f)
    mats = R.get("materials", {}); folder = R.get("part_folder", asset_path.rsplit("/", 1)[0] + "/Parts"); near = bool(R.get("near"))
    parts = []
    for p in R.get("parts", []):
        if "file" in p:
            o = dict({"nanite_shape": "voxel", "collision": "none", "materials": mats}, **p.get("options", {})); a = p.get("asset", f"{folder}/SM_{p['name']}")
            parts.append((p["name"], part(find(p["file"]), a, o), part(find(p["file"]), a + "_Near", dict(o, nanite_shape="area")) if near else None))
        else: m = unreal.load_asset(p["asset"]); parts.append((p.get("name", ""), m, m))
        if not parts[-1][1]: raise RuntimeError(f"part {p} could not be made")
    names = [p[0] for p in parts]; inst = {}
    for r in R.get("instances", []): inst.setdefault(int(r[0]), []).append(_xf(r))
    out = []

    def one(path, var, is_near):
        t0 = time.time(); m = {i: i for i in range(len(parts))}
        for d in var.get("drop", []): m[names.index(d)] = None
        for a, b in var.get("replace", {}).items(): m[names.index(a)] = names.index(b)
        o = dict({"nanite_shape": "voxel", "collision": "none", "materials": mats}, **R["trunk"].get("options", {})); o["save"] = False
        if is_near: o["nanite_shape"] = "area"
        # an existing assembly would first be rebuilt with its old parts by the import (a minute): start from a fresh settings struct
        if EAL.does_asset_exist(path):
            old = unreal.load_asset(path); old.set_editor_property("nanite_settings", unreal.MeshNaniteSettings())
        L.import_static_mesh(find(var.get("trunk", R["trunk"]["file"])), path, json.dumps(o)); mesh = unreal.load_asset(path)
        if R.get("df_proxy"):
            df = part(find(R["df_proxy"]), f"{folder}/{asset_path.rsplit('/', 1)[1]}_DF", {"collision": "none", "nanite": False}); ses = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
            b = ses.get_lod_build_settings(mesh, 0); b.set_editor_property("distance_field_replacement_mesh", df); ses.set_lod_build_settings(mesh, 0, b)
        ns = mesh.get_editor_property("nanite_settings"); ns.set_editor_property("num_rays", int(R.get("meta", {}).get("voxel_rays", 16))); mesh.set_editor_property("nanite_settings", ns)   # 64 (engine default) takes 4 times longer
        n = 0; groups = {}
        for i, x in inst.items():
            if m[i] is not None: groups.setdefault(m[i], []).extend(x)
        if groups:
            b = unreal.NaniteAssemblyStaticMeshBuilder.begin_edit_static_mesh_assembly_build(mesh)
            mo = unreal.NaniteAssemblyMaterialMergeOptions(); mo.set_editor_property("merge_behavior", unreal.NaniteAssemblyPartMaterialMerge.MERGE_IDENTICAL_SLOT_NAMES)
            for i, x in groups.items():
                pm = parts[i][2] if is_near else parts[i][1]
                if not b.add_assembly_parts(pm, x, mo): raise RuntimeError(f"{path}: part {names[i]} refused, see the editor log")
                n += len(x)
            if not b.finish_assembly_build(): raise RuntimeError(f"{path}: assembly refused, see the editor log")
        EAL.save_loaded_asset(mesh); out.append(path); print(f"tree {path}: {n} part instances, {time.time() - t0:.0f} s")
    for suffix, var in [("", {})] + [("_" + k, v) for k, v in R.get("variants", {}).items()]:
        one(asset_path + suffix, var, False)
        if near: one(asset_path + suffix + "_Near", var, True)
    return out
