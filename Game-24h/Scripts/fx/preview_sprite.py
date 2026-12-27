"""Sprite sheets with the game's shader: rows = sun directions, columns = times. python Scripts/fx/preview_sprite.py"""
import sys, numpy as np, cv2
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import d3d
ROOT = d3d.ROOT; SF = ROOT / "Source_Assets/fx"
BODY = r"""
#define PIXELSHADER 0
#include "/Dino/FxSprite.ush"
[numthreads(8,8,1)] void main(uint3 id : SV_DispatchThreadID)
{
	uint w, h; Out.GetDimensions(w, h); float2 g = float2(id.xy) / float2(w, h) * float2(K[0].x, K[0].y); int2 c = int2(floor(g)); float2 uv = frac(g); int i = c.y; float4 A = K[1 + i]; float t = (c.x + .7) / K[0].x; float sh = A.w; float frame = sh == 1 ? c.x % 4 * 16 + t * 15 : sh == 4 ? c.x * 5 : min(t * 63, 62.9);
	FFxSprite s = FxSpriteShade(uv, float2(frame, sh), float2(sh == 4 ? 1 : 0, .3), float4(K[20 + i].rgb, 1), float3(1,0,0), float3(0,0,1), float3(0,-1,0), normalize(A.xyz), K[0].z, BurstA, BurstB, PuffA, PuffB, BreathA, BreathB, MuzzleA, MuzzleB, Flame, Clamp, 1);
	float3 bg = lerp(float3(.05,.055,.05), float3(.16,.18,.2), 1 - uv.y); Out[id.xy] = float4(bg * (1 - s.Alpha) + s.Color * s.Alpha * 1.6 + s.Emissive, 1);
}
"""
r = d3d.Runner()
for n in ("Burst", "Puff", "Breath", "Muzzle"):
    for k in "AB": a = cv2.imread(str(SF / f"T_{n}_{k}.png"), -1); r.tex(n + k, cv2.cvtColor(a, cv2.COLOR_BGRA2RGBA).astype(np.float32) / 255, "RGBA8")
a = cv2.imread(str(SF / "T_Flame_M.png")); r.tex("Flame", np.dstack([a[..., ::-1].astype(np.float32) / 255, np.ones(a.shape[:2], np.float32)]), "RGBA8")
S = dict(back=(.2, .9, .35), side=(.9, -.2, .4), front=(.1, -.8, .5)); rows = [(0, "side", (.16, .115, .08)), (0, "back", (.42, .33, .225)), (1, "side", (.42, .33, .225)), (1, "back", (.42, .33, .225)), (2, "side", (.95, .95, .97)), (2, "back", (.95, .95, .97)), (3, "side", (.62, .62, .63)), (4, "side", (0, 0, 0))]
cb = np.zeros((40, 4), np.float32); cb[0] = [8, len(rows), 1, 0]
for i, (sh, l, c) in enumerate(rows): cb[1 + i] = [*S[l], sh]; cb[20 + i] = [*c, 1]
im = r.run(BODY, 8 * 224, len(rows) * 224, cb)[..., :3]; im = 1 - np.exp(-im * 1.7); (ROOT / "Work/fx/pv").mkdir(exist_ok=True, parents=True); cv2.imwrite(str(ROOT / "Work/fx/pv/sprites.png"), (np.clip(im[..., ::-1], 0, 1) ** (1 / 2.2) * 255).astype(np.uint8))
