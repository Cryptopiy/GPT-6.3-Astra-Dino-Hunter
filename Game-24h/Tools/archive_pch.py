"""Pack inactive PCH cache files in place, reversibly.
Use --editor to select only the retired shared UnrealEd PCH for the import module.
No workspaces, sources, object files, headers, or live build outputs are changed.
python Tools/archive_pch.py [--restore]"""
import hashlib,sys,os
from pathlib import Path
import zstandard as zstd

root=Path(__file__).resolve().parents[1]
folder=(root/'Work/farm/Intermediate/Build/Win64/x64').resolve()
assert folder.is_relative_to(root) and not folder.is_junction()
items={
 'DinoHunterEditor/Development/UnrealEd/SharedPCH.UnrealEd.Project.ValApi.ValExpApi.Cpp20.h.pch':'20764b134b57651b94b4',
 'UnrealEditor/Development/DinoHunter/PCH.DinoHunter.h.pch':'258ae07626d2d78623ac'}
if '--editor' in sys.argv:
    folder=(root/'Intermediate/Build/Win64/x64').resolve()
    assert folder.is_relative_to(root) and not folder.is_junction()
    candidate='DinoHunterEditor/Development/UnrealEd/SharedPCH.UnrealEd.Project.ValApi.ValExpApi.Cpp20.h.pch'
    key=folder/candidate
    stampfile=root/'Work/handoff/importer_shared_pch.sha256'
    if '--restore' not in sys.argv:
        assert 'PCHUsageMode.NoPCHs' in (root/'Source/DinoHunterEditor/DinoHunterEditor.Build.cs').read_text()
        for f in folder.rglob('*.rsp'):
            if not f.name.startswith('SharedPCH.'):
                assert key.name not in f.read_text(encoding="utf-8-sig",errors="ignore"),f
        if key.exists() and not stampfile.exists():
            assert key.stat().st_size==2555640072
            with key.open('rb') as src: stampfile.write_text(hashlib.file_digest(src,'sha256').hexdigest()+'\n')
    items={candidate:stampfile.read_text().strip()}
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
for rel,sha in items.items():
    path=(folder/rel).resolve()
    assert path.is_relative_to(folder) and path.suffix=='.pch'
    zp=path.with_suffix('.pch.zst')
    if '--restore' in sys.argv:
        if path.exists():continue
        with zp.open('rb') as src,path.open('xb') as dst:
            zstd.ZstdDecompressor().copy_stream(src,dst)
        assert digest(path).startswith(sha)
        print('restored',path)
        continue
    if not path.exists():continue
    stamp=path.stat()
    original=digest(path)
    if not original.startswith(sha):raise RuntimeError('File changed '+str(path))
    if not zp.exists():
        with path.open('rb') as src,zp.open('xb') as dst:
            zstd.ZstdCompressor(level=3,write_checksum=True).copy_stream(src,dst,size=stamp.st_size)
    with zp.open('rb') as stream,zstd.ZstdDecompressor().stream_reader(stream) as f:
        h=hashlib.sha256()
        while data:=f.read(2097152):h.update(data)
        assert h.hexdigest()==original
    assert path.stat().st_mtime_ns==stamp.st_mtime_ns
    path.unlink()
    print('Verified',original,stamp.st_size,'->',zp.stat().st_size,zp,flush=True)

