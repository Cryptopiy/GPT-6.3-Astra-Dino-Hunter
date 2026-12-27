"""Rewrites the generated file table of Docs/AUDIO.md from manifest.json (between the TABLE marks)."""
import json, re
from collections import OrderedDict
from core import OUT, ROOT
G = OrderedDict()
for d in json.loads((OUT / "manifest.json").read_text(encoding="utf8")): G.setdefault((d["group"], d["name"].rsplit("_", 1)[0]), []).append(d)
L = []; last = None
rg = lambda v, f="{:.0f}": f.format(min(v)) if f.format(min(v)) == f.format(max(v)) else f.format(min(v)) + ".." + f.format(max(v))
for (g, n), v in G.items():
    if g != last: L += [f"\n**{g}**\n", "| name | n | s | LUFS | peak | mix gain | loop | ch | radius m | use |", "|---|---|---|---|---|---|---|---|---|---|"]; last = g
    use = []; [use.append(d["use"]) for d in v if d["use"] not in use]; r = v[0]["radius_m"]
    L.append(f"| `{n}` | {len(v)} | {rg([d['sec'] for d in v], '{:.1f}')} | {rg([d['lufs'] for d in v])} | {rg([d['peak'] for d in v])} | {rg([d['gain_db'] for d in v], '{:+.0f}')} | {'yes' if v[0]['loop'] else ''} | {v[0]['ch']} | {'' if not r else f'{r[0]:g} / {r[1]:g}'} | {'; '.join(use)} |")
p = ROOT / "Docs" / "AUDIO.md"; s = p.read_text(encoding="utf8")
p.write_text(re.sub(r"<!-- TABLE -->.*<!-- /TABLE -->", lambda m: "<!-- TABLE -->\n" + "\n".join(L) + "\n<!-- /TABLE -->", s, flags=re.S), encoding="utf8"); print(len(G), "rows")
