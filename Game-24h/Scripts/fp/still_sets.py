"""Sets style08 and style09 (still life, "still" of Docs/FP_ANIM.md) from Work/fp/still_frame.json.  python Scripts/fp/still_sets.py [write]   write = into Content/Data/sets.json (only these two entries)."""
import sys, json, os
from pathlib import Path
F = json.load(open("Work/fp/still_frame.json")); r3 = lambda v, n=2: [round(float(x), n) for x in v]
CAMP = "/Game/Camp/SM_"; ST = "/Game/Rifle/Still/SM_"; PL = "/Game/Plants/Meshes/SM_"
def cam(n, focus, fstop=13., move=(0, 0, 0)): c = F["cams"][n]; return dict(pos=r3(c["pos"]), quat=r3(c["quat"], 6), fov=round(c["fov"], 1), focus=focus, fstop=fstop, move=list(move), seconds=8, handheld=.1)
def props(glove_only_left=False):
    p = [dict(mesh=CAMP + "Table", pos=[58, -2, -76.7], rot=[0, 50, 0], scale=[1.6, 1.6, 1]), dict(mesh="rifle", pos=r3(F["rifle"]["pos"]), quat=r3(F["rifle"]["quat"], 6)), dict(mesh=ST + "Jacket"),
         dict(mesh=CAMP + "Mug", pos=[50, -39, 0], rot=[0, -8, 0], scale=1.5, materials=dict(Steel="/Game/Rifle/Still/MI_Mug.MI_Mug"))]
    for g in F["gloves"]: p.append(dict(mesh=ST + g["mesh"].title(), pos=g["pos"], rot=g["rot"], scale=[1, g["flip"], 1]))
    fern = lambda n, x, y, z, yaw, sc, tilt=(0, 0): dict(mesh=PL + n, pos=[x, y, z], rot=[tilt[0], yaw, tilt[1]], scale=sc)
    p += [fern("SwordFern_Med_B", -24, 58, -31, 60, .75), fern("LadyFern_A", 6, 88, -48, 200, .9), fern("LadyFern_B", 40, 112, -52, 20, .9),          # beside the table, right
          fern("LadyFern_A", 66, -92, -8, 30, 1.0, (0, 12)), fern("Bracken_A", 105, -104, -45, 300, .9), fern("LadyFern_C", 120, -70, -50, 120, .9)]   # behind the mug
    return p
def still(at, yaw, tilt=(5.5, 0), top=.767): return {"at": list(at), "yaw": yaw, "top": top, "tilt": list(tilt), "camera": cam("08", [12, 6, 12], 13., (6, -3.5, .8)), "props": props()}
def sets(at=(-165., -260.), yaw=199., hour8=14.7, hour9=14.7):
    a = dict(note="Style/08: the rifle on the old jacket on the table by the lake", season="Summer", hour=hour8, weather="Clear", still=still(at, yaw))
    b = dict(note="Style/09: the gloved hand on the bolt", season="Summer", hour=hour9, weather="Clear", still=dict(base="style08", camera=cam("09", [4, 5, 12], 9., (3, 1.5, .4)), props=[p for p in props() if "Glove" not in p["mesh"]] + [dict(mesh="hand", pos=r3(F["rifle"]["pos"]), quat=r3(F["rifle"]["quat"], 6))]))
    return dict(style08=a, style09=b)
if __name__ == "__main__":
    if "write" in sys.argv:
        p = Path("Content/Data/sets.json"); d = json.loads(p.read_text(encoding="utf-8")); d.update(sets()); t = p.with_suffix(".tmp%d" % os.getpid()); t.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8"); os.replace(t, p)
    else: print(json.dumps(sets())[:400])
