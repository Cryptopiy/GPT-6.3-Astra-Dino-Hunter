"""Keeps the sandbox editor busy for a look-development session: runs scripts dropped into Work/nature/cmd/<n>.json ({"script":..,"args":..}) one after another,
prints into <n>.out (last line DONE ok|FAILED). Ends after ARGS["idle"] seconds without work (default 300)."""
import unreal, os, json, time, io, sys, inspect, traceback
C = ROOT + "/Work/nature/cmd"


def main():
    last = time.time()
    while time.time() - last < ARGS.get("idle", 300):
        todo = sorted(x for x in os.listdir(C) if x.endswith(".json"))
        if not todo: yield 0.3; continue
        p = f"{C}/{todo[0]}"; j = json.load(open(p)); os.remove(p); out = open(p[:-5] + ".out", "w", encoding="utf-8", buffering=1); ok = True; t0 = time.time()
        class W(io.TextIOBase):
            def write(s, x): out.write(x); return len(x)
        for n, m in list(sys.modules.items()):
            f = getattr(m, "__file__", None)
            if f and f.replace("\\", "/").startswith(ROOT + "/Scripts/ue") and "ued_server" not in f: del sys.modules[n]
        try:
            g = {"__name__": "__ued__", "__file__": j["script"], "ARGS": j.get("args") or {}, "ROOT": ROOT, "unreal": unreal}; old = sys.stdout; sys.stdout = W()
            try: exec(compile(open(j["script"], encoding="utf-8").read(), j["script"], "exec"), g); r = g["main"]() if "main" in g else None
            finally: sys.stdout = old
            while inspect.isgenerator(r):
                old = sys.stdout; sys.stdout = W()
                try: v = next(r)
                except StopIteration: break
                finally: sys.stdout = old
                yield v
        except BaseException: out.write(traceback.format_exc()); ok = False
        out.write(f"\nDONE {'ok' if ok else 'FAILED'} {time.time() - t0:.0f} s\n"); out.close(); last = time.time()
    print("session closed")
