"""Compare repeatable seasonal trials of adult male Pachycephalosaurus.
Inputs are two unforced DinoMindTest -Mode=Rut trials with identical seeds.
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT/"Docs/tests/Pachycephalosaurus_rut.json"


def read(folder,season):
    data = json.loads((ROOT/"_scratch/mind"/folder/"rut.json").read_text(encoding="utf-8-sig"))
    assert not data.get("mixed") and not data["invalid"] and data["season"]==season
    assert data.get("count",5)==5 and data["minutes"]==4
    rows = sorted(data["runs"],key=lambda r:r["seed"])
    assert [r["seed"] for r in rows]==list(range(1,65))
    for r in rows:
        if r["start"]>=0:
            assert season=="Autumn" and r["males"]>=2
        if r["touch"]>=0:
            assert r["touch"]>=r["start"]>=0 and r["seconds"]>0
        else:
            assert not r["seconds"]
    return rows


def compare(autumn,summer):
    rows = read(autumn,"Autumn")
    control = read(summer,"Summer")
    assert [r["males"] for r in rows]==[r["males"] for r in control]
    fields = ("seed","males","start","touch","seconds","closest_m")
    pairs = [{k:round(r[k],3) for k in fields} for r in rows if r["start"]>=0]
    assert any(r["seconds"]>.3 for r in pairs)
    return {
        "source":"DinoMindTest -Mode=Rut -Count=5 -Seeds=64 -Minutes=4",
        "conditions":"AspenSlope 08:00 clear, no hunter, autonomous herds, 10 Hz",
        "measure":"Paired shove, heading difference <=17 degrees, longitudinal offset <=62 cm, lateral gap 87..109 cm scaled to an adult, sustained in total >0.3 s. Not skin-collision measurements.",
        "eligible_seeds":[r["seed"] for r in rows if r["males"]>=2],
        "summer_starts":sum(r["start"]>=0 for r in control),
        "autumn_starts":len(pairs),
        "autumn_contact":sum(r["seconds"]>.3 for r in pairs),
        "autumn_pairs":pairs,
    }


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("autumn")
    cli.add_argument("summer")
    cli.add_argument("--save", action="store_true")
    args = cli.parse_args()
    res = compare(args.autumn,args.summer)
    print("Eligible",len(res["eligible_seeds"]),"summer starts",res["summer_starts"],
          "autumn starts",res["autumn_starts"],"contacts",res["autumn_contact"])
    if args.save:
        DEST.write_text(json.dumps(res,indent=2)+"\n",encoding="utf-8")
