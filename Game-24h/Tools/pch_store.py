"""Lossless storage for the two local, generated UE precompiled headers.
Use 'python Tools/pch_store.py enable' to store both between builds.
'python Tools/pch_store.py disable' restores ordinary uncompressed files.
Never scans other folders or archives older PCHs from other sessions.
"""
from pathlib import Path
import hashlib, json, os, shutil, sys, time
root = Path(__file__).absolute().parents[1]
store = root/'Work/build/pch'
mode = store/'settings.json'
targets = {'game':'UnrealGame', 'editor':'UnrealEditor'}
min_ctime = 1798092776
def state():
    return mode.exists() and json.loads(mode.read_bytes()).get('active', False)
def paths(target):
    raw = root/'Intermediate/Build/Win64/x64'/targets[target]/'Development/DinoHunter/PCH.DinoHunter.h.pch'
    blob = store/(target+'.pch.zst')
    info = store/(target+'.json')
    for f in (raw, blob, info):
        if not f.resolve().is_relative_to(root.resolve()) or f.resolve()!=f:
            raise OSError('Unexpected path '+str(f))
    return raw,blob,info
def fingerprint(f):
    st=f.stat()
    with f.open('rb') as fp:
        h=hashlib.file_digest(fp,'sha256').hexdigest()
    return dict(sha256=h,mtime=st.st_mtime_ns,atime=st.st_atime_ns,size=st.st_size)
def store_one(target):
    import zstandard as zstd
    raw,blob,info=paths(target)
    if not raw.is_file() or raw.stat().st_ctime<min_ctime:return
    store.mkdir(exist_ok=True,parents=True)
    t0=time.monotonic()
    head=fingerprint(raw)
    if blob.exists() and info.exists():
        prior=json.loads(info.read_bytes())
        if prior['sha256']!=head['sha256']:
            # A UBT rebuild produced a new PCH. Keep the superseded one.
            keep=store/prior['sha256']
            if keep.exists():
                raise FileExistsError(keep)
            keep.mkdir()
            blob.replace(keep/blob.name)
            info.replace(keep/info.name)
    if not blob.exists():
        partial=blob.with_suffix('.partial')
        with raw.open('rb') as src, partial.open('xb') as dst:
            zstd.ZstdCompressor(level=3,write_checksum=True).copy_stream(src,dst,size=head['size'])
        partial.replace(blob)
    with blob.open('rb') as src, zstd.ZstdDecompressor().stream_reader(src) as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=head['sha256']:
            raise ValueError('Compressed PCH failed verification')
    if raw.stat().st_mtime_ns!=head['mtime'] or raw.stat().st_size!=head['size']:
        raise OSError('UBT still writing')
    tmp=info.with_suffix('.tmp')
    tmp.write_text(json.dumps(head,indent=2),encoding='utf-8')
    tmp.replace(info)
    raw.unlink()
    print('Stored verified',target,'PCH',round(head['size']/2**20),'->',round(blob.stat().st_size/2**20),'MiB',round(time.monotonic()-t0,1),'s',flush=True)
def restore(target):
    import zstandard as zstd
    raw,blob,info=paths(target)
    if raw.exists() or not blob.exists():return
    if not info.exists():raise OSError('Missing header metadata for '+target)
    meta=json.loads(info.read_bytes())
    if shutil.disk_usage(root).free < meta['size'] + 15*2**30:raise OSError('Disk reserve')
    tmp=raw.with_suffix('.restoring')
    with blob.open('rb') as src,tmp.open('xb') as dst:
        zstd.ZstdDecompressor().copy_stream(src,dst)
    hd=fingerprint(tmp)
    if hd['sha256']!=meta['sha256'] or hd['size']!=meta['size']:
        raise ValueError('Unpacked PCH failed verification')
    os.utime(tmp,ns=(meta['atime'],meta['mtime']))
    tmp.rename(raw)
    print('Restored verified',target,'PCH with original timestamp',flush=True)
def before(target):
    if not state():return
    for other in targets:
        if other!=target:store_one(other)
    restore(target)
def after(target):
    if state():store_one(target)
if __name__=='__main__':
    from localbuild import Slot,resources
    if len(sys.argv)!=2 or sys.argv[1] not in ('enable','disable','verify'):
        sys.exit(__doc__)
    with Slot('build','PCH store'):
        resources(required=1,vram=0)
        store.mkdir(exist_ok=True,parents=True)
        if sys.argv[1]=='verify':
            for k in targets:
                store_one(k)
                restore(k)
                after(k)
        else:
            active=sys.argv[1]=='enable'
            mode.write_text(json.dumps({'active':active}),encoding='utf-8')
            for k in targets:(store_one if active else restore)(k)

