"""Checks a recorded clip: is it exactly 60 fps, complete, without repeated or black frames, with sound, and do the events fit?

    python Tools/check_clip.py Clips/trex_night                    # name with or without .mp4
    python Tools/check_clip.py Clips/trex_night --seconds 30 --size 2560x1440
    python Tools/check_clip.py Clips/sync --sync                   # clip of -RecordSyncTest: measures the offset between picture and sound
    options: --sheet out.jpg (default _scratch/clips/<name>_sheet.jpg)  --frames 12  --json out.json  --quiet-ok

Exit code 0: no fault. 1: faults (lines with FAULT). Things that may be intended (still picture, cuts, dark night) are notes only.
"""
import argparse
import json
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FPS, RATE = 60, 48000
SPF = RATE // FPS


def run(*a, text=True):
    p = subprocess.run([str(x) for x in a], capture_output=True, creationflags=NOWIN)
    if p.returncode:
        sys.exit(f"{a[0]} failed: {p.stderr.decode('utf-8', 'replace')[-800:]}")
    return p.stdout.decode("utf-8", "replace") if text else p.stdout


def small_frames(path, w, h):
    """Yields every decoded frame as grey w x h."""
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v", "-vf", f"scale={w}:{h}:flags=area,format=gray", "-fps_mode", "passthrough",
                          "-f", "rawvideo", "-"], stdout=subprocess.PIPE, creationflags=NOWIN, bufsize=w * h * 8)
    while True:
        b = p.stdout.read(w * h)
        if len(b) < w * h:
            break
        yield np.frombuffer(b, np.uint8).reshape(h, w)
    if p.wait():
        sys.exit("ffmpeg could not decode the picture")


def decode_audio(path):
    raw = run("ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-f", "f32le", "-ac", "2", "-ar", RATE, "-", text=False)
    return np.frombuffer(raw, np.float32).reshape(-1, 2)


def sheet(path, frames, n, out, events):
    n = max(1, min(n, frames))
    picks = [int(round(i * (frames - 1) / max(1, n - 1))) for i in range(n)]
    expr = "+".join(f"eq(n\\,{f})" for f in picks)
    w, h = 640, 360
    raw = run("ffmpeg", "-v", "error", "-i", path, "-map", "0:v", "-vf", f"select='{expr}',scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:-1:-1",
              "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-", text=False)
    k = len(raw) // (w * h * 3)
    cols = 3 if n <= 9 else 4
    im = Image.new("RGB", (cols * w, -(-k // cols) * h))
    d = ImageDraw.Draw(im)
    for i in range(k):
        x, y = i % cols * w, i // cols * h
        im.paste(Image.frombytes("RGB", (w, h), raw[i * w * h * 3:(i + 1) * w * h * 3]), (x, y))
        lo, hi = picks[i], picks[i + 1] if i + 1 < k else frames
        tag = ", ".join(sorted({e["type"] for e in events if lo <= e["frame"] < hi}))
        label = f"{picks[i] / FPS:.2f} s  #{picks[i]}" + (f"  -> {tag}" if tag else "")
        d.rectangle((x, y, x + 8 + 6.2 * len(label), y + 14), fill=(0, 0, 0))
        d.text((x + 4, y + 2), label, fill=(255, 255, 255))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, quality=88)


def sync_test(path, frames, audio, w, h):
    """Reads the frame numbers drawn by SDinoSyncOverlay and compares flashes with clicks."""
    gw, gh = 320, 180
    codes, flashes = [], []
    for i, g in enumerate(small_frames(path, gw, gh)):
        row = g[gh - gh // 24]
        cells = [int(row[int((c + 0.5) * gw / 20)]) > 128 for c in range(20)]
        codes.append(sum(b << (19 - c) for c, b in enumerate(cells) if c > 1) if cells[0] and not cells[1] else -1)
        if g[: gh - gh // 12 - 4].mean() > 200:
            flashes.append(i)
    wrong = [i for i, c in enumerate(codes) if c != i]
    mono = np.abs(audio).max(axis=1)
    clicks = []
    for s in range(1, frames // FPS + (1 if frames % FPS else 0)):
        a = max(0, (s * FPS - 12) * SPF)
        seg = mono[a:(s * FPS + 12) * SPF]
        hit = np.nonzero(seg > 0.1)[0]
        if len(hit):
            clicks.append(a + int(hit[0]))
    print(f"sync: {len(codes)} frame numbers read, wrong {len(wrong)}{' first ' + str(wrong[:5]) if wrong else ''}; flashes {len(flashes)}, clicks {len(clicks)}")
    res = {"wrong_numbers": len(wrong), "flashes": len(flashes), "clicks": len(clicks)}
    want = [s * FPS for s in range(1, frames // FPS + (1 if frames % FPS else 0))]
    ok = not wrong and flashes == want and len(clicks) == len(want)
    if len(clicks) == len(want) and want:
        d = np.array([c - f * SPF for c, f in zip(clicks, want)], float)
        x = np.array(want, float) / FPS
        drift = float(np.polyfit(x, d, 1)[0]) if len(d) > 2 else 0.0
        res.update(offset_samples=float(np.median(d)), min=float(d.min()), max=float(d.max()), drift_samples_per_s=drift)
        print(f"sync: sound after picture by median {np.median(d):.0f} samples = {np.median(d) / RATE * 1000:.2f} ms = {np.median(d) / SPF:.3f} frame; "
              f"min {d.min():.0f}, max {d.max():.0f}; drift {drift:.4f} samples per second over {x[-1] - x[0]:.0f} s")
        ok = ok and np.abs(d).max() < SPF / 2
    return ok, res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clip")
    ap.add_argument("--seconds", type=float)
    ap.add_argument("--size")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--sheet")
    ap.add_argument("--frames", type=int, default=12)
    ap.add_argument("--json")
    a = ap.parse_args()
    clip = Path(a.clip)
    if clip.suffix.lower() != ".mp4":
        clip = clip.with_name(clip.name + ".mp4")
    if not clip.is_absolute():
        clip = clip if clip.exists() else ROOT / clip
    if not clip.exists():
        sys.exit(f"no file {clip}")
    faults, notes, rep = [], [], {"file": str(clip)}

    info = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", clip))
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    s = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if not v:
        sys.exit("FAULT no picture stream")
    print(f"{clip.name}: {v['codec_name']} {v.get('profile')} {v['pix_fmt']} {v['width']}x{v['height']} {v['avg_frame_rate']} fps, {v.get('color_space')}/{v.get('color_range')}, "
          f"{int(info['format']['size']) / 1e6:.1f} MB, {int(info['format']['bit_rate']) / 1e6:.1f} Mbit/s; sound {s['codec_name'] + ' ' + s['sample_rate'] if s else 'NONE'}")
    if Fraction(v["avg_frame_rate"]) != FPS or Fraction(v["r_frame_rate"]) != FPS:
        faults.append(f"frame rate {v['avg_frame_rate']} / {v['r_frame_rate']}, not 60")
    if a.size and f"{v['width']}x{v['height']}" != a.size.lower():
        faults.append(f"size {v['width']}x{v['height']}, not {a.size}")

    base = Fraction(v["time_base"])
    pts = np.array(sorted(int(x) for x in re.findall(r"-?\d+", run("ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "packet=pts", "-of", "csv=p=0", clip))))
    frames = len(pts)
    step = Fraction(1, FPS) / base
    bad = int(np.count_nonzero(np.diff(pts) != step))
    if bad or pts[0] != 0:
        faults.append(f"{bad} uneven frame times, first time {float(pts[0] * base):.4f} s")
    print(f"frames {frames} = {frames / FPS:.3f} s, every step 1/60 s: {'yes' if not bad else 'NO'}")
    if a.seconds and frames != round(a.seconds * FPS):
        faults.append(f"{frames} frames instead of {round(a.seconds * FPS)}")

    # Changes between neighbouring frames at reduced size: repeated frames, jumps, black frames.
    prev, diff, mean = None, [], []
    for g in small_frames(clip, 480, 270):
        g = g.astype(np.int16)
        mean.append(float(g.mean()))
        if prev is not None:
            diff.append(float(np.abs(g - prev).mean()))
        prev = g
    diff, mean = np.array(diff), np.array(mean)
    if len(mean) != frames:
        faults.append(f"{len(mean)} frames decode, {frames} in the file")
    still = diff < 0.004
    dup = []
    for i in np.nonzero(still)[0]:
        near = np.concatenate([diff[max(0, i - 6):i], diff[i + 1:i + 7]])
        if len(near) and np.median(near) > 0.05:
            dup.append(int(i) + 1)
    jumps = []
    for i in range(len(diff)):
        near = np.concatenate([diff[max(0, i - 6):i], diff[i + 1:i + 7]])
        if len(near) and diff[i] > 6.0 and diff[i] > 6 * np.median(near):
            jumps.append(i + 1)
    black = np.nonzero(mean < 1.0)[0]
    if dup and not a.sync:
        faults.append(f"{len(dup)} repeated frames in moving picture: {dup[:10]}")
    if still.all() and not a.sync:
        faults.append("the picture never changes")
    elif still.sum() > len(dup) and not a.sync:
        notes.append(f"{int(still.sum()) - len(dup)} frames without any change (still picture)")
    if len(black) == frames:
        faults.append("the whole clip is black")
    elif len(black) and not a.sync:
        faults.append(f"{len(black)} black frames: {black[:10].tolist()}")
    if jumps and not a.sync:
        notes.append(f"sudden changes (cut, lightning, flash or popping: look at them): {[f'{j / FPS:.2f}s' for j in jumps[:12]]}")
    print(f"brightness mean {mean.mean():.1f}, min {mean.min():.1f}, max {mean.max():.1f} of 255; change per frame median {np.median(diff):.3f}, max {diff.max():.2f}")
    rep.update(frames=frames, repeated=dup, black=len(black), jumps=jumps, brightness=float(mean.mean()))

    audio = np.zeros((0, 2), np.float32)
    if not s:
        faults.append("no sound stream")
    else:
        audio = decode_audio(clip)
        length = len(audio) / RATE
        # AAC works in blocks of 1024 samples, so up to one block more at the end is normal.
        if not -0.001 <= length - frames / FPS <= 1024 / RATE + 0.001:
            faults.append(f"sound {length:.3f} s, picture {frames / FPS:.3f} s")
        if float(s.get("start_time", 0)) != 0:
            faults.append(f"sound starts at {s['start_time']} s")
        peak, rms = float(np.abs(audio).max(initial=0)), float(np.sqrt((audio ** 2).mean())) if len(audio) else 0.0
        sec = [float(np.sqrt((audio[i:i + RATE] ** 2).mean())) for i in range(0, len(audio) - RATE // 2, RATE)]
        db = lambda x: 20 * np.log10(max(x, 1e-7))
        silent = sum(db(x) < -70 for x in sec)
        print(f"sound {length:.3f} s, peak {db(peak):.1f} dB, rms {db(rms):.1f} dB, seconds below -70 dB: {silent} of {len(sec)}")
        if db(peak) < -60:
            faults.append("the sound is silent")
        elif silent and not a.sync:
            notes.append(f"{silent} silent seconds")
        # A missing block shows as a hole of exact zeros between loud samples.
        zero = (audio == 0).all(axis=1)
        if peak > 0.99:
            notes.append("sound reaches full scale")
        rep.update(sound_s=length, peak_db=db(peak), rms_db=db(rms), zero_share=float(zero.mean()) if len(zero) else 1.0)

    events = []
    ev = clip.with_name(clip.stem + ".events.json")
    if not ev.exists():
        faults.append(f"no {ev.name}")
    else:
        j = json.loads(ev.read_text(encoding="utf-8"))
        events = j["events"]
        if j.get("frames") != frames:
            faults.append(f"events file says {j.get('frames')} frames, the video has {frames}")
        for e in events:
            if not 0 <= e["frame"] < frames or abs(e["time"] - e["frame"] / FPS) > 0.001:
                faults.append(f"event outside the clip or wrong time: {e}")
        if [e["frame"] for e in events] != sorted(e["frame"] for e in events):
            faults.append("events are not in order")
        twin = clip.with_suffix("") / "events.json"
        if not twin.exists() or twin.read_bytes() != ev.read_bytes():
            faults.append(f"{twin.parent.name}/events.json is missing or different")
        print(f"events {len(events)}: " + ", ".join(f"{e['time']:.2f} {e['type']}{' ' + e['species'] if 'species' in e else ''}" for e in events[:20]))
        rep["events"] = len(events)

    if a.sync:
        ok, r = sync_test(clip, frames, audio, v["width"], v["height"])
        rep["sync"] = r
        if not ok:
            faults.append("sync test failed")

    out = Path(a.sheet) if a.sheet else ROOT / "_scratch/clips" / f"{clip.stem}_sheet.jpg"
    sheet(clip, frames, a.frames, out, events)
    print(f"sheet {out}")
    for n in notes:
        print("note:", n)
    for f in faults:
        print("FAULT", f)
    rep.update(faults=faults, notes=notes)
    if a.json:
        Path(a.json).write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print("CLIP OK" if not faults else f"CLIP HAS {len(faults)} FAULTS")
    sys.exit(1 if faults else 0)


if __name__ == "__main__":
    main()
