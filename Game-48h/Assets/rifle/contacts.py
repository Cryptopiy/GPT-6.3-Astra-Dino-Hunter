"""Writes Assets/rifle/rifle_parts.json (parts, pivots, motion, contact points for the hands) and the contact fields
Assets/build/rifle/rifle_collision.npz. Run: python Assets/rifle/contacts.py [--fast]"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from scipy.spatial import cKDTree

import parts as R
from sdf import *

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Assets/build/rifle"
B = R.B


def hit(f, start, d, tmax=30):
    """Walk from outside along d until the surface is met."""
    p, d = np.array(start, float), np.array(d, float) / np.linalg.norm(d)
    t = 0.0
    while t < tmax:
        v = float(evaluate(f, (p + d * t)[None])[0])
        if v < 0.002:
            break
        t += max(v * 0.6, 0.002)
    q = p + d * t
    n = normals(f, q[None].astype(np.float32), 0.02)[0]
    return [round(float(v), 3) for v in q], [round(float(v), 3) for v in n]


def contact(f, start, d, **kw):
    q, n = hit(f, start, d)
    return dict(pos=q, normal=n, **kw)


def main():
    static = lambda p: R.whole(p, False)
    all_ = lambda p: R.whole(p, True)
    xl = 34.0
    zl = R.zb(xl)
    k = R.KNOB
    c = {
        "left_hand_cradle": contact(static, (xl, 0, -6), (0, 0, 1), along=[1, 0, 0], half_width=round(R.aw(xl), 2), depth=round(B - 0.2 - zl, 2),
                                    note="centre of the palm under the fore-end; the hand may slide x 29..45 along the checkering"),
        "left_thumb": contact(static, (xl + 1.5, -8, B - 1.0), (0, 1, 0), note="thumb along the LEFT side of the fore-end, below the barrel"),
        "left_fingers": contact(static, (xl + 0.5, 8, B - 1.4), (0, -1, 0), note="finger tips on the RIGHT side of the fore-end"),
        "left_hand_loading": contact(static, (24.0, 0, -6), (0, 0, 1), along=[1, 0, 0], note="balance point: left hand here while the right hand loads"),
        "right_grip_palm": contact(static, (-1.2, 8, -0.8), (0, -1, 0), along=[-0.42, 0, -0.91], note="heel and palm of the right hand on the checkered right side"),
        "right_grip_web": contact(static, (0.2, 0, 9), (0, 0, -1), note="web between thumb and index finger lies over the wrist here"),
        "right_grip_thumb": contact(static, (1.8, -8, 2.6), (0, 1, 0), note="tip of the right thumb on the LEFT side of the wrist"),
        "right_grip_fingers": contact(static, (4.5, 0, -4.5), (-1, 0, 0.1), along=[-0.42, 0, -0.91], note="middle finger, front of the grip behind the guard"),
        "right_grip_little": contact(static, (4.5, 0, -5.3), (-1, 0, 0), note="little finger, lowest point of the grip front"),
        "trigger_finger": contact(R.trigger, (14, 0, -1.1), (-1, 0, 0), radius=0.75, note="pad of the index finger on the front of the trigger; blade 0.72 cm wide"),
        "trigger_finger_rest": contact(static, (13.0, 8, 1.6), (0, -1, 0), note="index finger straight along the stock above the guard when not firing"),
        "guard_opening": dict(pos=[9.2, 0, -1.75], normal=[0, 1, 0], size=[4.8, 3.3], note="clear opening of the trigger guard, x by z"),
        "bolt_knob": dict(pos=list(k), radius=R.KNOB_R, normal=[0, round(k[1] / 5.26, 3), round((k[2] - B) / 5.26, 3)],
                          note="centre of the ball; moves with the bolt. Closed: palm under it, lift with palm or thumb and index finger"),
        "loading_port": dict(pos=[16.75, 0.75, B + 0.35], normal=[0, 0.62, 0.785], size=[9.2, 1.95],
                             note="centre of the opening, x length by clear width; cartridges enter from the upper right, bullet forward"),
        "magazine_follower": dict(pos=[16.65, 0, R.FOLLOWER_TOP], normal=[0, 0, 1], travel=[0, 0, -3.5], note="top of the follower when empty"),
        "magazine_top_round": dict(pos=[13.0, 0.56, B - 1.68], axis=[1, 0, 0], note="base of the uppermost cartridge pressed into the magazine"),
        "chamber": dict(pos=[R.BREECH - 0.13, 0, B], axis=[1, 0, 0], note="base of a chambered cartridge with the bolt closed"),
        "butt_shoulder": dict(pos=[R.BUTT, 0, -2.7], normal=[-1, 0, 0], size=[13.0, 4.5], note="centre of the butt pad"),
        "cheek": contact(static, (-9.0, 0, 9), (0, 0, -1), note="comb, cheek contact"),
        "scope_eye": dict(pos=[R.SC0 - 9.0, 0, R.SCOPE_Z], axis=[1, 0, 0], eye_relief=9.0, note="eye behind the ocular when aiming; look along +X"),
        "floorplate_latch": dict(pos=[11.15, 0, -0.42], normal=[-1, 0, 0]),
        "safety_lever": dict(pos=[4.6, 1.75, B - 0.9], normal=[0, 1, 0]),
        "scope_turret_top": dict(pos=[R.TURRET_X, 0, R.SCOPE_Z + 3.35], radius=1.38, normal=[0, 0, 1]),
        "scope_mag_ring": dict(pos=[9.55, 0, R.SCOPE_Z], radius=2.0, axis=[1, 0, 0]),
        "muzzle": dict(pos=[R.MUZZLE, 0, B], axis=[1, 0, 0]),
        "balance_point": dict(pos=[17.5, 0, 3.6], note="centre of mass, 4.1 kg with scope"),
    }
    M = "/Game/Rifle/SM_"
    rot = [0, 0, B]

    def part(mesh, parent="rifle", pivot=(0, 0, 0), **kw):
        return dict(mesh=M + mesh + "." + "SM_" + mesh, parent=parent, pivot=[round(float(v), 3) for v in pivot], **kw)

    bolt_pivot = (R.BREECH, 0, B)
    parts = {
        "stock": part("Stock"), "receiver": part("Receiver"), "barrel": part("Barrel", pivot=rot), "bottom_metal": part("BottomMetal"),
        "floorplate": part("Floorplate", pivot=(R.MAG[1] + 0.12, 0, 0.12), motion=dict(type="rotate", axis=[0, -1, 0], range=[0, 95], note="opens downward about the front hinge; +angle swings the rear end down")),
        "follower": part("Follower", pivot=(16.65, 0, R.FOLLOWER_TOP), motion=dict(type="translate", axis=[0, 0, -1], range=[0, 3.5],
                         by_rounds=[0.0, 1.29, 2.04, 2.78, 3.53], note="depth for 0..4 rounds in the magazine")),
        "magazine_spring": part("MagSpring", pivot=(16.65, 0, 0.42), motion=dict(type="scale_z", rest_height=0.95, note="scale Z so that the top meets the under side of the follower: height = follower z - 0.62 - 0.42")),
        "bolt": part("Bolt", pivot=bolt_pivot, motion=[
            dict(name="lift", type="rotate", axis=[1, 0, 0], range=[0, R.BOLT_ROT], note="FQuat(FVector::XAxisVector, +angle): the knob on the right goes UP. First cocks and unlocks, only then it may slide"),
            dict(name="slide", type="translate", axis=[-1, 0, 0], range=[0, R.BOLT_TRAVEL], note="only when lift is at its maximum; primary extraction moves 0.25 cm back during the last 15 degrees of the lift")]),
        "shroud": part("Shroud", pivot=bolt_pivot, motion=dict(type="translate", axis=[-1, 0, 0], range=[0, R.BOLT_TRAVEL], note="slides with the bolt, does NOT rotate")),
        "cocking_piece": part("CockingPiece", parent="shroud", pivot=(2.75, 0, B + 0.34), motion=dict(type="translate", axis=[0.854, 0, 0.52], range=[-0.18, 0], note="0 = cocked; goes forward/in by 0.18 when fired: local axis along the slope normal [0.52,0,-0.854]")),
        "safety": part("Safety", parent="shroud", pivot=(R.SAFETY_PIVOT[0], 1.3, R.SAFETY_PIVOT[2]), motion=dict(type="rotate", axis=[0, 1, 0], range=[0, 40], note="0 = ready to fire, 40 = safe (lever turned back and up)")),
        "trigger": part("Trigger", pivot=R.TRIGGER_PIVOT, motion=dict(type="rotate", axis=[0, 1, 0], range=[0, 7], note="blade moves back about 0.33 cm")),
        "scope_mount": part("ScopeMount", pivot=(0, 0, 0)), "scope": part("Scope", pivot=(0, 0, R.SCOPE_Z)),
        "scope_mag_ring": part("ScopeMagRing", parent="scope", pivot=(9.55, 0, R.SCOPE_Z), motion=dict(type="rotate", axis=[1, 0, 0], range=[0, 160], note="1.5x at 0, 6x at 160")),
        "scope_turret_top": part("ScopeTurretTop", parent="scope", pivot=(R.TURRET_X, 0, R.SCOPE_Z), motion=dict(type="rotate", axis=[0, 0, 1], range=[-180, 180])),
        "scope_turret_side": part("ScopeTurretSide", parent="scope", pivot=(R.TURRET_X, 0, R.SCOPE_Z), motion=dict(type="rotate", axis=[0, 1, 0], range=[-180, 180])),
        "scope_lens_rear": part("ScopeLensRear", parent="scope", pivot=(R.SC0 + 0.85, 0, R.SCOPE_Z), radius=1.72, note="ocular; the picture through the scope belongs on this mesh"),
        "scope_lens_front": part("ScopeLensFront", parent="scope", pivot=(R.SC1 - 1.7, 0, R.SCOPE_Z), radius=2.1),
        "cartridge": part("Cartridge", parent=None, note="origin at the centre of the base, +X toward the bullet; length 8.4, case 6.55, base diameter 1.352"),
        "case_fired": part("CaseFired", parent=None, note="same origin; ejected when the bolt has moved back 7.5 cm, to the right and up"),
        "bullet": part("Bullet", parent=None, note="origin at the base of the bullet; length 3.0, diameter 0.953"),
    }
    doc = {
        "space": "rifle space: centimetres, X toward the muzzle, Y right, Z up (Unreal axes), origin inside the pistol grip. Rest pose: bolt closed and cocked, safety off, magazine empty.",
        "meshes": "every mesh has its own origin at 'pivot': put the component at pivot (minus the pivot of its parent) with no rotation to get the rest pose. All motions are about/along the axes given in rifle space through that pivot.",
        "bore": {"height": B, "breech_x": R.BREECH, "muzzle_x": R.MUZZLE, "barrel_length": 60.0, "calibre": 0.953},
        "scope": {"axis_height": R.SCOPE_Z, "rear_x": R.SC0, "front_x": R.SC1, "ocular_lens_x": R.SC0 + 0.85, "ocular_lens_radius": 1.72, "objective_lens_x": R.SC1 - 1.7,
                  "objective_lens_radius": 2.1, "magnification": [1.5, 6], "height_over_bore": round(R.SCOPE_Z - B, 3), "eye_relief": 9.0},
        "length": 110.0, "pull_length": 35.0, "mass_kg": 4.1,
        "magazine_rounds": [[13.0, 0.56 * (1 if i % 2 == 0 else -1), round(B - 1.68 - 0.745 * i, 3)] for i in range(4)],
        "magazine_rounds_note": "base centre of round 0 (top) .. 3 (bottom) of a full magazine; with n rounds use the first n",
        "parts": parts, "contacts": c,
        "collision": {"file": "Assets/build/rifle/rifle_collision.npz",
                      "fields": "static (everything that does not move), bolt (rest pose, without shroud), shroud (with safety), trigger, knob: arrays <name>_sdf float32 [nx,ny,nz] in cm (negative inside), <name>_origin, <name>_step; <name>_verts, <name>_tris: coarse mesh"},
    }
    (Path(__file__).parent / "rifle_parts.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print("json written", flush=True)
    for n, v in c.items():
        print(f"  {n:22s}", v["pos"], v.get("normal", ""))

    OUT.mkdir(parents=True, exist_ok=True)
    arr = {}
    jobs = [("static", static, (-27.5, -5, -11.5), (85.5, 5, 15), 0.25, 0.14), ("bolt", R.bolt, (5, -3.5, -1.5), (26, 7.5, 9.5), 0.2, 0.08),
            ("shroud", lambda p: union(R.shroud(p), R.safety(p)), (-1, -4, 2.5), (9.5, 4, 9.5), 0.2, 0.08), ("trigger", R.trigger, (6.5, -2.5, -4.5), (12.5, 2.5, 4), 0.15, 0.05)]
    for name, f, lo, hi, step, h in jobs:
        t = time.time()
        V, F = mesh(f, np.array(lo) + 0.3, np.array(hi) - 0.3, h)
        cen = V[F].mean(1)
        tree = cKDTree(np.concatenate([V, cen]))
        n = np.ceil((np.array(hi) - lo) / step).astype(int) + 1
        G = np.stack(np.meshgrid(*[lo[i] + np.arange(n[i]) * step for i in range(3)], indexing="ij"), -1).reshape(-1, 3)
        d = tree.query(G, workers=6)[0].astype(np.float32)
        raw = evaluate(f, G)
        near = d < h * 1.5
        d = np.where(near, np.abs(raw).clip(0, h * 2), d) * np.where(raw < 0, -1, 1)
        arr[name + "_sdf"] = d.reshape(n).astype(np.float32)
        arr[name + "_origin"], arr[name + "_step"] = np.array(lo, np.float32), np.float32(step)
        V2, F2 = (V, F) if name != "static" else mesh(f, np.array(lo) + 0.3, np.array(hi) - 0.3, 0.3)
        arr[name + "_verts"], arr[name + "_tris"] = V2.astype(np.float32), F2.astype(np.int32)
        print(f"{name}: grid {tuple(n)}, mesh {len(V2)} v, {time.time() - t:.0f} s", flush=True)
    np.savez_compressed(OUT / "rifle_collision.npz", **arr)
    print("collision written", (OUT / "rifle_collision.npz").stat().st_size >> 10, "KB")


main()
