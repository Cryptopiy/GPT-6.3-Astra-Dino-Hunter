"""Rifle and hands seen by the player, drawn offline in 0.1 s from the exported clips: poses can be judged without starting the game.

    from preview import Kit;  k = Kit();  img = k.view(pose, clip="slide", t=.5, lift=1, travel=.5)
pose = [ocular x,y,z cm in view space, pitch, yaw, roll] exactly as FPose in HunterPawn.cpp."""
import ctypes as C, json, os, subprocess, sys
from pathlib import Path
import numpy as np, cv2
from scipy.spatial.transform import Rotation as R
sys.path[:0] = ["Tools", "Scripts/fp"]
import dmesh
D = Path(__file__).absolute().parents[2]; W = D / "Work/fp"
def _dll():
    src, out = D / "Scripts/fp/preview.cpp", W / "preview.dll"
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        VC = Path("C:/Program Files/Microsoft Visual Studio/18/Community/VC/Tools/MSVC/14.51.36231"); K = Path("C:/Program Files (x86)/Windows Kits/10"); v = "10.0.26100.0"; j = lambda a: ";".join(map(str, a))
        env = dict(os.environ, TEMP=str(W), TMP=str(W), INCLUDE=j([VC / "include"] + [K / "Include" / v / x for x in ("ucrt", "um", "shared")]), LIB=j([VC / "lib/x64", K / "Lib" / v / "ucrt/x64", K / "Lib" / v / "um/x64"]))
        subprocess.run([VC / "bin/Hostx64/x64/cl.exe", "/nologo", "/std:c++20", "/O2", "/fp:fast", "/EHsc", "/LD", src, f"/Fo{W}/preview.obj", f"/Fe{out}", "/link", f"/IMPLIB:{W}/preview.lib"], check=True, cwd=D, env=env)
    return C.CDLL(str(out))
_d = _dll(); _p = lambda a: a.ctypes.data_as(C.c_void_p); S = np.array([1., -1, 1])
def q2(q): return np.array([-q[1], q[2], -q[3], q[0]])                     # file wxyz -> UE xyzw (mirror Y)
def mat(p):
    r = R.from_euler("ZYX", [p[4], -p[3], -p[5]], degrees=True).as_matrix(); return r, np.array(p[:3]) - r @ [-.3, 0, 8.78]
def look(eye, at, up=(0, 0, 1)):
    """camera given in rifle space (cm), usable as pose"""
    e = np.array(eye, float); f = np.array(at, float) - e; f /= np.linalg.norm(f); r = np.cross(up, f); r /= np.linalg.norm(r); m = np.stack([f, r, np.cross(f, r)]); return m, -m @ e
unit = lambda a: a / max(1e-9, np.linalg.norm(a))
def between(a, b): return R.from_quat(np.r_[np.cross(a, b), 1 + a @ b])
class Kit:
    def __init__(s, tex=1024):
        s.tex = {}
        for m, f in dict(M_Rifle_Wood="rifle/rifle_wood", M_Rifle_Metal="rifle/rifle_metal", M_Rifle_Scope="rifle/rifle_scope", M_Glove="hands/T_Glove", M_Sleeve="hands/T_Sleeve", M_Rifle_Brass="rifle/rifle_cartridge").items():
            s.tex[m] = np.ascontiguousarray(cv2.resize(cv2.imread(f"Source_Assets/{f}_C.png"), (tex, tex), interpolation=cv2.INTER_AREA)[..., ::-1])
        s.tex["lens"] = np.full((tex, tex, 3), 12, np.uint8); s.ts = tex
        def load(f):
            m = dmesh.load(f"Source_Assets/{f}.dmesh"); m["P"] = np.float32(m["P"] * 100 * S); m["N"] = np.float32(m["N"] * S); m["UV0"] = np.ascontiguousarray(m["UV0"], np.float32); return m
        s.rifle, s.arms, s.round, s.shell = load("rifle/rifle"), load("hands/arms"), load("rifle/cartridge"), load("rifle/case")
        s.rb = [b["name"] for b in s.rifle["bones"]]; s.ro = np.array([np.array(b["pos"]) * 100 * S for b in s.rifle["bones"]])
        B = s.arms["bones"]; s.par = [b["parent"] for b in B]; s.nm = [b["name"] for b in B]; s.H0 = np.array([np.array(b["pos"]) * 100 * S for b in B]); s.R0 = R.from_quat(np.array([q2(b["quat"]) for b in B]))
        s.load()
        m0 = s.arms; bi, bw = m0["BI"].astype(int), m0["BW"]; s.W = np.zeros((len(m0["P"]), len(B)), np.float32)
        for k in range(bi.shape[1]): np.add.at(s.W, (np.arange(len(bi)), bi[:, k]), bw[:, k])
    def load(s): s.data = json.load(open("Content/Data/fp/performance.json"))
    def key(s, clip, t):
        v = s.data["clips"][clip]; f = np.clip(t, 0, 1) * (len(v) - 1); i = min(int(f), len(v) - 1); a = np.array(v[i]); b = np.array(v[min(i + 1, len(v) - 1)]); u = f - i
        qa = R.from_quat(a[3:-5].reshape(-1, 4)); qb = R.from_quat(b[3:-5].reshape(-1, 4)); return [a[:3] * (1 - u) + b[:3] * u, qa * R.from_rotvec((qa.inv() * qb).as_rotvec() * u), a[-5:] * (1 - u) + b[-5:] * u]
    def loose(s, clip, t):
        v = s.data["loose"][clip]; f = np.clip(t, 0, 1) * (len(v) - 1); i = int(f); a = np.array(v[i]); b = np.array(v[min(i + 1, len(v) - 1)]); qb = b[3:] if a[3:] @ b[3:] > 0 else -b[3:]; return a[:3] * (1 - f + i) + b[:3] * (f - i), R.from_quat(a[3:] * (1 - f + i) + qb * (f - i))
    def fit(s, key, cam, x, left, blend, aim=None):
        """same as FHand::FitSleeve"""
        if blend <= 0: return key
        P, Q, M = key; q = [Q[i] for i in range(len(Q))]; c = R.from_matrix(cam); Up = c * q[0]; Lo = Up * q[1]; Ha = Lo * q[3]; U = Up.apply([1, 0, 0]); L = Lo.apply([1, 0, 0]); Wr = cam @ P + x + U * 29.2 + L * 26.8
        A, T, k = s.elbow(Wr, left) if aim is None else aim(Wr, left)
        g = unit(Wr - A); nl = unit(L + (g - L) * k * blend); E = Wr - nl * 26.8; T = T(E); up = unit(E - T); fore = between(L, nl) * Lo; arm = between(U, up) * Up
        arm = Up * R.from_rotvec((Up.inv() * arm).as_rotvec() * blend); q[0] = c.inv() * arm; q[1] = arm.inv() * fore; q[3] = fore.inv() * Ha
        return [cam.T @ (E - arm.apply([1, 0, 0]) * 29.2 - x), R.concatenate(q), M]
    @staticmethod
    def elbow(W, left):
        A = np.array([.31 * W[0], -20, min(-56, -.68 * W[0] - 20)]) if left else np.array([8., 34, -46])
        return A, (lambda E: np.array([-5, -19 if left else 17, min(-18, -1.4 * E[0] - 2) if left else min(-30, -.55 * E[0] - 6)])), .75 if left else .6
    def skin(s, right, left):
        n = len(s.nm); A = [None] * n; T = np.zeros((n, 3)); loc = {}
        for k, suf in ((left, "_l"), (right, "_r")):
            for i, b in enumerate(s.data["bones"]): loc[s.nm.index(b + suf)] = (k[1][i], k[0] if i == 0 else None)
        P = s.arms["P"].copy()
        for k, suf in ((left, "_l"), (right, "_r")):
            for w, m in zip(k[2], s.data["morphs"]):
                if abs(w) > 1e-3: P += np.float32(w * s.arms["MORPH_" + m + suf] * 100 * S)
        for i in range(n):
            p = s.par[i]; r0 = s.R0[i] if p < 0 else s.R0[p].inv() * s.R0[i]; t0 = s.H0[i] if p < 0 else s.R0[p].inv().apply(s.H0[i] - s.H0[p])
            if i in loc: r0 = loc[i][0]; t0 = t0 if loc[i][1] is None else loc[i][1]
            A[i] = r0 if p < 0 else A[p] * r0; T[i] = t0 if p < 0 else T[p] + A[p].apply(t0)
        M = np.array([(A[i] * s.R0[i].inv()).as_matrix() for i in range(n)]); d = T - np.einsum("bij,bj->bi", M, s.H0); X = (s.W @ M.reshape(n, 9)).reshape(-1, 3, 3)
        return np.float32(np.einsum("vij,vj->vi", X, P) + s.W @ d), np.float32(np.einsum("vij,vj->vi", X, s.arms["N"]))
    def view(s, pose, clip="grip", t=0., lift=0., travel=0., fov=66., size=(960, 540), loose=None, fit=(1., 0.), chamber=None, aim=None, bg=None, hand=None):
        cam, x = mat(pose) if not isinstance(pose, tuple) else pose; w, h = size; f = w * .5 / np.tan(np.radians(fov) / 2)
        out = np.zeros((h, w, 3), np.uint8); out[:] = (118, 132, 128) if bg is None else 0
        if bg is not None: out[:] = bg
        Z = np.zeros((h, w), np.float32)
        def draw(m, P, N, mats):
            P = np.float32(P @ cam.T + x); N = np.float32(N @ cam.T)
            for i, name in enumerate(m["materials"]):
                T = np.ascontiguousarray(m["T"][m["MAT"] == i], np.int32)
                if not len(T): continue
                tex = s.tex.get(name, s.tex["lens"]); g, mt = dict(M_Rifle_Wood=(60, 0), M_Rifle_Metal=(40, 1), M_Rifle_Scope=(22, 0), M_Rifle_Brass=(50, 1)).get(name, (6, 0))
                _d.raster(len(T), _p(T), _p(P), _p(N), _p(m["UV0"]), _p(tex), s.ts, C.c_float(g), C.c_float(mt), w, h, C.c_float(f), _p(Z), _p(out))
        P, N = s.rifle["P"].copy(), s.rifle["N"].copy(); b = s.rifle["BI"][:, 0]; i = s.rb.index("bolt"); q = R.from_rotvec([np.radians(66 * lift), 0, 0]).as_matrix(); v = b == i
        P[v] = (P[v] - s.ro[i]) @ q.T + s.ro[i]; N[v] = N[v] @ q.T; v = np.isin(b, [i, s.rb.index("shroud"), s.rb.index("firing_pin")]); P[v] -= np.float32([10.8 * travel, 0, 0]); draw(s.rifle, P, N, 0)
        r = hand or s.key(clip, t); r = s.fit(r, cam, x, False, fit[1], aim); l = s.fit(s.key("support", 0), cam, x, True, fit[0], aim); draw(s.arms, *s.skin(r, l), 0)
        if loose: p, q = s.loose(*loose); q = q.as_matrix(); draw(s.round, np.float32(s.round["P"] @ q.T + p), np.float32(s.round["N"] @ q.T), 0)
        if chamber: m = dict(live=s.round, case=s.shell)[chamber]; draw(m, m["P"] + np.float32([24.68 - 10.8 * travel, 0, 4.5]), m["N"], 0)
        return out
def sheet(ims, path, cols=4, labels=None):
    for i, a in enumerate(ims): cv2.putText(a, str(labels[i] if labels else i), (6, 18), 0, .5, (255, 255, 255), 1)
    while len(ims) % cols: ims.append(np.zeros_like(ims[0]))
    cv2.imwrite(path, np.vstack([np.hstack(ims[i:i + cols]) for i in range(0, len(ims), cols)])[..., ::-1])
if __name__ == "__main__":
    import time; k = Kit(); t = time.time(); hip = [45.08 - 12.77 * .3 + .28, 21.25 + 3.17 * .3, -5.2, 0, -11.4, -8.4]; work = [42.8, -6, -.6, 13.3, 44, -7]
    sheet([k.view(hip), k.view(work, "turn", 1, 1, 0, fit=(1, 1)), k.view(work, "slide", 1, 1, 1, fit=(1, 1)), k.view(work, "press", .5, 1, 1, fit=(1, 1), loose=("press", .5))], "Work/fp/pv0.png", 2); print(time.time() - t)
