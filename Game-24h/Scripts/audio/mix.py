"""Checks of sounds that are heard TOGETHER or against each other: python Scripts/audio/mix.py   -> printed table.
shot + tail as the game starts them (same sample), T. rex through a small loudspeaker, order of loudness, insects, breath cycles, echo times."""
import json, sys
import numpy as np, soundfile as sf
from scipy import signal
from core import OUT, SR
M = {d["name"]: d for d in json.loads((OUT / "manifest.json").read_text(encoding="utf8"))}
def rd(n):
    x, _ = sf.read(OUT / n.split("_")[0] / f"{n}.wav", always_2d=True); return x
def env(x, ms=20):
    k = ms * 48; return 10 * np.log10((x[:len(x) // k * k] ** 2).mean(1).reshape(-1, k).mean(1) + 1e-14)
def loud50(x): return 10 * np.log10(np.convolve((x ** 2).mean(1), np.ones(2400) / 2400, "same").max() + 1e-14)
def shot(shot_l=-5., tail_l=dict(forest=-9.85, open=-10.75, lake=-10.)):
    """levels of the game: LUFS of the runtime for 140 dB and 101 / 95 / 100 dB (DinoSound.cpp, Shot)"""
    print("shot + tail, 20 ms rms, dB under the first window"); ok = True
    for k in tail_l:
        for i in range(1, 4):
            a = rd(f"rifle_shot_close_{i:02d}") * 10 ** ((shot_l - M[f"rifle_shot_close_{i:02d}"]["lufs"]) / 20); b = rd(f"rifle_tail_{k}_{i:02d}") * 10 ** ((tail_l[k] - M[f"rifle_tail_{k}_{i:02d}"]["lufs"]) / 20)
            s = b.copy(); s[:len(a)] += a[:len(b)]; e, t = env(s), env(b); r = e[0]; e100, t100 = 10 * np.log10((a[:4800] ** 2).mean()), 10 * np.log10((b[:4800] ** 2).mean())
            L = env(b, 100); late = L[10:].max() - L.max(); p, _ = signal.find_peaks(np.convolve(10 ** (env(b, 10) / 10), np.hanning(13), "same") ** .5 + 0, prominence=10 ** (L.max() / 20) * .03)
            print(f"  {k:6s} {i}", " ".join(f"{q - r:.0f}" for q in e[:16]), f"| at .5 s {e[25] - r:.0f}, 1 s {e[50] - r:.0f} | tail in 100 ms {t100 - e100:.1f} dB under the shot, tail max at {t.argmax() * 20} ms, after 1 s {late:.0f} dB | echo peaks s", [round(q / 100, 2) for q in p.tolist() if q > 40][:7])
def rex():
    print("T. rex: energy above 150 / 250 / 500 Hz of the whole, dB")
    for n in sorted(M):
        if n.startswith("trex_contact"):
            m = rd(n).mean(1); P = np.abs(np.fft.rfft(m)) ** 2; F = np.fft.rfftfreq(len(m), 1 / SR); print("  " + n, [round(float(10 * np.log10(P[F > f].sum() / P.sum())), 1) for f in (150, 250, 500)])
def order():
    print("loudest 50 ms after gain_db, dBFS")
    for n in "rifle_shot_close_01 rifle_tail_forest_01 thunder_near_01 trex_contact_01 trex_alarm_01 para_alarm_02 para_contact_01 tri_contact_01 galli_alarm_01 dstep_giant_soil_01 step_leaves_run_01 step_forest_slow_01 rain_leaves_01 wind_leaves_broad_02 bed_forest_day_01 bed_meadow_insects_01 ui_move_01".split(): print(f"  {n:26s} {loud50(rd(n)) + M[n]['gain_db']:6.1f}  (gain {M[n]['gain_db']})")
def insects():
    m = rd("bed_meadow_insects_01").mean(1); print("meadow bed, octaves:", [(f, round(10 * np.log10((signal.sosfilt(signal.butter(3, (f / 1.41, min(f * 1.41, 23000)), "band", fs=SR, output="sos"), m) ** 2).mean()))) for f in (63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)])
    for a, b in ((3500, 6000), (6000, 9000), (9000, 14000)): e = env(signal.sosfilt(signal.butter(4, (a, b), "band", fs=SR, output="sos"), m)[:, None], 20); print(f"  {a}-{b} Hz: median {np.median(e):.0f}, 99 % {np.percentile(e, 99) - np.median(e):+.0f}, 5 % {np.percentile(e, 5) - np.median(e):+.0f} dB")
def breaths():
    for n in sorted(M):
        if "breath_loop" in n and M[n]["radius_m"]:
            m = rd(n).mean(1); e = np.sqrt(np.convolve(m ** 2, np.hanning(9600), "same")[::480]); l = 20 * np.log10(e / e.max() + 1e-9); p, _ = signal.find_peaks(l, prominence=5, distance=20); print(f"  {n:24s} {len(m) / SR:5.1f} s, peaks {len(p)}, levels", l[p].round().astype(int).tolist())
if __name__ == "__main__":
    for f in sys.argv[1:] or ["shot", "rex", "order", "insects", "breaths"]: globals()[f]()
