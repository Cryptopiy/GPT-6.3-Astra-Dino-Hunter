"""How often the Tyrannosaurus hunts herds, from day runs: python Scripts/ai/hunts.py Work/ai/day_real"""
import json, glob, sys
for f in sorted(glob.glob(sys.argv[1] + "/day*.json")):
    d = json.load(open(f, encoding="utf-8")); an = {a["i"]: a for a in d["animals"]}; T = [a["i"] for a in d["animals"] if a["species"] == "TRex"]; print(f[-11:], "wind %.1f %.1f" % tuple(d["wind"]))
    for x in d["log"]:
        h = (d["hour"] + x[0] * 12 / 3600) % 24
        if (x[1] in T and (x[2] in ("rush", "outcome", "eat", "hurt") or "stalk" in x[3])) or x[2] == "dead": print(f"   {h:4.1f} h {an[x[1]]['species'][:6]}{an[x[1]]['id']} {x[2]}: {x[3]}")
