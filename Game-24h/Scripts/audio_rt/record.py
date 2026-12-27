"""Records sound scenes through the offline audio device, no window, no GPU:
    python Scripts/audio_rt/record.py [--sb snd] [--out Work/snd/out] forest_day,river_walk,... | every
The scenes are in Source/DinoHunter/Sound/DinoSoundTest.cpp. Pictures afterwards: Scripts/audio_rt/analyse.py"""
import argparse, subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "Tools"))
from slot import Slot
ap = argparse.ArgumentParser(); ap.add_argument("scenes"); ap.add_argument("--sb", default=""); ap.add_argument("--out", default="Work/snd/out"); ap.add_argument("--extra", default=""); ap.add_argument("--timeout", type=int, default=560); a = ap.parse_args()
P = R / "Work" / "sb" / a.sb if a.sb else R; O = R / a.out; O.mkdir(parents=True, exist_ok=True); L = O / "log.txt"
cmd = ["C:/Program Files/Epic Games/UE_5.8/Engine/Binaries/Win64/UnrealEditor-Cmd.exe", str(P / "DinoHunter.uproject"), "/Engine/Maps/Entry", "-game", "-nullrhi", "-deterministicaudio", "-AudioCallbackBufferFrameSize=800", "-benchmark", "-fps=60", "-unattended", "-nosplash", "-nop4",
       "-DDC=InstalledNoZenLocalFallback", f"-LocalDataCachePath={R}/DDC", f"-SndTest={a.scenes}", f"-SndOut={O}", f"-abslog={L}"] + a.extra.split()
with Slot("ue", "sound scenes " + a.scenes[:80]):
    t = time.time(); p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    try: rc = p.wait(a.timeout)
    except subprocess.TimeoutExpired: p.kill(); rc = "killed after timeout"
T = L.read_text(encoding="utf8", errors="replace").splitlines() if L.exists() else []
print("\n".join(x[:260] for x in T if any(k in x for k in ("SndTest", "DinoSound", "Spatialization Plugin", "MaxSources", "Fatal", "Assert", "LogAudioMixer: Err", "LogAudio: Err", "ensure", "Unhandled"))))
print(f"exit {rc}, {time.time()-t:.0f} s")
