"""Check the visual ledger and printable links. No generated image is modified here."""
from collections import Counter
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / 'References/index.jsonl'


def inventory():
    rows = [json.loads(l) for l in LOG.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    # The original queue keeps prior images as _v1, _v2 when reusing an output path.
    counts = Counter(j['file'] for j in rows)
    seen = Counter()
    errors = []
    tracked = {}
    for number, row in enumerate(rows, 1):
        name = row['file']
        seen[name] += 1
        if seen[name] < counts[name]:
            name = name[:-4] + f"_v{seen[name]}.png"
        f = ROOT / name
        if not f.is_file() or not row.get('prompt') or (row.get('model') != "gpt-6.3-astra" and row.get('source') != "author"):
            errors.append(f"{number} invalid row {name}")
        for ref in row.get('refs', []):
            if not (ROOT / ref).is_file() and ref not in row.get("missing_inputs", []):
                errors.append(f"{number} missing source {ref}")
        tracked[name] = number
    for f in (ROOT / 'References').rglob('*.png'):
        if 'src' in f.parts or '_astra' in f.parts:
            continue
        name = f.relative_to(ROOT).as_posix()
        if name not in tracked:
            errors.append("Unlogged reference " + name)
    return tracked, errors


if __name__ == '__main__':
    tracked, errors = inventory()
    m = (ROOT / 'REFERENCE_MAP.md').read_text(encoding="utf-8")
    links = set(re.findall(r'\]\(((?:References|Style|Pairs)/[^)]+\.png)\)', m))
    for link in links:
        if not (ROOT / link).is_file():
            errors.append("Broken link " + link)
    print(f"{len(tracked)} reference records. {len(links)} distinct mapped links. {len(errors)} problem(s).")
    for e in errors:
        print(e)
    sys.exit(1 if errors else 0)
