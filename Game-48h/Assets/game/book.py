"""Assemble the field book from the reviewed Astra prints and a real Reserve frame.
Run from the root of Game-48h. Copies are byte-for-byte, UVs are held by Slate.
"""
from pathlib import Path
import hashlib
import shutil

folder = Path("DinoHunter/Content/DinoData/Book")
folder.mkdir(exist_ok=True, parents=True)
art = Path("References/ui")
items = {name + ".png": art / (name + ".png") for name in (
    "fieldbook_paper", "inspection_paper", "species_index", "stamp_deinonychus", "print_triceratops"
)}
items["loading.png"] = Path("Pairs/lake_morning_clear_game.png")
for path in sorted(art.glob("print_*.png")):
    items[path.name] = path

for name, path in items.items():
    data = path.read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n"), path
    dest = folder / name
    if not dest.exists() or dest.read_bytes() != data:
        shutil.copyfile(path, dest)
    assert dest.read_bytes() == data
    print(name, hashlib.sha256(data).hexdigest()[:16], len(data))

