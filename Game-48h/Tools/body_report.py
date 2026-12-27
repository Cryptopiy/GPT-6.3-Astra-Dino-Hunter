"""Verify every pose dump and the contact logs of a DinoBodyTest batch.

Call from Game-48h. For example:
  python Tools/body_report.py Parasaurolophus05 Parasaurolophus_Juvenile05 --save
Produces an auditable summary in Docs/tests. The maximum joint acceleration
is diagnostic and includes the analytical collapse after the physics handoff.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ROW = re.compile(r"Display: BODY (\w+)\s+(ok|BAD)\s+slide ([\d.]+) cm, stretch ([\d.]+) cm, "
                 r"(\d+) steps, end speed ([\d.]+), joint acc ([\d.]+) g \(([\w-]+) at ([\d.]+) s\)")
HANDS = re.compile(r"Display: HANDS (\w+) lifted (\d) clearance ([-\d.]+) cm returned (\d)")
STANDARD = set("walk trot run fast gears turn spot back stop slope down bumps wade limp "
               "drink graze alert call threat paw attack shake scratch lie flinch die".split())


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inspect_dump(path, bones):
    data = np.fromfile(path, dtype="<f4").reshape(-1, 18+3*len(bones))
    if len(data) < 3 or not np.isfinite(data).all() or not (np.diff(data[:, 0]) > 0).all():
        raise ValueError(f"{path} has corrupt poses or times")
    points = data[:, 15:-3].reshape(-1, len(bones), 3).astype(np.float64)
    slip = 0.
    # Re-measure every uninterrupted contact in the exported final poses.
    # A running biped has contact bits only for the two hind feet.
    for i, label in enumerate(("foot_l", "foot_r", "hand_l", "hand_r")):
        on = data[:, 7+2*i] > .5
        if not on.any():
            continue
        bone = points[:, bones.index(label)]
        starts = np.flatnonzero(on & ~np.r_[False, on[:-1]])
        stops = 1 + np.flatnonzero(on & ~np.r_[on[1:], False])
        for a,b in zip(starts,stops):
            slip = max(slip, float(np.linalg.norm(bone[a:b]-bone[a],axis=1).max()))
    result = dict(frames=len(data), max_m_s=round(float(data[:,5].max()),2),
                  contacts_cm=round(slip,4))
    if "vane_01_l" in bones:
        # Distance between corresponding follicles, independent of heading.
        span = {}
        for prefix in ("hand", "vane_10"):
            l,r = (points[:,bones.index(prefix+suffix)] for suffix in ("_l","_r"))
            d = np.linalg.norm(l-r,axis=1)
            span[prefix] = [round(float(d.min()),2),round(float(d.max()),2)]
        result["wing_cm"] = span
    if path.stem == "run":
        # Holdout check for overreaching a future landing point. Ground is
        # flat in the sprint trial, so the support height is absolute.
        fast = data[:,5] > data[:,5].max() * .94
        if fast.sum()>60:
            heights = points[fast,bones.index("thigh_r"),2]
            result["sprint_hip_cm"] = [round(float(x),2) for x in np.percentile(heights,[0,50,100])]
    return result


def check(tag, save=False):
    name = re.fullmatch(r"([a-zA-Z_]+)(\d+)",tag)
    if not name:
        raise ValueError(f"Bad tag {tag}")
    model = name[1]
    sp = model.split("_")[0]
    folder = ROOT / "_scratch/motion" / tag
    log = (ROOT / f"DinoHunter/Saved/Logs/astra_body_{tag}.log").read_text(
        encoding="utf-8-sig",errors="replace")
    if "Fatal error:" in log or "LogDino: Error:" in log:
        raise RuntimeError(f"Errors in {tag}")
    rig = json.loads((folder/"rig.json").read_text(encoding="utf-8-sig"))
    profile = ROOT / f"DinoHunter/Content/DinoData/{model}.json"
    body = json.loads(profile.read_text(encoding="utf-8-sig"))
    changes_gait = body.get("biped_above",0)>0
    expected = STANDARD | ({"rear"} if changes_gait else set())
    hands = {n:dict(lifted=bool(int(held)),both_clear_cm=float(h),returned=bool(int(back)))
             for n,held,h,back in HANDS.findall(log)}
    if changes_gait:
        for n in ("gears","run","rear"):
            if not hands[n]["lifted"] or (n!="run" and not hands[n]["returned"]):
                raise ValueError(f"{tag} incomplete hand transfer in {n}")
    tests = {}
    for n,status,slide,err,steps,end,acc,joint,t in ROW.findall(log):
        if n in tests:
            raise ValueError(f"{tag} duplicate {n}")
        row = inspect_dump(folder / (n+".f32"),rig["names"])
        if status!="ok" or row["contacts_cm"]>=1. or float(slide)>=1. or float(err)>=2.:
            raise ValueError(f"{tag} failed {n} {row}, log {slide} {err} {status}")
        tests[n] = dict(**row, slide_cm=float(slide),stretch_cm=float(err),steps=int(steps),
                        end_m_s=float(end),peak_g=float(acc),joint=joint,time_s=float(t))
    if expected!=set(tests):
        raise ValueError(f"{tag} missing or extra tests {expected ^ set(tests)}")
    if body.get("tune",{}).get("wing",0)>0:
        closed = tests["walk"]["wing_cm"]["hand"][1]
        for name in ("threat","attack"):
            if tests[name]["wing_cm"]["hand"][1] < 1.5 * closed:
                raise ValueError(f"{tag}: folded wings in {name}")
    out = dict(source="DinoBodyTest", model=model, bones=len(rig["names"]),
               hip_cm=round(rig["hip"],2), profile_sha256=digest(profile),
               mesh_sha256=digest(ROOT/f"Assets/build/dinos/{sp.lower()}/SK_{model}_LOD0.dmesh"),
               hand_transfer=hands, tests=tests)
    print(tag, len(tests), "passed, max slip", max(x["contacts_cm"] for x in tests.values()),
          "cm, stretch", max(x["stretch_cm"] for x in tests.values()),"cm,",
          sum(x["frames"] for x in tests.values()),"poses")
    if save:
        dest=ROOT / f"Docs/tests/{model}_body.json"
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(json.dumps(out,indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tags",nargs="+")
    cli.add_argument("--save",action="store_true")
    args=cli.parse_args()
    for tag in args.tags:
        check(tag,args.save)
