"""Quick sketch of a view without the game: ground by surface class, water, trunks, crowns, stones and logs of grove.f32.

    python Assets/trees/sketch.py out.jpg Meadow River "x,y,eye,pitch,yaw,fov" ...      about a second per view, run it from Game-48h after reserve.py
"""
import sys, json, numpy as np
from PIL import Image, ImageDraw
W='DinoHunter/Content/WorldData/'; J=json.load(open(W+'world.json')); N,M=J['height_res'],J['mask_res']; HF=(N-1)/2
H=np.fromfile(W+'height.r16','<u2').reshape(N,N).astype('f4')*J['height_scale_cm']/100+J['height_offset_cm']/100
wt=np.fromfile(W+'water.r16','<u2').reshape(M,M).astype('f4'); wat=np.where(wt>0,wt*J['height_scale_cm']/100+J['height_offset_cm']/100,-1e3)
S=np.fromfile(W+'surface.r8','u1').reshape(M,M); C=np.fromfile(W+'canopy.r8','u1').reshape(M,M); A=np.fromfile(W+'habitat_AspenSlope.r8','u1').reshape(M,M)
g=np.fromfile(W+'grove.f32','<f4').reshape(-1,7); cat=json.load(open(W+'grove.json'))['grove']
hi=np.array([c['high'] for c in cat]); ra=np.array([c['radius'] for c in cat]); kd=np.array([c['kind'] for c in cat]); asp=np.array(['aspen' in c['name'] for c in cat]); ln=np.array([c['length'] for c in cat])
CO=np.array([[70,55,35],[90,70,50],[105,130,55],[150,148,140],[120,118,115],[70,110,40],[190,175,130]],float)
def view(at,w=800,sticks=True):
    x,y,e,pi,ya,fov=at; h=w*9//16; f=w/2/np.tan(np.radians(fov/2)); 
    hz=lambda a,b:H[np.clip(b+HF,0,N-1).astype(int),np.clip(a+HF,0,N-1).astype(int)]
    ez=max(hz(x,y),wat[int((y+HF)/2),int((x+HF)/2)])+e
    im=np.zeros((h,w,3),float)+[150,180,215]; zb=np.full((h,w),1e9); top=np.full(w,h); u=(np.arange(w)-w/2+.5)/f
    c,s=np.cos(np.radians(ya)),np.sin(np.radians(ya)); hor=h/2+f*np.tan(np.radians(pi)); d=1.2
    cols=np.arange(w)
    while d<2600:
        px,py=x+d*(c-u*s),y+d*(s+u*c); j,i=np.clip((py+HF)/2,0,M-1).astype(int),np.clip((px+HF)/2,0,M-1).astype(int)
        z=hz(px,py); wa=wat[j,i]; isw=wa>z; z=np.maximum(z,wa)
        sy=np.clip(hor-(z-ez)/d*f,0,h).astype(int)
        lum=.8+.2*np.sin(z*3)
        col=np.where(isw[:,None],[60,110,140],CO[np.minimum(S[j,i],6)]*lum[:,None]*(1-.35*C[j,i,None]/255))
        col=col*np.exp(-d/2500)+np.array([150,180,215])*(1-np.exp(-d/2500))
        for q in np.nonzero(sy<top)[0]:
            im[sy[q]:top[q],q]=col[q]; zb[sy[q]:top[q],q]=d; top[q]=sy[q]
        d*=1.004; d+=.01
    I=Image.fromarray(im.clip(0,255).astype('u1')); D=ImageDraw.Draw(I)
    if sticks:
        dx,dy=g[:,0]/100-x,g[:,1]/100-y; a=dx*c+dy*s; b=dy*c-dx*s; ok=(a>.8)&(a<420)&(abs(b)<a*w/2/f*1.1); ids=np.nonzero(ok)[0]; ids=ids[np.argsort(-a[ids])]
        for q in ids:
            k=int(g[q,5]); sc=g[q,4]; X=w/2+b[q]/a[q]*f; z0=hor-(g[q,2]/100-ez)/a[q]*f; hh=hi[k]*sc/a[q]*f; r=max(.5,ra[k]*sc/a[q]*f)
            if not(0<=X<w) : 
                if a[q]>12: continue
            yy=int(np.clip(z0-hh*.3,0,h-1)); xx=int(np.clip(X,0,w-1))
            if kd[k]>=3:
                if a[q]<120:
                    if ln[k]:
                        t=np.radians(g[q,3]-ya); L=ln[k]*sc/2; pts=[]
                        for sg in(-1,1):
                            aa,bb=a[q]+sg*L*np.cos(t),b[q]+sg*L*np.sin(t); aa=max(aa,.6); pts.append((w/2+bb/aa*f,hor-(g[q,2]/100+.3-ez)/aa*f))
                        D.line(pts,fill=(170,160,150),width=int(max(2,2*r)))
                    else: D.ellipse((X-r,z0-hh,X+r,z0+hh*.3),fill=(120,120,125),outline=(60,60,60))
                continue
            if zb[yy,xx]<a[q]*.97: continue
            fd=np.exp(-a[q]/400); tc=(200,195,170) if asp[k] else (70,45,30); cc=(110,150,50) if asp[k] else (30,60,40)
            cr=cat[k]['crown']*sc/a[q]*f; b0=.4 if asp[k] else (.35 if hi[k]>25 else .1)
            if a[q]>9: D.polygon([(X-cr,z0-hh*b0),(X+cr,z0-hh*b0),(X+(cr*.7 if asp[k] else 0),z0-hh),(X-(cr*.7 if asp[k] else 0),z0-hh)],fill=tuple(int(v*fd+130*(1-fd)) for v in cc))
            D.rectangle((X-r,z0-hh*(b0 if a[q]>9 else 1),X+r,z0),fill=tc)
    return I
if __name__=='__main__':
    ims=[]
    for a in sys.argv[2:]:
        if ',' in a: ims.append((a,view([float(v) for v in a.split(',')])))
        else:
            v=next(v for v in J['views'] if v['name']==a); X,Y=v['pos'][0]/100,v['pos'][1]/100
            e=v['pos'][2]/100-H[int(round(Y+HF)),int(round(X+HF))]; ims.append((a,view([X,Y,e,v['rot'][0],v['rot'][1],v['fov']])))
    R=(len(ims)+1)//2; s=Image.new('RGB',(1610,R*465))
    for i,(t,m) in enumerate(ims): s.paste(m,(i%2*805,i//2*465+14)); ImageDraw.Draw(s).text((i%2*805+4,i//2*465+1),t)
    s.save(sys.argv[1],quality=88)
