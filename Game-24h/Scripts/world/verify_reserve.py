"""Compare Samples from Scripts/ue/reserve_check.py to source elevation and hydrology."""
from pathlib import Path
import numpy as np, json
d=json.loads(Path("Work/world/ue_test.json").read_text())
D=Path("Source_Assets/world")
h=np.load(D/"height.npy",mmap_mode="r"); m=np.load(D/"maps.npz")
r=np.asarray(d["land"]); a=np.asarray(d["world"]); i,j=np.array(d["I"]).T
good=r[:,0]>-1e6
err=(r[:,0]-h[i,j]*100)[good]
print("Actors",d["actors"])
print(f"Landscape {sum(good)}/{len(r)}. Error cm max abs {abs(err).max():.3f}, mean {err.mean():.3f}. Surface IDs",np.unique(r[:,1],return_counts=True))
i,j=np.array(d["J"]).T
print("Map error cm",np.max(abs(a[:,2]-h[::2,::2][i,j]*100)))
water=m["water_z"][i,j]; depth=m["depth"][i,j]; w=~np.isnan(water)&(depth>.02); dry=np.isnan(water)
print(f"Water in map {sum(a[w,3]>-1e5)}/{sum(w)} wet, {sum(a[dry,3]<-1e5)}/{sum(dry)} dry. Z error cm {np.max(abs(a[w,3]-water[w]*100)):.3f}. Depth error cm {np.max(abs(a[w,4]-depth[w]*100)):.3f}")
for k,n,s in [(7,"trail",100),(8,"shore",100),(9,"canopy",1)]:
    print(n, "max error",np.max(abs(a[:,k]-m[n][i,j]*s)))
