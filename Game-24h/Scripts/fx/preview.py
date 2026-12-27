"""Look-dev of footprints, blood, beaten ground with the game's shader code, no editor: scenes in SCENES.   python Scripts/fx/preview.py <scene> [...] [--out Work/fx/pv]"""
import sys, math, numpy as np, cv2
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import d3d
ROOT = d3d.ROOT; SF = ROOT / "Source_Assets/fx"; MAXD = 48
SIZES = [150, 120, 50, 80, 80, 120, 60, 50, 260]
BODY = r'''
#define PIXELSHADER 0
#define DECAL_PRIMITIVE 1
static float4x4 DecalToWorld; static float4 DecalColorParam;
#include "/Dino/FxDecals.ush"
// K[0] cam xyz, fov tan   K[1] right  K[2] up  K[3] fwd  K[4] sun xyz, daylight   K[5] sun colour, ndecals  K[6] sky colour, slice  K[7] size relief rough snow  K[8] wet rain time spp  K[9] tremor  K[10+3i] pos half | X-axis N yaw | data   K[..] kind
float3 Sky(float3 d) { float h = d.z; float3 c = lerp(K[6].rgb * 1.6, K[6].rgb * .75, saturate(h * 1.4)); float n = DnFbm2(float2(atan2(d.y, d.x) * 6, h * 9), 4); float tree = smoothstep(.30 + n * .5, .24 + n * .5, h); float gap = smoothstep(.55, .75, DnFbm2(float2(atan2(d.y, d.x) * 14, h * 22), 3)); c = lerp(c, float3(.020, .032, .014) * (dot(K[6].rgb, .33) * 1.2) + c * gap * .35, tree); float s = saturate(dot(d, K[4].xyz)); return c + K[5].rgb * (pow(s, 1200) * 60 + pow(s, 60) * .12) * (1 - tree * .8); }
float GGX(float nh, float a) { float a2 = a * a; float d = nh * nh * (a2 - 1) + 1; return a2 / (3.14159 * d * d); }
float3 Shade(FFxDecal d, float3 V)
{
	float3 L = K[4].xyz, H = normalize(L + V); float nl = saturate(dot(d.N, L)), nv = saturate(abs(dot(d.N, V))) + .02, nh = saturate(dot(d.N, H)); float a = max(d.Rough * d.Rough, .002); float f0 = .08 * d.Spec; float F = f0 + (1 - f0) * pow(1 - saturate(dot(V, H)), 5), Fv = f0 + (max(1 - d.Rough, f0) - f0) * pow(1 - nv, 5);
	float3 c = d.Color / 3.14159 * (K[5].rgb * nl * 3.14159 + K[6].rgb * 3.14159 * (.55 + .45 * d.N.z)); c += K[5].rgb * nl * GGX(nh, a) * F / (4 * max(nl * nv, .05)) * 3.14159 * (d.Spec / .5);
	float3 R = reflect(-V, d.N); R.z = abs(R.z); float3 s = 0; for (int i = 0; i < 6; i++) { float2 h = DnHash22(float2(i, 3)) * 2 - 1; s += Sky(normalize(R + float3(h, h.x * h.y) * a * .9)) / 6; } c += s * Fv * lerp(1, .35, d.Rough) * (d.Spec / .5) * (d.Spec > .29 ? 1 : 1); return c;
}
[numthreads(8, 8, 1)] void main(uint3 id : SV_DispatchThreadID)
{
	uint w, h; Out.GetDimensions(w, h); int spp = (int)K[8].w; float3 acc = 0;
	for (int s = 0; s < spp; s++)
	{
		float2 j = float2((s & 1) + .5, (s >> 1) + .5) / 2; if (spp == 1) j = .5; float2 q = (float2(id.xy) + j) / float2(w, h) * 2 - 1; float3 dir = normalize(K[3].xyz + K[1].xyz * q.x * K[0].w - K[2].xyz * q.y * K[0].w * h / w);
		if (dir.z > -.02) { acc += Sky(dir); continue; }
		float t = -K[0].z / dir.z; float3 P = K[0].xyz + dir * t; float pix = t * 2 * K[0].w / w; float3 V = -dir;
		FFxDecal g; float4 a = Tiles.SampleLevel(Wrap, float3(P.xy / K[7].x, K[6].w), max(0, log2(pix * 1024 / K[7].x))); float e = max(pix, .5); float l = max(0, log2(pix * 1024 / K[7].x)); float2 gr = float2(Tiles.SampleLevel(Wrap, float3((P.xy + float2(e, 0)) / K[7].x, K[6].w), l).a - a.a, Tiles.SampleLevel(Wrap, float3((P.xy + float2(0, e)) / K[7].x, K[6].w), l).a - a.a) * K[7].y / e; gr /= 1 + .35 * length(gr);
		float wt = saturate(K[8].x * 1.2); g.N = normalize(float3(-gr, 1)); g.Color = lerp(a.rgb, pow(a.rgb, 1.18) * .66, wt) * lerp(.65, 1, saturate(a.a * 1.7)); g.Rough = lerp(K[7].z, K[7].z * .5, wt); g.Spec = .5; g.Alpha = 1;
		if (K[7].w > .3) { FDnSnow sn = DnSnowSurface(P); g.Color = sn.Color; g.Rough = sn.Rough; float e2 = .8; g.N = normalize(float3(-(DnSnowSurface(P + float3(e2, 0, 0)).Height - sn.Height) / e2, -(DnSnowSurface(P + float3(0, e2, 0)).Height - sn.Height) / e2, 1)); }
		for (int i = 0; i < (int)K[5].w; i++)
		{
			float4 A = K[10 + i * 3], B = K[11 + i * 3]; float3 X = float3(0, 0, -1), Y = float3(-cos(B.x), -sin(B.x), 0), Z = float3(-sin(B.x), cos(B.x), 0); float hd = 30; float3 r = P - A.xyz; float2 uv = float2(dot(r, Z), dot(r, Y)) / (2 * A.w) + .5; if (any(uv < 0) || any(uv > 1)) continue;
			DecalToWorld = float4x4(float4(X * hd, 0), float4(Y * A.w, 0), float4(Z * A.w, 0), float4(0, 0, 0, 1)); DecalColorParam = K[12 + i * 3]; FFxDecal d;
			if (B.y < .5) d = FxTrack(uv, .5, V, P, t, pix, Prints, Clamp, Tiles, Wrap, Noise, Wrap, K[4].xyz, K[4].w, K[8].x, K[8].y, K[7].w, K[8].z, K[9]);
			else if (B.y < 1.5) d = FxBeaten(uv, V, P, t, pix, Tiles, Wrap, Noise, Wrap, K[8].x, K[7].w); else d = FxBlood(uv, P, t, pix, Blood, Clamp, Tiles, Wrap, K[8].x);
			g.Color = lerp(g.Color, d.Color, d.Alpha); g.N = normalize(lerp(g.N, d.N, d.Alpha)); g.Rough = lerp(g.Rough, d.Rough, d.Alpha); g.Spec = lerp(g.Spec, d.Spec, d.Alpha);
		}
		acc += Shade(g, V);
	}
	Out[id.xy] = float4(acc / spp, 1);
}
'''
R = None
def runner():
    global R
    if R is None:
        R = d3d.Runner(); rd = lambda n: cv2.imread(str(SF / n), -1); p = rd("T_Prints_H.png").astype(np.float32) / 65535; R.tex("Prints", p, "R16")
        R.tex("Tiles", [cv2.cvtColor(rd(f"tile_{i:02d}.png"), cv2.COLOR_BGRA2RGBA).astype(np.float32) / 255 for i in range(9)], "RGBA8S"); al = lambda a: np.dstack([a[..., ::-1].astype(np.float32) / 255, np.ones(a.shape[:2], np.float32)])
        R.tex("Noise", al(rd("T_FxNoise_M.png")), "RGBA8"); R.tex("Blood", al(rd("T_Blood_M.png")), "RGBA8")
    return R
def table():
    t = (ROOT / "Work/sb/fx/Source/DinoHunter/Fx/DinoPrintTable.inl").read_text(); return [tuple(float(x.strip().rstrip("f")) for x in l.split("}")[0].strip(" \t{").split(",")) for l in t.splitlines() if "{" in l and "//" in l]
NAMES = "tri_f tri_h para_f para_h rex deino pachy anky_f anky_h galli boot crater".split(); SURF = dict(Forest=0, Mud=1, Moss=2, Grass=3, Gravel=4, LakeBed=6, Snow=8)
def track(name, x, y, yaw, surf, wear=0, water=0, left=0, seed=.37, clear=1, length=None, snow=1):
    p = NAMES.index(name); f, cm, ln = table()[p]; length = length or ln; d = cm * length / ln * clear * {0: .62, 1: 1, 2: .75, 3: .6, 4: .45, 6: .8, 8: 1}[SURF[surf]]
    if surf == "Snow": d = min(max(d * 1.6, 3), 2.5 + 16 * snow)
    k = np.clip((wear - .35) / .65, 0, 1); d *= 1 - k * k * (3 - 2 * k); return [x, y, 0, .5 * length / f, math.radians(yaw), 0, 0, 0, p + 32 * SURF[surf] + 512 * left + .02 + .96 * seed, d, wear, water]
def blood(shape, x, y, half, yaw=0, grow=1, age=0, wash=0, froth=0, seed=.3, surf="Gravel"): return [x, y, 0, half, math.radians(yaw), 2, 0, 0, shape + 16 * SURF[surf] + .02 + .96 * seed, grow, age, wash + 2 * froth]
def beaten(x, y, surf, k=1, seed=.3, half=170): return [x, y, 0, half, 0, 1, 0, 0, SURF[surf] + .02 + .96 * seed, k, 0, 0]
LIGHT = dict(soft=((-.35, .65, .67), (.35, .34, .32), (.80, .86, .95), 1), low=((.25, .93, .27), (2.4, 1.65, 1.0), (.42, .50, .66), 1), back=((.93, -.1, .36), (2.1, 1.65, 1.2), (.40, .47, .60), 1), noon=((-.4, .3, .86), (2.3, 2.15, 1.95), (.40, .50, .66), 1), night=((.4, .6, .69), (.020, .026, .038), (.010, .013, .02), .02))
GRD = dict(Forest=(0, 150, 1.7, .9), Mud=(1, 120, 1.0, .7), Moss=(2, 50, 1.6, .92), Grass=(3, 80, 1.7, .75), Gravel=(4, 80, 2.4, .8), LakeBed=(5, 120, .4, .6), Snow=(6, 60, .4, .8))
def shot(name, dec, cam, look, surf="Mud", fov=60, light="soft", wet=.0, rain=0, snow=0, size=(1280, 720), ev=1.0, time=3.3, tremor=(0, 0, 0, 10), out="Work/fx/pv", spp=4):
    cam, look = np.array(cam, float), np.array(look, float); f = look - cam; f /= np.linalg.norm(f); r = np.cross([0, 0, 1], f); r /= np.linalg.norm(r); u = np.cross(f, r); s, sc, sk, day = LIGHT[light]; s = np.array(s) / np.linalg.norm(s); g = GRD[surf]
    cb = [[*cam, math.tan(math.radians(fov / 2))], [*r, 0], [*u, 0], [*f, 0], [*s, day], [*sc, min(len(dec), MAXD)], [*sk, g[0]], [g[1], g[2], g[3], snow if surf == "Snow" else 0], [wet, rain, time, spp], list(tremor)]
    for d in dec[:MAXD]: cb += [d[:4], d[4:8], d[8:12]]
    while len(cb) < 10 + 3 * MAXD: cb.append([0] * 4)
    im = runner().run(BODY, size[0], size[1], np.array(cb, np.float32))[..., :3] * ev * (1 if light != "night" else 30); im = im * (2.51 * im + .03) / (im * (2.43 * im + .59) + .14); im = np.clip(im, 0, 1) ** (1 / 2.2)
    p = ROOT / out; p.mkdir(parents=True, exist_ok=True); cv2.imwrite(str(p / f"{name}.png"), (im[..., ::-1] * 255 + .5).astype(np.uint8)); return im
def one(name, surf, light="soft", **k):
    if surf == "Snow": k.setdefault("ev", .55)
    # like the pictures References/fxteam/on_*: 1.5 m away, 50 degrees down
    tk = {a: k.pop(a) for a in ("wear", "water", "left", "seed", "clear", "snow") if a in k}; pr = k.pop("print", "rex"); d = k.pop("dist", 150); shot(name, [track(pr, 0, 0, 0, surf, **tk)], (-d * .64, 0, d * .77), (0, 0, 0), surf, light=light, snow=tk.get("snow", 1) if surf == "Snow" else 0, **k)
def sheet(names, cols, out, w=640):
    L = [cv2.imread(str(ROOT / f"Work/fx/pv/{n}.png")) for n in names]; L = [cv2.resize(i, (w, int(w * i.shape[0] / i.shape[1])), interpolation=cv2.INTER_AREA) for i in L]
    while len(L) % cols: L.append(L[0] * 0)
    cv2.imwrite(str(ROOT / f"Work/fx/pv/{out}.png"), np.vstack([np.hstack(L[i:i + cols]) for i in range(0, len(L), cols)]))
def ground():
    for s in SURF: one("g_" + s, s, water=.45 if s in ("Mud", "LakeBed") else 0, wet=.3)
    sheet(["g_" + s for s in SURF], 3, "ground")
def species():
    for n in NAMES: one("s_" + n, "Mud", print=n, dist=max(30, 1.9 * table()[NAMES.index(n)][2]), water=.2)
    sheet(["s_" + n for n in NAMES], 4, "species", 480)
def bloods():
    g = [("Gravel", 0), ("Moss", 0), ("Mud", 0), ("Snow", 0)]; n = []
    for su, _ in g:
        for tag, age, wash in (("fresh", 0, 0), ("dry", 1.5, 0), ("old", 20, .2)):
            B = lambda *a, **k: blood(*a, surf=su, **k); d = [B(0, 14, -12, 4.5, age=age, wash=wash), B(5, 10, 6, 5, yaw=20, age=age, wash=wash), B(6, -2, -20, 5, yaw=10, age=age, wash=wash), B(8, 0, 14, 8, age=age, wash=wash), B(9, -8, -4, 6, age=age, wash=wash, froth=1 if su == "Moss" else 0), B(10, 12, 24, 9, yaw=15, age=age, wash=wash), B(13, -20, 14, 13, age=age, wash=wash, froth=0), B(11, 24, 2, 9, yaw=30, age=age, wash=wash)]
            shot(f"b_{su}_{tag}", d, (-52, 0, 50), (0, 2, 0), su, light="soft", snow=1 if su == "Snow" else 0, ev=.55 if su == "Snow" else 1); n.append(f"b_{su}_{tag}")
    sheet(n, 3, "blood")
def walk(name, surf, x0, x1, y=0, yaw=0, step=None, wide=None, seed=0, **k):
    """the prints of one animal along x"""
    R = np.random.default_rng(seed); L = {"tri": ("tri_h", "tri_f", 150, 55), "rex": ("rex", None, 190, 28), "para": ("para_h", "para_f", 145, 38), "deino": ("deino", None, 62, 9), "boot": ("boot", None, 72, 11), "galli": ("galli", None, 105, 10), "anky": ("anky_h", "anky_f", 95, 45), "pachy": ("pachy", None, 80, 16)}[name]; o = []; x = x0; s = 0
    while x < x1:
        for q, dx in ((L[1], L[2] * .28), (L[0], 0)):
            if q: o.append(track(q, x + dx + R.normal() * 4, y + (1 if s else -1) * L[3] + R.normal() * 3, yaw + (6 if s else -6) + R.normal() * 4, surf, left=1 - s, seed=R.random(), **k))
        x += L[2] * R.uniform(.92, 1.08); s ^= 1
    return o
def trails():
    n = []
    for su, li, wet, wa in (("Mud", "soft", .5, .5), ("Mud", "back", .2, .25), ("Snow", "low", 0, 0), ("LakeBed", "low", .2, .3), ("Forest", "low", 0, 0), ("Gravel", "soft", 0, 0)):
        d = walk("tri", su, 0, 1300, 0, water=wa, seed=3) + walk("boot", su, 0, 900, 130, seed=5, water=wa * .4) + walk("deino", su, -20, 900, 118, seed=8)
        shot(f"t_{su}_{li}", d, (-260, 40, 165), (240, 20, 0), su, light=li, wet=wet, snow=1 if su == "Snow" else 0, ev=.5 if su == "Snow" else 1, fov=66); n.append(f"t_{su}_{li}")
    sheet(n, 2, "trails", 960)
def herd():
    R = np.random.default_rng(4); d = [beaten(x * 130 + R.normal() * 20, y * 130 + R.normal() * 20, "Mud", k, R.random()) for x in range(-1, 8) for y, k in ((-1, .6), (0, 1), (1, .5))][:20] + walk("tri", "Mud", -100, 1000, -80, seed=1, water=.4)[:14] + walk("tri", "Mud", -60, 900, 70, seed=2, water=.4)[:14]
    shot("herd", d, (-300, 0, 165), (250, 0, 0), "Mud", light="back", wet=.4)
def main():
    for a in sys.argv[1:]: globals()[a]()
if __name__ == "__main__": main()
