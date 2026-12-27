"""Runs inside the headless editor (started by Tools/ued.py). Executes job scripts from Work/ued/queue one by one.

A job script is plain editor Python. It gets: ARGS (dict), ROOT (project folder), unreal, wait helpers.
If it defines main() as a generator, every `yield` gives the editor one frame; `yield 2.5` waits seconds;
`yield "shaders"` waits until shader/asset compilation is finished.
print() output and errors go back to the caller.
"""
import json, os, sys, time, traceback, io, inspect
import unreal

import re
PROJ = os.path.abspath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())).replace("\\", "/")
ROOT = PROJ.split("/Work/sb/")[0]  # the game folder, also when running from a sandbox
W = (re.search(r'-UedDir="?([^"]+?)"?(?= -|$)', unreal.SystemLibrary.get_command_line()) or [0, ROOT + "/Work/ued"])[1]
Q, D = W + "/queue", W + "/done"
IDLE_QUIT = 240
if ROOT + "/Scripts/ue" not in sys.path:
    sys.path.insert(0, ROOT + "/Scripts/ue")


class Job:
    def __init__(self, path):
        self.path = path
        self.id = os.path.basename(path)[:-5]
        with open(path, encoding="utf-8") as f:
            self.spec = json.load(f)
        self.out = io.StringIO()
        self.gen = None
        self.until = 0.0
        self.wait_compile = False
        self.quiet = 0
        self.error = None
        self.t0 = time.time()

    def write(self, s):
        self.out.write(s)

    def flush(self):
        pass

    def step(self):
        """True when finished"""
        old = sys.stdout, sys.stderr
        sys.stdout = sys.stderr = self
        try:
            if self.gen is None:
                # drop cached project modules so edited helpers are re-read
                for n, m in list(sys.modules.items()):
                    f = getattr(m, "__file__", None)
                    if f and f.replace("\\", "/").startswith(ROOT + "/Scripts/ue") and "ued_server" not in f:
                        del sys.modules[n]
                src = open(self.spec["script"], encoding="utf-8").read()
                g = {"__name__": "__ued__", "__file__": self.spec["script"], "ARGS": self.spec.get("args") or {}, "ROOT": ROOT, "unreal": unreal}
                exec(compile(src, self.spec["script"], "exec"), g)
                m = g.get("main")
                if m is None:
                    return True
                r = m()
                if inspect.isgenerator(r):
                    self.gen = r
                    return False
                return True
            if self.wait_compile:
                left = unreal.DinoEditorLibrary.get_num_compiling() if hasattr(unreal, "DinoEditorLibrary") else 0
                self.quiet = self.quiet + 1 if left == 0 else 0
                if self.quiet < 5:
                    return False
                self.wait_compile = False
            if time.time() < self.until:
                return False
            v = next(self.gen)
            if isinstance(v, (int, float)):
                self.until = time.time() + v
            elif v == "shaders":
                self.wait_compile, self.quiet = True, 0
            return False
        except StopIteration:
            return True
        except BaseException:
            self.error = traceback.format_exc()
            return True
        finally:
            sys.stdout, sys.stderr = old

    def finish(self):
        res = {"ok": self.error is None, "output": self.out.getvalue(), "error": self.error, "seconds": round(time.time() - self.t0, 1)}
        tmp = f"{D}/{self.id}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(res, f)
        os.replace(tmp, f"{D}/{self.id}.json")


def private_gb():
    """Commit memory of this editor. Everything on this PC shares 68 GB, so a grown editor restarts between jobs."""
    import ctypes
    class C(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [(n, ctypes.c_size_t) for n in ("peak_ws", "ws", "a", "b", "c", "d", "pagefile", "peak_pagefile", "private")]
    c = C(); c.cb = ctypes.sizeof(c)
    k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = ctypes.c_void_p
    f = ctypes.windll.psapi.GetProcessMemoryInfo; f.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    return c.private / 2**30 if f(k.GetCurrentProcess(), ctypes.byref(c), c.cb) else 0.0


STATE = {"job": None, "beat": 0.0, "inside": False, "last": time.time()}


def tick(dt):
    if STATE.get("quit"):
        return
    if STATE["inside"]:  # editor slow tasks pump Slate while a job is executing
        return
    STATE["inside"] = True
    try:
        tick_inner()
    finally:
        STATE["inside"] = False


def tick_inner():
    try:
        if time.time() - STATE["beat"] > 1.0:
            STATE["beat"] = time.time()
            with open(W + "/alive.json", "w") as f:
                json.dump({"pid": os.getpid(), "t": time.time(), "job": STATE["job"].spec.get("script") if STATE["job"] else None}, f)
        j = STATE["job"]
        if j is None:
            files = sorted(x for x in os.listdir(Q) if x.endswith(".json"))
            if not files:
                w = ROOT + "/Work/ued_waiting"
                try: wanted = time.time() - os.path.getmtime(w) < 8
                except OSError: wanted = False
                if time.time() - STATE["last"] > (6 if wanted else 90):
                    STATE["last"] = time.time() + 1e6
                    unreal.SystemLibrary.quit_editor()
                return
            p = Q + "/" + files[0]
            j = Job(p)
            os.remove(p)
            STATE["job"] = j
        if j.step():
            STATE["job"] = None
            j.finish()
            STATE["last"] = time.time()
            if private_gb() > 7.0:
                unreal.log("ued_server: %.1f GB, restarting to free memory" % private_gb())
                try: os.remove(W + "/alive.json")
                except OSError: pass
                STATE["job"] = None; STATE["quit"] = True
                unreal.SystemLibrary.quit_editor()
    except BaseException:
        unreal.log_error("ued_server: " + traceback.format_exc())
        STATE["job"] = None


unreal.register_slate_post_tick_callback(tick)
unreal.log("UED server ready")
