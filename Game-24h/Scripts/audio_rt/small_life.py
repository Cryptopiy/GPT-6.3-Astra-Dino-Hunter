"""Single small sounds that the game places round the listener (sound runtime team): birds, frog, owl, insect, rustle, cone, creak, ringing ears.
Dry mono, the game adds distance, echo and leaves. Uses the synthesis team's instruments in Scripts/audio (read only).
    python Scripts/audio_rt/small_life.py            -> Source_Assets/audio_rt/life_*.wav"""
import sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "Scripts" / "audio"))
import numpy as np, soundfile as sf
from core import *
from mats import *
import nature
OUT2 = R / "Source_Assets" / "audio_rt"; OUT2.mkdir(parents=True, exist_ok=True)

def put(name, i, x, loud, hpf=60, peak=-3):
    x = hp(trim(np.asarray(x, float) - np.mean(x)), hpf); n = len(x); k, e = min(ns(.002), n // 8), min(ns(.03), n // 5)
    x[:k] *= np.linspace(0, 1, k); x[-e:] *= .5 + .5 * np.cos(np.linspace(0, np.pi, e))
    for _ in range(3): x = limit(x * db(loud - lufs(x)), db(peak))
    sf.write(OUT2 / f"life_{name}_{i:02d}.wav", (np.clip(x, -1, 1) * 32767).astype(np.int16), SR, subtype="PCM_16"); print(f"life_{name}_{i:02d} {n/SR:.2f}s {lufs(x):.1f} LUFS peak {todb(np.abs(x).max()):.1f}")

n_of = dict(whistle=8, trill=6, warble=8, dove=4, rasp=5, peep=8, frog=6, owl=3)
for kind, k in n_of.items():
    for i in range(1, k + 1):
        S = nature.Singer(kind, 500 + (i + 1) // 2); put(kind, i, S.phrase(rng(f"life{kind}{i}")), -24)      # two takes of each individual
for i in range(1, 9):       # a small animal in the litter: a few bursts of short steps
    r = rng(f"rustle{i}"); n = ns(r.uniform(.7, 1.9)); x = np.zeros(n); t = .02
    while t < n / SR - .15:
        for _ in range(r.integers(2, 7)):
            for a in r.gamma(1.6, .012, r.integers(3, 9)): add(x, leafcrumb(r, .5), ns(t + a), r.exponential(.5))
            t += r.uniform(.045, .11)
            if t > n / SR - .1: break
        t += r.uniform(.1, .5)
    put("rustle", i, x, -30, 150)
for i in range(1, 6):       # a cone or a dead twig falls through the branches to the ground
    r = rng(f"cone{i}"); n = ns(1.8); x = np.zeros(n); t = .02
    for _ in range(r.integers(2, 6)): add(x, twig(r, r.uniform(.3, .8)), ns(t), r.uniform(.1, .5)); [add(x, leafcrumb(r, .3), ns(t + a), .3) for a in r.gamma(1.5, .02, 5)]; t += r.uniform(.08, .32)
    add(x, thud(r, r.uniform(110, 170), .03, .9), ns(t + .1), .9); [add(x, leafcrumb(r, .5), ns(t + .1 + a), r.exponential(.5)) for a in r.gamma(1.5, .015, 14)]; put("cone", i, x, -29, 50)
for i in range(1, 8): r = rng(f"creak1{i}"); put("creak", i, nature.creak(r), -28, 90)
for i in range(1, 5):
    x = nature.flyby(rng(f"fly1{i}")).sum(1); put("flyby", i, x, -28, 90)
# ears after a shot: a narrow band of noise near 5.6 kHz with weak side bands, no pure tone, fades within three seconds
r = rng("earring"); n = ns(3.4); f = np.fft.rfftfreq(n, 1 / SR); x = 0
for fc, bw, g in ((5600, 22, 1), (6900, 40, .35), (4150, 40, .25)): x = x + g * unit(sfft.irfft((r.standard_normal(len(f)) + 1j * r.standard_normal(len(f))) * np.exp(-((f - fc) / bw) ** 2), n))
put("ear_ring", 1, x * perc(n, .05, 5.) * fadeout(n, .5), -36, 1000)
