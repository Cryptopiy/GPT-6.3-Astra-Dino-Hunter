"""What the motion solver needs to know about a model: skeleton, markers and the contact hull (support points of the skin per body part).

    python Scripts/dinoanim/measure.py <species> [folder with rig.json and body.dmesh]   -> Content/Data/dinos/<species>_rig.json   (<species>_calf: Source_Assets/dinos/<species>/calf)
RUN IT AGAIN whenever the model of a species changes its joints or its shape (run.py does it by itself when the source is newer).
Default folder: Source_Assets/dinos/<species>, else the stand-in Work/anim/standin/<species>. Metres, X forward, Y left, Z up.
Also prints the skin distances used for the lying pose (lie_hip, lie_chest) and the tail radius.
"""
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "Tools"))
import dmesh


def folder(sp):
    """<species> or <species>_calf"""
    d = ROOT / "Source_Assets/dinos" / sp
    if sp.endswith("_calf"): return ROOT / "Source_Assets/dinos" / sp[:-5] / "calf"
    return d if (d / "rig.json").exists() and (d / "body.dmesh").exists() else ROOT / "Work/anim/standin" / sp


def support(P, dirs,spacing=.05):
    if len(P) == 0: return []
    i = np.unique((P @ dirs.T).argmax(0)); Q = P[i]; keep = []
    size = np.linalg.norm(P.max(0) - P.min(0))
    for q in Q:
        if all(np.linalg.norm(q - k) > spacing * size for k in keep): keep.append(q)
    return keep


def dirs(n):
    i = np.arange(n) + .5; ph = np.arccos(1 - 2 * i / n); th = np.pi * (1 + 5 ** .5) * i
    return np.stack([np.cos(th) * np.sin(ph), np.sin(th) * np.sin(ph), np.cos(ph)], 1)


def main(sp, fd=None, output=None):
    fd = Path(fd) if fd else folder(sp); m = dmesh.load(str(fd / "body.dmesh")); names = [b["name"] for b in m["bones"]]; P = m["P"].astype(float); pos = {b["name"]: np.array(b["pos"]) for b in m["bones"]}
    dom = m["BI"][np.arange(len(P)), m["BW"].argmax(1)]; out = {}; par = [b["parent"] for b in m["bones"]]
    def owner(i):  # small bones belong to the body part they sit on
        n = names[i]
        if n.startswith(("eye", "lid")): return "head"
        if n.startswith(("finger", )): return "finger_" + n[-1]
        if n.startswith("sickle"): return "foot_" + n[-1]
        return n
    lab = np.array([owner(i) for i in range(len(names))])[dom]
    for n in np.unique(lab):
        if n == "root": continue
        Q = P[lab == n]; k = 14
        if n in ("hips", "spine_01", "spine_02", "spine_03", "spine_04", "belly"): k = 18
        if n == "head": k = 40
        if n.startswith(("tail", "neck")): k = 12
        if n.startswith(("toes", "finger", "foot", "hand")): k = 12
        # Broad rounded muscles also touch on their flanks. Sparse spherical
        # samples alone miss the lateral poles when the animal rolls.
        if n.startswith(("thigh","upperarm","lowerarm","shin")): k=55
        if n.startswith(("hand","finger","foot")): k=28
        axes=np.vstack((dirs(k),np.eye(3),-np.eye(3)))
        spacing=.05
        if sp=="ankylosaurus" and n.startswith(("hips","spine","belly","foot","hand","finger","toes","tail_","lowerarm","shin")):
            # Its wide belly can be the primary support on a bank. Sample
            # the full underside, including both lateral rows of claw tips.
            mesh=np.linspace(-.75,.75,12)
            extra=np.array([(u,v,-1.) for u in mesh for v in mesh])
            axes=np.vstack((axes,extra,dirs(45)))
            spacing=.018
        if sp=="ankylosaurus" and (n=="head" or n.startswith("neck_")):
            # The cheek flares well outside the line from muzzle to occiput.
            # Sample lateral contact too, especially the rear of the horn.
            axes=np.vstack((axes,dirs(384 if n=="head" else 124)))
            spacing=.012
        out[n] = [[round(float(v), 4 if sp=="ankylosaurus" else 3) for v in q] for q in support(Q,axes,spacing)]
    # Support envelope of the actual skinned digits over the toe roll.
    # This is deliberately separate from the coarser impact hull.
    # Resolve the underside of the snout separately. The sparse physics
    # shell is too coarse at the curved lower lip when drinking.
    pitch=np.deg2rad(np.arange(-10.,90.,4.))
    directions=np.vstack([np.column_stack((np.sin(pitch),np.full(len(pitch),bank),-np.cos(pitch))) for bank in (-.22,0.,.22)])
    for bone in ('jaw','head'):
        patch=P[lab==bone]
        if len(patch):
            ids=np.unique((patch@directions.T).argmax(0))
            out['chin_'+bone]=np.round(patch[ids],5).tolist()
    sole={}
    roll=np.radians(np.arange(0.,86.,2.5))
    axes=np.stack((np.sin(roll),np.zeros_like(roll),-np.cos(roll)),axis=1)
    for n in names:
        if not n.startswith(("finger_","toes_")):continue
        limb=m["BW"]*(m["BI"]==names.index(n))
        q=P[limb.sum(axis=1)>.72]
        if len(q)<12 or q[:,2].min()>.08:continue
        ref=q[np.unique(np.argmax(q@axes.T,axis=0))]
        sole[n]=np.round(ref,6).tolist()
    rj = json.load(open(fd / "rig.json")); f = Path(output) if output else ROOT / "Content/Data/dinos" / f"{sp}_rig.json"; f.parent.mkdir(parents=True, exist_ok=True)
    json.dump({"_source": str(fd.relative_to(ROOT)).replace("\\", "/"), "species": sp, "mass_kg": rj.get("mass_kg", 1000), "bones": [{"name": b["name"], "parent": b["parent"], "pos": b["pos"]} for b in rj["bones"]], "markers": rj["markers"], "hull": out, "sole": sole}, open(f, "w"))
    tr = P[np.isin(lab, ["hips", "spine_01", "spine_02", "belly"])]; ch = P[np.isin(lab, ["spine_03", "spine_04", "throat"])]; hz, cz = pos["thigh_l"][2], pos["upperarm_l"][2]
    print(sp, "points", sum(len(v) for k, v in out.items() if k[0] != "_"), "| belly bottom z %.2f chest bottom z %.2f -> lie_hip %.2f lie_chest %.2f" % (tr[:, 2].min(), ch[:, 2].min(), (hz - tr[:, 2].min()) / hz, (cz - ch[:, 2].min()) / cz), "| rad_tail %.3f" % ((lambda q: (q[:, 2].max() - q[:, 2].min()) / 2 / hz)(P[lab == "tail_02"])), "| %.2f x %.2f x %.2f m" % tuple(P.max(0) - P.min(0)))


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: a = ["triceratops", "parasaurolophus", "trex", "deinonychus", "pachycephalosaurus", "ankylosaurus", "gallimimus"]
    if len(a) == 2 and ("/" in a[1] or "\\" in a[1]): main(a[0], a[1])
    else:
        for s in a: main(s)
