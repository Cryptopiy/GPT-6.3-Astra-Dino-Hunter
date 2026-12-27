"""Reads the runs of sim.py: one picture per run (map + lanes of tasks, alarm, events), a classification of the outcome, a table.

    python Scripts/ai/timeline.py <folder> [--pics 4] [--table Work/ai/table.md] [--text Triceratops_careful_01]
"""
import argparse, collections, re, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from common import *

def classify(d):
    """End of the hunt + the way the animals behaved, only from the log."""
    g = d["group"]; mine = {a["i"] for a in d["animals"] if a["group"] == g}; t0 = d["arrive"]; L = [x for x in d["log"] if x[0] >= t0]
    own = [x for x in L if x[1] in mine]; man = [x for x in L if x[1] == -2]
    shots = [x for x in man if x[2] == "shot"]; hits = [x for x in shots if x[3].startswith("hits")]; died = any("dies" in x[3] for x in man)
    # A glancing impact still has an action in the log. It does not
    # produce a wound, start a blood trail or mark the time of a fatal hit.
    shields = [x for x in hits if "armour turns" in x[3]]
    wounds = [x for x in hits if "armour turns" not in x[3]]
    dead = [x for x in own if x[2] == "dead"]; t_shot = shots[0][0] if shots else 1e9
    notice = next((x for x in own if x[2] == "alarm" and "calm -> " in x[3] and ("man" in x[3] or "something" in x[3])), None)
    fl = [x for x in own if x[2] == "flee"]; early = [x for x in fl if x[0] < t_shot]
    tx = " | ".join(x[2] + " " + x[3] for x in own)
    tags = []
    def tag(c, n):
        if c: tags.append(n)
    tag(" charge" in tx and "in earnest" in tx, "charged"); tag("bluff" in tx and "charge" in tx, "bluff charge"); tag("trunk stops" in tx, "tree saved him"); tag("ran past" in tx, "ran past"); tag("warning was enough" in tx, "warned, he left"); tag("| warn " in "| " + tx and " charge " not in tx, "warned")
    tag(bool(shields), "plate hit")
    tag("swings the club" in tx, "club"); tag("guard turns the tail" in tx, "tail to him"); tag("pressed down until" in tx, "pressed down")
    tag("starts to follow" in tx or "-> shadow" in tx, "followed him"); tag("stared down" in tx, "stared down"); tag("slipped away" in tx, "slipped away"); tag("dares a dash" in tx, "dashed at him"); tag("loses interest" in tx, "lost interest")
    tag("rush at the man" in tx, "attacked"); tag("-> stalk" in tx, "stalked"); tag("-> track" in tx, "tracked scent"); tag("does not like it" in tx or "goes round him" in tx, "avoided him"); tag("cannot catch" in tx or "out of breath" in tx, "gave up the run")
    tag("rears up" in tx, "reared up"); tag("barks" in tx, "barked"); tag("moves off" in tx, "walked off")
    if d["style"] == 2 and not died: end = ("ran" if fl else "attacked, he lived" if any(t in tags for t in ("charged", "attacked", "club", "dashed at him")) else "warned him off" if any("warned" in t for t in tags) else "tail or belly to the ground" if any(t in tags for t in ("tail to him", "pressed down")) else
        "followed him" if "followed him" in tags else "went away quietly" if any(t in tags for t in ("walked off", "slipped away", "avoided him")) else "let him near" if notice else "never noticed him")
    elif died: end = "man killed"
    elif dead: end = "killed at once" if dead[0][0] - (wounds[0][0] if wounds else dead[0][0]) < 25 else "killed after a search"
    elif wounds: end = "wounded, got away"
    elif shields: end = "armour held"
    elif early and not shots: end = "ran before a shot"
    elif shots: end = "missed, ran" if fl else "missed, stayed"
    elif not notice: end = "never noticed him"
    elif any(t in tags for t in ("walked off", "slipped away", "avoided him")): end = "went away quietly"
    else: end = "noticed, no shot"
    m = re.search(r"\((\w+) by ([\w ]+), (\d+) m", notice[3]) if notice else None
    causes = collections.Counter(re.search(r"by ([\w ]+),", x[3]).group(1) for x in own if x[2] == "alarm" and "calm -> " in x[3] and " by " in x[3])
    first = [x[0] for x in fl[:1]]; spread = 0
    if fl:
        f1 = {}; [f1.setdefault(x[1], x[0]) for x in fl if x[0] - fl[0][0] < 12]; spread = max(f1.values()) - min(f1.values()) if len(f1) > 1 else 0
    return dict(end=end, tags=tags, notice_t=notice[0] - t0 if notice else None, notice_by=m.group(2) if m else "", notice_m=int(m.group(3)) if m else None, shots=len(shots), shield_hits=len(shields), wounds=len(wounds), flee_spread=spread, n=len(mine), causes=causes)

def picture(d, c, f, folder):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    m = load_map(folder); g = d["group"]; T = d["tasks"]; S = d["samples_t"]; an = {a["i"]: a for a in d["animals"]}; mine = [a["i"] for a in d["animals"] if a["group"] == g]
    tr = collections.defaultdict(list)
    for s in S:
        for q in s[7]: tr[q[0]].append((s[0], *q[1:]))
    others = [i for i in tr if i not in mine and an[i]["species"] in ("TRex",) and i in tr][:1]; lanes = mine[:10] + others
    man = np.array([[s[0], s[2], s[3]] for s in S if s[2] < 9000]); t0 = d["arrive"]
    fig = plt.figure(figsize=(19, 9.2), dpi=90); ax = fig.add_axes([0.02, 0.05, 0.42, 0.88]); ax.imshow(map_image(m), extent=EXT, interpolation="bilinear")
    P = [np.array(tr[i])[:, 1:3] for i in mine if i in tr]; A = np.concatenate(P + ([man[:, 1:3]] if len(man) else [])); x0, y0 = A.min(0) - 40; x1, y1 = A.max(0) + 40; h = max(x1 - x0, y1 - y0, 200) / 2; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    ax.set_xlim(cy - h, cy + h); ax.set_ylim(cx - h, cx + h)
    for i in lanes:
        q = np.array(tr[i]); seg = np.stack([q[:-1, [2, 1]], q[1:, [2, 1]]], 1); ok = np.abs(seg[:, 0] - seg[:, 1]).max(1) < 60; ax.add_collection(LineCollection(seg[ok], colors=[ACOL[int(a)] for a in q[:-1, 7][ok]], linewidths=2.2 if i in mine else 1.4)); ax.plot(q[0, 2], q[0, 1], "o", ms=4, color="w", mec="k"); ax.text(q[-1, 2], q[-1, 1], str(an[i]["id"]) + ("c" if an[i]["calf"] else ""), fontsize=7)
    if len(man): ax.plot(man[:, 2], man[:, 1], "-", color="k", lw=1.6); ax.plot(man[0, 2], man[0, 1], "k^", ms=8)
    for x in d["log"]:
        if x[2] == "shot": ax.plot(x[5], x[4], "*", ms=13, color="yellow" if "miss" in x[3] else "red", mec="k")
        if x[2] == "dead": ax.plot(x[5], x[4], "X", ms=11, color="k", mec="w")
    w = d["wind"]; ax.annotate("wind", xy=(0.1 + 0.06 * w[1] / np.hypot(*w), 0.92 + 0.06 * w[0] / np.hypot(*w)), xytext=(0.1, 0.92), xycoords="axes fraction", textcoords="axes fraction", arrowprops=dict(arrowstyle="->", lw=2), fontsize=9)
    ax.set_title(f'{d["species"]} {f.stem}  hour {d["hour"]:.1f}  {c["end"]}  [{", ".join(c["tags"])}]', fontsize=9)
    bx = fig.add_axes([0.5, 0.30, 0.49, 0.63]); used = {}
    for k, i in enumerate(lanes):
        q = np.array(tr[i]); y = len(lanes) - k; t = q[:, 0]; ch = np.flatnonzero(np.diff(q[:, 5], prepend=-1)); 
        for a, b in zip(ch, list(ch[1:]) + [len(q) - 1]): n = T[int(q[a, 5])]; used[n] = 1; bx.barh(y, t[b] - t[a], left=t[a], height=0.42, color=TCOL.get(n, "#999"), align="edge", lw=0)
        bx.plot(t, y - 0.04 - 0.38 * (1 - q[:, 6]), color="#333", lw=0.7); bx.text(t[0], y + 0.43, f'{an[i]["species"][:5]} {an[i]["id"]}{"c" if an[i]["calf"] else ""} b{an[i]["bold"]:.1f} c{an[i]["caution"]:.1f}', fontsize=6.5)
    for x in d["log"]:
        if x[1] == -2: bx.axvline(x[0], color="r" if x[2] == "shot" else "#777", lw=1.0 if x[2] == "shot" else 0.6, ls="-" if x[2] == "shot" else ":"); bx.text(x[0], len(lanes) + 1.0, x[3][:34], fontsize=6, rotation=28, color="r" if x[2] == "shot" else "#444")
    bx.set_ylim(0.4, len(lanes) + 1); bx.set_yticks([]); bx.set_xlim(S[0][0], S[-1][0]); bx.legend([plt.Rectangle((0, 0), 1, 1, color=TCOL.get(n, "#999")) for n in used], list(used), fontsize=6.5, ncol=8, loc="upper center", bbox_to_anchor=(0.5, -0.04), frameon=False)
    cxs = fig.add_axes([0.5, 0.05, 0.49, 0.13]); 
    if len(man):
        mt = {round(t, 2): (x, y) for t, x, y in man}
        for i in mine[:10]: q = [(p[0], np.hypot(p[1] - mt[round(p[0], 2)][0], p[2] - mt[round(p[0], 2)][1])) for p in tr[i] if round(p[0], 2) in mt]; q = np.array(q); cxs.plot(q[:, 0], q[:, 1], lw=0.8)
        cxs.set_ylabel("m to man", fontsize=7); cxs.set_xlim(S[0][0], S[-1][0]); cxs.set_ylim(0, 400); cxs.grid(alpha=0.3)
    fig.savefig(f.with_suffix(".png")); plt.close(fig)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("folder"); ap.add_argument("--pics", type=int, default=0); ap.add_argument("--table", default=""); ap.add_argument("--text", default=""); ap.add_argument("--only", default=""); a = ap.parse_args(); F = Path(a.folder)
    if a.text:
        d = load(F / f"{a.text}.json"); nm = {x["i"]: f'{x["species"][:6]}{x["id"]}{"c" if x["calf"] else ""}' for x in d["animals"]}; nm[-2] = "MAN"; near = {x["i"] for x in d["animals"] if x["group"] == d["group"]} | {-2}
        for x in d["log"]:
            if x[1] in near and x[0] > d["arrive"] - 30 and x[2] != "voice": print(f"{x[0]:7.1f} {nm[x[1]]:10s} S{x[6]:.2f} {x[2]}: {x[3]}")
        print(classify(d)); sys.exit()
    R = collections.defaultdict(list); pics = collections.Counter()
    for f in sorted(F.glob("*.json")):
        if a.only and a.only not in f.stem: continue
        d = load(f)
        if d["mode"] != "Hunt": continue
        c = classify(d); R[d["species"]].append((f.stem, d, c)); 
        if pics[d["species"]] < a.pics: pics[d["species"]] += 1; picture(d, c, f, str(F))
    out = ["| Species | runs | outcomes | behaviour seen | noticed by | noticed at, m (median, range) | herd reacts within, s |", "|---|---|---|---|---|---|---|"]
    for sp, L in R.items():
        e = collections.Counter(c["end"] for _, _, c in L); t = collections.Counter(x for _, _, c in L for x in c["tags"]); by = collections.Counter(c["notice_by"] for _, _, c in L if c["notice_by"]); nm = [c["notice_m"] for _, _, c in L if c["notice_m"]]; sp_ = [c["flee_spread"] for _, _, c in L if c["flee_spread"] > 0]
        q = lambda C: ", ".join(f"{k} {v}" for k, v in C.most_common())
        out.append(f"| {sp} | {len(L)} | {q(e)} | {q(t)} | {q(by)} | {np.median(nm) if nm else 0:.0f} ({min(nm, default=0)}-{max(nm, default=0)}) | {np.median(sp_) if sp_ else 0:.1f} |")
    print("\n".join(out)); 
    for sp, L in R.items():
        for n, d, c in L: print(f'  {n:34s} {c["end"]:22s} {",".join(c["tags"]):60s} notice {c["notice_by"]} {c["notice_m"]} m t={c["notice_t"]}  stuck {sum(x["stuck"] for x in d["animals"])} flips {d["flips"]}')
    if a.table: Path(a.table).write_text("\n".join(out) + "\n", encoding="utf-8")
