"""Readable table of the ProfileGPU dumps in a log.   python Tools/gpu_profile.py DinoHunter/Saved/Logs/x.log [min ms] [depth]"""
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
lines = open(sys.argv[1], encoding="utf-8", errors="replace").read().split("\n")
least = float(sys.argv[2]) if len(sys.argv) > 2 else 0.35
depth = int(sys.argv[3]) if len(sys.argv) > 3 else 9
starts = [i for i, l in enumerate(lines) if "r.ProfileGPU.Root " in l] + [len(lines)]
for a, b in zip(starts, starts[1:]):
    print("=" * 30, lines[a][1:24])
    for l in lines[a:b]:
        p = l.split("┃")
        if len(p) < 4:
            continue
        m = re.findall(r"([\d.]+) ms", p[2])
        name = p[3].rstrip()
        d = (len(name) - len(name.lstrip()) - 1) // 3
        if m and float(m[-1]) >= least and d <= depth:
            print(f"{float(m[-1]):8.2f}  {'  ' * d}{name.strip()[:90]}")
