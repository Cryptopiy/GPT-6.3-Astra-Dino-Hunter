"""Whole day of the reserve: map of all tracks, feeding / drinking / resting places, activity over the hours, checks.

    python Scripts/ai/daymap.py Work/ai/day/day_01.json [--out Work/ai/day_01.png]
"""
import argparse, collections, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from common import *
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
ap = argparse.ArgumentParser(); ap.add_argument("file"); ap.add_argument("--out", default=""); a = ap.parse_args(); f = Path(a.file); d = load(f); m = load_map(str(f.parent)); T = d["tasks"]; an = {x["i"]: x for x in d["animals"]}
SP = ["Triceratops", "Parasaurolophus", "TRex", "Deinonychus", "Pachycephalosaurus", "Ankylosaurus", "Gallimimus"]; SC = ["#ff8c1a", "#ffe14d", "#e02020", "#b04ae0", "#35c2ff", "#101010", "#ffffff"]
tr = collections.defaultdict(list)
for s in d["samples_t"]:
    for q in s[7]: tr[q[0]].append((s[0], s[1], *q[1:]))
tr = {k: np.array(v, float) for k, v in tr.items()}
fig = plt.figure(figsize=(21, 13), dpi=80); ax = fig.add_axes([0.015, 0.03, 0.59, 0.94]); ax.imshow(map_image(m), extent=EXT)
for i, q in tr.items():
    c = SC[SP.index(an[i]["species"])]; ax.plot(q[:, 3], q[:, 2], "-", lw=0.7, color=c, alpha=0.8)
    for name, mk, s in (("drink", "v", 26), ("rest", "s", 9), ("sleep", "s", 14), ("bathe", "D", 26)):
        k = T.index(name); on = np.flatnonzero((q[:, 6] == k) & (np.diff(q[:, 6], prepend=-1) != 0)); ax.scatter(q[on, 3], q[on, 2], s=s, marker=mk, color=c, edgecolors="k", linewidths=0.5, zorder=3)
for n, c in zip(SP, SC): ax.plot([], [], color=c, lw=3, label=n)
ax.legend(loc="lower left", fontsize=9, framealpha=0.7); ax.set_xlim(-1512, 1512); ax.set_ylim(-1512, 1512); ax.set_title(f"{f.stem}: tracks of {len(tr)} animals; v drink, small squares rest/sleep, diamonds bath", fontsize=10)
# activity by hour
keep = ["sleep", "rest", "feed", "drink", "bathe", "scratch", "play", "spar", "watch", "idle", "lead", "follow", "regroup", "assess", "flee", "look back", "patrol", "track", "stalk", "rush", "eat carcass", "warn", "charge", "guard", "freeze", "slip away", "shadow", "leave"]
for r, sp in enumerate(SP):
    bx = fig.add_axes([0.64, 0.865 - r * 0.133, 0.35, 0.105]); Q = [tr[i] for i in tr if an[i]["species"] == sp]
    if not Q: continue
    A = np.concatenate(Q); h = np.floor((A[:, 1] - d["hour"]) % 24 * 2).astype(int); H = np.zeros((len(keep), 48))
    for k, n in enumerate(keep): np.add.at(H[k], h[A[:, 6] == T.index(n)], 1)
    H /= np.maximum(H.sum(0), 1); base = np.zeros(48); x = (d["hour"] + np.arange(48) / 2)
    for k, n in enumerate(keep): bx.bar(x, H[k], 0.5, bottom=base, color=TCOL.get(n, "#aaa"), align="edge"); base += H[k]
    bx.set_xlim(d["hour"], d["hour"] + 24); bx.set_xticks(range(int(d["hour"]), int(d["hour"]) + 25, 2)); bx.set_xticklabels([str(v % 24) for v in range(int(d["hour"]), int(d["hour"]) + 25, 2)], fontsize=6); bx.set_yticks([]); bx.set_title(f"{sp} ({len(Q)})", fontsize=8, pad=2)
fig.legend([plt.Rectangle((0, 0), 1, 1, color=TCOL.get(n, "#aaa")) for n in keep], keep, ncol=9, fontsize=7, loc="lower right", bbox_to_anchor=(0.995, 0.0), frameon=False)
out = Path(a.out) if a.out else f.with_suffix(".png"); fig.savefig(out); print("picture", out)
hours = d["seconds"] * 12 / 3600; print(f'{hours:.1f} game hours, {d["wall"]:.0f} s wall, {d["tick_ms"]:.3f} ms per tick (worst {d["worst_ms"]:.1f}), stuck {sum(x["stuck"] for x in d["animals"])}, samples in deep water {d["in_water"]}, in rock {d["in_rock"]} of {d["samples"]}')
for sp in SP:
    ids = [i for i in tr if an[i]["species"] == sp]
    if not ids: continue
    n = lambda t: np.mean([((tr[i][:, 6] == T.index(t)) & (np.diff(tr[i][:, 6], prepend=-1) != 0)).sum() for i in ids]); sh = lambda *t: 100 * np.mean([np.isin(tr[i][:, 6], [T.index(k) for k in t]).mean() for i in ids])
    print(f'{sp:20s} n {len(ids):2d}  way {np.mean([an[i]["way"] for i in ids]) / 1000:.1f} km  drinks {n("drink"):.1f} (none: {sum(((tr[i][:, 6] == T.index("drink")).sum() == 0) for i in ids)})  feeding {sh("feed"):.0f}%  rest {sh("rest", "sleep"):.0f}%  on the way {sh("lead", "follow"):.0f}%  danger {sh("assess", "flee", "look back", "warn", "charge", "recover", "guard", "freeze", "slip away", "shadow"):.0f}%  hunting {sh("track", "stalk", "rush", "eat carcass", "patrol", "leave"):.0f}%  play {n("play"):.1f} spar {n("spar"):.1f} mud {n("bathe"):.1f} scratch {n("scratch"):.1f}  dead {sum(1 - an[i]["alive"] for i in ids)}  needs {np.mean([an[i]["needs"] for i in ids], 0).round(2)}')
E = collections.Counter((x[2], x[3].split(",")[0][:40]) for x in d["log"] if x[2] in ("rush", "outcome", "dead", "charge", "eat", "warn", "quarrel", "guard", "arrive")); print("events:", "; ".join(f"{a} {b} x{n}" for (a, b), n in E.most_common(40)))
