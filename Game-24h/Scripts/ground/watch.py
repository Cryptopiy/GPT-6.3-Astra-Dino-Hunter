"""Processes ground textures as soon as their Astra pictures arrive (waits for the height map, 40 min at most)."""
import time, textures as t, traceback
from pathlib import Path
R = t.R; done = {}; t0 = time.time()
def src(n): return next((p for p in (R / f"References/textures/{n}.png", R / f"References/ground/{n}.png") if p.exists()), None)
for n in t.TAB:
    o = t.OUT / f"{n}_CH.png"; s = src(n); h = s.with_name(n + "_H.png") if s else None
    if o.exists() and s and h.exists() and o.stat().st_mtime > max(h.stat().st_mtime, Path(t.__file__).stat().st_mtime): done[n] = "H"
while len([1 for v in done.values() if v == "H"]) < len(t.TAB) and time.time() - t0 < 4 * 3600:
    for n in t.TAB:
        s = src(n)
        if not s: continue
        h = s.with_name(n + "_H.png"); k = "H" if h.exists() or (n == "bark_douglasfir") else "C"
        if done.get(n) in ("H", k): continue
        time.sleep(1)
        try: t.make(n); done[n] = k
        except Exception as e: print(n, repr(e)[:200], flush=True); time.sleep(20)
    time.sleep(10)
