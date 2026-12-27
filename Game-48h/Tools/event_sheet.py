"""Inspect the actual gameplay around an event in a packaged preview or recording.

    python Tools/event_sheet.py firsthunt shot --before .4 --after 1.8
    python Tools/event_sheet.py pcrut02 rut_contact --before 7 --after 12
"""
import argparse
import json
import re
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw
from capture_audit import ROOT, run


def sources(record, event, index, pre, post, count):
    if "movie" in record:
        meta = json.loads((ROOT / record["timeline"]["file"]).read_text(encoding="utf-8-sig"))
        rows = [r for r in meta["events"] if r["type"]==event]
        anchor = rows[index]["frame"]
        fps = meta["fps"]
        start, stop = max(0,anchor-round(fps*pre)), min(meta["frames"]-1,anchor+round(fps*post))
        frames = {round(start + i*(stop-start)/(count-1)) for i in range(count)}
        # Seek to a whole second on the fixed 60 fps timeline. Decode the
        # window only once and retain at most one full-sized frame here.
        chosen = sorted(frames | {anchor})
        second = start // fps
        pick = "+".join(f"eq(n,{f-second*fps})" for f in chosen)
        w,h = meta["width"],meta["height"]
        cmd = ["ffmpeg","-v","error","-nostdin","-threads","2","-filter_threads","1","-ss",str(second),
               "-i",str(ROOT/record["movie"]["file"]),"-an","-vf",f"select='{pick}'",
               "-fps_mode","passthrough","-frames:v",str(len(chosen)),"-pix_fmt","rgb24","-f","rawvideo","-"]
        with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
            for f in chosen:
                blob = proc.stdout.read(w*h*3)
                if len(blob)!=w*h*3:
                    raise RuntimeError(f"Short frame at {f}/{fps}")
                yield f/fps, anchor/fps, Image.frombytes("RGB",(w,h),blob), str(f)
        if proc.returncode:
            raise RuntimeError(f"ffmpeg exited {proc.returncode}")
        return
    log = (ROOT / record["log"]["file"]).read_text(encoding="utf-8",errors="replace")
    matches = re.findall(r"\[event ([\d.]+)\] "+re.escape(event)+r"\b",log)
    anchor = float(matches[index])
    snaps = {float(p.stem.split("_")[1]):p for p in (ROOT / record["args"]["Snap"]).glob("*.png")
             if re.fullmatch(r"\d{3,5}_\d+\.\d+\.png",p.name)}
    nearest = lambda t:min(snaps,key=lambda k:abs(t-k))
    when = {nearest(anchor-pre+i*(pre+post)/(count-1)) for i in range(count)}
    for t in sorted(when | {nearest(anchor)}):
        if abs(t-anchor)>max(pre,post)+float(record["args"].get("SnapEvery",2)):
            continue
        yield t, anchor, Image.open(snaps[t]), snaps[t].stem.split("_")[0]


def sheet(a,record):
    cells = []
    h = round(a.w * int(record["args"]["ResY"])/int(record["args"]["ResX"]))
    try:
        for t,at,frame,num in sources(record,a.event,a.index,a.before,a.after,a.count):
            with frame:
                view = frame.convert("RGB").resize((a.w,h),Image.Resampling.LANCZOS)
            cells.append((view,f"{num}   {t:.2f} s     {t-at:+.2f} s"))
    except IndexError as exc:
        raise ValueError(f"{a.tag}: event {a.event} #{a.index} absent, recorded types {record['events']}") from exc
    if not cells:
        raise ValueError(f"No frames around {a.event}, check archived sheets")
    grid = Image.new("RGB",(min(a.cols,len(cells))*a.w,((len(cells)+a.cols-1)//a.cols)*(h+21)),(27,27,27))
    draw = ImageDraw.Draw(grid)
    for i,(pic,label) in enumerate(cells):
        x,y = i%a.cols*a.w,i//a.cols*(h+21)
        grid.paste(pic,(x,y+21))
        draw.text((x+4,y+3),label,"white")
    out = ROOT/"_scratch/review"/f"{a.tag}_{a.event}{a.index}.jpg"
    out.parent.mkdir(parents=True,exist_ok=True)
    grid.save(out,quality=93,subsampling=0)
    print(f"{a.event} at {at:.3f}s | {len(cells)} frames | {out.relative_to(ROOT)}")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tag")
    cli.add_argument("event")
    cli.add_argument("--index",type=int,default=0)
    cli.add_argument("--before",type=float,default=3)
    cli.add_argument("--after",type=float,default=6)
    cli.add_argument("--count",type=int,default=11,choices=range(2,61))
    cli.add_argument("--w",type=int,default=400)
    cli.add_argument("--cols",type=int,default=3)
    args = cli.parse_args()
    if not re.fullmatch(r"\w+",args.event):
        cli.error("Bad event type")
    if args.cols<1 or args.w<64 or min(args.before,args.after)<0:
        cli.error("Bad dimensions or time span")
    sheet(args,run(args.tag))
