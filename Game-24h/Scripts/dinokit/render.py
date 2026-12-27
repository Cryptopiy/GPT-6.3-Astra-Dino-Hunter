"""Cycles pictures of a finished animal.   python Scripts/dinokit/render.py triceratops --set compare|poses|beauty|head|feet [--tag x] [--clay] [--samples 64] [--scale 1]
Result: Work/dinos/<species>/r_<tag><shot>.png"""
import sys, os, json, argparse, importlib, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "species"), os.path.join(ROOT, "Tools")]


def run(sp, shots, tag="", pose=None, clay=False, samples=64, mesh=None):
    sa = os.path.join(ROOT, "Source_Assets", "dinos", sp.FOLDER); w = f"Work/dinos/{sp.FOLDER}"
    for k, s in shots.items(): s["out"] = f"{w}/r_{tag}{k}.png"
    j = {"root": ROOT, "mesh": mesh or os.path.join(sa, "body.dmesh"), "tex": sa, "name": sp.NAME, "pose": pose, "shots": list(shots.values()), "samples": samples, "clay": clay}
    f = os.path.join(ROOT, w, f"job_{tag or 'r'}.json"); json.dump(j, open(f, "w"))
    r = subprocess.run([sys.executable, os.path.join(ROOT, "Tools", "slot.py"), "gpu", "--", "blender.exe", "--factory-startup", "-b", "--python", os.path.join(HERE, "render_bl.py"), "--", f], capture_output=True, text=True, errors="replace")
    print("\n".join(l for l in r.stdout.splitlines() if l.startswith(("shot", "Error", "Trace", "  File", "cpu")) or "Error" in l)); return [s["out"] for s in shots.values()]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("species"); ap.add_argument("--set", default="compare"); ap.add_argument("--tag", default=""); ap.add_argument("--clay", action="store_true"); ap.add_argument("--samples", type=int, default=64); ap.add_argument("--scale", type=float, default=1); a = ap.parse_args(); sp = importlib.import_module(a.species)
    sh = {k: dict(v) for k, v in sp.SHOTS[a.set].items()}
    for s in sh.values(): s["size"] = [int(q * a.scale) for q in s["size"]]
    if a.set == "poses":
        import posetest; al = posetest.poses(json.load(open(os.path.join(ROOT, "Source_Assets", "dinos", sp.FOLDER, "rig.json"))))
        for p in sp.POSE_SHOTS: run(sp, {k: dict(v) for k, v in sh.items()}, a.tag + p + "_", al[p], a.clay, a.samples)
    else: run(sp, sh, a.tag, None, a.clay, a.samples)
