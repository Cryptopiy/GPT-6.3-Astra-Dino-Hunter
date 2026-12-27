"""Foreground mask of an Astra sheet (plain grey background): colour distance to a smooth background fit."""
import cv2
import numpy as np


def load(path):
    im = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if im is None:
        raise FileNotFoundError(path)
    return cv2.cvtColor(im, cv2.COLOR_BGR2RGB).astype(np.float32) / 255


def mask(im, thr=0.055, sides=True):
    h, w = im.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    A = np.stack([np.ones_like(xx), xx / w, yy / h, (xx / w) ** 2, (yy / h) ** 2, xx * yy / w / h], -1)
    edge = np.zeros((h, w), bool)
    b = max(8, h // 40)
    edge[:b] = True
    if sides:
        edge[:, :b] = edge[:, -b:] = True
    med = np.median(im[edge], 0)
    edge &= np.abs(im - med).max(-1) < 0.06
    c = np.linalg.lstsq(A[edge], im[edge], rcond=None)[0]
    bg = A @ c
    d = np.abs(cv2.GaussianBlur(im, (0, 0), 1.0) - bg).max(-1)
    m = (d > thr).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    # fill holes, keep the largest part
    inv = cv2.copyMakeBorder(1 - m, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1)
    n, l = cv2.connectedComponents(inv, connectivity=4)
    big = np.bincount(l.ravel(), minlength=n) > 400
    big[0] = False
    m = 1 - big[l][1:-1, 1:-1].astype(np.uint8)
    n, l, st, _ = cv2.connectedComponentsWithStats(m)
    if n > 1:
        m = (l == 1 + np.argmax(st[1:, 4])).astype(np.uint8)
    # narrow gaps between the legs were closed above: open them again
    g = cv2.morphologyEx((np.abs(cv2.GaussianBlur(im, (0, 0), 0.7) - bg).max(-1) < 0.03).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, l, st, _ = cv2.connectedComponentsWithStats(g)
    big = st[:, 4] > 60
    big[0] = False
    m[big[l]] = 0
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
