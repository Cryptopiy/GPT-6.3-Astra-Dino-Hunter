"""Pictures of the fx team. ued.py --sb fx run Scripts/ue/fx_shots.py --args '{"do":["seq"],"kind":"bullet","surf":"Mud","times":[...],"light":"morning"}'"""
import unreal, os, math, random
import fx_scene as S, shot, matlib
V = unreal.Vector; O = ROOT + "/Work/fx/ue/"

def seq(name, setup, cam, look, times, fov=50, size=(960, 540), step=1 / 90):
    """setup() emits; then a picture at every time (seconds after)"""
    S.F.clear(S.W()); setup(); t0 = 0
    for i, t in enumerate(times):
        S.adv(t - t0, cam, step); t0 = t
        yield from shot.take(f"{O}{name}_{i:02d}.png", cam, look_at=look, fov=fov, size=size, warm=.6 if i == 0 else .15, compile_first=i == 0)
    print(name, S.F.stats(S.W()))

E_ = lambda kind, p, d, su, a, b: S.F.emit(S.W(), kind, V(*p), V(*d), S.surf(su), a, b)
KIND = {
    "bullet": lambda su: (lambda: E_("bullet", (0, 0, 0), (0, 0, 1), su, 3000, .3), (-60, -190, 60), (0, 0, 32), [.02, .06, .12, .22, .4, .8, 1.5, 2.6]),
    "bark": lambda su: (lambda: E_("bullet", (0, 0, 120), (0, -1, 0), "Wood", 3000, 0), (-90, -170, 135), (0, 0, 115), [.02, .06, .12, .22, .4, .8, 1.5, 2.6]),
    "step": lambda su: (lambda: E_("foot", (0, 0, 0), (170, 0, 0), su, 7000, .8), (-120, -420, 110), (0, 0, 40), [.03, .1, .2, .35, .6, 1.2, 2.2, 3.5]),
    "run": lambda su: (lambda: [E_("foot", (x, y, 0), (900, 0, 0), su, 6000, 1.1) for x, y in ((0, 0), (110, 50))], (-160, -560, 120), (0, 0, 60), [.03, .1, .2, .35, .6, 1.2, 2.2, 3.5]),
    "breath": lambda su: (lambda: E_("breath", (0, 0, 160), (.9, 0, -.42), su, 90, 0), (30, -330, 165), (30, 0, 150), [.1, .25, .45, .7, 1.1, 1.6, 2.2, 3.0]),
    "muzzle": lambda su: (lambda: E_("muzzle", (0, 0, 150), (1, 0, 0), su, 0, 0), (-75, -28, 166), (60, 6, 148), [.012, .03, .06, .12, .25, .6, 1.4, 3.0]),
    "blood": lambda su: (lambda: E_("blood", (0, 0, 120), (.4, -.5, .2), su, 1, 0), (-40, -260, 120), (0, 0, 100), [.02, .05, .1, .17, .26, .4, .6, 1.0]),
    "debris": lambda su: (lambda: E_("debris", (0, 0, 170), (1, 0, .2), su, 1.2, 0), (-60, -420, 140), (20, 0, 120), [.03, .12, .25, .45, .75, 1.2, 2, 4]),
    "trunk": lambda su: (lambda: E_("bark", (0, 0, 140), (0, -1, .1), su, 1.2, 0), (-60, -420, 140), (0, 0, 100), [.03, .1, .2, .35, .6, 1, 1.8, 3]),
    "pinch": lambda su: (lambda: E_("pinch", (0, 0, 135), (0, 0, 1), su, 1, 0), (-55, 0, 160), (0, 6, 128), [.05, .15, .3, .5, .8, 1.2, 1.8, 2.6]),
    "needles": lambda su: (lambda: E_("needles", (0, 0, 0), (0, 0, 1), su, 1.2, 350), (-420, 0, 160), (0, 0, 170), [.2, .5, .9, 1.3, 1.8, 2.4, 3.2, 4.5]),
}
def do_seq():
    su = ARGS.get("surf", "Mud"); li = ARGS.get("light", "morning"); S.stage(ARGS.get("ground", su if su in ("Forest", "Mud", "Moss", "Grass", "Gravel", "LakeBed", "Snow") else "Forest")); S.light(li); S.weather(**ARGS.get("weather", {}))
    for k in ARGS["kind"].split(","):
        a = KIND[k](su); yield from seq(f"{k}_{su}_{li}", a[0], a[1], a[2], ARGS.get("times", a[3]), size=tuple(ARGS.get("size", (960, 540))))

def do_prints():
    """one Tyrannosaurus print on every ground, camera as in References/fxteam/on_*"""
    li = ARGS.get("light", "morning"); S.stage("Mud"); d = ARGS.get("dist", 150)
    for su in ARGS.get("surfs", ["Mud", "Forest", "Moss", "Grass", "Gravel", "LakeBed", "Snow"]):
        S.F.clear(S.W()); S.light(li); w = dict(SnowCover=1.0) if su == "Snow" else dict(Wetness=.4, Puddles=.4) if su in ("Mud", "LakeBed") else {}; S.weather(**{**w, **ARGS.get("weather", {})}); S.ground("Forest" if su == "Snow" else su)
        S.adv(.01); S.track(ARGS.get("species", "T_REX"), 0, 0, 0, ARGS.get("length", 80), su); S.adv(ARGS.get("soak", 6), (0, 0, 150), .1)
        yield from shot.take(f"{O}print_{su}_{li}.png", (-d * .64, 0, d * .77), look_at=(0, 0, 0), fov=60, size=(1280, 720)); print(su, S.F.stats(S.W()))

def do_fire():
    S.stage("Forest"); S.light(ARGS.get("light", "night")); S.weather(); a = S.EAS().spawn_actor_from_class(unreal.DinoFire, V(0, 0, 8)); t = 0
    for i, dt in enumerate([4, .1, .1, .1, .25, .25, .5, 1]):
        S.adv(dt, (0, -300, 100), 1 / 45); yield from shot.take(f"{O}fire_{ARGS.get('light', 'night')}_{i:02d}.png", (-60, -260, 110), look_at=(0, 0, 60), fov=55, size=(960, 540), warm=.5, compile_first=i == 0)

def main():
    os.makedirs(O, exist_ok=True)
    for k in ARGS.get("do", ["prints"]): yield from globals()["do_" + k]()
