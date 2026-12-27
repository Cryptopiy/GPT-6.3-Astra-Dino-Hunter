"""Measures a clip of /Game/CapTest/CapTest: frame count, order, smoothness, tags, sound sync.
    python Scripts/capture/check_clip.py Clips/test.mp4 [--shot picture.png]"""
import argparse, json, subprocess, sys
import numpy as np
ap = argparse.ArgumentParser(); ap.add_argument("clip"); ap.add_argument("--shot"); a = ap.parse_args()
pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-count_packets", "-of", "json", a.clip], capture_output=True, text=True, check=True).stdout)
v = next(s for s in pr["streams"] if s["codec_type"] == "video"); au = next(s for s in pr["streams"] if s["codec_type"] == "audio")
print({k: v.get(k) for k in ("codec_name", "profile", "level", "width", "height", "pix_fmt", "r_frame_rate", "avg_frame_rate", "nb_read_packets", "duration", "start_time", "color_range", "color_space", "color_transfer", "color_primaries", "bit_rate", "has_b_frames")})
print({k: au.get(k) for k in ("codec_name", "sample_rate", "channels", "duration", "start_time", "bit_rate")}, "MB", round(int(pr["format"]["size"]) / 1e6, 1))
W, H = v["width"], v["height"]; fps = eval(v["r_frame_rate"])
pts = [float(x) for x in subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "frame=pts_time", "-of", "csv=p=0", a.clip], capture_output=True, text=True).stdout.replace(",", " ").split()]
d = np.diff(pts); print("frames %d, first pts %.6f, step min %.6f max %.6f" % (len(pts), pts[0], d.min() if len(d) else 0, d.max() if len(d) else 0))
# luma of three stripes only: the code row, the bar, the panel
s = W / 80
p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", a.clip, "-f", "rawvideo", "-pix_fmt", "gray", "-"], stdout=subprocess.PIPE, bufsize=W * H * 4)
idx, bar, flash = [], [], []
n = 0
while True:
    b = p.stdout.read(W * H)
    if len(b) < W * H: break
    im = np.frombuffer(b, np.uint8).reshape(H, W)
    bits = [im[int(1.3 * s):int(1.7 * s), int(s * (1 + k * 1.25) + .3 * s):int(s * (1 + k * 1.25) + .7 * s)].mean() > 128 for k in range(16)]
    idx.append(sum(1 << k for k, x in enumerate(bits) if x))
    row = im[int(H * .5):int(H * .5) + 4].astype(float).mean(0); m = np.clip(row - 200, 0, None)
    bar.append((m * np.arange(W)).sum() / m.sum() if m.sum() > 0 else np.nan)
    flash.append(im[int(H * .5 - W * .100):int(H * .5 - W * .090), int(W * .45):int(W * .55)].mean()); n += 1
idx, bar, flash = map(np.array, (idx, bar, flash))
print("decoded", n, "| code = frame number for", int((idx == np.arange(n)).sum()), "of", n, "| wrong at", np.nonzero(idx != np.arange(n))[0][:10])
st = np.diff(bar); ok = np.abs(st) < 100; st = st[ok]
print("bar step px: mean %.4f, std %.4f, min %.3f, max %.3f (n %d)" % (st.mean(), st.std(), st.min(), st.max(), len(st)))
th = (np.nanmin(flash) + np.nanmax(flash)) / 2; on = np.nonzero((flash[1:] > th) & (flash[:-1] <= th))[0] + 1
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", a.clip, "-map", "0:a", "-f", "f32le", "-ac", "2", "-ar", "48000", "-"], capture_output=True).stdout
x = np.abs(np.frombuffer(raw, np.float32).reshape(-1, 2)).max(1); print("sound samples", len(x), "expected", n * 48000 / fps, "peak %.3f" % x.max())
hot = np.nonzero(x > x.max() * .35)[0]; starts = hot[np.insert(np.diff(hot) > 4800, 0, True)] if len(hot) else []
print("flashes", len(on), "clicks", len(starts))
if len(on) and len(on) == len(starts):
    e = starts / 48000 - on / fps
    print("sound minus picture, ms: first %.2f last %.2f min %.2f max %.2f" % (e[0] * 1e3, e[-1] * 1e3, e.min() * 1e3, e.max() * 1e3))
else: print("flash frames", on[:5], "click s", np.array(starts[:5]) / 48000)
ev = a.clip[:-4] + ".events.json"
try:
    E = json.load(open(ev)); f = [x["frame"] for x in E["events"] if x["type"] == "test_flash"]
    print("events", len(E["events"]), "flash frames equal to json:", list(on) == f, "| fps recorded", E["recorded_frames_per_second"], "repeated", E["repeated_frames"])
except OSError as e: print(e)
if a.shot:
    from PIL import Image
    png = np.asarray(Image.open(a.shot).convert("RGB")).astype(float)
    f0 = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", a.clip, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout, np.uint8).reshape(H, W, 3).astype(float)
    for i in range(11):
        xx, yy = int(s * (1 + i * 1.5) + .75 * s), int(H - 2.25 * s); q = int(.4 * s)
        print("patch", i, "png", png[yy - q:yy + q, xx - q:xx + q].mean((0, 1)).round(1), "mp4", f0[yy - q:yy + q, xx - q:xx + q].mean((0, 1)).round(1))
    print("whole picture mean difference", np.abs(png - f0).mean().round(2), "signed", (f0 - png).mean((0, 1)).round(2))
