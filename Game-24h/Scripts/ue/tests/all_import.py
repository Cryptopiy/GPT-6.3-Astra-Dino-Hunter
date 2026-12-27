"""Runs several scripts one after another in one job (one editor start). ARGS: {"scripts": [["Scripts/ue/core_assets.py", {}], ...]}"""
import traceback, inspect


def main():
    for f, a in ARGS["scripts"]:
        print("=====", f, flush=True)
        g = {"__name__": "__ued__", "__file__": f, "ARGS": a, "ROOT": ROOT, "unreal": unreal}
        try:
            exec(compile(open(ROOT + "/" + f, encoding="utf-8").read(), f, "exec"), g)
            if g.get("main"):
                r = g["main"]()
                if inspect.isgenerator(r): yield from r
        except Exception: print("FAILED", f, "\n" + traceback.format_exc())
