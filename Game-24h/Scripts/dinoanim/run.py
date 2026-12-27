"""Run a scenario offline and look at it.

    python Scripts/dinoanim/run.py <species> <scenario name or json file> [--view side,front] [--t 0 4] [--n 16] [--cols 4] [--size 480x300] [--out name] [--set param=value ...]
Named scenarios are in Scripts/dinoanim/scenarios.json. Pictures: Work/anim/sheets/<species>_<scenario>_<view>.png, numbers on stdout.
"""
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(Path(__file__).parent)); W = ROOT / "Work/anim"
import sheet, measure
DLL = []  # set by daemon.py: [ctypes library]
SC = lambda: json.loads("\n".join(l.split("//")[0] if not l.strip().startswith('"_') else l for l in (Path(__file__).parent / "scenarios.json").read_text(encoding="utf-8").splitlines()))


def ground_fn(g):
    g = g or {}; t = g.get("type", "flat"); d = np.radians(g.get("dir", 0)); dx, dy = np.cos(d), np.sin(d); a = np.tan(np.radians(g.get("deg", 20))); h = g.get("h", .3) * 100; w = g.get("w", 1.5) * 100
    def f(x, y):
        x = np.asarray(x, float); y = np.asarray(y, float); u = x * dx + y * dy; v = -x * dy + y * dx
        if t == "slope": return a * u
        if t == "steps":
            k = np.floor(u / w); fr = u / w - k; e = np.clip((fr - (1 - 8 / w)) / (8 / w), 0, 1); e = e * e * (3 - 2 * e); up = lambda n: np.where(n < 4, n, 8 - np.minimum(n, 8)); return np.where(u < 0, 0, h * (up(k) * (1 - e) + up(k + 1) * e))
        if t == "hills": return h * (np.sin(u / w) * np.cos(v / w * .83 + .7) + .35 * np.sin(u / w * 2.7 + 1.1) * np.sin(v / w * 2.1))
        return np.zeros_like(x)
    return f


def run(sp, sc, name, params=None, *, trial_motion=None, trial_body=None):
    fd = Path(trial_body) if trial_body else measure.folder(sp); sc = dict(sc); D = ROOT / "Content/Data/dinos"; out = W / "out" / f"{sp}_{name}.pose"; out.parent.mkdir(parents=True, exist_ok=True)
    rf = (fd if trial_body else D) / f"{sp}_rig.json"
    if not rf.exists() or rf.stat().st_mtime < (fd / "body.dmesh").stat().st_mtime or json.load(open(rf))["_source"] != str(fd.relative_to(ROOT)).replace("\\", "/"): measure.main(sp, fd, rf)
    sc.update(rig=str(rf), motion=str(D / f"{sp}_motion.json"), actions=str(D / "actions_common.json"), out=str(out))
    if trial_motion is not None:
        trial=out.with_suffix(".motion.json");trial.write_text(json.dumps(trial_motion),encoding="utf-8");sc["motion"]=str(trial)
    if params: sc["params"] = {**sc.get("params", {}), **params}
    j = W / "out" / f"{sp}_{name}.json"; j.write_text(json.dumps(sc)); 
    if DLL:
        rc = DLL[0].dino_run(str(j).encode())
        if rc: raise RuntimeError(f"dino_run failed {rc}, see the daemon log")
    else:
        r = subprocess.run([str(W / "dinotest.exe"), str(j)], capture_output=True, text=True, errors="replace")
        if r.returncode: raise RuntimeError(f"dinotest failed ({r.returncode}): {r.stdout} {r.stderr}")
    d = sheet.Dump(str(out), str(fd / "body.dmesh"), ground_fn(sc.get("ground"))); d.water = sc.get("ground", {}).get("depth", -1e7) * 100
    mk = json.load(open(fd / "rig.json"))["markers"]; S = np.array([100, -100, 100.]); d.tip = [np.array(mk[k]) * S for k in ("toetip_l", "toetip_r", "fingertip_l", "fingertip_r")]; return d


def action_scenario(name):
    """act_<action>: play it standing after 0.5 s"""
    d = json.load(open(ROOT / "Content/Data/dinos/actions_common.json"))[name]
    if "dur" not in d: return {"seconds": 12, "script": [{"t": 0.5, "act": name, "time": 1}]}
    w = {"browse_high": {}, "drink": {"type": "flat", "depth": -0.05}}.get(name)
    sc = {"seconds": d["dur"] + 1.5, "script": [{"t": 0.5, "act": name, "time": 0.01, "side": 1}]}
    if name == "drink": sc["ground"] = {"type": "flat", "depth": 0.04}
    return sc


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("species"); ap.add_argument("scenario"); ap.add_argument("--view", default="side"); ap.add_argument("--t", nargs=2, type=float); ap.add_argument("--n", type=int, default=16); ap.add_argument("--cols", type=int, default=4); ap.add_argument("--size", default="480x300"); ap.add_argument("--out"); ap.add_argument("--set", nargs="*", default=[]); ap.add_argument("--zoom", type=float, default=1); ap.add_argument("--quiet", action="store_true"); ap.add_argument("--graph", action="store_true"); ap.add_argument("--sum", action="store_true")
    a = ap.parse_args(argv); allsc = SC()
    for sp in a.species.split(","):
        for nm in a.scenario.split(","):
            sc = json.load(open(nm)) if nm.endswith(".json") else action_scenario(nm[4:]) if nm.startswith("act_") else allsc[nm]; st = Path(nm).stem; d = run(sp, sc, st, {k: float(v) for k, v in (x.split("=") for x in a.set)}); t0, t1 = a.t or (0, d.n * d.dt)
            if a.sum: m = sheet.metrics(d); print(f"{sp[:8]:8s} {st:8s} slip {max(m['slip_cm']):4.1f} pen {max(m['penetration_cm']):4.1f} stretch {max(m['stretch_max']):.2f} knee/s {max(m['knee_deg_s']):5.0f} kink {max(m['knee_kink_deg']):4.0f} head {m['head_acc_max_m_s2']:6.0f} turn {m['max_turn_deg_frame']}")
            elif not a.quiet: print(sp, st, json.dumps(sheet.metrics(d)))
            if a.graph: p = W / "sheets" / f"{a.out or sp + '_' + st}_graph.png"; sheet.graph(d, p, t0, t1); print(p.relative_to(ROOT))
            for v in a.view.split(","):
                if v == "none": continue
                p = W / "sheets" / f"{a.out or sp + '_' + st}_{v}.png"; sheet.contact(d, p, v, t0, t1, a.n, a.cols, tuple(map(int, a.size.split("x"))), zoom=a.zoom); print(p.relative_to(ROOT))


if __name__ == "__main__": main()
