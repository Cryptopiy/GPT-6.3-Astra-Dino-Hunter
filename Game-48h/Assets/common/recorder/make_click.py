"""The click of -RecordSyncTest: starts at sample 0 with full level, 20 ms long.
    python Assets/common/recorder/make_click.py
    python Tools/ue.py --project _wt/tools/DinoHunter cmdlet DinoImport -Manifest=Assets/common/recorder/import.json
"""
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
out = ROOT / "Assets/build/recorder/S_RecClick.wav"
out.parent.mkdir(parents=True, exist_ok=True)
t = np.arange(9600) / 48000.0
x = 0.8 * np.cos(2 * np.pi * 2000 * t) * np.exp(-t / 0.004)
x[960:] = 0
with wave.open(str(out), "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(48000)
    w.writeframes((x * 32767).astype("<i2").tobytes())
print(out)
