"""The eight down tufts of gallimimus_tufts.png as a strand map: the colour of the coat comes from the skin below, so that the marks of the
sheets stay where they are painted. R = brightness of the strand against its tuft, G = slope across the strand, B = slow variation, A = cover.

    python Assets/dinos/gallimimus/tufts.py      ->  Assets/build/dinos/gallimimus/T_Gallimimus_Tufts.png and tufts.json (boxes)
"""
import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT/"References/dinos/gallimimus/gallimimus_tufts.png"
OUT = ROOT/"Assets/build/dinos/gallimimus"


def main():
    im = cv2.imread(str(SRC),cv2.IMREAD_UNCHANGED).astype(np.float32)/255
    a = im[...,3]
    solid = (a>.45).astype(np.uint8)
    n,lab,stat,_ = cv2.connectedComponentsWithStats(cv2.dilate(solid,np.ones((9,9),np.uint8)))
    big = sorted([k for k in range(1,n) if stat[k,4]>5000],key=lambda k: stat[k,0])
    assert len(big)==8,len(big)
    lum = im[...,:3]@np.array([.114,.587,.299],np.float32)
    out = np.zeros((*a.shape,4),np.float32)
    out[...,:3] = .5
    boxes = []
    for k in big:
        m = (lab==k)*np.clip((a-.10)/.55,0,1)
        w = cv2.GaussianBlur(m,(0,0),26)+1e-4
        lo = cv2.GaussianBlur(lum*m,(0,0),26)/w
        w2 = cv2.GaussianBlur(m,(0,0),5)+1e-4
        mid = cv2.GaussianBlur(lum*m,(0,0),5)/w2
        mean = (lum*m).sum()/m.sum()
        det = np.clip(lum/np.maximum(mid,.02),.45,1.9)
        gx = cv2.Sobel(cv2.GaussianBlur(np.where(m>.02,det,1),(0,0),1.1),cv2.CV_32F,1,0,ksize=3)
        sel = lab==k
        # single hairs vanish at three metres: the locks of several hairs carry the contrast
        wl = cv2.GaussianBlur(m,(0,0),3.2)+1e-4
        lock = cv2.GaussianBlur(lum*m,(0,0),3.2)/wl/np.maximum(lo,.02)
        out[sel,0] = np.clip(.5*(lum/np.maximum(lo,.02))**.55*np.maximum(lock,.05)**1.9,0,1)[sel]
        out[sel,1] = np.clip(.5+gx*.42,0,1)[sel]
        out[sel,2] = np.clip(lo/mean*.5,0,1)[sel]
        out[...,3] = np.maximum(out[...,3],m)
        ys,xs = np.where((a>.3)&sel)
        # the straight cut of the roots dissolves strand by strand, or the coat looks like shingles
        y0,y1 = ys.min(),ys.max()
        h = np.clip((y1-np.arange(a.shape[0]))/(.30*(y1-y0)),0,1)[:,None]
        fade = np.clip((h-.75*(1-np.clip(det-.55,0,1)))/.35,0,1)
        out[...,3] = np.where(sel,out[...,3]*fade,out[...,3])
        boxes.append([int(xs.min())-2,int(xs.max())+3,int(ys.min())-2,int(ys.max())-6])
    OUT.mkdir(parents=True,exist_ok=True)
    cv2.imwrite(str(OUT/"T_Gallimimus_Tufts.png"),(out*255+.5).astype(np.uint8))
    (OUT/"tufts.json").write_text(json.dumps(dict(size=[a.shape[1],a.shape[0]],boxes=boxes)))
    print(boxes)


if __name__=="__main__":
    main()
