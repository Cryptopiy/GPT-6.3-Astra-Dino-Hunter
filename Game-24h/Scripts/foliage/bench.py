"""Foliage bench: builds a scene from a json in a real game window-less run, measures a list of settings.

    python Scripts/foliage/bench.py <config.json> [--sb fol] [--res 2560x1440] [--sp 58] [--passes]
Config: see Docs/FOLIAGE_TECH.md, C++ side is UDinoFolBench (-FolBench=file). Prints one line per run: fps, frame/GPU ms (median), the biggest GPU passes, VRAM.
"""
import argparse, csv, json, os, re, statistics, subprocess, sys, threading, time
from pathlib import Path
import psutil
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools"))
from slot import Slot
EXE = "C:/Program Files/Epic Games/UE_5.8/Engine/Binaries/Win64/UnrealEditor.exe"


def smi():
    o = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,clocks.gr,power.draw", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout
    try: return [float(x) for x in o.strip().split(",")]
    except ValueError: return [-1.0] * 4   # the driver is being reset


def commit_free():
    """GB of commit left in Windows (RAM + page file, 68 GB here). At 0 every program that allocates dies, also the GPU device."""
    import ctypes
    class M(ctypes.Structure): _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in ("tp", "ap", "tc", "ac", "tv", "av", "ae")]
    m = M(); m.n = ctypes.sizeof(M); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); return m.ac / 2 ** 30


def parse(p):
    with open(p, newline="", encoding="utf-8", errors="replace") as f: rows = list(csv.reader(f))
    if len(rows) < 12: return {}
    head = rows[0]; data = [r for r in rows[1:] if len(r) >= len(head) - 1 and r and r[0] != "EVENTS" and re.match(r"^[-\d.eE+]*$", r[1] or "0")]
    out = {}
    for i, h in enumerate(head):
        v = []
        for r in data[5:]:
            try: v.append(float(r[i]))
            except (ValueError, IndexError): pass
        if v: out[h] = statistics.median(v)
        if v and h == "FrameTime": out["Frame95"] = sorted(v)[int(len(v) * .95)]
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cfg"); ap.add_argument("--sb", default="fol"); ap.add_argument("--res", default="2560x1440"); ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--extra", default=""); ap.add_argument("--timeout", type=float, default=900); ap.add_argument("--parse", action="store_true"); ap.add_argument("--map", default="/Game/FolTest/Bench")
    a = ap.parse_args()
    cfg = json.loads(Path(a.cfg).read_text(encoding="utf-8")); name = Path(a.cfg).stem
    out = ROOT / "Work/fol/bench" / name; out.mkdir(parents=True, exist_ok=True)
    cfg["out"] = str(out).replace("\\", "/"); j = out / "_cfg.json"; j.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    log = out / "_game.log"; load = []
    if not a.parse:
        for p in out.glob("*.csv"): p.unlink()
        proj = ROOT / ("Work/sb/" + a.sb if a.sb else "") / "DinoHunter.uproject"; w, h = a.res.split("x")
        cmd = [EXE, str(proj), a.map, "-game", "-RenderOffscreen", f"-ResX={w}", f"-ResY={h}", "-ForceRes", "-unattended", "-NoSound", "-nosplash", "-NoVerifyGC", "-novsync",
               "-DDC=InstalledNoZenLocalFallback", f"-LocalDataCachePath={ROOT}/DDC".replace("\\", "/"), f"-FolBench={j}".replace("\\", "/"), f"-abslog={log}".replace("\\", "/"),
               "-csvCompression=0", "-ExecCmds=t.MaxFPS 0,r.VSync 0,r.GPUStatsEnabled 1,r.GPUCsvStatsEnabled 1,csv.CompressionMode 0"] + a.extra.split()
        with Slot("ue", "foliage bench " + name):
            t0 = time.time()
            print(f"waited {time.time()-t0:.0f} s for memory, commit left {commit_free():.0f} GB; nvidia-smi before:", smi(), flush=True)
            p = subprocess.Popen(cmd); t0 = time.time()
            while p.poll() is None and time.time() - t0 < a.timeout:
                time.sleep(2); load.append(smi())
            if p.poll() is None:
                print("TIMEOUT, killing pid", p.pid); p.kill()
            print(f"game ran {time.time()-t0:.0f} s, exit {p.poll()}, peak VRAM of the whole card {max(x[1] for x in load):.0f} MB")
        for l in log.read_text(encoding="utf-8", errors="replace").splitlines():
            if "FolBench" in l or "Fatal error" in l or ("LogDino" in l and "Bench" in l): print("  ", l.split("]", 2)[-1][:220])
    res = {}
    for r in cfg["runs"]:
        p = out / (r["name"] + ".csv")
        if not p.exists(): print(r["name"], "MISSING"); continue
        d = parse(p); res[r["name"]] = d
        gpu = d.get("GPUTime", 0)
        cats = {k: v for k, v in d.items() if k.startswith("GPU/") and k not in ("GPU/Total", "GPU/Busy", "GPU/Wait", "GPU/Idle") and v > 0.02 and k.count("/") == 1}
        top = sorted(cats.items(), key=lambda x: -x[1])[:a.top]
        vr = next((d[k] for k in d if "LocalUsed" in k), 0)
        print(f"{r['name']:<26} fps {1000/max(d.get('FrameTime',1e9),1e-3):5.1f} frame {d.get('FrameTime',0):6.2f} (95% {d.get('Frame95',0):6.2f}) GPU {gpu:6.2f} RT {d.get('RenderThreadTime',0):5.2f} GT {d.get('GameThreadTime',0):5.2f} VRAM {vr:5.0f} | " + " ".join(f"{k[4:]} {v:.2f}" for k, v in top))
    (out / "_result.json").write_text(json.dumps(res, indent=0))


main()
