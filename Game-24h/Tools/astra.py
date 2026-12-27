"""Ask GPT 6.3 Astra for one reference picture.

    python Tools/astra.py --out References/dinos/trex_side.png --ref Style/07.png --prompt "..."
    python Tools/astra.py --out References/rifle/bolt_open.png --ref Style/08.png Style/09.png --prompt-file p.txt

Run it from the game folder. --ref takes the pictures Astra must follow (style, the same animal, the
same rifle). Several calls may run at the same time (up to 3). Every picture is logged with its prompt
in References/index.jsonl. The model is fixed on purpose: if Astra is unavailable the script fails,
it never falls back to another model.
"""
import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

MODEL = "gpt-6.3-astra"
ROOT = Path.cwd().resolve()


def codex():
    ps = "(Get-AppxPackage OpenAI.Codex | Sort-Object Version -Descending | Select-Object -First 1).InstallLocation"
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip()
    exe = Path(out) / "app" / "resources" / "codex.exe"
    if not out or not exe.exists():
        sys.exit("ASTRA_ERROR: the Codex desktop app was not found")
    return str(exe)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--prompt")
    src.add_argument("--prompt-file")
    ap.add_argument("--ref", nargs="*", default=[])
    ap.add_argument("--timeout", type=int, default=540, help="seconds")
    a = ap.parse_args()

    out = (ROOT / a.out).resolve()
    if ROOT not in out.parents or out.suffix.lower() != ".png":
        sys.exit("ASTRA_ERROR: --out must be a .png inside the current folder")
    refs = [Path(r).resolve() for r in a.ref]
    for r in refs:
        if not r.is_file():
            sys.exit(f"ASTRA_ERROR: no such reference: {r}")
    prompt = a.prompt or Path(a.prompt_file).read_text(encoding="utf-8")

    work = ROOT / "References" / "_astra" / f"{out.stem}-{dt.datetime.now():%Y%m%d-%H%M%S-%f}"
    work.mkdir(parents=True)
    task = (
        "Use your built-in image generation tool to create exactly ONE image, then copy the resulting file into the "
        "current working directory as result.png. Do not draw it with code and do not use any other image source. "
        "If the tool is unavailable or refuses, say why and stop. "
        + ("Pass the attached pictures to the tool as visual references: follow their realism, light, materials and the "
           "design of anything that is the same subject. " if refs else "")
        + "\n\nIMAGE DESCRIPTION\n" + prompt
    )
    cmd = [codex(), "exec", "-m", MODEL, "-c", 'model_reasoning_effort="medium"', "-s", "workspace-write",
           "--skip-git-repo-check", "-C", str(work), "-o", str(work / "last.txt")]
    for r in refs:
        cmd += ["-i", str(r)]
    cmd.append("-")

    start = time.time()
    try:
        p = subprocess.run(cmd, input=task, text=True, encoding="utf-8", errors="replace",
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=a.timeout)
        log, code = p.stdout, p.returncode
    except subprocess.TimeoutExpired as e:
        log, code = f"{e.stdout or ''}\nTIMEOUT after {a.timeout} s", -1
    (work / "log.txt").write_text(str(log), encoding="utf-8")

    result = work / "result.png"
    if code != 0 or not result.is_file():
        print(str(log)[-1500:])
        sys.exit(f"ASTRA_ERROR: no picture (exit {code}); full log: {work / 'log.txt'}")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():  # keep the earlier version
        n = 1
        while (old := out.with_name(f"{out.stem}_v{n}.png")).exists():
            n += 1
        out.rename(old)
    shutil.move(str(result), out)
    entry = {"file": out.relative_to(ROOT).as_posix(), "model": MODEL, "prompt": prompt,
             "refs": [r.relative_to(ROOT).as_posix() if r.is_relative_to(ROOT) else r.name for r in refs], "made_at": dt.datetime.now().isoformat(timespec="seconds"),
             "seconds": round(time.time() - start)}
    with open(ROOT / "References" / "index.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"OK {entry['file']} ({entry['seconds']} s)")


if __name__ == "__main__":
    main()
