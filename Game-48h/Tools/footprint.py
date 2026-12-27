"""Count the game's disk use without following junctions or counting hard links twice."""
import argparse
import os
from collections import Counter
from pathlib import Path
import shutil
import stat

ROOT = Path(__file__).resolve().parents[1]


def measure(depth=1):
    seen = set()
    sizes = Counter()
    todo = [ROOT]
    while todo:
        path = todo.pop()
        try:
            entries = os.scandir(path)
        except FileNotFoundError:
            continue  # transient shader and staging directories
        except PermissionError:
            if path != ROOT / "_scratch/uat/release-37dak9mz":
                raise
            # A private, empty directory left by tempfile on Windows. The sandbox
            # could not create even the first child here, so no asset was staged.
            print("Empty inaccessible staging directory:", path.relative_to(ROOT))
            continue
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
                if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    continue
                if stat.S_ISDIR(info.st_mode):
                    todo.append(Path(entry.path))
                    continue
                if not stat.S_ISREG(info.st_mode):
                    continue
                if info.st_nlink != 1:
                    file_id = entry.inode()
                    if file_id and file_id in seen:
                        continue
                    seen.add(file_id)
                sizes["/".join(Path(entry.path).relative_to(ROOT).parts[:depth])] += info.st_size
            except FileNotFoundError:
                continue
    return sizes


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--depth", type=int, default=1)
    args = ap.parse_args()
    sizes = measure(args.depth)
    for k, size in sizes.most_common():
        if size > 1e7:
            print(f"{size / 2**30:7.3f} GiB {k}")
    print(f"Total {sum(sizes.values()) / 2**30:.2f} GiB, free W {shutil.disk_usage(ROOT).free / 2**30:.2f} GiB")
