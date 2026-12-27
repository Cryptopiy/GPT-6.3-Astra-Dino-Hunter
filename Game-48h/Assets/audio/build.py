"""Makes the sounds: python Assets/audio/build.py [--only shot,bolt*] [--jobs 5] [--force] [--sheet]
Writes Assets/build/audio/<name>_NN.wav (48 kHz 24 bit), import manifest Assets/audio/import.json, run-time bank
DinoHunter/Content/DinoData/audio_bank.json and the table Assets/audio/levels.csv. A sound is made again when the text of its module or dsp.py changed."""
import argparse
import csv
import fnmatch
import hashlib
import importlib
import json
import os
import sys
import time
from concurrent.futures import BrokenExecutor, ProcessPoolExecutor
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(v, "1")
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np

import dsp
from reg import SOUNDS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = ROOT / "Assets/build/audio"
MODULES = [m for m in ("weapon", "steps", "voices", "ambience", "birds", "camp") if (HERE / f"{m}.py").exists()]
for m in MODULES:
    importlib.import_module(m)


def write24(path, x):
    x = np.asarray(x)
    ch = 1 if x.ndim == 1 else x.shape[1]
    i = np.clip(np.round(x * 8388607), -8388608, 8388607).astype("<i4").reshape(-1)
    raw = i.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    import struct
    hdr = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(raw), b"WAVE", b"fmt ", 16, 1, ch, dsp.FS, dsp.FS * ch * 3, ch * 3, 24, b"data", len(raw))
    path.write_bytes(hdr + raw)


def read24(path):
    b = np.frombuffer(Path(path).read_bytes(), np.uint8)
    ch = int(b[22])
    d = b[44:44 + (len(b) - 44) // 3 * 3].reshape(-1, 3)
    i = np.zeros((len(d), 4), np.uint8)
    i[:, 1:] = d
    x = i.reshape(-1).view("<i4") / 2147483648.0
    return x if ch == 1 else x.reshape(-1, ch)


def one(args):
    name, i = args
    s = SOUNDS[name]
    t = time.time()
    for k in range(8):
        try:
            x = np.asarray(s["fn"](dsp.rng_for(name, i), i), float)
            break
        except MemoryError:                  # the machine is shared: wait until others give memory back
            time.sleep(8 + 6 * k)
        except Exception:
            import traceback
            return dict(name=name, i=i, error=traceback.format_exc())
    else:
        return dict(name=name, i=i, error="no memory")
    if not np.isfinite(x).all():
        return dict(name=name, i=i, error="not finite")
    if s["kind"] != "loop":
        x = x - x.mean(0) * 0
        # Trim silence below -72 dB at the end.
        a = np.abs(x) if x.ndim == 1 else np.abs(x).max(1)
        k = np.flatnonzero(a > a.max() * 2.5e-4)
        x = x[:min(len(x), k[-1] + 480)] if len(k) else x
        e = min(len(x) // 4, 480)
        w = np.linspace(1, 0, e) ** 2
        x[-e:] = (x[-e:].T * w).T
    x = x * (dsp.db(-1.5) / (np.abs(x).max() + 1e-12))
    short = s["kind"] == "one"
    L, M = dsp.loud(x, 0.2 if short else 0.4, 0.02 if short else 0.1)
    seam = 0.0
    if s["kind"] == "loop":
        d = np.abs(np.diff(x, axis=0))
        seam = float(np.max(np.abs(x[0] - x[-1])) / (np.percentile(d, 99.9) + 1e-12))
    f = OUT / f"{name}_{i + 1:02d}.wav"
    write24(f, x)
    X = np.abs(np.fft.rfft(x if x.ndim == 1 else x.mean(1))) ** 2
    fr = np.fft.rfftfreq(len(x), 1 / dsp.FS)
    cen = float((X * fr).sum() / X.sum())
    c = np.cumsum(X) / X.sum()
    env = ""
    if name.startswith("call_"):                 # 15 levels a second, one hex digit each: moves jaw and throat
        w = dsp.FS // 15
        e = np.sqrt(np.add.reduceat(x ** 2, np.arange(0, len(x), w)) / w)
        env = "".join("%x" % int(round(15 * v)) for v in np.clip(e / (np.percentile(e, 97) + 1e-9), 0, 1) ** 0.6)
    return dict(name=name, i=i, env=env, sec=len(x) / dsp.FS, ch=1 if x.ndim == 1 else x.shape[1], loud=L, mean=M, crest=-1.5 - L, seam=seam,
                f10=float(fr[np.searchsorted(c, 0.1)]), f50=float(fr[np.searchsorted(c, 0.5)]), f90=float(fr[np.searchsorted(c, 0.9)]), t=time.time() - t)


def commit_free_gb():
    """Memory that Windows can still promise (RAM + page file). Numpy fails when it is used up, even with free RAM."""
    import ctypes

    class M(ctypes.Structure):
        _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in ("tp", "ap", "tc", "ac", "tv", "av", "ax")]
    m = M(n=ctypes.sizeof(M))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ac / 2 ** 30


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="*")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--trust", action="store_true", help="files outside --only stay as they are although dsp.py changed")
    ap.add_argument("--ir", action="store_true", help="make the impulse responses again")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    idxf = OUT / "index.json"
    idx = json.loads(idxf.read_text()) if idxf.exists() else {}
    base = (HERE / "dsp.py").read_bytes()
    h = {m: hashlib.md5(base + (HERE / f"{m}.py").read_bytes()).hexdigest()[:12] for m in MODULES}
    jobs = []
    for n, s in SOUNDS.items():
        if not any(fnmatch.fnmatch(n, p) for p in a.only.split(",")):
            for i in range(s["n"]) if a.trust else ():
                if f"{n}_{i + 1:02d}" in idx:
                    idx[f"{n}_{i + 1:02d}"]["hash"] = h[s["fn"].__module__]
            continue
        for i in range(s["n"]):
            k = f"{n}_{i + 1:02d}"
            if a.force or idx.get(k, {}).get("hash") != h[s["fn"].__module__] or not (OUT / f"{k}.wav").exists():
                jobs.append((n, i))
    print(len(SOUNDS), "sounds,", len(jobs), "files to make", flush=True)
    bad = 0
    t = time.time()
    # New processes for every batch give the memory back (max_tasks_per_child of Python 3.12 can hang).
    todo, tries, done = list(jobs), 0, 0
    while todo and tries < 60:
        part, rest = todo[:160], todo[160:]
        got = set()
        while commit_free_gb() < 3 + 0.8 * a.jobs:
            time.sleep(10)
        try:
            with ProcessPoolExecutor(a.jobs) as ex:
                for r in ex.map(one, part, chunksize=2):
                    got.add((r["name"], r["i"]))
                    if "error" in r:
                        bad += 1
                        if bad < 6:
                            print("ERROR", r["name"], r["i"], r["error"][-900:], flush=True)
                        continue
                    r["hash"] = h[SOUNDS[r["name"]]["fn"].__module__]
                    idx[f"{r['name']}_{r['i'] + 1:02d}"] = r
        except (MemoryError, OSError, BrokenExecutor):       # the machine is shared: wait until others give memory back
            tries += 1
            time.sleep(20)
        todo = [j for j in part if j not in got] + rest
        done += len(got)
        idxf.write_text(json.dumps(idx, indent=0))
        print(done, "of", len(jobs), f"{time.time() - t:.0f} s", flush=True)
    # Forget what no longer exists.
    want = {f"{n}_{i + 1:02d}" for n, s in SOUNDS.items() for i in range(s["n"])}
    for k in [k for k in idx if k not in want]:
        idx.pop(k)
        (OUT / f"{k}.wav").unlink(missing_ok=True)
    idxf.write_text(json.dumps(idx, indent=0))
    bank, man = {}, []
    for n, s in sorted(SOUNDS.items()):
        v = [idx.get(f"{n}_{i + 1:02d}") for i in range(s["n"])]
        if not all(v):
            continue
        bank[n] = dict(group=s["group"], kind=s["kind"], spl=s["spl"], var=s["var"], ref=s["ref"], verb=s["verb"],
                       lu=[round(q["loud"], 1) for q in v], sec=[round(q["sec"], 2) for q in v], mid=round(float(np.median([q["f50"] for q in v]))))
        if n.startswith("call_"):
            bank[n]["env"] = [q["env"] for q in v]
        for i in range(s["n"]):
            e = {"type": "sound", "src": f"Assets/build/audio/{n}_{i + 1:02d}.wav", "path": f"/Game/Audio/{n}_{i + 1:02d}", "loop": s["kind"] == "loop", "props": {"LoadingBehavior": "ForceInline"}}
            if s["kind"] == "loop":                          # plain samples: no codec block can disturb the seam
                e["props"]["SoundAssetCompressionType"] = "PCM"
            man.append(e)
    p = ROOT / "DinoHunter/Content/DinoData/audio_bank.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    from weapon import place_ir
    for k, sec in (("forest", 2.4), ("valley", 5.5), ("lake", 5.5)):
        f = p.parent / f"ir_{k}.f32"
        if a.force or a.ir or not f.exists():
            ir = place_ir(k, 1, sec)
            (ir / np.sqrt((ir ** 2).sum(0).mean())).astype("<f4").tofile(f)       # unit energy: the runtime sets the level
    p.write_text(json.dumps({"sounds": bank}, indent=0))
    (HERE / "import.json").write_text(json.dumps({"assets": man}, indent=0))
    with open(HERE / "levels.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow("file,seconds,channels,max loudness LUFS (0.2 s / loops 0.4 s),mean LUFS,peak dBFS,10% Hz,50% Hz,90% Hz,seam (loops; below 1 is clean),level at 1 m dB SPL".split(","))
        for k in sorted(idx):
            q = idx[k]
            w.writerow([k, f"{q['sec']:.2f}", q["ch"], f"{q['loud']:.1f}", f"{q['mean']:.1f}", "-1.5", f"{q['f10']:.0f}", f"{q['f50']:.0f}", f"{q['f90']:.0f}", f"{q['seam']:.2f}" if q["seam"] else "", SOUNDS[q["name"]]["spl"]])
    mb = sum(f.stat().st_size for f in OUT.glob("*.wav")) / 1e6
    print(f"made {len(jobs) - bad}, failed {bad}, {time.time() - t:.0f} s, {len(idx)} files, {mb:.0f} MB")
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
