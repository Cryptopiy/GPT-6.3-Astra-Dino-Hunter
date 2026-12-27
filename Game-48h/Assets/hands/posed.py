"""Poses the finished arms like a frame of a clip or like single grips and writes static meshes plus a -Shots file, so that the real
materials can be judged in the engine without the weapon code.
    from posed import Stage; st = Stage("name"); st.add("shot", rifle=6-vector, right=(H, q), left=(H, q), lift=0, ...); st.write(...)"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "solver"), str(HERE.parents[1] / "Tools"), str(HERE.parents[1] / "Assets/rifle")]
import clips as CL  # noqa: E402
import dmesh  # noqa: E402
import rig as RG  # noqa: E402
import scene as SC  # noqa: E402
import view as VW  # noqa: E402
from contact import ten  # noqa: E402
from rig import BUILD  # noqa: E402

DEV = "/Game/Dev/hands/"


def skin_all(arm, G):
    """Final mesh and normals under bone matrices G (component space)."""
    X = np.asarray(G) @ np.linalg.inv(arm.rig.G0)
    n = len(arm.P)
    v, nn = np.empty((n, 3)), np.empty((n, 3))
    N = arm.final["N"].astype(float)
    for a in range(0, n, 15000):
        T = np.einsum("nk,kij->nij", arm.W[a:a + 15000], X[:, :3])
        v[a:a + 15000] = np.einsum("nij,nj->ni", T[:, :, :3], arm.P[a:a + 15000]) + T[:, :, 3]
        nn[a:a + 15000] = np.einsum("nij,nj->ni", T[:, :, :3], N[a:a + 15000])
    return v, nn / np.linalg.norm(nn, axis=1, keepdims=True)


class Stage:
    def __init__(self, name):
        self.name, self.assets, self.shots = name, [], []
        self.arms = {s: SC.Arm(s) for s in "rl"}
        self.out = BUILD / "posed"

    def bones(self, side, rifle6, Hq, state="carry"):
        M = CL.mat6(rifle6)[0]
        H, q = Hq
        i = 0 if side == "r" else 1
        G = RG.fk_hand(self.arms[side].rig, ten(q[None]), ten((M @ H)[None])).cpu().numpy()
        return RG.arm_ik(self.arms[side].rig, G, [CL.SHOULDER[state][i]], [CL.POLE[state][i]])[0]

    def add(self, name, rifle6, right=None, left=None, state="carry", lift=0, slide=0, trigger=0, cart=None, cam=(0, 0, 0), rot=(0, 0, 0), shoulder=None, pole=None, **shot):
        """cam, rot: the first-person camera in the world of the shot; everything hangs on it."""
        import shots as RS
        spawn = []
        C = SC.pose_matrix(cam, rot)
        M = C @ CL.mat6(rifle6)[0]
        Rrot = [float(v) for v in rotator(M[:3, :3])]
        spawn += RS.spawn_rifle(M[:3, 3], Rrot, lift=lift * 60, slide=slide * 10, trigger=trigger * 7, rounds=3)
        if cart is not None:
            X = M @ cart
            spawn.append(dict(mesh=RS.DOC["parts"]["cartridge"]["mesh"], pos=X[:3, 3].round(4).tolist(), rot=[round(float(v), 4) for v in rotator(X[:3, :3])]))
        for side, Hq in (("r", right), ("l", left)):
            if Hq is None:
                continue
            G = Hq if isinstance(Hq, np.ndarray) else self.bones(side, rifle6, Hq, state)
            a = self.arms[side]
            v, n = skin_all(a, G)
            f = self.out / f"{self.name}_{name}_{side}.dmesh"
            dmesh.save(f, slots=["glove", "sleeve", "snap"], pos=v, nrm=n, uv0=a.uv, tri=a.t[:, ::-1], mat=a.m)
            S = side.upper()
            path = f"{DEV}SM_{self.name}_{name}_{S}"
            self.assets.append({"type": "mesh", "src": str(f.relative_to(RG.ROOT)).replace("\\", "/"), "path": path, "materials": {"glove": f"/Game/Rifle/Hands/MI_Glove{S}", "sleeve": f"/Game/Rifle/Hands/MI_Sleeve{S}", "snap": "/Game/Rifle/Hands/M_Snap"}, "collision": "none"})
            spawn.append(dict(mesh=path, pos=[float(x) for x in cam], rot=[float(x) for x in rot]))
        self.shots.append({"name": name, "pos": [float(x) for x in cam], "rot": [float(x) for x in rot], "fov": 75, "spawn": spawn, **shot})

    def write(self, studio=True, **top):
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / f"{self.name}_import.json").write_text(json.dumps({"assets": self.assets}, indent=1))
        doc = {"out": f"_scratch/hands/{self.name}", "studio": studio, "defaults": {"warm": 24}, **top, "shots": self.shots}
        (self.out / f"{self.name}_shots.json").write_text(json.dumps(doc, indent=1))
        print("python Tools/ue.py --project _wt/tools/DinoHunter cmdlet DinoImport -Manifest=" + str((self.out / f"{self.name}_import.json").relative_to(RG.ROOT)).replace("\\", "/"))


def rotator(R):
    """Matrix with axis columns -> pitch, yaw, roll of Unreal."""
    x, y, z = R[:, 0], R[:, 1], R[:, 2]
    p = np.degrees(np.arctan2(x[2], np.hypot(x[0], x[1])))
    yw = np.degrees(np.arctan2(x[1], x[0]))
    s, c = np.sin(np.radians(yw)), np.cos(np.radians(yw))
    ya = np.array([-s, c, 0])
    return p, yw, np.degrees(np.arctan2(z @ ya, y @ ya))
