"""Shoot the game side of the comparison pairs again with the current build, at the same cameras.

    python Tools/pairs.py table                      write Pairs/shots.json from Work/logs/runs.jsonl (which command made which picture)
    python Tools/pairs.py shoot [--only a,b] [--exe Work/testbuild/Windows/DinoHunter.exe] [--sb name]
    python Tools/pairs.py sheet [--only a,b]         reference | old game picture | best new frame, for a look before accepting
    python Tools/pairs.py accept a,b|all [--frame a=12]   copy the new frame over Pairs/<name>_game.png

New frames: Work/pairs/<run>/s_000.png ... The frame most like the old picture is proposed; another one can be chosen by number.
"""
import argparse, datetime as dt, json, shutil, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
P, W, T = ROOT / "Pairs", ROOT / "Work" / "pairs", ROOT / "Pairs" / "shots.json"


def table():
    old = json.loads(T.read_text(encoding="utf-8")) if T.is_file() else {}
    runs = [json.loads(x) for x in open(ROOT / "Work/logs/runs.jsonl", encoding="utf-8")]
    runs = [r for r in runs if r["kind"] in ("main", "packaged") and any(a.lower().startswith("-shot=") for a in r["args"])]
    root = str(ROOT).replace("\\", "/") + "/"
    for f in sorted(P.glob("*_game.png")):
        n = f.name[:-9]; t = dt.datetime.fromtimestamp(f.stat().st_mtime).isoformat()
        c = [r for r in runs if r["start"] < t and t[:10] == r["start"][:10]][-1:]
        if n in old or not c: continue
        old[n] = [a.replace(root, "") for a in c[0]["args"] if not a.startswith("/Game/") and not a.lower().startswith("-shot=")]
    T.write_text(json.dumps(old, indent=1, ensure_ascii=False), encoding="utf-8"); print(len(old), "pairs with a command")
    print("without:", [f.name[:-9] for f in P.glob("*_game.png") if f.name[:-9] not in old])


def key(args): return "|".join(a for a in args if not a.lower().startswith(("-res=",)))


def small(f):
    a = np.asarray(Image.open(f).convert("RGB").resize((160, 90), Image.BILINEAR), np.float32) / 255
    g = a.mean(2); gx, gy = np.gradient(g); v = np.concatenate([(g - g.mean()).ravel(), 2 * gx.ravel(), 2 * gy.ravel()]); return v / (np.linalg.norm(v) + 1e-6)


def groups(names):
    J = json.loads(T.read_text(encoding="utf-8")); G = {}
    for n in names or J:
        if n in J: G.setdefault(key(J[n]), []).append(n)
    return J, G


def best(n):
    d = W / json.loads((W / "where.json").read_text())[n]; fr = sorted(d.glob("s*.png")); o = small(P / f"{n}_game.png")
    s = [float(small(f) @ o) for f in fr]; i = int(np.argmax(s)) if s else -1
    return (fr[i], s[i], i) if fr else (None, 0, -1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["table", "shoot", "sheet", "accept"]); ap.add_argument("what", nargs="?"); ap.add_argument("--only"); ap.add_argument("--exe"); ap.add_argument("--sb"); ap.add_argument("--frame", action="append", default=[]); ap.add_argument("--max", type=float, default=400, help="skip runs longer than this many game seconds")
    a = ap.parse_args(); names = a.only.split(",") if a.only else None; W.mkdir(parents=True, exist_ok=True); wf = W / "where.json"
    if a.cmd == "table": return table()
    if a.cmd == "shoot":
        J, G = groups(names); where = json.loads(wf.read_text()) if wf.is_file() else {}
        for ns in G.values():
            args = J[ns[0]]; sec = max([float(x.split("=")[1]) for x in args if x.lower().startswith("-seconds=")] or [0])
            if sec > a.max: print("skipped", ns, sec, "s"); continue
            d = W / ns[0]; shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
            cmd = [sys.executable, str(ROOT / "Tools/game.py")] + (["--sb", a.sb] if a.sb else ["--packaged"]) + (["--exe", str((ROOT / a.exe).resolve())] if a.exe else []) + ["--timeout", "900", "--show", "3", "--"] + args + [f"-Shot={d}/s.png".replace("\\", "/")]
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, errors="replace")
            for n in ns: where[n] = d.name
            wf.write_text(json.dumps(where)); fr = len(list(d.glob("s*.png")))
            print(ns, "exit", r.returncode, fr, "frames", [(n, best(n)[2], round(best(n)[1], 2)) for n in ns] if fr else r.stdout[-300:], flush=True)
    elif a.cmd == "sheet":
        J, G = groups(names); where = json.loads(wf.read_text()); L = [n for ns in G.values() for n in ns if n in where]; F = []
        for n in L:
            b = best(n)[0]
            if b: F += [str(P / f"{n}_ref.png"), str(P / f"{n}_game.png"), str(b)]
        for i in range(0, len(F), 12): subprocess.run([sys.executable, str(ROOT / "Tools/sheet.py"), str(W / f"sheet_{i // 12}.png"), "--w", "640", "--cols", "3"] + F[i:i + 12])
    else:
        J, G = groups(None if a.what == "all" else a.what.split(",")); pick = dict(x.split("=") for x in a.frame)
        for n in [n for ns in G.values() for n in ns]:
            b, s, i = best(n)
            if n in pick: b = sorted(b.parent.glob("s*.png"))[int(pick[n])]
            if b: Image.open(b).convert("RGB").save(P / f"{n}_game.png"); print(n, b.name, round(s, 2))


if __name__ == "__main__":
    main()
