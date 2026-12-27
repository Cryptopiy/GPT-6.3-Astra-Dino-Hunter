"""Camera registration utilities and hidden-surface tiles shared by species."""
import numpy as np


def projection(view,key,anchors,zone,gain=1.,outline=True,**kw):
    axis,scale,origin = view
    return dict(sheet=key,cam=axis,scale=scale,origin=origin,marks=anchors,zone=zone,gain=gain,outline=outline,**kw)


def profile(drawing,points):
    return [(drawing.point(x,y),dest[0] if dest else (x,y)) for x,y,*dest in points]


def bilateral(center,points):
    return [([x,sign*y,z],(center+sign*(u-center),v))
            for (x,y,z),(u,v) in points for sign in (-1,1)]


def tiled_skin(j,patch,metres,belly=None):
    """Triplanar high-frequency fallback for surfaces hidden in all views.
    Only normalised detail is used. Large markings come from the closest skin.
    """
    import cv2
    from dinokit import prep,sheets
    root = sheets.ROOT/"References"/"dinos"/j.species
    def load(path,size):
        data = cv2.imread(str(root/path))
        assert data is not None, path
        tile = cv2.resize(data,(1024,1024),interpolation=cv2.INTER_AREA)
        edge = cv2.copyMakeBorder(tile,128,128,128,128,cv2.BORDER_WRAP)
        h1,h2,_,pg = prep.maps(edge,np.ones(edge.shape[:2],bool),size/1024)
        crop = slice(128,-128)
        low = cv2.GaussianBlur(edge.astype(np.float32)/255,(0,0),35)
        albedo = (edge.astype(np.float32)/255/np.maximum(low,.01))[crop,crop]
        maps = np.dstack((albedo,h1[crop,crop],h2[crop,crop],pg[crop,crop])).astype(np.float32)

        def sample(x,y):
            K = 8192
            n = len(x)
            uv = lambda q: np.pad(((q/size)%1 * 1024).astype(np.float32),(0,(-n)%K)).reshape(-1,K)
            X,Y = uv(x),uv(y)
            return np.hstack([cv2.remap(maps[...,s:s+3],X,Y,cv2.INTER_LINEAR,
                                         borderMode=cv2.BORDER_WRAP).reshape(-1,3)[:n] for s in (0,3)])

        def apply(q,w):
            return sum(sample(q[:,a],q[:,b])*w[:,i:i+1] for i,(a,b) in enumerate(((1,2),(0,2),(0,1))))
        return apply
    top = load(patch,metres)
    lower = load(*belly) if belly else None

    def tiles(p,n):
        w = np.abs(n)**6
        w /= np.maximum(w.sum(1,keepdims=True),1e-8)
        q = p + .041*np.sin(p[:,[1,2,0]]*3.1+p[:,[2,0,1]]*2.7)
        o = top(q,w)
        if lower:
            under = np.clip((-n[:,2]-.1)*2,0,1)*np.clip((p[:,2]-.05)/.3,0,1)
            o += under[:,None]*(lower(q,w)-o)
        return o[:,:3],o[:,3],o[:,4],o[:,5]*.5
    return tiles
