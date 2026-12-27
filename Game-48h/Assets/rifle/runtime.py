"""Verify the baked clip stream and provide a compact runtime assembly table.
Run from Game-48h after updating Assets/rifle/rifle_parts.json or baking the hands.
"""
import json
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CONTENT = ROOT/"DinoHunter/Content"
DATA = CONTENT/"RifleData"
sys.path.insert(0,str(ROOT/"Tools"))
import dmesh


def emit():
    assembly = json.loads((ROOT/"Assets/rifle/rifle_parts.json").read_text(encoding="utf-8"))
    motion = json.loads((DATA/"anims.json").read_text(encoding="utf-8"))
    stream = np.memmap(DATA/motion["bin"],mode="r",dtype="<f4").reshape((-1,motion["stride"]))
    assert motion["stride"] == 999 and len(motion["bones_l"]) == len(motion["bones_r"]) == 69
    assert np.isfinite(stream).all()
    assert len(motion["clips"]) == 19 and sum(c["frames"] for c in motion["clips"].values()) == len(stream)
    for k in ("rifle","arm_r","arm_l","case","cart"):
        j = motion["layout"][k]
        count = 69 if k.startswith("arm") else 1
        data = stream[:, j:j+7*count].reshape(-1,7)
        assert np.max(np.abs(np.linalg.norm(data[:,:4],axis=1)-1)) < .001
    for name,c in motion["clips"].items():
        assert c["first"]>=0 and c["first"]+c["frames"]<=len(stream)
        assert all(0<=e["t"]<=c["frames"]/motion["fps"] for e in c["events"])
    # Catch accidental mirrored exports independently of camera angles and the hand pose.
    manifest=json.loads((ROOT/"Assets/rifle/import.json").read_text(encoding="utf-8"))
    bolt=next(x for x in manifest["assets"] if x["path"].endswith("/SM_Bolt"))
    part=dmesh.load(ROOT/bolt["src"])[1]["pos"]
    handle=part[part[:,1]>part[:,1].max()-1.0].mean(0)
    assert handle[1]>4 and handle[2]<0 and part[:,1].min()>-2.0
    raised=handle[1]*np.sin(np.pi/3)+handle[2]*np.cos(np.pi/3)
    assert raised>1.5
    print(f"Handle right of bore (+Y) by {handle[1]:.2f} cm, lifts by {raised-handle[2]:.2f} cm")
    for clip in ("bolt_aim","bolt_carry"):
        c=motion["clips"][clip]
        seq=stream[c["first"]:c["first"]+c["frames"]]
        assert np.all(seq[seq[:,8]>.03,7]>.99), "bolt moved before the lift"
        events=[e["name"] for e in c["events"]]
        assert events.index("bolt_up")<events.index("case_out")<events.index("round_in")<events.index("bolt_down")
    out = {k:assembly[k] for k in ("parts","scope","bore","magazine_rounds")}
    for name,row in out["parts"].items():
        assert (CONTENT/(row["mesh"].split(".")[0][6:]+".uasset")).is_file(),name
    (DATA/"assembly.json").write_text(json.dumps(out,indent=1),encoding="utf-8")
    print(f'{len(out["parts"])} parts, {len(motion["clips"])} clips, {len(stream)} frames with 138 local bone transforms verified')


if __name__=="__main__":
    emit()
