"""Repack my intermediate capture checks for the on-disk development budget.
A designated set of PNGs made by this run under Work/shots only. Keep the originals
of approved frames and those used in comparisons or mentioned in the log.
"""
import json, hashlib, sys, os, re, time
from pathlib import Path
from PIL import Image,ImageChops,ImageStat
HERE=Path(__file__).absolute().parents[1]
ROOT=HERE/'Work/shots'
AFTER=1798092776 # 2026-12-24 06:12:56 UTC
def run():
    assert HERE.resolve()==Path.cwd().resolve()
    named='\n'.join(p.read_text('utf-8-sig',errors='ignore').replace(chr(92),'/') for p in [*HERE.glob('*.md'),*HERE.glob('Docs/*.md')])
    keep=set(re.findall(r'Work/shots/([a-zA-Z0-9._/-]+?\.png)',named))
    for k in ('tri_first/turn_003.png','pack_qa6/shot_058.png','pack_camp1/qa_011.png','camp3/qa_006.png','camp3/qa_016.png','camp3/qa_033.png'):
        keep.add(k)
    for folder,prefix,files in [('pack7_hunt','shot',[0,44,59,64,76]),('pack7_pose','turn',[0,5,14,37,42,49,53,60]),('pack7_crest','shot',[0,3,7,10]),('pack8_hunt','shot',[0,4,21,105,107,109,110,111,113,115,119]),('pack8_pose','turn',[0,12,30,39,50,53,60])]:
        keep.update(folder+f'/{prefix}_{i:03}.png' for i in files)
    for folder in ('rifle_show_2','rifle_show_3','rifle_show_4','rifle_show_5','rifle_show_6','rifle_show_7'):
        keep.update(folder+f'/clip_{i:03}.png' for i in [0,24,38,65])
    keep.update('tri_final/turn_%03d.png'%i for i in [2,3,7,10,14,26,30,31,43,54,94,95,96,98,105])
    for folder,files in {'para_shore':[3,16,19,21],'para_wade':[2,4,19,68,72,74,95,103,110],'para_crest2':[3,12,16],'pack6_crest':[12],'para_ridge':[2,24,26],'pack6_scope':[0,4,14,23],'pack6_hunt':[1,5,72,86]}.items():
        keep.update(folder+f'/{prefix}_{i:03}.png' for i in files for prefix in ('shot','turn'))
    sec=time.time()
    for arg in sys.argv[1:]:
        assert re.fullmatch('[a-zA-Z0-9_-]+',arg)
        d=ROOT/arg
        assert d.resolve()==d and d.resolve().parent==ROOT and d.stat().st_ctime>AFTER
        gain,total,k=0,0,0
        with (d/'qa_frames.jsonl').open('a') as log:
            for f in sorted(d.glob('*.png')):
                rel=f.relative_to(ROOT).as_posix()
                if rel in keep or not re.fullmatch('[A-Za-z0-9_]+_[0-9]{3,5}.png',f.name):continue
                if f.resolve()!=f or f.stat().st_ctime<AFTER: continue
                dest=f.with_suffix('.webp')
                if dest.exists():continue
                with Image.open(f) as im:
                    assert im.format=='PNG'
                    if 'A' in im.getbands() and im.getextrema()[-1]!=(255,255):continue
                    a=im.convert('RGB')
                a.save(dest,quality=91,method=2)
                with Image.open(dest) as q:
                    assert q.format=='WEBP' and q.size==a.size
                    mae=max(ImageStat.Stat(ImageChops.difference(a,q.convert('RGB'))).mean)
                if mae>6.0 or dest.stat().st_size>=f.stat().st_size:continue
                info={'picture':dest.name,'size':a.size,'mean_abs_error':round(mae,3),'source':hashlib.sha256(f.read_bytes()).hexdigest(),'webp':hashlib.sha256(dest.read_bytes()).hexdigest()}
                print(json.dumps(info),file=log,flush=True)
                old=f.stat().st_size
                # A temporary QA snapshot is now stored in the verified diagnostic format.
                f.unlink()
                total+=old;gain+=old-dest.stat().st_size;k+=1
        print(arg,k,round(total/2**20),'MB',round(gain/2**20),'MB reclaimed',round(time.time()-sec,1),'sec',flush=True)
if __name__=="__main__":run()
