"""Image-space maps of a super sheet: height of folds and scales from the darkness of the creases (flat dome light: dark = deep), pigment removed first."""
import cv2
import numpy as np


def mblur(x, m, s):
    """gaussian blur inside a mask, large sigmas on a reduced picture"""
    r = max(1, int(s // 4))
    h, w = m.shape
    if r > 1:
        sz = (max(8, w // r), max(8, h // r))
        a = cv2.resize(x * (m if x.ndim == 2 else m[..., None]), sz, interpolation=cv2.INTER_AREA)
        b = cv2.resize(m, sz, interpolation=cv2.INTER_AREA)
    else:
        a, b = x * (m if x.ndim == 2 else m[..., None]), m
    a = cv2.GaussianBlur(a, (0, 0), s / r)
    b = cv2.GaussianBlur(b, (0, 0), s / r) + 1e-4
    a = a / (b if x.ndim == 2 else b[..., None])
    return cv2.resize(a, (w, h), interpolation=cv2.INTER_LINEAR) if r > 1 else a


SIG = (0.0016, 0.0050, 0.0170, 0.0600)
AMP = (0.00030, 0.00125, 0.0052)        # metres rms: grain, scales, folds


def maps(bgr, mask, mpp, low=0.045):
    """bgr uint8, mask bool, metres per pixel. Returns heights (scales+grain, folds) in metres, low frequency colour (reduced), pigment 0..1"""
    m = cv2.erode(mask.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(np.float32)
    f = bgr.astype(np.float32) / 255
    Y = np.log(0.114 * f[..., 0] + 0.587 * f[..., 1] + 0.299 * f[..., 2] + 0.02)
    C = np.log(f[..., 2] + 0.03) - np.log(f[..., 0] + 0.03)
    # pigment: orange patches, relative to the grey-brown of the hide
    sel = m > 0.5
    c0, c1 = np.percentile(C[sel][::50], (30, 97))
    pig = np.clip((C - c0) / (c1 - c0), 0, 1)
    B = [mblur(Y, m, s / mpp) if s / mpp > 0.6 else Y for s in SIG]
    Cb = [mblur(C, m, s / mpp) if s / mpp > 0.6 else C for s in SIG]
    out = []
    for k in range(3):
        y, c = B[k] - B[k + 1], Cb[k] - Cb[k + 1]
        a, b = y[sel][::37], c[sel][::37]
        beta = max(0.0, float((a * b).sum() / ((b * b).sum() + 1e-9))) * 0.8
        z = y - beta * c
        s = float(np.sqrt(np.mean(np.square(z[sel][::37]))) + 1e-6)
        z = z / s
        z = np.where(z < 0, 2.6 * np.tanh(z / 2.6), 1.6 * np.tanh(z / 1.6))      # creases may be deep, domes stay flat
        out.append((z * AMP[k] * m).astype(np.float32))
    L = mblur(f, m, low / mpp)
    q = max(1, int(low / mpp / 4))
    L = cv2.resize(L, (L.shape[1] // q, L.shape[0] // q), interpolation=cv2.INTER_AREA)
    return out[0] + out[1], out[2], L, (cv2.GaussianBlur(pig, (0, 0), 1.5) * m).astype(np.float32)
