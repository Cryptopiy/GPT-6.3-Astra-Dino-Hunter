"""Ground and trunk stand-ins of the test levels: writes dev.json (assets in /Game/Dev/understory)."""
import json
from pathlib import Path

D = "/Game/Dev/understory/"
A = [{"type": "texture", "src": f"References/textures/{s}.png", "path": D + n, "kind": "color", "max": 1024} for s, n in (("mud", "T_Mud"), ("forest_floor", "T_Floor"), ("bark_cedar", "T_Bark"))]


def mat(path, code, **tex):
    n = {"uv": {"class": "TextureCoordinate"}, "wp": {"class": "WorldPosition"}, "ground": {"mpc": "EnvGround"}, "p": {"vector": "P", "default": [0, 0, 0, 0]}}
    for k, v in tex.items():
        n[k] = {"texture": k, "default": D + v}
    n["c"] = {"custom": code, "include": ["/DinoHunter/DinoCommon.ush"], "out": "float3", "in": {"UV": "uv", "WP": "wp", "Ground": "ground", "P": "p.RGBA", **{k: k for k in tex}},
              "outs": {"OutRough": "float1", "OutNormal": "float3"}}
    return {"type": "material", "path": path, "model": "MSM_DefaultLit", "usage": ["Nanite", "InstancedStaticMeshes"], "nodes": n,
            "pins": {"BaseColor": "c", "Roughness": "c.OutRough", "Normal": "c.OutNormal"}}


A.append(mat(D + "M_Ground", """WP.y = fmod(WP.y + 30000.0, 60000.0) - 30000.0; float2 q = WP.xy / 180.0; FDHGrad G = DH_AnyGrad(q);
float3 a = DH_Tex(Mud, q, G).rgb, b = DH_Tex(Floor, q * 0.9, G).rgb;
float t = 12 + 0.000256 * WP.x * WP.x; float n = DH_Fbm2(WP.xy * 0.03, 3);
float m = smoothstep(58, 78, abs(WP.y - t) + (n - 0.5) * 60);
float3 c = lerp(a, b, m);
float l1 = dot(a, 0.33), l2 = dot(DH_Tex(Mud, q + float2(0.004, 0), G).rgb, 0.33), l3 = dot(DH_Tex(Mud, q + float2(0, 0.004), G).rgb, 0.33);
OutNormal = normalize(float3((l1 - l2) * 6, (l1 - l3) * 6, 1));
float w = Ground.x; c *= lerp(1, 0.62, w); OutRough = lerp(0.85, lerp(0.35, 0.7, m), w);
float s = P.x * smoothstep(0.25, 0.55, DH_Fbm2(WP.xy * 0.05, 4) + 0.25); c = lerp(c, float3(0.78, 0.82, 0.9), s); OutRough = lerp(OutRough, 0.8, s);
if (P.y > 0.5) { c = 0.21; OutRough = 0.9; OutNormal = float3(0, 0, 1); }
return c;""", Mud="T_Mud", Floor="T_Floor"))
A.append(mat(D + "M_Trunk", """float2 q = float2(UV.x * 3, WP.z / 140.0); FDHGrad G = DH_AnyGrad(q); OutRough = 0.85; OutNormal = float3(0, 0, 1);
float3 c = DH_Tex(Bark, q, G).rgb; float m = smoothstep(0.35, 0.6, DH_Fbm2(float2(UV.x * 14, WP.z * 0.02), 3) + saturate(1 - WP.z / 160) * 0.35);
return lerp(c * 0.8, float3(0.10, 0.14, 0.03), m * 0.7);""", Bark="T_Bark"))
A.append({"type": "material", "path": D + "M_Dome", "model": "MSM_Unlit", "props": {"TwoSided": True}, "usage": [], "pins": {"EmissiveColor": "c"}, "nodes": {
    "wp": {"class": "WorldPosition"}, "cam": {"class": "CameraPositionWS"},
    "c": {"custom": """float3 d = normalize(WP - Cam); float r = round(WP.y / 60000.0); float e = saturate(d.z * 2.2); float g;
if (r < 0.5) { g = saturate(dot(d, normalize(float3(0.95, -0.28, 0.42)))); return lerp(float3(0.10, 0.145, 0.07), float3(0.24, 0.31, 0.17), e) + float3(0.9, 0.8, 0.45) * pow(g, 10) * 0.5; }
if (r < 1.5) { g = saturate(dot(d, normalize(float3(0.98, -0.13, 0.10)))); return lerp(float3(0.62, 0.36, 0.20), float3(0.22, 0.25, 0.34), saturate(e * 1.6)) + float3(1.6, 0.75, 0.25) * pow(g, 14); }
return lerp(float3(0.34, 0.30, 0.42), float3(0.13, 0.18, 0.34), e);""", "out": "float3", "in": {"WP": "wp", "Cam": "cam"}}}})
A.append({"type": "instance", "path": D + "MI_Ground", "parent": D + "M_Ground"})
A.append({"type": "instance", "path": D + "MI_GroundSnow", "parent": D + "M_Ground", "vectors": {"P": [1, 0, 0, 0]}})
A.append({"type": "instance", "path": D + "MI_Grey", "parent": D + "M_Ground", "vectors": {"P": [0, 1, 0, 0]}})
A.append({"type": "instance", "path": D + "MI_Trunk", "parent": D + "M_Trunk"})
Path(__file__).with_name("dev.json").write_text(json.dumps({"assets": A}, indent=1))
