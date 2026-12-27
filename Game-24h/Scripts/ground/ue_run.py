"""Editor: several ground scripts one after another in one job. args {"steps": [["ue_textures.py", {}], ["ue_import.py", {"only": ["Boulder"]}], ["ue_scene.py", {...}]]}"""
import unreal, traceback, inspect
def main():
    import json
    for f, a in (ARGS.get("steps") or json.loads(open(ROOT + "/" + ARGS["file"], encoding="utf-8").read())):
        p = ROOT + "/Scripts/ground/" + f; g = {"__name__": "__ued__", "__file__": p, "ARGS": a, "ROOT": ROOT, "unreal": unreal}
        try:
            exec(compile(open(p, encoding="utf-8").read(), p, "exec"), g); r = g["main"]()
            if inspect.isgenerator(r): yield from r
            print("== done", f, a.get("scene", ""))
        except Exception: print("== FAILED", f); traceback.print_exc()
