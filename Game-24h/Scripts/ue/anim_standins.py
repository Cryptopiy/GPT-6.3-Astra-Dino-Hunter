"""Imports the stand-in animals for movement tests: /Game/DinoAnim/SK_S_<Species> + a plain material.
    python Tools/ued.py --sb anim run Scripts/ue/anim_standins.py --args '{"species":["trex"], "real":["triceratops"]}'
real: also import Source_Assets/dinos/<species>/body.dmesh as /Game/DinoAnim/SK_R_<Species> (test copy with plain materials, independent of the final asset)."""
import json, os, unreal
import matlib
NAMES = {"triceratops": "Triceratops", "parasaurolophus": "Parasaurolophus", "trex": "TRex", "deinonychus": "Deinonychus", "pachycephalosaurus": "Pachycephalosaurus", "ankylosaurus": "Ankylosaurus", "gallimimus": "Gallimimus"}
COL = {"Body": (.20, .16, .12), "Head": (.24, .18, .13), "Eye": (.5, .15, .02), "Horn": (.55, .48, .36), "LegL": (.17, .14, .11), "LegR": (.17, .14, .11), "*": (.2, .17, .13)}


def main():
    m = matlib.Mat("/Game/DinoAnim/M_Standin", usage=["skeletal"])
    m.out(BaseColor=m.vector("Color", (.2, .17, .13, 1)).rgb, Roughness=m.scalar("Rough", .7)); yield from m.done()
    mats = {}
    for k, c in COL.items():
        p = "/Game/DinoAnim/MI_Standin_" + ("Any" if k == "*" else k); matlib.instance(p, m, Color=(*c, 1.), Rough=.25 if k == "Eye" else .7); mats[k] = p
    L = unreal.DinoEditorLibrary
    for s in ARGS.get("species", list(NAMES)): L.import_skeletal_mesh(f"Work/anim/standin/{s}/body.dmesh", f"/Game/DinoAnim/SK_S_{NAMES[s]}", json.dumps({"materials": mats})); print("standin", s)
    for s in ARGS.get("real", []): L.import_skeletal_mesh(f"Source_Assets/dinos/{s}/body.dmesh", f"/Game/DinoAnim/SK_R_{NAMES[s]}", json.dumps({"materials": mats})); print("real", s)
    yield "shaders"
