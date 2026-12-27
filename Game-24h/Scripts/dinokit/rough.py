"""Stage 2b: quick skinned body.dmesh from the base volume, so that others can start.   python Scripts/dinokit/rough.py triceratops [--verts 40000]"""
import sys, os, json, argparse, importlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "species"), os.path.join(ROOT, "Tools")]
import mesh as M, skin, dmesh

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("species"); ap.add_argument("--verts", type=int, default=40000); a = ap.parse_args()
    sp = importlib.import_module(a.species); w = os.path.join(ROOT, "Work", "dinos", sp.FOLDER); d = np.load(os.path.join(w, "base.npz"))
    rig = json.load(open(os.path.join(ROOT, "Source_Assets", "dinos", sp.FOLDER, "rig.json")))
    P, T, src = M.acvd(d["P"], d["T"], a.verts, it=15); part = d["L"][src]; names = [str(n) for n in d["names"]]
    W = skin.weights(P, T, rig, sp, part, names); BI, BW = skin.pack(W)
    np.savez(os.path.join(w, "rough.npz"), P=P, T=T, W=W, L=part, names=np.array(names))
    hard = np.isin(part, [names.index(n) for n in ("horn", "nosehorn", "nail", "scute", "beak_up", "beak_low") if n in names])
    head = W[:, [i for i, b in enumerate(rig["bones"]) if b["name"] in ("head", "jaw")]].sum(1) > .5
    mt = np.where(hard[T].sum(1) >= 2, 2, np.where(head[T].sum(1) >= 2, 1, 0))
    col = np.where(hard[:, None], [.45, .36, .25], [.17, .145, .115]); uv = np.stack([P[:, 0] / 9 + .4, P[:, 2] / 9], 1)
    out = os.path.join(ROOT, "Source_Assets", "dinos", sp.FOLDER, "body.dmesh")
    dmesh.save(out, P, T, UV0=uv, COL=col, MAT=mt, materials=["Body", "Head", "Horn"], bones=rig["bones"], BI=BI, BW=BW, name="SK_" + sp.NAME, meta={"stage": "rough"}); print(out, len(P), len(T))
