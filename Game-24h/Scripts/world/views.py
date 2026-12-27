"""python views.py half|full [names...]  pictures from the player's eyes with cone trees -> Work/world/<half|full>/view_<name>.png"""
import sys, os, numpy as np, torch
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE]
import geo, tt, view, qa
from tt import DEV, sample
from PIL import Image
D = os.path.abspath(HERE + "/../../Work/world") + "/" + sys.argv[1]
w = torch.load(D + "/world.pt"); C = lambda a: a.to(DEV)
MP, SC, SF = {k: C(v) for k, v in w["MP"].items()}, w["SC"], w["SF"]
grids = [(C(a), s) for a, s in w["FG"]]; grids = [grids[0], (C(w["NB"][0]), w["NB"][1]), (C(w["h"]), SF)] + grids[1:]
wz = torch.nan_to_num(MP["water_z"], nan=-1e4)
wz = torch.maximum(wz, tt.F.max_pool2d(torch.where(wz < -1e3, torch.full_like(wz, -1e4), wz)[None, None], 5, 1, 2)[0, 0])          # reach under the banks


def water(x, y):
    i = ((x + 1512) / 1.5).round().long().clamp(0, 2016); j = ((y + 1512) / 1.5).round().long().clamp(0, 2016)
    return torch.where((x.abs() < 1512) & (y.abs() < 1512), wz[i, j], torch.full_like(x, -1e4))


LC = torch.tensor([(.085, .062, .038), (.055, .038, .026), (.06, .11, .035), (.15, .17, .06), (.24, .23, .21), (.17, .17, .175), (.12, .12, .10)], device=DEV)
ly = C(w["LY"]).float() / 255; ls = (-1512.0, -1512.0, 3024.0 / (ly.shape[1] - 1), ly.shape[1], ly.shape[2])
rgb = torch.einsum("lij,lc->cij", ly, LC)
asp = MP["z_aspen"]


def color(x, y):
    return torch.stack([sample(rgb[c], ls, x, y) for c in range(3)], -1), (x.abs() < 1511) & (y.abs() < 1511)


sc = view.Scene(grids, canopy=[(torch.where(torch.isnan(MP["water_z"]), MP["canopy"], 0 * MP["canopy"]), SC)], water=water, color=color)
names = sys.argv[2:] or list(geo.VIEWS) + ["air_lake", "air_river", "air_peaks", "air_all"]
SUN = dict(Lake=(115, 22), River=(238, 6), OldForest=(150, 40), AspenSlope=(170, 40), Meadow=(120, 30), Camp=(110, 20), Ledges=(180, 40))
AIR = dict(air_lake=((250, 60, 330), 212, -20, 65), air_river=((1050, 1050, 260), 222, -18, 70), air_peaks=((-2300, -900, 900), 207, -2, 60), air_all=((1900, 1900, 1700), 225, -30, 65))
for n in names:
    big = (1672, 941) if n in ("Lake", "River") else (1200, 675)
    if n in geo.VIEWS:
        x, y, e, yaw, pit, fov = geo.VIEWS[n]; X = torch.tensor([float(x)], device=DEV); Y = torch.tensor([float(y)], device=DEV); z = float(sc.ground(X, Y)) + e
        sc.render(f"{D}/view_{n}.png", (x, y, z), yaw, pit, fov, size=big, sun=SUN[n], clear=22 if n != "OldForest" else 5, haze=9000 if n != "River" else 14000)
        print(n, "ground", round(z - e, 2))
    else:
        c, yaw, pit, fov = AIR[n]; sc.render(f"{D}/view_{n}.png", c, yaw, pit, fov, sun=(130, 32), haze=22000, trees=n != "air_peaks", clear=1)
for a, b in (("Lake", "01"), ("River", "03")):
    if a in names:
        p, q = Image.open(f"{D}/view_{a}.png").convert("RGB"), Image.open(HERE + f"/../../Style/{b}.png").convert("RGB")
        im = Image.new("RGB", (1672, 941 * 2)); im.paste(p, (0, 0)); im.paste(q.resize((1672, 941)), (0, 941)); im.resize((1254, 1412)).save(f"{D}/cmp_{a}.jpg")
