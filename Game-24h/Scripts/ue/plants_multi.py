"""runs several plants_*.py scripts in one editor job: args {"steps": [["plants_stage.py", {...}], ...]}; a failing step does not stop the rest"""
import inspect, traceback, sys
def main():
    for s, a in ARGS["steps"]:
        for n in ("plants_lib", "shot", "plants_ground"): sys.modules.pop(n, None)
        try:
            p = ROOT + "/Scripts/ue/" + s; g = {"__name__": "__ued__", "__file__": p, "ARGS": a, "ROOT": ROOT, "unreal": unreal}; exec(compile(open(p, encoding="utf-8").read(), p, "exec"), g); r = g["main"]()
            if inspect.isgenerator(r): yield from r
            print("OK", s)
        except Exception: print("ERROR", s, traceback.format_exc())
        yield 0.5
