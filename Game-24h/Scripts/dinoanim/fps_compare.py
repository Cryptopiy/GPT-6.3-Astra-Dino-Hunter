"""Physical foot contacts and knee movement at the time steps used by captures.
All results come from the compiled motion solver.
"""
import json,numpy as np,sys
import run, sheet
def checks(sp,tag,tests):
 out={}
 for name in tests:
  res={}
  for hz in [20,24,30,45,60,90]:
   sc=run.action_scenario(name[4:]) if name.startswith('act_') else run.SC()[name]
   d=run.run(sp,dict(sc,dt=1./hz),'rates_'+name)
   m=sheet.metrics(d)
   assert np.isfinite(d.X).all()
   knee=np.array([leg['knee'] for leg in d.leg[:d.nl]])
   changes=np.abs(np.diff(knee))
   r=dict(plant=max(m['slip_cm']),depth=max(m['penetration_cm']),rotation=m['max_turn_deg_frame'][0],stretch=max(m['stretch_max']),
          knee95=round(float(np.percentile(changes,95)),2),knee=round(float(changes.max()),2),downs=sum(e['type']==0 for e in d.events),cpu_us=m['us'])
   res[hz]=r
  print(sp,name,"20/24/30/45/60/90", *(k+':'+','.join(str(r[k]) for r in res.values()) for k in ['plant','knee','downs','stretch','rotation']))
  out[name]=res
 path=run.ROOT/"Work/anim/results"/(sp+"_"+tag+"_rate.json");path.write_text(json.dumps(out,indent=2))
if __name__=="__main__":checks(sys.argv[1],sys.argv[2],sys.argv[3:] or ['walk','run','across'])
