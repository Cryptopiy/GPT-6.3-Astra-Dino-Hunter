"""World layers -> pictures that the ground material reads.

    python Assets/ground/splat.py [--world DinoHunter/Content/WorldData] [--out Assets/build/ground]

T_SplatA  R forest litter  G grass  B mud  A gravel
T_SplatB  R rock  G moss  B sand  A aspen grove
T_SplatC  R trail  G hollow (0.5 = plane, 1 = water stands here)  B canopy  A height above the nearest water (0 = 0 m, 1 = 2.55 m)
One texel per metre, sample (0, 0) of the height map lies in the centre of texel (0, 0). Also writes noise pictures and splat.json with the
mapping for the material.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[2]
SURF = dict(ForestFloor=0, Mud=1, Grass=2, Gravel=3, Rock=4, Moss=5, Sand=6)
u8 = lambda x: (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)


def up(a, n, order=cv2.INTER_CUBIC):
    """2 m mask -> 1 m grid; sample positions of both grids start in the same corner."""
    if a.shape[0] == n:
        return a
    k = (n - 1) / (a.shape[0] - 1)
    m = np.array([[k, 0, 0], [0, k, 0]], np.float32)
    return cv2.warpAffine(a, m, (n, n), flags=order, borderMode=cv2.BORDER_REPLICATE)


def noise_fbm(n, octaves, first, seed, gain=0.5):
    """Periodic gaussian fBm built in the frequency domain, 0..1 with a flat histogram."""
    r = np.random.default_rng(seed)
    f = np.fft.rfft2(r.standard_normal((n, n)))
    fy, fx = np.fft.fftfreq(n)[:, None] * n, np.fft.rfftfreq(n)[None] * n
    k = np.hypot(fy, fx)
    amp = np.where(k > 0, (np.maximum(k, first) / first) ** (np.log2(gain) - 1.0), 0) * (k < first * 2 ** octaves) * np.exp(-(first / np.maximum(k, 1e-3) / 1.6) ** 4)
    a = np.fft.irfft2(f * amp, s=(n, n))
    a = (a - a.mean()) / a.std()
    return a


def flat(a):
    from scipy.special import erf
    return (0.5 + 0.5 * erf(a / np.sqrt(2) * 0.9)).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--world", default="DinoHunter/Content/WorldData")
    ap.add_argument("--out", default="Assets/build/ground")
    a = ap.parse_args()
    W, O = ROOT / a.world, ROOT / a.out
    O.mkdir(parents=True, exist_ok=True)
    J = json.loads((W / "world.json").read_text(encoding="utf-8"))
    n, m = J["height_res"], J["mask_res"]
    hs, ho = J["height_scale_cm"], J["height_offset_cm"]
    H = np.fromfile(W / "height.r16", np.uint16).reshape(n, n).astype(np.float32) * hs + ho
    rd = lambda f, t=np.uint8: np.fromfile(W / f, t).reshape(m, m)
    S = rd("surface.r8")
    wat = rd("water.r16", np.uint16).astype(np.float32)
    f8 = lambda f: rd(f).astype(np.float32) / 255
    trail, canopy, aspen = f8("trail.r8"), f8("canopy.r8"), f8("habitat_AspenSlope.r8")
    # Trails at the full resolution from the lines of the terrain worker, when they belong to this world.
    t1 = up(trail, n)
    lines = ROOT / "Assets/build/terrain/lines.npz"
    if lines.exists() and "WorldData" in a.world:
        Z, big = np.load(lines), np.zeros((n, n), np.float32)
        for k in Z:
            if not k.startswith("trail_"):
                continue
            q = Z[k]
            c = np.round((q[:, :2] + (n - 1) / 2) * 16).astype(np.int32)
            for i in range(len(q) - 1):
                cv2.line(big, tuple(map(int, c[i])), tuple(map(int, c[i + 1])), 1.0, max(1, int(round(q[i, 2]))), cv2.LINE_AA, 4)
        big = cv2.GaussianBlur(big, (0, 0), 0.7)
        t1 = np.clip(np.minimum(big * 1.15, cv2.dilate(t1, np.ones((5, 5), np.uint8)) * 1.3), 0, 1)
    # Soft class weights: one-hot, slightly blurred, enlarged; the shader breaks the borders up with noise and height blending.
    w = {k: up(cv2.GaussianBlur((S == v).astype(np.float32), (0, 0), 0.75), n) for k, v in SURF.items()}
    known = sum(w.values())
    # The mask calls trails mud in 2 m squares: under the exact trail map that share goes back to the neighbours.
    if lines.exists() and "WorldData" in a.world:
        near = cv2.dilate(t1, np.ones((7, 7), np.uint8))
        back = w["Mud"] * near
        soft = {k: cv2.GaussianBlur(w[k], (0, 0), 3.0) for k in ("ForestFloor", "Grass", "Moss")}
        tot = sum(soft.values()) + 1e-3
        for k in soft:
            w[k] = w[k] + back * soft[k] / tot
        w["Mud"] = w["Mud"] - back
    w["Grass"] = w["Grass"] + np.clip(1 - known, 0, 1)
    # Hollows where water collects: below the surroundings at 2 and 7 m.
    d = 0.6 * (cv2.GaussianBlur(H, (0, 0), 2) - H) / 7 + 0.4 * (cv2.GaussianBlur(H, (0, 0), 7) - H) / 22
    hollow = np.clip(0.5 + 0.5 * d, 0, 1)
    # Height above the nearest water within 12 m.
    has = wat > 0
    if has.any():
        idx = ndi.distance_transform_edt(~has, return_distances=False, return_indices=True)
        dist = ndi.distance_transform_edt(~has) * J["mask_step_cm"] / 100
        lvl = (wat * hs + ho)[idx[0], idx[1]]
        above = (H - up(lvl.astype(np.float32), n, cv2.INTER_LINEAR)) / 255
        above = np.clip(above, 0, 1) + np.clip((up(dist.astype(np.float32), n, cv2.INTER_LINEAR) - 12) / 12, 0, 1)
    else:
        above = np.ones_like(H)
    res = 1 << int(np.ceil(np.log2(n)))

    def write(name, r, g, b, al):
        im = np.dstack([u8(b), u8(g), u8(r), u8(al)])
        im = cv2.copyMakeBorder(im, 0, res - n, 0, res - n, cv2.BORDER_REPLICATE)
        cv2.imwrite(str(O / f"{name}.png"), im)
    write("T_SplatA", w["ForestFloor"], w["Grass"], w["Mud"], w["Gravel"])
    write("T_SplatB", w["Rock"], w["Moss"], w["Sand"], up(aspen, n))
    write("T_SplatC", t1, hollow, up(canopy, n), above)
    # Noise: four independent flat-histogram fields, and one relief with its slopes (dH/du, dH/dv).
    N = 1024
    if not (O / "T_GroundNoise.png").exists():
        ch = [flat(noise_fbm(N, 6, 4, s)) for s in (1, 2, 3, 4)]
        cv2.imwrite(str(O / "T_GroundNoise.png"), np.dstack([u8(ch[2]), u8(ch[1]), u8(ch[0]), u8(ch[3])]))
        h = noise_fbm(N, 4, 6, 9, 0.42)
        h = np.clip(h / 6 + 0.5, 0, 1)
        gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / 2 * N       # per tile
        gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / 2 * N
        g = 40.0
        cv2.imwrite(str(O / "T_GroundHum.png"), np.dstack([u8(0.5 + gy / g / 2), u8(0.5 + gx / g / 2), u8(h), u8(flat(noise_fbm(N, 7, 24, 11, 0.6)))]))
        print("noise written, slope p99.9", np.percentile(np.abs(gx), 99.9))
    half = (n - 1) * J["height_step_cm"] / 2
    inv = 1 / (J["height_step_cm"] * res)
    info = {"origin": [-half - 0.5 * J["height_step_cm"], -half - 0.5 * J["height_step_cm"]], "inv_size": inv, "res": res, "scale_z": hs * 128}
    (O / "splat.json").write_text(json.dumps(info, indent=1))
    print(info, {k: round(float(v.mean()), 3) for k, v in w.items()})


if __name__ == "__main__":
    main()
