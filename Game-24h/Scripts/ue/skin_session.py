"""Several steps in one editor session: materials, instances, pictures of the skin stage.
    python Tools/ued.py --sb skn run Scripts/ue/skin_session.py --args '{"materials":["skin"],"instances":["trex"],"tex":[],"shots":[...],"out":"Work/skn/b"}'"""
import unreal


def part(name, args, wait=True):
    g = {"__name__": "__ued__", "ARGS": args, "ROOT": ROOT, "unreal": unreal}; exec(compile(open(f"{ROOT}/Scripts/ue/{name}.py", encoding="utf-8").read(), name, "exec"), g); yield from g["main"]()


def main():
    if ARGS.get("materials"): yield from part("dino_materials", dict(only=ARGS["materials"])); yield "shaders"
    if ARGS.get("tex"): yield from part("dino_import", dict(species=ARGS["tex"], what=["tex"], **({"slots": ARGS["slots"]} if ARGS.get("slots") else {})))
    if ARGS.get("instances"): yield from part("dino_import", dict(species=ARGS["instances"], what=["mat"]))
    if ARGS.get("shots"): yield from part("skin_stage", ARGS)
