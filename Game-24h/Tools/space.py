"""Disk use, excluding junctions inside the old branch workspaces."""
from pathlib import Path
import os,sys,shutil
from collections import Counter
ROOT=Path(__file__).absolute().parents[1]
def sizes(root=ROOT,depth=1):
    stats=Counter()
    stack=[(root,(),0)]
    while stack:
        path,pre,d=stack.pop()
        key='/'.join(pre)
        try:
            with os.scandir(path) as ds:
                for e in ds:
                    try:
                        s=e.stat(follow_symlinks=False)
                        if getattr(s,'st_file_attributes',0) & 0x400: continue
                        if e.is_dir(follow_symlinks=False): stack.append((e.path, pre+(e.name,) if d<depth else pre, d+1))
                        else: stats[key]+=s.st_size
                    except FileNotFoundError: pass
        except FileNotFoundError: pass
    return stats
if __name__=="__main__":
    depth=int(sys.argv[1]) if len(sys.argv)>1 else 1
    stats=sizes(depth=depth)
    print("Game-24h %.2f GiB / 45   W free %.2f GiB"%(sum(stats.values())/2**30,shutil.disk_usage(ROOT).free/2**30))
    for k,n in stats.most_common():
        if n>60*2**20: print("%6.2f"%(n/2**30),k)
