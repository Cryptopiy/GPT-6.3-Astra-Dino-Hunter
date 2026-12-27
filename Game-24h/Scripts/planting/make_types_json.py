"""Content/Data/scatter_types.json: mesh, collision, cover and draw rules of every type name of types_.py for ADinoForest (.dfor header, Docs/FOLIAGE_TECH.md).
Keeps what is already in the file for the keys listed in `keep`; picks a real mesh as soon as its asset exists on disk, else the stand-in.
    python Scripts/planting/make_types_json.py"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); from types_ import T
ROOT = Path(__file__).resolve().parents[2]; F = ROOT / "Content/Data/scatter_types.json"
# where the teams put their meshes: first existing one wins ({n} = type name)
K = {}      # nominal height of types_.py / height of the real mesh, only for the trees team's own names (the ground team builds to our nominal size)
def _t(n, a, k): ALIAS_T[n] = "/Game/Trees/SM_" + a; K[n] = round(k, 4)
ALIAS_T = {}
for n, a, k in [("fir_old_a", "FirOldA", 50 / 52), ("fir_old_b", "FirOldB", 50 / 47), ("fir_old_c", "FirOldC", 50 / 56), ("cedar_old_a", "CedarA", 40 / 42), ("cedar_old_b", "CedarB", 40 / 36), ("fir_edge_a", "FirEdgeA", 28 / 30), ("fir_edge_b", "FirEdgeB", 28 / 35), ("fir_edge_c", "FirEdgeC", 28 / 23),
                ("fir_young_a", "FirYoungA", 8 / 11), ("fir_young_b", "FirYoungB", 8 / 7.5), ("fir_young_c", "FirYoungC", 8 / 5), ("fir_young_d", "FirYoungD", 8 / 3.2), ("cedar_young_a", "CedarYoung", 1), ("fir_sapling_a", "FirSaplingA", 1.4 / 1.7), ("fir_sapling_b", "FirSaplingB", 1.4 / .85),
                ("aspen_a", "AspenA", 16 / 17.5), ("aspen_b", "AspenB", 16 / 14.5), ("aspen_c", "AspenC", 16 / 19.5), ("aspen_d", "AspenD", 16 / 12), ("aspen_sapling_a", "AspenSaplingA", 3 / 3.4), ("aspen_sapling_b", "AspenSaplingB", 1.5), ("snag_a", "SnagA", 20 / 25), ("snag_b", "SnagB", 20 / 19.5), ("snag_c", "SnagC", 20 / 13),
                ("stump_a", "StumpA", 1.0), ("stump_b", "StumpB", .95), ("fir_far_a", "FarFirA", 1.0), ("fir_far_b", "FarFirB", 30 / 26)]: _t(n, a, k)
WHERE = ["/Game/Ground/Meshes/SM_{n}", "/Game/Trees/SM_{n}", "/Game/Trees/{n}", "/Game/Plants/SM_{n}", "/Game/Ground/SM_{n}", "/Game/Ground/{n}"]
ALIAS = dict(ALIAS_T, maple_a="/Game/Plants/Meshes/SM_VineMaple_A", maple_b="/Game/Plants/Meshes/SM_VineMaple_B", maple_c="/Game/Plants/Meshes/SM_Hazel_A", willow_a="/Game/Plants/Meshes/SM_Willow_A", willow_b="/Game/Plants/Meshes/SM_Willow_B", willow_c="/Game/Plants/Meshes/SM_Willow_C")
OLD = json.loads(F.read_text()) if F.exists() else {}


def find(n):
    b, _, st = n.partition("_bare") if n.endswith("_bare") else (n, "", "")
    if b in ALIAS:
        p = ALIAS[b] + ("_Bare" if n.endswith("_bare") else ""); return p if (ROOT / "Content" / (p[6:] + ".uasset")).exists() else None
    for st in ("_snow",):
        if n.endswith(st) and n[:-5] in ALIAS_T: p = ALIAS_T[n[:-5]] + "_Snow"; return p if (ROOT / "Content" / (p[6:] + ".uasset")).exists() else None
    # New production meshes use lower case in /Ground, earlier boulders and cobbles use
    # CamelCase in /Ground/Meshes. Resolve the real asset case and a separate moss variant.
    root_name = n.removesuffix("_snow")
    if root_name in T and T[root_name]["cat"] in ("rock","log"):
        normal="/Game/Ground/SM_"+n
        if (ROOT/"Content"/(normal[6:]+".uasset")).exists(): return normal
        kind,_,letter=root_name.rpartition("_")
        label={"boulder":"Boulder","stone":"Stone","branch":"Branch","cobble":"Cobbles"}.get(kind)
        old_base="SnagFork" if root_name=="snag_forked" else (label+"_"+letter.upper() if label else None)
        if old_base:
            for ending in (["_Snow"] if n.endswith("_snow") else ["_Moss",""]):
                legacy="/Game/Ground/Meshes/SM_"+old_base+ending
                if (ROOT/"Content"/(legacy[6:]+".uasset")).exists(): return legacy
    for w in WHERE:
        p = w.format(n=n)
        if (ROOT / "Content" / (p[6:] + ".uasset")).exists(): return p
    return None


def rule(n, t):
    c, h, r = t["cat"], t["h"], t["r"]; b = n.rsplit("_", 1)[0]; o = dict(cell=256, wind=False, wind_dist=80, shadow=True, df=True, gi=True, cull=0); cap = []; cov = None
    if c == "tree": o.update(wind=b != "snag"); cap = [dict(a=[0, 0, 0], b=[0, 0, min(h * .4, 12)], r=round(r * 1.05, 3))]
    if b in ("fir_old", "cedar_old"): cov = dict(radius=t["c"], z0=h * .33, z1=h, density=.35)
    if b == "fir_edge": cov = dict(radius=t["c"] * .7, z0=.5, z1=h, density=.45)
    if b in ("fir_young", "cedar_young"): o.update(cull=1100); cov = dict(radius=t["c"] * .65, z0=.1, z1=h * .9, density=.8)
    if b == "aspen": cov = dict(radius=t["c"], z0=h * .4, z1=h, density=.25, bare=.2)
    if b in ("fir_sapling", "aspen_sapling"): o.update(cell=256, cull=190, wind=True, wind_dist=40, df=False, detail=True); cap = []; cov = dict(radius=t["c"] * .8, z0=0, z1=h * .9, density=.7)
    if b == "maple": o.update(cull=320, wind=True, wind_dist=45, detail=True); cov = dict(radius=t["c"] * .85, z0=.4, z1=h, density=.55, bare=.15)
    if b == "willow": o.update(cull=700, wind=True, wind_dist=45); cov = dict(radius=t["c"] * .85, z0=.1, z1=h, density=.8, bare=.2)
    if c == "log" and b != "branch": cap = [dict(a=[0, 0, r], b=[h * .92, 0, r * .8], r=round(r * .9, 3))]; o.update(cell=512, cull=450); cov = dict(radius=r * 2, z0=0, z1=r * 1.8, density=2)
    if b == "branch": o.update(cell=256, cull=75, df=False, gi=False, detail=True)
    if b == "stump": cap = [dict(a=[0, 0, 0], b=[0, 0, h * .8], r=r)]; o.update(cell=512, cull=450)
    if c == "rock": o.update(cell=512, cull={"boulder": 700, "giant": 0, "ledge": 0, "stone": 130, "cobble": 180}[b])
    if b in ("boulder", "giant", "ledge"): o.update(mesh_collision=True); cov = dict(radius=h * .5, z0=0, z1=h * .6, density=6)
    if b in ("stone", "cobble"): o.update(df=False, gi=False, detail=True)
    if c == "far": o.update(cell=1500, wind=False, gi=False, df=False, shadow=False)
    o["cull"] = round(o["cull"]); o["capsules"] = cap
    if cov: o["cover"] = cov
    return o


out = {}; real = 0
for n, t in T.items():
    o = rule(n, t); p = find(n); m = dict(leaf=p or f"/Game/Planting/Standin/SM_{n}"); real += p is not None
    if p:
        for s in ("bare", "autumn", "snow"):
            q = find(f"{n}_{s}")
            if q: m[s] = q
    if p and n in K:                                     # the planter's sizes stay true: instance scale is multiplied by k, the capsule is given in mesh units
        o["k"] = K[n]
        for c in o["capsules"]: c.update(a=[v / K[n] for v in c["a"]], b=[v / K[n] for v in c["b"]], r=c["r"] / K[n])
        if "cover" in o: o["cover"].update({q: o["cover"][q] / K[n] for q in ("radius", "z0", "z1")})
    o = dict(meshes=m, **o); old = OLD.get(n, {})
    for k in old.get("keep", []): o[k] = old[k]
    if "keep" in old: o["keep"] = old["keep"]
    out[n] = o
F.write_text("{\n" + ",\n".join(f" {json.dumps(k)}: {json.dumps(v)}" for k, v in out.items()) + "\n}\n"); print(f"{len(out)} types, {real} real meshes, {len(out) - real} stand-ins")
