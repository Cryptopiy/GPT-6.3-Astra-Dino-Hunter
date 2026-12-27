"""QA pictures of the generated world (north up)"""
import numpy as np, torch, cv2, tt, geo
from tt import grid
ZC = dict(oldforest=(20, 70, 25), youngforest=(60, 115, 45), aspen=(215, 190, 40), willow=(130, 170, 90), meadow=(190, 205, 110), gravel=(185, 180, 170), rock=(110, 105, 105), marsh=(70, 130, 120), camp=(230, 90, 40))


def up(im): return np.ascontiguousarray(im[::-1])[..., ::-1]


def hill(h, st, az=315, el=40):
    _, gx, gy = tt.slope_deg(h, st); a, e = np.radians(az), np.radians(el)
    n = torch.stack([-gx, -gy, torch.ones_like(gx)]); n = n / n.norm(dim=0)
    s = n[0] * np.cos(a) * np.cos(e) + n[1] * np.sin(a) * np.cos(e) + n[2] * np.sin(e)
    return s.clamp(0, 1).cpu().numpy()


def pictures(W, MP, LY, d):
    SC = W["SC"]; k = int(round(1.5 / W["SF"][2])); h = W["h"][::k, ::k]
    s = hill(h, 1.5) * np.float32(0.75) + hill(h, 1.5, 60, 50) * np.float32(0.25)
    g = (s[..., None] * np.array([255, 250, 240], np.float32)).clip(0, 255)
    dep = MP["depth"].cpu().numpy(); wet = ~np.isnan(MP["water_z"].cpu().numpy())
    c = np.stack([np.interp(dep, [0, .5, 2, 20], v).astype(np.float32) for v in ([170, 120, 60, 10], [210, 180, 125, 40], [225, 215, 180, 95])], -1)
    a = g.copy(); a[wet] = c[wet]; t = MP["trail"].cpu().numpy() < 1.6; a[t & ~wet] = (200, 60, 20)
    a = a.astype(np.uint8)
    for n, v in geo.VIEWS.items():
        i, j = int((v[0] + 1512) / 1.5), int((v[1] + 1512) / 1.5); y = np.radians(v[3])
        cv2.arrowedLine(a, (j, i), (int(j + 45 * np.sin(y)), int(i + 45 * np.cos(y))), (255, 0, 200), 4, tipLength=0.4)
    cv2.imwrite(d + "/qa_hillshade.png", up(a))
    z = sum(MP["z_" + n].cpu().numpy()[..., None] * np.array(cc, np.float32) for n, cc in ZC.items()) * (0.35 + 0.8 * s[..., None]); z[wet] = (60, 110, 170); cv2.imwrite(d + "/qa_zones.png", up(z.clip(0, 255).astype(np.uint8)))
    sl = tt.slope_deg(h, 1.5)[0].cpu().numpy(); b = np.zeros((*sl.shape, 3)); 
    for lo, cc in ((0, (70, 140, 70)), (12, (150, 180, 80)), (20, (230, 210, 90)), (28, (235, 150, 60)), (35, (215, 70, 50)), (45, (120, 20, 60))): b[sl >= lo] = cc
    b[wet] = (60, 110, 170); cv2.imwrite(d + "/qa_slope.png", up(b.astype(np.uint8)))
    cv2.imwrite(d + "/qa_canopy.png", up(np.repeat((MP["canopy"].cpu().numpy() * 255).astype(np.uint8)[..., None], 3, 2)))
    LC = np.array([(95, 75, 50), (60, 42, 30), (60, 110, 40), (150, 170, 70), (170, 165, 155), (105, 105, 110), (60, 100, 130)], np.float32)
    l = LY[:, ::k, ::k].cpu().numpy(); cv2.imwrite(d + "/qa_layers.png", up(sum(l[i][..., None].astype(np.float32) / 255 * LC[i] for i in range(7)).astype(np.uint8)))
    small = [cv2.resize(cv2.imread(d + f"/qa_{n}.png"), (1000, 1000), interpolation=cv2.INTER_AREA) for n in ("hillshade", "zones", "slope", "layers")]
    cv2.imwrite(d + "/qa_sheet.jpg", np.vstack([np.hstack(small[:2]), np.hstack(small[2:])]))
