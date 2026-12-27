"""Folds of the jacket sleeve: a thin elastic shell (waxed cotton, thick and stiff in bending, soft in shear) is pushed together
along the arm and twisted a little; the energy is minimised with Adam, coarse to fine. Right arm, mm, hand frame.
-> Work/hands/sleeve.npz P (nv,nu,3): rows from the hem (x = X0) to the upper arm, u counter-clockwise seen from the shoulder, u=0 at +Y (thumb side), +Z (back) at u=1/4"""
import sys, numpy as np, torch, time
from PIL import Image
DEV = "cuda" if torch.cuda.is_available() else "cpu"
X0, X1 = -22.0, -405.0
PUSH = 1.075                # length of the cloth / length of the arm it covers
VCUFF = 50.0                # mm of the cuff (kept calm by its own stiffness)


def section(x):             # half axes and centre height of the resting sleeve
    s = -np.asarray(x, float)
    ry = np.interp(s, [22, 72, 100, 180, 268, 340, 405], [45, 46.5, 54, 60, 67, 69, 70]); rz = np.interp(s, [22, 72, 100, 180, 268, 340, 405], [37.5, 39, 48, 57, 66, 69, 70])
    return ry, rz, np.interp(s, [22, 100, 268, 405], [-3, -5, -6, -5])


def armsec(x):
    s = -x; f = lambda ys: torch.tensor(np.interp(s.detach().cpu().numpy(), [0, 60, 150, 268, 330, 470], ys), device=x.device, dtype=x.dtype); return f([30, 32, 41, 47, 50, 55]), f([24, 26, 37, 46, 50, 55])


def lowpass(n, a, b):
    nv, nu = n.shape; f = np.fft.fft2(n); fu = np.fft.fftfreq(nu) * nu; fv = np.fft.fftfreq(nv) * nv
    n = np.real(np.fft.ifft2(f * np.exp(-(fu[None] / a) ** 2 - (fv[:, None] / b) ** 2))); return n / n.std()


def run(out, seed=5, tb=1.35, twist=.26):
    rng = np.random.default_rng(seed); EX0 = lowpass(rng.normal(size=(96, 64)), 2.2, 6); ST0 = lowpass(rng.normal(size=(96, 64)), 3, 8); t0 = time.time(); T = lambda a: torch.tensor(np.asarray(a), dtype=torch.float32, device=DEV); P = None
    for nu, nv, iters, lr in ((64, 96, 1800, .35), (128, 192, 1500, .16), (256, 384, 900, .07)):
        v = np.linspace(0, 1, nv); LR = (X0 - X1 - VCUFF) * PUSH + VCUFF; sv = v * LR                     # cloth coordinate along the sleeve, mm
        xr = np.where(sv < VCUFF, X0 - sv, X0 - VCUFF - (sv - VCUFF) / PUSH); a = np.linspace(0, 2 * np.pi, nu, endpoint=False); ry, rz, cz = section(xr)
        k = np.clip((sv - VCUFF) / (LR - VCUFF), 0, 1) * twist; aa = a[None] + k[:, None]
        E = np.stack([np.repeat(xr[:, None], nu, 1), ry[:, None] * np.cos(aa), rz[:, None] * np.sin(aa) + cz[:, None]], -1); Et = T(E)
        per = np.pi * (3 * (ry + rz) - np.sqrt((3 * ry + rz) * (ry + 3 * rz))); lu = T(per / nu)[:, None]; dv = LR / (nv - 1); lu1 = (lu[1:] + lu[:-1]) / 2
        if P is None:
            n = rng.normal(size=(nv, nu)); f = np.fft.fft2(n); fu = np.fft.fftfreq(nu) * nu; fv = np.fft.fftfreq(nv) * nv; f *= np.exp(-(fu[None] / 4) ** 2 - (fv[:, None] / 14) ** 2); n = np.real(np.fft.ifft2(f)); n /= n.std()
            d = E.copy(); d[..., 0] = 0; d /= np.linalg.norm(d, axis=-1, keepdims=True); P = T(E + d * n[..., None] * 1.8)
        else:
            q = torch.cat([P, P[:, :1]], 1).permute(2, 0, 1)[None]; P = torch.nn.functional.interpolate(q, size=(nv, nu + 1), mode="bicubic", align_corners=True)[0].permute(1, 2, 0)[:, :-1]
        up = lambda m: torch.nn.functional.interpolate(T(np.c_[m, m[:, :1]])[None, None], size=(nv, nu + 1), mode="bicubic", align_corners=True)[0, 0, :, :-1]
        el = np.exp(-((xr + 262) / 42) ** 2)[:, None] * (.5 + .5 * np.cos(a - np.pi / 2))[None]                                  # inner side of the elbow (towards the back of the hand)
        near = np.exp(-((sv - VCUFF - 26) / 22) ** 2)[:, None]
        exc = 1 + (.050 * up(EX0) + T(.07 * el + .05 * near)).clamp(-.05, .20) * T(np.clip((sv - VCUFF) / 15, 0, 1))[:, None]; stif = torch.exp(.55 * up(ST0)); ex1 = (exc[1:] + exc[:-1]) / 2
        free = T(np.clip((sv - VCUFF + 6) / 14, 0, 1) * np.clip((LR - sv) / 10, 0, 1))[:, None, None]; P = P.detach().clone().requires_grad_(True); opt = torch.optim.Adam([P], lr=lr, betas=(.9, .99))
        for it in range(iters):
            for g in opt.param_groups: g["lr"] = lr * min(1, 2.2 * (1 - it / iters) + .05)
            X = Et + (P - Et) * free; R1 = torch.roll(X, -1, 1); du = (R1 - X) / lu[..., None]; dw = (X[1:] - X[:-1]) / dv
            eu = du.norm(dim=-1) - 1; ev = dw.norm(dim=-1) / ex1 - 1; A = lu * dv
            stretch = (torch.where(eu > 0, eu, .55 * eu) ** 2 * A).sum() + (torch.where(ev > 0, ev, .55 * ev) ** 2 * lu1 * dv).sum()
            sh = (.5 * (du[1:] + du[:-1]) * dw).sum(-1); shear = .10 * (sh ** 2 * lu1 * dv).sum()
            cu = (R1 - 2 * X + torch.roll(X, 1, 1)) / (lu * lu)[..., None]; cv = (X[2:] - 2 * X[1:-1] + X[:-2]) / dv ** 2; cuv = (torch.roll(dw, -1, 1) - dw) / lu1[..., None]
            kb = tb ** 2 / 12; bend = kb * ((cu ** 2).sum(-1) * A * stif).sum() + kb * ((cv ** 2).sum(-1) * (A * stif)[1:-1]).sum() + 2 * kb * ((cuv ** 2).sum(-1) * lu1 * dv * stif[1:]).sum()
            if it % 20 == 0: ay, az = armsec(X[..., 0])
            r = ((X[..., 1] / ay) ** 2 + ((X[..., 2] + 2) / az) ** 2).sqrt(); col = (.02 * ((1.04 - r).clamp(min=0) * ay) ** 2 * A).sum()
            loss = stretch + shear + bend + col + 2.0e-5 * (X[..., 2] * A).sum(); opt.zero_grad(); loss.backward(); opt.step()
        P = (Et + (P - Et) * free).detach(); print(nu, nv, "energy", loss.item(), "stretch", stretch.item(), "bend", bend.item(), round(time.time() - t0), "s", flush=True)
    np.savez(out, P=P.cpu().numpy(), sv=sv)


def pv(npz, png):
    import rast
    P = np.load(npz)["P"]; nv, nu = P.shape[:2]; i, j = np.meshgrid(np.arange(nv - 1), np.arange(nu), indexing="ij"); j2 = (j + 1) % nu
    Q = np.stack([i * nu + j, i * nu + j2, (i + 1) * nu + j2, (i + 1) * nu + j], -1).reshape(-1, 4)[:, ::-1]; T = rast.quads2tris(Q); P = P.reshape(-1, 3)
    Image.fromarray(rast.sheet([rast.view(P, T, d, u, (-210, 0, 0), 420, (1000, 440), dev=DEV) for d, u in (((0, 0, -1), (0, 1, 0)), ((0, 0, 1), (0, -1, 0)), ((0, -1, 0), (0, 0, 1)), ((0, 1, 0), (0, 0, 1)))], 2)).save(png)


if __name__ == "__main__":
    run(sys.argv[1]); pv(sys.argv[1], sys.argv[2])
