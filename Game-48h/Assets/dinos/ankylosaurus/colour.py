"""albedo of the finished textures against the sheets, sRGB 0..255: mean and percentiles of the luminance"""
import sys; from pathlib import Path
R=Path(__file__).resolve().parents[3]; sys.path[:0]=[str(R/"Assets"),str(R/"Tools")]
import numpy as np,cv2,dmesh
from dinokit import look,sheet_mask
from dinos.ankylosaurus.sculpt import D
tag=sys.argv[1] if len(sys.argv)>1 else ""
sheet="old_side" if tag else "ankylosaurus_stand"
h,a=dmesh.load(R/f"Assets/build/dinos/ankylosaurus/SK_Ankylosaurus{tag}_LOD0.dmesh")
v=a["pos"]/100*[1,-1,1]; t=a["tri"]; mat=a["mat"]; uv=a["uv0"]
s,o=(.004535,(954.,714.)) if tag else (.004412,(954.,713.))
pv=look.project(v.astype("f"),look.camera("side"),s,o)
from dinokit import native
im=cv2.imread(str(R/f"References/dinos/ankylosaurus/{sheet}.png")); H,W=im.shape[:2]
tri,b,z=native.raster(pv,t.astype("i4"),W,H); m=tri>=0
out=np.zeros((H,W,3),"f"); mt=np.full((H,W),9)
T=[cv2.imread(str(R/f"Assets/build/dinos/ankylosaurus/T_Ankylosaurus{tag}_{n}_D.png")) for n in ("Head","Body","Mouth")]
k=tri[m]; U=(uv[t[k]]*b[m][...,None]).sum(1); M=mat[k]; c=np.zeros((len(k),3),"f")
for i in range(3):
    f=M==i; A=cv2.resize(T[i],None,fx=.25,fy=.25,interpolation=cv2.INTER_AREA) if i<2 else T[i]
    q=U[f]*[A.shape[1],A.shape[0]]; c[f]=A[np.clip(q[:,1].astype(int),0,len(A)-1),np.clip(q[:,0].astype(int),0,A.shape[1]-1)]
out[m]=c; mask=m&sheet_mask.mask(sheet_mask.load(R/f"References/dinos/ankylosaurus/{sheet}.png"))
dy=-25 if tag else 0
for n,(x0,y0,x1,y1) in dict(back=(450,280+dy,900,330+dy),plates=(615,310+dy,680,340+dy),flank=(560,430,840,500),belly=(550,565,820,600),head=(70,400+dy,200,490+dy),beak=(35,450+dy,60,490+dy),leg=(390,560,460,680),club=(1535,400+dy,1620,490+dy),tail=(1100,370+dy,1400,470+dy)).items():
    f=np.zeros((H,W),bool); f[y0:y1,x0:x1]=1; f&=mask
    L=lambda I: I[f]@[.114,.587,.299]
    p=lambda I: (I[f].mean(0)[::-1].round().astype(int).tolist(),np.percentile(L(I),(10,50,90)).round().astype(int).tolist())
    print(f"{n:7}",'sheet',*p(im.astype("f")),' albedo',*p(out))
cv2.imwrite(str(R/f"_scratch/ankylo/albedo{tag}.jpg"),np.vstack([im,np.where(m[...,None],out,im)])[180:])
