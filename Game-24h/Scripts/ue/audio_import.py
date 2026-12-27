"""Sounds -> game. One command, run it again whenever WAV files or the terrain changed (only changed files are imported):

    python Scripts/ue/audio_import.py [--sb snd] [--force] [--table-only]

1. (outside Unreal) measures every Source_Assets/audio/**/*.wav and Source_Assets/audio_rt/*.wav, writes Content/Data/audio.json (levels, groups; the table RULES below),
   Content/Data/audio_ir.bin (echo of forest, meadow, lake) and Content/Data/audio_world.bin (coarse cover, height and noisy water from Source_Assets/world/maps.npz).
2. (inside the headless editor) imports the files as USoundWave /Game/Audio/<name>.
Format of the files and meaning of the numbers: Docs/SOUND_RUNTIME.md"""
import json, os, re, sys

# name pattern: dB at 1 m, size of the source m, echo of the place dB, priority 0..9, kind (EDinoSoundKind)
K = dict(other=0, life=1, step=2, rifle=3, voice=4, body=5, bed=6, water=7, weather=8, thunder=9, hunter=10, camp=11, ui=12, music=13)
RULES = [
    (r"life_(whistle|trill|warble)", 78, .1, -22, 7, "life"), (r"life_dove", 74, .2, -22, 7, "life"), (r"life_rasp", 84, .2, -20, 7, "life"), (r"life_peep", 66, .1, -24, 8, "life"), (r"life_owl", 80, .2, -20, 6, "life"),
    (r"life_frog", 72, .1, -27, 7, "life"), (r"life_flyby", 42, .2, -99, 8, "life"), (r"life_rustle", 46, .3, -30, 7, "life"), (r"life_cone", 52, .2, -28, 7, "life"), (r"life_creak", 58, .4, -24, 7, "life"), (r"life_ear_ring", 31, 1, -99, 2, "ui"),
    (r"step_.*_land", 58, .3, -32, 3, "step"), (r"step_.*_run", 52, .3, -32, 3, "step"), (r"step_", 40, .3, -32, 3, "step"),
    (r"gear_cloth", 28, .3, -99, 5, "hunter"), (r"gear_rustle", 36, .3, -99, 5, "hunter"), (r"brush_fern", 40, .5, -34, 5, "body"),
    (r"breath_calm", 25, .3, -99, 3, "hunter"), (r"breath_effort", 40, .3, -99, 3, "hunter"), (r"breath_exh", 52, .3, -99, 3, "hunter"), (r"breath_(hold|release)", 36, .3, -99, 3, "hunter"), (r"breath_gasp", 54, .3, -99, 2, "hunter"),
    (r"heart_", 46, .3, -99, 3, "hunter"),
    (r"rifle_shot_close", 140, .5, -99, 0, "rifle"), (r"rifle_shot_far", 90, 1, -99, 0, "rifle"), (r"rifle_tail", 100, 1, -99, 0, "rifle"), (r"rifle_crack", 128, 1, -26, 0, "rifle"),
    (r"rifle_impact_(flesh|bone)", 96, .5, -28, 1, "rifle"), (r"rifle_impact_(rock|armour)", 104, .5, -24, 1, "rifle"), (r"rifle_impact_dirt", 90, .5, -28, 2, "rifle"), (r"rifle_impact_water", 94, .5, -27, 2, "rifle"), (r"rifle_impact_wood", 100, .5, -24, 1, "rifle"),
    (r"rifle_bolt", 55, .3, -34, 1, "rifle"), (r"rifle_cartridge", 40, .3, -99, 2, "rifle"), (r"rifle_case", 44, .2, -34, 3, "rifle"), (r"rifle_dry", 48, .2, -34, 1, "rifle"), (r"rifle_safety", 36, .2, -99, 2, "rifle"), (r"rifle_(raise|lower|scope)", 32, .3, -99, 3, "rifle"),
    (r"tri_breath", 62, .8, -99, 4, "voice"), (r"tri_idle", 82, 1, -28, 3, "voice"), (r"tri_(contact|dying)", 100, 1, -27, 1, "voice"), (r"tri_calf", 88, .5, -27, 2, "voice"), (r"tri_", 108, 1, -26, 1, "voice"),
    (r"para_breath", 58, .7, -99, 4, "voice"), (r"para_idle", 84, 1, -28, 3, "voice"), (r"para_(contact|dying)", 110, 1, -25, 1, "voice"), (r"para_young", 94, .6, -27, 2, "voice"), (r"para_", 114, 1, -25, 1, "voice"),
    (r"trex_breath", 66, 1, -99, 2, "voice"), (r"trex_idle", 88, 1.2, -28, 2, "voice"), (r"trex_(contact|dying)", 112, 1.5, -26, 0, "voice"), (r"trex_hiss", 90, .8, -30, 1, "voice"), (r"trex_jaw", 98, .8, -27, 1, "voice"), (r"trex_", 112, 1.2, -26, 0, "voice"),
    (r"dein_breath", 44, .3, -99, 5, "voice"), (r"dein_idle", 66, .3, -30, 4, "voice"), (r"dein_hiss", 72, .3, -30, 2, "voice"), (r"dein_", 88, .3, -28, 2, "voice"),
    (r"pachy_breath", 48, .4, -99, 5, "voice"), (r"pachy_idle", 72, .4, -29, 4, "voice"), (r"pachy_knock", 96, .5, -25, 2, "voice"), (r"pachy_", 98, .5, -26, 2, "voice"),
    (r"anky_breath", 62, .8, -99, 4, "voice"), (r"anky_idle", 80, .8, -28, 3, "voice"), (r"anky_swing", 74, 1, -30, 1, "voice"), (r"anky_clubhit", 104, 1, -25, 1, "voice"), (r"anky_", 98, 1, -27, 1, "voice"),
    (r"galli_breath", 48, .4, -99, 5, "voice"), (r"galli_idle", 72, .4, -29, 4, "voice"), (r"galli_flock", 88, 4, -27, 3, "voice"), (r"galli_", 100, .5, -26, 2, "voice"),
    (r"dstep_giant", 82, 1.2, -30, 2, "body"), (r"dstep_large", 72, 1, -30, 3, "body"), (r"dstep_medium", 58, .5, -31, 4, "body"), (r"dstep_light", 46, .3, -32, 5, "body"),
    (r"fall_giant", 104, 3, -27, 0, "body"), (r"fall_large", 96, 2.5, -27, 0, "body"), (r"fall_medium", 84, 1.2, -28, 1, "body"), (r"fall_light", 72, .7, -29, 1, "body"),
    (r"branch_break_big", 86, .8, -26, 2, "body"), (r"branch_break_small", 66, .4, -27, 4, "body"), (r"trunk_hit", 98, 1.5, -26, 1, "body"), (r"bush_push_big", 62, 1.5, -31, 4, "body"), (r"bush_push_small", 50, .7, -32, 5, "body"),
    (r"horn_clash", 100, 1, -25, 1, "body"), (r"ground_scrape", 76, .8, -29, 2, "body"),
    (r"bed_", 32, 10, -99, 4, "bed"), (r"wind_", 38, 10, -99, 4, "weather"), (r"rain_", 55, 10, -99, 3, "weather"), (r"thunder_", 100, 100, -99, 0, "thunder"),
    (r"water_drip", 40, .1, -27, 8, "life"), (r"water_", 55, 10, -99, 3, "water"), (r"ice_creak", 84, 3, -99, 4, "life"),
    (r"camp_fire", 52, .5, -36, 3, "camp"), (r"camp_embers", 36, .4, -99, 4, "camp"), (r"camp_tent_wind", 42, 1.5, -99, 4, "camp"), (r"camp_", 46, .4, -34, 4, "camp"), (r"journal_", 38, .3, -99, 3, "camp"), (r"ui_", 34, .3, -99, 1, "ui"), (r"music_", 60, 1, -99, 0, "music"),
]
FAR_M = dict(tri=260, para=650, trex=500, dein=180, pachy=240, anky=260, galli=420)   # metres at which the *_far variants were made


# ===================================================================== inside the editor
def editor():
    import unreal
    todo, force = ARGS["files"], ARGS.get("force")
    EAL, tools = unreal.EditorAssetLibrary, unreal.AssetToolsHelpers.get_asset_tools()
    if not EAL.does_directory_exist("/Game/Audio"): EAL.make_directory("/Game/Audio")
    done = bad = 0
    for i, (name, path, stamp, loop) in enumerate(todo):
        ap = f"/Game/Audio/{name}"; a = EAL.load_asset(ap) if EAL.does_asset_exist(ap) else None
        if a and not force and EAL.get_metadata_tag(a, "DinoStamp") == stamp: continue
        t = unreal.AssetImportTask(); t.filename, t.destination_path, t.destination_name = path, "/Game/Audio", name
        t.automated = t.replace_existing = True; t.save = False; t.replace_existing_settings = False
        fac = unreal.SoundFactory(); fac.set_editor_property("auto_create_cue", False); t.factory = fac
        tools.import_asset_tasks([t]); a = EAL.load_asset(ap)
        if not a: bad += 1; print("FAILED", name, path); continue
        a.set_editor_property("looping", bool(loop))
        a.set_editor_property("loading_behavior", unreal.SoundWaveLoadingBehavior.FORCE_INLINE)      # no streaming: no late or missing starts
        a.set_editor_property("sound_asset_compression_type", unreal.SoundAssetCompressionType.PCM if ARGS.get("pcm") else unreal.SoundAssetCompressionType.BINK_AUDIO)
        a.set_editor_property("compression_quality", 90 if loop else 80)
        EAL.set_metadata_tag(a, "DinoStamp", stamp); EAL.save_loaded_asset(a, False); done += 1
        if i % 20 == 19: yield 0.01
    want = set(ARGS["all"])
    for p in EAL.list_assets("/Game/Audio", True):
        n = p.split("/")[-1].split(".")[0]
        if n not in want: print("unlisted asset preserved:", n)
    print(f"imported {done}, failed {bad}, of {len(want)}")


# ===================================================================== outside
def outside():
    import argparse, hashlib, struct, subprocess; os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
    from pathlib import Path
    import numpy as np, soundfile as sf
    from scipy import signal, ndimage
    ap = argparse.ArgumentParser(); ap.add_argument("--sb", default=""); ap.add_argument("--force", action="store_true"); ap.add_argument("--pcm", action="store_true"); ap.add_argument("--table-only", action="store_true"); a = ap.parse_args()
    R = Path(__file__).resolve().parents[2]; A = R / "Source_Assets"; DATA = R / "Content" / "Data"; DATA.mkdir(parents=True, exist_ok=True)
    W = R / "Work" / "snd"; W.mkdir(parents=True, exist_ok=True); CF = W / "measure.json"
    cache = json.loads(CF.read_text()) if CF.exists() else {}

    def lufs(x, sr):
        x = signal.sosfilt([[1.53512485958697, -2.69169618940638, 1.19839281085285, 1, -1.69065929318241, .73248077421585], [1, -2, 1, 1, -1.99004745483398, .99007225036621]], x, axis=0)
        b = int(.4 * sr); x = np.pad(x, ((0, max(0, b - len(x))), (0, 0))); h = b // 4
        c = np.concatenate([np.zeros((1, x.shape[1])), np.cumsum(x ** 2, 0)]); i = np.arange(0, len(x) - b + 1, h); p = ((c[i + b] - c[i]) / b).sum(1)
        l = -.691 + 10 * np.log10(p + 1e-15); k = l > -70
        if not k.any(): return -70.
        k &= l > -.691 + 10 * np.log10(p[k].mean()) - 10; return float(-.691 + 10 * np.log10(p[k].mean()))

    snd, files, al = {}, [], []
    for p in sorted([*A.glob("audio/*/*.wav"), *A.glob("audio_rt/*.wav")]):
        if p.parent.name in ("ir", "music") or p.stem.lower().startswith("music_"): continue
        m = re.match(r"(.+)_(\d+)$", p.stem)
        if not m: print("name without a number, skipped:", p.name); continue
        s = p.stat(); key = f"{p.stem}:{s.st_size}:{int(s.st_mtime)}"
        if key not in cache:
            try: x, sr = sf.read(p, always_2d=True)
            except Exception as e: print("cannot read (being written?)", p.name, e); continue
            pk = np.abs(x).max(0); cache[key] = [round(lufs(x, sr), 2), round(len(x) / sr, 4), x.shape[1], sr, hashlib.md5(p.read_bytes()).hexdigest()[:16]]
        l, sec, ch, sr, md = cache[key]; base = m[1]
        rule = next((q for q in RULES if re.match(q[0], base)), None)
        if not rule: print("no rule for", base, "- using 60 dB"); rule = ("", 60, .5, -28, 5, "other")
        loop = bool(re.match(r"(bed|wind|rain)_|water_(?!drip)|.*_loop$", base))
        d = snd.setdefault(base, dict(db=rule[1], size=rule[2], wet=rule[3], prio=rule[4], kind=K[rule[5]], loop=loop, stereo=ch == 2, files=[]))
        d["files"].append([p.stem, l, sec]); al.append(p.stem); files.append([p.stem, str(p).replace("\\", "/"), f"{md}:{int(loop)}:{int(a.pcm)}:3", loop])
    # wind strengths are separate sounds for the mixer
    for base in list(snd):
        if base.endswith("_far"):
            snd[base]["wet"] = -99; o = snd.get(base[:-4]); sp = base.split("_")[0]
            if o and sp in FAR_M: o["far"] = base; o["farfrom"] = round(FAR_M[sp] * .45)
    CF.write_text(json.dumps(cache)); (DATA / "audio.json").write_text(json.dumps(dict(sounds=snd), indent=0), encoding="utf8")
    print(f"{len(snd)} sounds, {len(files)} files -> Content/Data/audio.json")

    # echo
    with open(DATA / "audio_ir.bin", "wb") as f:
        f.write(b"DIR1" + struct.pack("<i", 3))
        for n in ("forest", "meadow", "lake"):
            x, sr = sf.read(A / "audio" / "ir" / f"ir_{n}_01.wav", always_2d=True); assert sr == 48000
            x = np.repeat(x, 2, 1)[:, :2]; x = x / np.sqrt((x ** 2).sum() / 2)          # energy 1 per ear: the send level is the level of the echo
            e = np.cumsum((x ** 2).sum(1)[::-1])[::-1]; x = x[:int(np.argmax(e < e[0] * 1e-7)) or len(x)]
            sc = np.abs(x).max() / 32767; f.write(struct.pack("<if", len(x), sc)); f.write(np.round(x / sc).astype("<i2").tobytes()); print(f"echo {n}: {len(x)/sr:.2f} s")

    # world
    src = A / "world" / "maps.npz"; M = 505; g = -1512 + 6. * np.arange(M); X, Y = np.meshgrid(g, g, indexing="ij")
    if src.exists():
        z = np.load(src); H = np.load(A / "world" / "height.npy", mmap_mode="r")
        pool = lambda q, s=4: ndimage.uniform_filter(np.nan_to_num(np.asarray(q, np.float32)), s)[::4, ::4]
        zone = lambda k: pool(z["z_" + k]) if "z_" + k in z.files else np.zeros((M, M), np.float32)
        height = ndimage.uniform_filter(np.asarray(H[::2, ::2], np.float32), 4)[::4, ::4]; canopy = pool(z["canopy"])
        con = zone("oldforest") + .75 * zone("youngforest") + .3 * zone("aspen") + .5 * zone("rock"); bro = .7 * zone("aspen") + zone("willow") + .25 * zone("youngforest")
        grass, rock = np.clip(zone("meadow") + .7 * zone("marsh"), 0, 1), np.clip(zone("rock") + zone("gravel"), 0, 1)
        wz = np.asarray(z["water_z"], np.float32); wet = np.isfinite(wz); dep = np.nan_to_num(np.asarray(z["depth"], np.float32)); v = np.hypot(np.nan_to_num(z["flow_x"]).astype(np.float32), np.nan_to_num(z["flow_y"]).astype(np.float32))
        lab, k = ndimage.label(wet & (np.abs(np.nan_to_num(wz, nan=99)) < .06) & (v < .12)); lake = lab == (1 + np.argmax(ndimage.sum(wet, lab, range(1, k + 1)))) if k else np.zeros_like(wet)
        st = np.asarray(z["stream"], np.float32); run = wet & ~lake & (v > .05)
        ld = (ndimage.distance_transform_edt(~lake) - ndimage.distance_transform_edt(lake)) * 1.5; lakedist = ld[::4, ::4]
        riff = np.clip((v - .3) / .7, 0, 1) * np.clip((.9 - dep) / .5, 0, 1); isst = run & (st < 2.5)
        # energy at 1 m of each 1.5 m cell: a glide murmurs, a riffle hisses, a small stream babbles
        e = np.where(isst, 10 ** ((36 + 12 * np.clip(v, 0, 1.2)) / 10), 10 ** ((27 + 9 * np.clip(v, 0, 1.5) + 21 * riff) / 10)) * run
        cells = []; EN = np.zeros((M, M))
        for t, mask in ((0, run & ~isst & (riff < .4)), (1, run & ~isst & (riff >= .4)), (2, isst)):
            s = ndimage.uniform_filter((e * mask).astype(np.float32), 4)[::4, ::4] * 16; zz = ndimage.uniform_filter(np.where(mask, np.nan_to_num(wz), 0).astype(np.float32), 4)[::4, ::4] / np.maximum(ndimage.uniform_filter(mask.astype(np.float32), 4)[::4, ::4], 1e-6); EN += s
            for i, j in np.argwhere(s > 10 ** 2.8): cells.append((g[i], g[j], zz[i, j], s[i, j], t))
        print("world from", src.name)
    else:
        print("Source_Assets/world/maps.npz is not there yet: simple stand-in from the anchors of Docs/WORLD.md")
        el = np.hypot((X + 650) / 475, (Y + 400) / 325); lakedist = (el - 1) * 400; b = lambda x, y, r: np.clip(1.6 - np.hypot(X - x, Y - y) / r, 0, 1)
        P = np.array([[1400, 1300], [1100, 950], [760, 640], [640, 620], [300, 300], [50, 60], [-260, -60]], float); seg = np.linspace(0, len(P) - 1, 700); L = np.stack([np.interp(seg, range(len(P)), P[:, i]) for i in (0, 1)], 1)
        from scipy.spatial import cKDTree
        dr, ir = cKDTree(L).query(np.stack([X.ravel(), Y.ravel()], 1)); dr = dr.reshape(M, M); rz = 34 * (1 - ir.reshape(M, M) / 700.)
        md, as_ = b(250, 900, 380), b(850, -50, 350); canopy = np.clip(.85 - 1.2 * md - .15 * as_, .05, .9) * np.clip(lakedist / 25, 0, 1) * np.clip((dr - 20) / 30, 0, 1)
        con = 1 - .7 * as_; bro = .7 * as_; grass = np.clip(md + .1, 0, 1); rock = np.clip(1 - dr / 50, 0, 1); height = np.where(lakedist < 0, -3, np.minimum(lakedist * .04, 40)); height = np.where(dr < 60, rz + (dr > 22) * (dr - 22) * .08, height)
        cells = []; EN = np.zeros((M, M))
        for i, j in np.argwhere((dr < 22) & (lakedist > 0)):
            r = np.exp(-(np.hypot(X[i, j] - 640, Y[i, j] - 620) / 70) ** 2) + .8 * np.exp(-(np.hypot(X[i, j] - 1000, Y[i, j] - 850) / 60) ** 2); s = 10 ** ((44 + 21 * min(r, 1)) / 10); EN[i, j] += s; cells.append((X[i, j], Y[i, j], rz[i, j], s, 1 if r > .4 else 0))
        for t in np.linspace(0, 1, 90): x, y = 150 + 300 * t - 500 * t * t, -1180 + 60 * np.sin(9 * t) + 550 * t; i, j = int((x + 1512) / 6), int((y + 1512) / 6); s = 10 ** 5.3; EN[i, j] += s; cells.append((x, y, height[i, j], s, 2))
    nrun = len(cells)
    for i, j in np.argwhere(np.abs(lakedist) < 3.2): cells.append((g[i], g[j], 0., 10 ** 4.2, 3))
    k = np.arange(-70, 71) * 6.; D2 = k[:, None] ** 2 + k[None] ** 2; D = np.sqrt(D2); ker = 1 / (D2 + 9) * 10 ** (-.0018 * D) * np.clip(1 - D / 420, 0, 1) ** 2 * 10 ** (-.1 * np.minimum(10, .018 * D))
    wdb = 10 * np.log10(np.maximum(signal.fftconvolve(EN, ker, "same"), 1e-3)); s = con + bro + 1e-3; con, bro = con / s, bro / s
    u8 = lambda q: np.clip(np.round(np.asarray(q) * 255), 0, 255).astype(np.uint8).tobytes()
    with open(DATA / "audio_world.bin", "wb") as f:
        f.write(b"DSW1" + struct.pack("<iffi", M, 6., 1512., len(cells)))
        for q in (canopy, con, bro, grass, rock): f.write(u8(q))
        f.write(np.clip(np.round(wdb * 2), 0, 255).astype(np.uint8).tobytes()); f.write(np.clip(np.round(height * 10), -32000, 32000).astype("<i2").tobytes()); f.write(np.clip(np.round(lakedist * 10), -32000, 32000).astype("<i2").tobytes())
        f.write(np.asarray(cells, "<f4").tobytes())
    print(f"world: {nrun} running and {len(cells)-nrun} shore cells, loudest water {wdb.max():.0f} dB")
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 4, figsize=(20, 5))
    for q, n, w in zip(ax, ("canopy", "conifer share", "running water dB", "lake distance m"), (canopy, con, np.maximum(wdb, 0), np.clip(lakedist, -300, 600))): q.imshow(w, origin="lower", extent=(-1512, 1512, -1512, 1512)); q.set_title(n + " (x up = north)")
    fig.savefig(W / "world.png", dpi=60, bbox_inches="tight")
    if a.table_only: return 0
    args = dict(files=files, all=al, force=a.force, pcm=a.pcm); J = W / "import_args.json"; J.write_text(json.dumps(args))
    cmd = [sys.executable, str(R / "Tools" / "ued.py")] + (["--sb", a.sb] if a.sb else []) + ["run", str(Path(__file__).resolve()), "--timeout", "1500", "--args", json.dumps(dict(json=str(J).replace("\\", "/")))]
    return subprocess.run(cmd, cwd=R).returncode


if "ARGS" in globals():
    if "json" in ARGS: ARGS = json.load(open(ARGS["json"], encoding="utf8"))
    main = editor
elif __name__ == "__main__":
    sys.exit(outside())
