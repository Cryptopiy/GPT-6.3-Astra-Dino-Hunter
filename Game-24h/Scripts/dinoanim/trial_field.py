"""Evaluate motion and planted contact on the decimated trial skin, before baking."""
import argparse,sys,json
from pathlib import Path
import numpy as np
import run,measure,sheet,sole_test
from trial_body import trial,dmesh

def field(sp,checks,tag,kw=None,save=False):
    geom=trial(sp)
    mesh=dmesh.load(str(geom/"body.dmesh"))
    feet={}
    fields={}
    scenes=run.SC()
    for key in checks:
        sc=scenes[key] if key in scenes else run.action_scenario(key[4:])
        d=run.run(sp,sc,"trial_"+key,kw,trial_body=geom)
        assert np.isfinite(d.X).all(),key
        m=sheet.metrics(d)
        rows=[]
        for i in range(d.nl):
            if i not in feet:feet[i]=sole_test.sole_vertices(mesh,i)
            rows.append(sole_test.metric(feet[i],d,i))
        if save:
            sheet.contact(d,"Work/handoff/"+tag+"_"+key+".jpg",view="side",
                    n=8,cols=4,size=(319,178),zoom=1.03)
        fields[key]={"motion":m,"sole":rows}
        items=lambda k: [round(float(r.get(k,0)),2) for r in rows]
        print(key,"skin Z",items("min_cm"),"high",items("supported_p95_cm"),"path",items("planted_path_max_cm"),"knees",np.round(m["knee_kink_deg"],1),"stretch",max(m["stretch_max"]),flush=True)
    (run.W/"results"/(tag+"_contacts.json")).write_text(json.dumps(fields,default=float,indent=2))
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("sp")
    ap.add_argument("tag")
    ap.add_argument("tests",nargs="*")
    ap.add_argument("--kv",default="{}")
    ap.add_argument("--pictures",action="store_true")
    a=ap.parse_args()
    field(a.sp,a.tests or ['walk','run','up','down','across','water'],a.tag,json.loads(a.kv),a.pictures)
