"""Makes maps wrap: half of the step between opposite borders is added on each side with a smooth falloff.
    python Scripts/refs_world/fix_seams.py References/textures/a.png ... [--width 40]      original kept in Work/refs_world/orig/"""
import sys, os, shutil, numpy as np, cv2
a = sys.argv[1:]; w = 40
if "--width" in a: i = a.index("--width"); w = int(a[i+1]); a = a[:i]+a[i+2:]
os.makedirs("Work/refs_world/orig", exist_ok=True)
for f in a:
    shutil.copy(f, "Work/refs_world/orig/"+os.path.basename(f)); x = cv2.imread(f).astype(np.float32)
    grey = np.abs(x[..., 0]-x[..., 2]).max() < 6
    if grey: x[:] = x.mean(2, keepdims=True)
    for _ in range(2):
        d = x[0]-x[-1]; t = 0.5*(1-np.sin(np.clip((np.arange(w)+0.5)/w, 0, 1)*np.pi/2))
        for k in range(w):
            s = cv2.GaussianBlur(d[None], (0, 0), sigmaX=0.6+k*0.35, borderType=cv2.BORDER_REFLECT)[0]
            x[k] -= s*t[k]; x[-1-k] += s*t[k]
        x = x.transpose(1, 0, 2).copy()
    cv2.imwrite(f, np.clip(x, 0, 255).round().astype(np.uint8)); print("fixed", f)
