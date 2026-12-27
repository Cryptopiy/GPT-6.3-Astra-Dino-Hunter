"""Seconds instead of a game start: draws a set as points (ground, water, trunks, logs, stones, plants of the set, animals) from its camera.
python: from preview import draw; draw(set_dict, "out.png")"""
import sys, json, glob; from pathlib import Path
import numpy as np
from setkit import ROOT, H, D, TYPES, forestio
sys.path.insert(0, str(ROOT / "Tools")); import dmesh
_M = {}
BASE = forestio.load(str(ROOT / "Content/Data/forest.dfor"))
_idx = {p.stem.lower(): p for d in ("ground/mesh", "plants", "ground") for p in (ROOT / "Source_Assets" / d).glob("*.dmesh")}


def verts(name, n):
    k = name.lower().replace("sm_", "")
    if k not in _M:
        f = _idx.get(k) or _idx.get("sm_" + k) or _idx.get(k.replace("_moss", "")) or _idx.get(k.replace("log_mossy_a", "log_mossy_c"))
        if f is None: _M[k] = None
        else:
            m = dmesh.load(str(f)); p = np.asarray(m["P"] if isinstance(m, dict) else m[0], np.float32).reshape(-1, 3); _M[k] = p[np.random.default_rng(0).permutation(len(p))[:30000]] * [1, -1, 1]
    p = _M[k]; return None if p is None else p[:n]


def animal(species):
    k = "an_" + species
    if k not in _M:
        d = ROOT / "Source_Assets/dinos" / species.lower(); f = sorted(d.glob("*.dmesh"), key=lambda q: -q.stat().st_size); m = dmesh.load(str(f[0])); p = np.asarray(m["P"] if isinstance(m, dict) else m[0], np.float32).reshape(-1, 3); _M[k] = p[np.random.default_rng(0).permutation(len(p))[:60000]] * [1, -1, 1]
    return _M[k]


def rotq(q, v):  # q xyzw
    u, w = q[:3], q[3]; t = 2 * np.cross(u, v); return v + w * t + np.cross(u, t)


def draw(S, out, w=1000, height=562, key=0):
    K = S["camera"]["keys"][key]; c = np.array(K["pos"]) / 100; c[2] += H(c[None, :2])[0] if S["camera"].get("height") == "ground" else 0
    pit, yaw = K["rot"][0], K["rot"][1]; a, b = np.radians(yaw), np.radians(pit); f = np.array([np.cos(a) * np.cos(b), np.sin(a) * np.cos(b), np.sin(b)]); r = np.array([-np.sin(a), np.cos(a), 0]); u = np.cross(f, r); F = w / 2 / np.tan(np.radians(K["fov"] / 2))
    img = np.full((height, w, 3), 235, np.uint8); L = []
    def add(P, col, s=1):
        q = P - c; z = q @ f; m = z > .15; z = z[m]; x = (w / 2 + F * (q[m] @ r) / z); y = (height / 2 - F * (q[m] @ u) / z); k = (x > -4) & (x < w + 4) & (y > -4) & (y < height + 4); fog = np.exp(-z[k] / 90)[:, None]; col = np.asarray(col, float); col = col[m][k] if col.ndim == 2 else col
        L.append((z[k], x[k], y[k], np.clip(np.asarray(col) * fog + 225 * (1 - fog), 0, 255) * np.ones((k.sum(), 3)), np.maximum(s, np.minimum(7, F * .012 * s / z[k])).astype(int)))
    R = np.random.default_rng(1); rr = 1.0 + 150 * R.random(260000) ** 2.2; an = a + np.radians(K["fov"] * .62) * (2 * R.random(len(rr)) - 1); P = np.stack([c[0] + rr * np.cos(an), c[1] + rr * np.sin(an)], 1); z = H(P); d = D(P)
    dry = d < .02; g = 105 + 40 * np.sin(z * 25); add(np.stack([P[dry, 0], P[dry, 1], z[dry]], 1), np.stack([g[dry], g[dry] * .85, g[dry] * .6], 1), 3); add(np.stack([P[~dry, 0], P[~dry, 1], z[~dry] + d[~dry]], 1), (70, 120, 200), 3)
    def inst(t, data, clear):
        p = data["p"]; near = np.hypot(p[:, 0] - c[0], p[:, 1] - c[1]) < 160
        for i in np.flatnonzero(near):
            q = p[i]; dd = np.hypot(q[0] - c[0], q[1] - c[1])
            if any(np.hypot(q[0] - e[0], q[1] - e[1]) < e[2] and (len(e) < 4 or e[3] in t["name"]) for e in clear): continue
            if (q[:2] - c[:2]) @ f[:2] < -9: continue
            s = float(data["s"][i]); Q = data["q"][i] / 32767.; n = t["name"]; lie = n.startswith(("log", "drift", "snag_f", "boulder", "stone", "giant", "ledge", "branch", "cobble")) or "SM_" in n
            if lie:
                if dd > 60: continue
                v = verts((t["meshes"].get("leaf") or "").split("/")[-1], int(np.clip(60000 / max(dd, 2), 300, 30000)))
                if v is None: continue
                col = (110, 75, 45) if n.startswith(("log", "drift", "snag", "branch")) else (150, 150, 155) if n.startswith(("boul", "ston", "gian", "ledg", "cob")) else (40, 130, 40); add(rotq(Q, v * s) + q, col, 1)
            elif t.get("capsules"):
                rad = t["capsules"][0]["r"] * s; ht = t["capsules"][0]["b"][2] * s * 2.2; m = int(np.clip(26000 / max(dd, 2), 150, 9000)); hh = ht * R.random(m) ** 1.5; an = 2 * np.pi * R.random(m); rx = rad * (1 - .3 * hh / ht) * (1 + .5 * np.exp(-hh / .5)); col = np.outer(60 + 50 * (.5 - .5 * np.cos(an * 9)), (.95, .8, .65)) if not n.startswith("aspen") else (215, 215, 205); add(np.stack([q[0] + rx * np.cos(an), q[1] + rx * np.sin(an), q[2] + hh], 1), col, 2)
                if n.startswith(("fir_y", "fir_e", "cedar_y", "aspen")): m //= 2; hh = R.random(m); base = .35 if n.startswith("aspen") else .08; add(np.stack([*(q[:2, None] + (1 - hh) * ht * .2 * np.sqrt(R.random(m)) * np.stack([np.cos(6.28 * R.random(m)), np.sin(6.28 * R.random(m))])), q[2] + ht * (base + hh * (1 - base))], 1), (170, 190, 60) if n.startswith("aspen") else (45, 90, 45), 2)
            else:
                m = int(np.clip(9000 / max(dd, 2), 60, 3000)); hh = 2.2 * s * R.random(m); an = 6.28 * R.random(m); add(np.stack([q[0] + .9 * s * np.sqrt(R.random(m)) * np.cos(an), q[1] + .9 * s * np.sqrt(R.random(m)) * np.sin(an), q[2] + .3 + hh], 1), (120, 180, 60), 1)
    clear = S.get("clear", [])
    for t in BASE: inst(t, t["data"], clear)
    if S.get("forest"):
        for t in forestio.load(str(ROOT / "Content" / S["forest"])): inst(t, t["data"], [])
    for e in S.get("tracks", []):
        y = np.radians(e["yaw"]); q = np.array([[e["pos"][0] + e["length"] / 200 * (x * np.cos(y + o) ), e["pos"][1] + e["length"] / 200 * (x * np.sin(y + o))] for o in (-.5, 0, .5) for x in np.linspace(-1, 1, 200)]); add(np.column_stack([q, H(q) + .01]), (30, 20, 200), 3)
    for e in S.get("animals", []):
        v = animal(e["species"]); size = e.get("size", 1) * (.45 if e.get("age") == "calf" else 1); y = np.radians(e["yaw"]); p = e["pos"]; zz = H(np.array([p]))[0] + e.get("_z", 0)
        w0 = v * size; W = np.stack([p[0] + w0[:, 0] * np.cos(y) - w0[:, 1] * np.sin(y), p[1] + w0[:, 0] * np.sin(y) + w0[:, 1] * np.cos(y), zz + w0[:, 2]], 1); add(W, np.outer(120 + 60 * np.clip(v[:, 2] / v[:, 2].max(), 0, 1), (1, .55, .45)), 1)
    z, x, y, col, s = [np.concatenate([l[i] for l in L]) for i in range(5)]; o = np.argsort(-z); x, y, col, s = x[o].astype(int), y[o].astype(int), col[o].astype(np.uint8), s[o]
    zb = np.full((height, w), 1e9, np.float32); z = z[o]
    for k in range(int(s.max()) + 1):
        for j in range(int(s.max()) + 1):
            m = (s > k) & (s > j); X, Y = x[m] + k - s[m] // 2, y[m] + j - s[m] // 2; g = (X >= 0) & (X < w) & (Y >= 0) & (Y < height); X, Y, C, Zz = X[g], Y[g], col[m][g], z[m][g]
            best = np.full((height, w), 1e9, np.float32); best[Y, X] = Zz; ci = np.zeros((height, w, 3), np.uint8); ci[Y, X] = C; hit = best < zb; img[hit] = ci[hit]; zb[hit] = best[hit]
    from PIL import Image; Image.fromarray(img).save(out)
