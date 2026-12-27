"""Correct motion vectors for everything that sways: MPC values have no 'previous frame', so the offset of the last frame was computed with the new WindPhase
and TSR saw standing leaves (smears, ghosts). A small node puts the phase back by the wind time of one frame when the engine evaluates the previous frame:
the Time node is View.PrevFrameGameTime there. Rate = UNatureSubsystem::Step. Idempotent. ARGS: materials [paths], dry"""
import unreal
MEL = unreal.MaterialEditingLibrary; EAL = unreal.EditorAssetLibrary; MP = unreal.MaterialProperty
from windphase import wind_phase
DEF = ["/Game/Plants/M_Plant", "/Game/Trees/M_TreeNeedle", "/Game/Trees/M_TreeLeaf", "/Game/Trees/M_TreeBark"]


def patch(path):
    m = unreal.load_asset(path); root = MEL.get_material_property_input_node(m, MP.MP_WORLD_POSITION_OFFSET)
    if not root: print(path, "no WPO"); return False
    seen, todo, users, src = set(), [root], [], {}
    while todo:
        n = todo.pop()
        if n is None or n.get_name() in seen: continue
        seen.add(n.get_name()); names = [str(x) for x in MEL.get_material_expression_input_names(n)]; ins = list(MEL.get_inputs_for_material_expression(m, n))
        if isinstance(n, unreal.MaterialExpressionCustom) and "DN_PREV" in n.get_editor_property("code"): print(path, "already done"); return False
        for k, x in zip(names, ins):
            if x is None: continue
            if isinstance(x, unreal.MaterialExpressionCollectionParameter):
                p = str(x.get_editor_property("parameter_name")); src[p] = x
                if p == "WindPhase": users.append((n, k))
            else: todo.append(x)
    print(path, "users of WindPhase:", [(u.get_name(), k) for u, k in users], sorted(src))
    if not users or ARGS.get("dry"): return False
    col = src["WindPhase"].get_editor_property("collection")
    c = wind_phase(m, col)
    for n, k in users:
        if not MEL.connect_material_expressions(c, "", n, k): raise RuntimeError(f"link {n.get_name()}.{k}")
    MEL.recompile_material(m); return m


def main():
    done = [x for x in (patch(p) for p in ARGS.get("materials", DEF)) if x]
    yield "shaders"
    for m in done:
        e = unreal.DinoEditorLibrary.get_material_errors(m); print(m.get_name(), "OK" if not e else list(e)[:5])
        if not e: EAL.save_loaded_asset(m)
