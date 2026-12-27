"""args: {"masters": true, "trees": ["FirEdgeA", ...]}  Imports textures, parts, trees. Everything updates in place."""
import unreal, importlib, trees_lib as tl
importlib.reload(tl)
def main():
    if ARGS.get("masters"):
        ms = [tl.master(k) for k in ("Needle", "Leaf", "Bark")]; yield "shaders"
        for m in ms:
            for e in unreal.DinoEditorLibrary.get_material_errors(m): print("SHADER ERROR", m.get_name(), e)
    for n in ARGS.get("trees", []):
        target=ARGS.get('prefix','')+n
        budget=ARGS.get("budgets",{}).get(n,ARGS.get("budget",0))
        opts=ARGS.get('variants')
        if opts=='season': opts=['Bare','Snow']
        print(n,tl.build(n,ARGS.get("wind"),budget,opts,target))
        yield "shaders"
