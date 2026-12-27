"""Builds the meshes of the understory: Assets/build/understory/<name>.dmesh, stats.json.

    python Assets/understory/plants.py [name part ...]      # all, or those whose name contains one of the words; run atlas.py first
    --missing: only meshes without a file, -v: stop at the first error
"""
import json
import sys
import time

from plants_c import REG
from leaflib import BUILD, load_atlas


def main():
    words = [w for w in sys.argv[1:] if not w.startswith("-")]
    at = load_atlas()
    f = BUILD / "stats.json"
    st = json.loads(f.read_text()) if f.exists() else {}
    for n, fn in REG.items():
        if words and not any(w in n for w in words):
            continue
        if "--missing" in sys.argv and (BUILD / f"{n}.dmesh").exists():
            continue
        t0 = time.time()
        for attempt in range(6):           # the machine is shared and sometimes out of memory for a moment
            try:
                pl, kw = fn(n, at)
                st[n] = pl.finish(BUILD / f"{n}.dmesh", **kw)
                break
            except MemoryError:
                print(f"{n}: no memory, waiting", flush=True)
                time.sleep(20)
            except (KeyError, ValueError, IndexError) as e:
                print(f"{n}: not built, {type(e).__name__} {e}", flush=True)
                if "-v" in sys.argv:
                    raise
                break
        print(f"   {time.time() - t0:.1f} s", flush=True)
        f.write_text(json.dumps(st, indent=0))


if __name__ == "__main__":
    main()
