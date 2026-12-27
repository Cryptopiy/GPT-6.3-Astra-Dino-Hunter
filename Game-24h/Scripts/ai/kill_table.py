"""Does the Tyrannosaurus find the hunter's kill by itself? python Scripts/ai/kill_table.py Work/ai/kill   (runs made with -Mode=Kill)"""
import json, glob, math, sys
n = came = 0
for f in sorted(glob.glob(sys.argv[1] + "/*.json")):
    d = json.load(open(f, encoding="utf-8")); an = {a["i"]: a for a in d["animals"]}; tr = [a["i"] for a in d["animals"] if a["species"] == "TRex"][0]
    sh = [x for x in d["log"] if x[2] == "shot"][0]; k = [x for x in d["log"] if x[2] == "dead"][0]; st = [x for x in d["log"] if x[1] == tr and x[0] < sh[0] + 60]; n += 1
    ev = [x for x in d["log"] if x[1] == tr and x[0] > sh[0]]; g = lambda s: next((f"{(x[0]-sh[0])/60:.1f}" for x in ev if s in x[3]), "-"); came += g("at the carcass") != "-"
    man = [x[3] for x in ev if x[2] in ("rush", "guard", "outcome") and "man" in x[3]]
    print(f"{f[-7:-5]} {d['species'][:6]} hour {d['hour']:4.1f} T.rex {math.hypot(k[4]-st[-1][4], k[5]-st[-1][5]) if st else 0:4.0f} m away, bold {an[tr]['bold']:.2f}: goes for the noise {g('over there')}, meat on the wind {g('meat on the wind')}, at the carcass {g('at the carcass')} min; {'; '.join(man[:4])}")
print(f"came {came} of {n}")
