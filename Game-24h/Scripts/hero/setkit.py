"""Staged scenes with their own plants, logs, stones. Used by Scripts/hero/*_sets.py; runtime: ADinoGameMode::DressSet.
View = camera on the ground: at(f, r) gives the world place f metres ahead and r metres to the right. Objects("name").add(type or mesh, x, y, ...) writes Content/Data/hero/<name>.dfor."""
import sys, json, os
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "Scripts/foliage"), str(ROOT / "Scripts/planting")]
import forestio
from kit import Map
H = Map(np.load(ROOT / "Source_Assets/world/height.npy"))
_Z = np.load(ROOT / "Source_Assets/world/maps.npz"); D = Map(np.nan_to_num(_Z["depth"].astype(np.float32), nan=0.))
TYPES = {t["name"]: {k: v for k, v in t.items() if k not in ("data", "count", "offset")} for t in forestio.load(str(ROOT / "Content/Data/forest.dfor"))}
P = "/Game/Plants/Meshes/SM_"; G = "/Game/Ground/Meshes/SM_"


def h(x, y): return float(H(np.array([[x, y]], float))[0])
def depth(x, y): return float(D(np.array([[x, y]], float))[0])


def quat(yaw, pitch=0., roll=0.):
    """Unreal FRotator -> quaternion w x y z"""
    p, y, r = [np.radians(a) / 2 for a in (pitch, yaw, roll)]; sp, sy, sr, cp, cy, cr = np.sin(p), np.sin(y), np.sin(r), np.cos(p), np.cos(y), np.cos(r)
    return [cr * cp * cy + sr * sp * sy, cr * sp * sy - sr * cp * cy, -cr * sp * cy - sr * cp * sy, cr * cp * sy - sr * sp * cy]


class View:
    def __init__(s, x, y, yaw): s.x, s.y, s.yaw = x, y, yaw; a = np.radians(yaw); s.f = np.array([np.cos(a), np.sin(a)]); s.r = np.array([-s.f[1], s.f[0]])
    def at(s, f, r): p = np.array([s.x, s.y]) + s.f * f + s.r * r; return round(float(p[0]), 3), round(float(p[1]), 3)
    def cam(s, z, pitch, fov, f=0., r=0., yaw=0., t=0): x, y = s.at(f, r); return {"t": t, "pos": [round(x * 100, 1), round(y * 100, 1), round(z * 100, 1)], "rot": [pitch, round(s.yaw + yaw, 2), 0], "fov": fov}
    def spot(s, f, r, rad, amount, kind=""): x, y = s.at(f, r); return [x, y, rad, amount] + ([kind] if kind else [])


class Objects:
    def __init__(s, name): s.name = name; s.d = {}; s.types = dict(TYPES)
    def own(s, name, like, **k): s.types[name] = {**TYPES[like], "name": name, **k}
    def add(s, t, x, y, yaw=0., scale=1., z=0., pitch=0., roll=0., tint=.5, slope=0., wind=True, base=None):
        """t = type of forest.dfor or a mesh path (short: P + 'SwordFern_Large_A'); z above the ground, slope 1 = lies on the ground"""
        q = quat(yaw, pitch, roll); zz = (h(x, y) if base is None else base) + z
        if slope:
            e = .6; n = np.array([h(x - e, y) - h(x + e, y), h(x, y - e) - h(x, y + e), 2 * e]); n = n / np.linalg.norm(n) * slope + np.array([0, 0, 1 - slope]); q0 = forestio.quats([yaw], [n])[0]; q = [q0[3], q0[0], q0[1], q0[2]]
        s.d.setdefault(t, []).append((x, y, zz, *q, scale, tint))
    def log(s, t, a, b, za=0., zb=0., scale=1., length=7.82, roll=0.):
        """a log from a to b (world places), both ends on the ground + za/zb"""
        a, b = np.array(a), np.array(b); d = b - a; L = np.hypot(*d); yaw = np.degrees(np.arctan2(d[1], d[0])); h0, h1 = h(*a) + za, h(*b) + zb
        s.add(t, a[0], a[1], yaw, scale, base=h0, pitch=float(np.degrees(np.arctan2(h1 - h0, L))), roll=roll)
    def save(s):
        out = []
        for t, L in s.d.items():
            a = np.array(L, float); d = dict(s.types[t]) if t in s.types else {"name": t.split("/")[-1], "meshes": {"leaf": t}, "cell": 32, "wind": True, "wind_dist": 40}
            d.update(P=a[:, :3], quat=a[:, 3:7], scale=a[:, 7], tint=a[:, 8]); out.append(d)
        f = ROOT / "Content/Data/hero" / (s.name + ".dfor"); forestio.save(str(f), out); return "Data/hero/" + s.name + ".dfor"


def merge(sets, path=ROOT / "Content/Data/sets.json"):
    """writes only the given sets into the shared file (read fresh)"""
    d = json.loads(path.read_text(encoding="utf-8")); d.update(sets); t = path.with_suffix(".tmp%d" % os.getpid()); t.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8"); os.replace(t, path)


def tour(variants, out, step=3.0, res="1600x900", sb="hrb", fps=30, warm=4, extra=(), cols=3, w=900, shots=1):
    """one start of the game, every variant {name: set} staged one after the other; pictures in out/"""
    import subprocess, shutil, re
    out = Path(out).resolve(); out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("_s_*"): f.unlink()
    (out / "_sets.json").write_text(json.dumps(variants), encoding="utf-8"); S = []
    for n in variants: S += [{"name": n if k == 0 else f"{n}_{k}", "cmd": ["dino.Set " + n] if k == 0 else []} for k in range(shots)]
    (out / "_tour.json").write_text(json.dumps({"shots": S}), encoding="utf-8"); n0 = next(iter(variants)); p = lambda n: str(out / n).replace("\\", "/")
    cmd = [sys.executable, str(ROOT / "Tools/game.py"), "--sb", sb, "--timeout", "1200", "--show", "12", "--", "-Scene=Showcase", "-Set=" + n0, "-SetFile=" + p("_sets.json"), "-LookTour=" + p("_tour.json"), "-Seed=7", "-HUD=0", "-Camera=Free",
           f"-Res={res}", f"-FPS={fps}", f"-Warmup={warm}", f"-ShotEvery={step}", f"-Seconds={step * (len(S) - 1) + .1:.2f}", "-Shot=" + p("_s.png"), *extra]
    r = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace"); print(r.stdout[-1500:])
    log = (ROOT / "Work/logs" / f"game_{sb}.log").read_text(errors="replace"); print("\n".join(re.findall(r"(\[Set\].*)", log)[:60])); files = []
    for i, s in enumerate(S):
        f = out / f"_s_{i:03d}.png"
        if f.exists(): g = out / (s["name"] + ".png"); shutil.move(f, g); files.append(str(g))
        else: print("MISSING", s["name"])
    if files: subprocess.run([sys.executable, str(ROOT / "Tools/sheet.py"), str(out / "sheet.png"), "--w", str(w), "--cols", str(cols)] + files)
