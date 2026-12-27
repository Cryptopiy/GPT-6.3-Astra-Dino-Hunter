"""Tools/game.py with patience: tries again while the PC has not enough memory or VRAM (at most 25 minutes).   python Scripts/ground/game.py <arguments of Tools/game.py>"""
import subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]
def run(args, quiet=True):
    t = time.time()
    while True:
        p = subprocess.run([sys.executable, "Tools/game.py", *args], cwd=R, capture_output=True, text=True, errors="replace"); o = p.stdout + p.stderr
        if "Not enough resources" not in o or time.time() - t > 1500: break
        time.sleep(15)
    print("\n".join(o.strip().splitlines()[-6 if quiet else -40:])); return p.returncode
if __name__ == "__main__": sys.exit(run(sys.argv[1:]))
