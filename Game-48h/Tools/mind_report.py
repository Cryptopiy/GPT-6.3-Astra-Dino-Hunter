"""Preserve a compact account of behaviour runs. Inputs are DinoMindTest logs, not rendered footage."""
from collections import Counter
import json
from pathlib import Path
import argparse

ROOT = Path(__file__).resolve().parents[1]


def report(source, species, style, save):
    runs = json.loads(source.read_text(encoding="utf-8-sig"))["runs"]
    rows = sorted([d for d in runs if d["species"] == species and d["style"] == style], key=lambda d: d["seed"])
    if [q["seed"] for q in rows] != list(range(1,11)):
        raise ValueError(f"{species}, {style} expected exactly seeds 1 through 10")
    fields = ("seed","animals","alarm_s","alarm_m","reason","chain","closest_m","moved_m","hunter_dead","hunter_hurt","shots","dead","count")
    data = {"source":"DinoMindTest -Mode=Species -Seeds=10", "species":species,"style":style,
            "runs":[{k:round(d[k],2) if isinstance(d[k], float) else d[k] for k in fields} for d in rows]}
    print(species,style,len(rows),"runs.")
    for d in data["runs"]:
        print(d["seed"],d["chain"] or ("alarm" if d["alarm_s"]>=0 else "no alarm"),
              "hunter fell" if d["hunter_dead"] else "",f'kills {d["dead"]}' if d["dead"] else "")
    if save:
        dest=ROOT/"Docs"/"tests"/(species+"_"+style+".json")
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder")
    cli.add_argument("species")
    cli.add_argument("style",nargs="?",choices=("stalk","walk","upwind","run","ambush","shoot"))
    cli.add_argument("--save",action="store_true")
    args=cli.parse_args()
    file=ROOT/"_scratch"/"mind"/args.folder/"outcomes.json"
    if args.style:
        report(file,args.species,args.style,args.save)
    else:
        raw=json.loads(file.read_text(encoding="utf-8-sig"))["runs"]
        for style in sorted({i["style"] for i in raw}):
            group=[i for i in raw if i["species"]==args.species and i["style"]==style]
            print(style,len(group),dict(Counter(i["first"] or "quiet" for i in group)),
                  "players down",sum(i["hunter_dead"] for i in group),"animals down",sum(i["dead"] for i in group))

