"""Prove the movement in the real engine: runs scenarios in the game, makes contact sheets of the pictures and measures the bones the engine used.

    python Scripts/dinoanim/game_test.py <species[,..]> <scenario[,..]> [--sb anim] [--view q] [--shots 12] [--t 2 6] [--res 960x540] [--mesh /Game/..] [--no-pictures]
Output: Work/anim/ue/<species>_<scenario>/*.png, ..._sheet.png, .pose; numbers on stdout. Same scenario names as run.py (scenarios.json and act_<action>).
"""
import argparse, glob, json, os, shutil, subprocess, sys
from pathlib import Path
import numpy as np, cv2
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(Path(__file__).parent))
import run, sheet, measure
NAMES = {"triceratops": "Triceratops", "parasaurolophus": "Parasaurolophus", "trex": "TRex", "deinonychus": "Deinonychus", "pachycephalosaurus": "Pachycephalosaurus", "ankylosaurus": "Ankylosaurus", "gallimimus": "Gallimimus"}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("species"); ap.add_argument("scenarios"); ap.add_argument("--sb", default="anim"); ap.add_argument("--view", default="q"); ap.add_argument("--shots", type=int, default=12); ap.add_argument("--t", nargs=2, type=float); ap.add_argument("--res", default="960x540"); ap.add_argument("--mesh"); ap.add_argument("--no-pictures", action="store_true"); ap.add_argument("--zoom", type=float, default=1); ap.add_argument("--cols", type=int, default=4)
    a = ap.parse_args(); W, H = map(int, a.res.split("x")); allsc = run.SC()
    for sp in a.species.split(","):
        for sc_name in a.scenarios.split(","):
            sc = dict(run.action_scenario(sc_name[4:]) if sc_name.startswith("act_") else allsc[sc_name]); D = ROOT / "Work/anim/ue" / f"{sp}_{sc_name}"; shutil.rmtree(D, ignore_errors=True); D.mkdir(parents=True)
            real = (ROOT / f"Content/DinoAnim/SK_R_{NAMES[sp]}.uasset").exists(); mesh = a.mesh or f"/Game/DinoAnim/SK_{'R' if real else 'S'}_{NAMES[sp]}"; t0, t1 = a.t or (0, sc["seconds"] - .1)
            sc.update(species=NAMES[sp], mesh=mesh, out=str(D / "engine.pose").replace("\\", "/"))
            if not a.no_pictures: sc["shots"] = {"dir": str(D).replace("\\", "/"), "every": max((t1 - t0) / max(1, a.shots - 1) - 1e-4, 1 / 60), "from": t0, "to": t1 + .01, "view": a.view, "zoom": a.zoom}
            (D / "scenario.json").write_text(json.dumps(sc)); cmd = [sys.executable, "Tools/game.py", *(["--sb", a.sb] if a.sb != "main" else []), "--timeout", "900", "--log", "--", "/Engine/Maps/Entry", f"-DinoAnimTest=Work/anim/ue/{sp}_{sc_name}/scenario.json", "-RenderOffscreen", f"-ResX={W}", f"-ResY={H}", "-ForceRes", "-NoSound"] + (["-nullrhi"] if a.no_pictures else [])
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, errors="replace"); print("\n".join(l[-220:] for l in r.stdout.splitlines() if "AnimTest" in l or "Motion" in l or "!" in l or "exit" in l))
            if not (D / "engine.pose").exists(): print("NO RESULT", sp, sc_name); continue
            fd = measure.folder(sp) if real or a.mesh else ROOT / "Work/anim/standin" / sp; d = sheet.Dump(str(D / "engine.pose"), str(fd / "body.dmesh"), run.ground_fn(sc.get("ground"))); mk = json.load(open(fd / "rig.json"))["markers"]; S = np.array([100, -100, 100.]); d.tip = [np.array(mk[k]) * S for k in ("toetip_l", "toetip_r", "fingertip_l", "fingertip_r")]
            m = sheet.metrics(d); print(sp, sc_name, "ENGINE:", json.dumps({k: v for k, v in m.items()}, default=float))
            P = sorted(glob.glob(str(D / "*.png")))[:a.shots]
            if P:
                I = [cv2.resize(cv2.imread(p), (480, 480 * H // W), interpolation=cv2.INTER_AREA) for p in P]
                for i, p in zip(I, P): cv2.putText(i, Path(p).stem[5:] + "s", (6, 16), cv2.FONT_HERSHEY_SIMPLEX, .45, (255, 255, 255), 1, cv2.LINE_AA)
                while len(I) % a.cols: I.append(np.zeros_like(I[0]))
                o = ROOT / f"Work/anim/ue/{sp}_{sc_name}_sheet.png"; cv2.imwrite(str(o), np.concatenate([np.concatenate(I[i:i + a.cols], 1) for i in range(0, len(I), a.cols)])); print(o.relative_to(ROOT))


if __name__ == "__main__": main()
