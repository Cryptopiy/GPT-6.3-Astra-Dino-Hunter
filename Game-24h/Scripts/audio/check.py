"""Measured quality check of every file. python Scripts/audio/check.py -> Work/audio/check.json and a list of problems."""
import json, sys, numpy as np, soundfile as sf
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from core import OUT, ROOT, SR, lufs, robust
from scipy import signal
MF = [60, 120, 200, 320, 480, 700, 1000, 1400, 2000, 2800, 4000, 5600, 8000, 11000, 16000, 22000]
def feat(m):
    f, t, S = signal.stft(m, SR, nperseg=1024, noverlap=768); P = np.abs(S) ** 2
    B = np.array([P[(f >= a) & (f < b)].sum(0) for a, b in zip(MF[:-1], MF[1:])]); L = 10 * np.log10(B + 1e-12); return L
def one(d): return robust(one_, d)
def one_(d):
    x, sr = sf.read(OUT / d["file"]); m = x if x.ndim == 1 else x.mean(1); o = dict(name=d["name"]); p = []
    a = np.abs(x).max(); o["peak"] = 20 * np.log10(a); o["dc"] = float(np.abs(x.mean(0)).max()); o["crest"] = 20 * np.log10(a / np.sqrt((x ** 2).mean()))
    if sr != SR: p.append("rate")
    if a > .9995: p.append("clip")
    if o["dc"] > 4e-3: p.append(f"dc {o['dc']:.5f}")
    if x.ndim == 2: o["corr"] = float(np.corrcoef(x[::7, 0], x[::7, 1])[0, 1])
    if d["loop"]:
        # seam: the step and the local spectrum across the loop point against the rest of the file
        y = np.concatenate([m[-4800:], m[:4800]]); jump = abs(m[0] - m[-1]); o["seam"] = float(jump / (np.percentile(np.abs(np.diff(m)), 99.9) + 1e-9))
        h = signal.sosfilt(signal.butter(4, 6000, "highpass", fs=SR, output="sos"), np.concatenate([m[-9600:], m[:9600]])); e = lambda q: np.sqrt((q ** 2).mean()); o["seam_hf"] = float(e(h[9360:9840]) / (np.median([e(h[k:k + 480]) for k in range(2000, 17000, 480)]) + 1e-9))
        if o["seam"] > 1.5: p.append(f"seam {o['seam']:.1f}")
        if o["seam_hf"] > 4: p.append(f"seam hf {o['seam_hf']:.1f}")
        env = np.array([np.sqrt((m[k:k + 2400] ** 2).mean()) for k in range(0, len(m) - 2400, 2400)]); env = np.log(env + 1e-6)
        o["env_range"] = float(8.69 * (np.percentile(env, 95) - np.percentile(env, 5)))
        env = (env - env.mean()) / (env.std() + 1e-9); ac = np.fft.irfft(np.abs(np.fft.rfft(env)) ** 2); ac /= ac[0]; k = slice(min(120, len(ac) // 4), len(ac) // 2); o["period"] = float(ac[k].max()); o["period_s"] = float((np.argmax(ac[k]) + k.start) * .05)
        if o["period"] > .5 and not any(w in d["name"] for w in ("breath", "heart")): p.append(f"repeats {o['period']:.2f} at {o['period_s']:.1f}s")
    else:
        L = np.abs(m); 
        if L[0] > .02 * a or L[-1] > .01 * a: p.append("edge")
    if len(m) > 12000:      # ringing: a narrow line that stands far above its neighbours for long
        f, q = signal.welch(m, SR, nperseg=4096); md = signal.medfilt(q, 61); r = 10 * np.log10(q / (md + q.max() * 1e-7)); i = np.argmax(r * (f > 100)); o["line"] = float(r[i]); o["line_hz"] = float(f[i])
    P = np.abs(np.fft.rfft(m)) ** 2; F = np.fft.rfftfreq(len(m), 1 / SR); o["centroid"] = float((F * P).sum() / P.sum()); o["lufs"] = lufs(x); o["problems"] = p
    fe = feat(m[:SR * 6]); T = np.linspace(0, fe.shape[1] - 1, 24).astype(int); return o, (None if d["loop"] else fe[:, T])
if __name__ == "__main__":
    man = json.loads((OUT / "manifest.json").read_text(encoding="utf8"))
    res = [one(d) for d in man]
    G = defaultdict(list)
    for (o, f), d in zip(res, man):
        if f is not None: G[d["name"].rsplit("_", 1)[0]].append((o, f))
    sim = {}
    for g, v in G.items():
        if len(v) < 2: continue
        D = [np.sqrt((((a[1] - a[1].max()).clip(-50) - (b[1] - b[1].max()).clip(-50)) ** 2).mean()) for i, a in enumerate(v) for b in v[i + 1:]]; sim[g] = (min(D), float(np.mean(D)))
        lv = [a[0]["lufs"] for a in v]
        if min(D) < 3.0: print(f"SAME?  {g}: nearest pair {min(D):.1f} dB")
        if max(lv) - min(lv) > 3: print(f"LEVEL  {g}: spread {max(lv) - min(lv):.1f} LU")
    for o, _ in res:
        if o["problems"]: print("PROBLEM", o["name"], o["problems"])
    lp_ = [o for o, _ in res if "seam" in o]; print("loops", len(lp_), "worst seam", max(o["seam"] for o in lp_)); 
    for o in lp_: print(f"  {o['name']:30s} seam {o['seam']:.2f} hf {o['seam_hf']:.2f} range {o['env_range']:.1f} dB, repeat {o['period']:.2f} at {o['period_s']:.1f}s corr {o.get('corr', 1):.2f}")
    print("strongest lines:"); [print(f"  {o['name']:32s} {o['line']:.0f} dB at {o['line_hz']:.0f} Hz") for o in sorted((o for o, _ in res if "line" in o), key=lambda o: -o["line"])[:25]]
    print("variant distance, smallest:", sorted((round(v[0], 1), g) for g, v in sim.items())[:12])
    (ROOT / "Work/audio/check.json").write_text(json.dumps(dict(files=[o for o, _ in res], variants=sim), indent=0, default=float))
