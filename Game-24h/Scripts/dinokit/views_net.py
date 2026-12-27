"""Small network that learned from Astra's own colour -> normal pairs how skin relief looks, so not every tile needs its own Astra normal map.
    python Tools/slot.py gpu -- python Scripts/dinokit/views_net.py train        pairs: Scripts/dinokit/views_species/pairs.json [[colour, normal, scale], ...]
Weights: Source_Assets/dinos/_net/skin_normal.pt. Output: slopes (-dz/dx, dz/dy up) without the large volumes (high pass sigma SIG px)."""
import cv2, json, sys, time, numpy as np, torch, torch.nn as nn, torch.nn.functional as Fn
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import views_img as V
ROOT = Path(__file__).resolve().parents[2]; SIG = 19; W = ROOT / "Source_Assets/dinos/_net/skin_normal.pt"; DEV = "cuda" if torch.cuda.is_available() else "cpu"


def feats(im):
    """Colour picture (BGR uint8) -> log luminance with local contrast removed + two chroma channels."""
    f = np.log(im.astype(np.float32) / 255 + .03); lum = f.mean(2); lo = cv2.GaussianBlur(lum, (0, 0), 40)
    c1, c2 = f[..., 2] - f[..., 0], f[..., 1] - (f[..., 0] + f[..., 2]) / 2
    return np.stack([(lum - lo) * 2, c1 - cv2.GaussianBlur(c1, (0, 0), 40), (c2 - cv2.GaussianBlur(c2, (0, 0), 40)) * 2]).astype(np.float32)


def slopes(nim):
    n = nim[..., ::-1].astype(np.float32) / 127.5 - 1; z = np.maximum(n[..., 2:], .25); s = n[..., :2] / z
    return np.clip(s - cv2.GaussianBlur(s, (0, 0), SIG), -2.5, 2.5).transpose(2, 0, 1)


class Net(nn.Module):
    def __init__(s, c=(40, 72, 112, 160)):
        super().__init__(); b = lambda i, o: nn.Sequential(nn.Conv2d(i, o, 3, padding=1, padding_mode="reflect"), nn.GroupNorm(8, o), nn.SiLU(), nn.Conv2d(o, o, 3, padding=1, padding_mode="reflect"), nn.GroupNorm(8, o), nn.SiLU())
        s.d = nn.ModuleList([b(3, c[0]), b(c[0], c[1]), b(c[1], c[2]), b(c[2], c[3])]); s.u = nn.ModuleList([b(c[3] + c[2], c[2]), b(c[2] + c[1], c[1]), b(c[1] + c[0], c[0])]); s.o = nn.Conv2d(c[0], 2, 3, padding=1)
    def forward(s, x):
        k = []
        for i, d in enumerate(s.d):
            x = d(x if i == 0 else Fn.avg_pool2d(x, 2)); k.append(x)
        for i, u in enumerate(s.u): x = u(torch.cat([Fn.interpolate(x, scale_factor=2, mode="bilinear", align_corners=False), k[2 - i]], 1))
        return s.o(x)


def pairs():
    out = []
    for c, n, k in json.loads((ROOT / "Scripts/dinokit/views_species/pairs.json").read_text()):
        if not ((ROOT / c).exists() and (ROOT / n).exists()): print("no pair yet:", n); continue
        a, b = V.read(c), V.read(n); b = cv2.resize(b, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_CUBIC)
        if k != 1: a, b = (cv2.resize(q, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC) for q in (a, b))
        bg = (np.abs(b.astype(int) - np.median(b[:6].reshape(-1, 3), 0)).max(2) > 5).astype(np.uint8)
        m = cv2.erode(cv2.morphologyEx(bg, cv2.MORPH_CLOSE, np.ones((15, 15))), np.ones((15, 15))).astype(np.float32)
        if (np.abs(np.median(b[:6].reshape(-1, 3), 0) - (255, 128, 128)).max() > 12): m[:] = 1
        out.append((c, feats(a), slopes(b), m)); print(c, "skin", round(float(m.mean()), 2), "slope rms", round(float(np.sqrt((out[-1][2][:, m > 0] ** 2).mean())), 3))
    return out


def batch(T, prob, rng, S, n=8):
    X, Y, M = [], [], []
    while len(X) < n:
        _, x, y, m = T[rng.choice(len(T), p=prob)]; k = np.exp(rng.uniform(-.35, .35)); s = int(S / k); H, Wd = m.shape
        if s >= min(H, Wd): continue
        r, c = rng.integers(0, H - s), rng.integers(0, Wd - s); q = m[r:r + s, c:c + s]
        if q.mean() < .5: continue
        rs = lambda a: np.stack([cv2.resize(b, (S, S), interpolation=cv2.INTER_AREA if s > S else cv2.INTER_CUBIC) for b in a])
        a, b, q = rs(x[:, r:r + s, c:c + s]), rs(y[:, r:r + s, c:c + s]), cv2.resize(q, (S, S))
        if rng.random() < .5: a, b = a[:, :, ::-1], b[:, :, ::-1] * np.array([-1, 1], np.float32)[:, None, None]; q = q[:, ::-1]
        if rng.random() < .5: a, b = a[:, ::-1], b[:, ::-1] * np.array([1, -1], np.float32)[:, None, None]; q = q[::-1]
        if rng.random() < .5: a, b, q = a.transpose(0, 2, 1), -b.transpose(0, 2, 1)[::-1], q.T      # swap x and y (y is up)
        a = a * np.array([rng.uniform(.8, 1.25), rng.uniform(.5, 1.5), rng.uniform(.5, 1.5)], np.float32)[:, None, None] + rng.normal(0, .02, a.shape).astype(np.float32)
        X.append(a.copy()); Y.append(b.copy()); M.append(q.copy())
    X, Y, M = (torch.tensor(np.stack(a), device=DEV) for a in (X, Y, M)); M = M[:, None]
    return X, Y, M


def train(minutes=8, hold=None):
    P = pairs(); T = [p for i, p in enumerate(P) if i != hold]; rng = np.random.default_rng(0); net = Net().to(DEV); net.load_state_dict(torch.load(W, map_location=DEV)) if W.exists() else None; opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-4); t0 = time.time(); step = 0; ema = {k: v.clone() for k, v in net.state_dict().items()}
    S = 224; prob = np.array([p[3].sum() for p in T]) ** .5; prob /= prob.sum()
    while (el := time.time() - t0) < minutes * 60:
        for g in opt.param_groups: g["lr"] = 2e-3 * (1 - el / minutes / 60) ** .7 + 1e-5
        try: X, Y, M = batch(T, prob, rng, S)
        except MemoryError: time.sleep(5); continue          # the PC is shared
        with torch.autocast(DEV, dtype=torch.bfloat16): p = net(X)
        p = p.float(); e = ((p - Y) ** 2 + 1e-3).sqrt(); gx = lambda a: a[..., 1:] - a[..., :-1]; gy = lambda a: a[..., 1:, :] - a[..., :-1, :]
        l = (e * M).mean() + .7 * ((gx(p) - gx(Y)).abs() * M[..., 1:]).mean() + .7 * ((gy(p) - gy(Y)).abs() * M[..., 1:, :]).mean()
        opt.zero_grad(); l.backward(); nn.utils.clip_grad_norm_(net.parameters(), 1.); opt.step(); step += 1
        with torch.no_grad():
            for k_, v in net.state_dict().items(): ema[k_].lerp_(v, .005 if step > 200 or W.exists() else .1)
        if step % 300 == 0: (W.parent.mkdir(parents=True, exist_ok=True), torch.save(ema, W)); print(f"{el:.0f} s step {step} loss {l.item():.4f} vram {torch.cuda.max_memory_allocated()/1e9:.1f} GB", flush=True)
    net.load_state_dict(ema); W.parent.mkdir(parents=True, exist_ok=True); torch.save(ema, W)
    G = []
    for i, (n, x, y, m) in enumerate(P):
        p = infer_feats(net, x); w = m > .5; a, b = p[:, w], y[:, w]
        print(("HELD OUT " if i == hold else "") + n, "correlation", round(float(np.corrcoef(a.ravel(), b.ravel())[0, 1]), 3), "strength ratio", round(float(a.std() / b.std()), 3), flush=True)
        if i and n.find("whole") < 0: G.append(float(b.std() / a.std()))
    W.with_suffix(".json").write_text(json.dumps({"gain": round(float(np.clip(np.median(G or [1.4]), 1, 1.7)), 3), "sigma_px": SIG, "pairs": [q[0] for q in P]}))


def infer_feats(net, x, tile=768, pad=64):
    H, Wd = x.shape[1:]; out = np.zeros((2, H, Wd), np.float32); xp = np.pad(x, ((0, 0), (pad, pad + tile), (pad, pad + tile)), mode="reflect" if min(H, Wd) > tile + pad else "symmetric"); net.eval()
    with torch.no_grad():
        for r in range(0, H, tile):
            for c in range(0, Wd, tile):
                t = torch.tensor(xp[:, r:r + tile + 2 * pad, c:c + tile + 2 * pad][None], device=DEV)
                with torch.autocast(DEV, dtype=torch.bfloat16, enabled=DEV == 'cuda'): p = net(t)
                q = p.float()[0, :, pad:pad + tile, pad:pad + tile].cpu().numpy(); h, w = min(tile, H - r), min(tile, Wd - c); out[:, r:r + h, c:c + w] = q[:, :h, :w]
    return out


def infer(col, mask=None):
    """BGR picture -> slopes HxWx2 (same convention as slopes())."""
    net = Net().to(DEV); net.load_state_dict(torch.load(W, map_location=DEV)); c = col.astype(np.float32)
    if mask is not None:                                  # continue the skin beyond the outline
        k = lambda s: cv2.GaussianBlur(c * mask[..., None], (0, 0), s) / np.maximum(cv2.GaussianBlur(mask, (0, 0), s), 1e-3)[..., None]
        c = c * mask[..., None] + k(12) * (1 - mask[..., None])
    s = infer_feats(net, feats(np.clip(c, 0, 255).astype(np.uint8))); del net; return s.transpose(1, 2, 0)


if __name__ == "__main__":
    if sys.argv[1] == "infer": np.save(ROOT / sys.argv[4], infer(V.read(sys.argv[2]), V.read(sys.argv[3], 0).astype(np.float32) / 255).astype(np.float16))
    else: train(float(sys.argv[2]) if len(sys.argv) > 2 else 8, int(sys.argv[3]) if len(sys.argv) > 3 else None)
