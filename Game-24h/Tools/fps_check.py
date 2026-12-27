"""Real time frame rate of the packaged game at 2560x1440, no recording: python Tools/fps_check.py [--exe path]
Walks with the autopilot through several places, one start each, the game writes its own frame times (-PerfLog)."""
import argparse, glob, os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT / "Tools"))
from slot import Slot
CASES = {"forest": "-Scene=World -Place=OldForest -Hour=10 -Season=Summer -AutoPlay=Walk", "river herd": "-Scene=Hunt -Species=Triceratops -Count=4 -Distance=45 -Place=River -Hour=17 -Season=Autumn -AutoPlay=Stalk",
         "meadow flock": "-Scene=Hunt -Species=Gallimimus -Count=10 -Distance=70 -Place=Meadow -Hour=9 -Season=Summer -AutoPlay=Stalk", "lake": "-Scene=World -Place=Lake -Hour=8 -Season=Summer -AutoPlay=Walk"}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--exe", default="Build/Windows/DinoHunter.exe"); ap.add_argument("--only"); a = ap.parse_args(); exe = (ROOT / a.exe).resolve()
    out = {}
    for name, args in CASES.items():
        if a.only and a.only not in name: continue
        with Slot("ue", f"sb:packaged fps_check {name}"):
            p = subprocess.Popen([str(exe)] + args.split() + ["-Seed=7", "-Weather=Clear", "-HUD=0", "-RenderOffscreen", "-ResX=2560", "-ResY=1440", "-ForceRes", "-unattended", "-NoVSync", "-PerfLog", "-ExecCmds=t.MaxFPS 0,r.VSync 0"], cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW)
            time.sleep(26)      # start, streaming, settling
            pid = p.pid
            t = time.time(); smi = []
            while time.time() - t < 20: smi.append(subprocess.check_output(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"], text=True).strip()); time.sleep(2)
            import psutil
            for c in psutil.Process(pid).children(recursive=True) + [psutil.Process(pid)]:
                try: c.kill()
                except psutil.Error: pass
        log = sorted((exe.parent / "DinoHunter" / "Saved" / "Logs").glob("*.log"), key=os.path.getmtime)[-1].read_text(encoding="utf-8", errors="replace")
        L = [x for x in log.splitlines() if "[Perf]" in x]; out[name] = L[-1].split("[Perf]")[1].strip() if L else "no [Perf] line"
        print(name, "|", out[name], "| gpu", smi[-1], flush=True)


if __name__ == "__main__": main()
