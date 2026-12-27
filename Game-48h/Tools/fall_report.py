"""Trace ground contact and the final rest pose from packaged -TestBody=die runs.

Times are relative to ragdoll activation. 'ground' first marks the impact
sound/track event, not the first touch of a toe. Speed averages the bodies.
The three signed values are world vertical components of the pelvis,
spine_03 and head up axes. New logs include wet mass / total mass. A body
floating in a current has a 90 second physics limit instead of 14 seconds.
Always inspect the original frames too.
"""
import argparse
import json
import re
from capture_audit import ROOT, run

DEST = ROOT/"Docs/tests/falls.json"
ROW = re.compile(r"Fall (\w+) ([\d.]+)s ground ([01]) height ([-\d.]+) up ([-\d.]+) ([-\d.]+) ([-\d.]+) speed ([\d.]+)")


def test(tag):
    run_info = run(tag)
    args = run_info["args"]
    if args.get("TestBody") != "die" or args.get("Scene") != "Showcase":
        raise ValueError(f"{tag}: expected -Scene=Showcase -TestBody=die")
    species = args["Species"]
    raw = (ROOT/run_info["log"]["file"]).read_text(encoding="utf-8",errors="replace")
    readings = [m for m in ROW.finditer(raw) if m[1]==species]
    curve = [list(map(float,m.groups()[1:])) for m in readings]
    wet = [float(s[1]) for m in readings if (s := re.match(r" submerged ([\d.]+)",raw[m.end():m.end()+32]))]
    if wet and (len(wet)!=len(curve) or min(wet)<0 or max(wet)>1):
        raise ValueError(f"{tag}: missing or invalid submerged mass fraction")
    if not curve:
        raise ValueError(f"{tag}: use -FallStats")
    times = [r[0] for r in curve]
    if any(b<=a or b-a>.36 for a,b in zip(times,times[1:])):
        raise ValueError(f"{tag}: discontinuous fall log")
    contacts = [r[0] for r in curve if r[1]]
    settled = re.search(rf"{species} settled after ([\d.]+) s",raw)
    t = float(settled[1]) if settled else None
    h = [r[2] for r in curve]
    h_last = [r[2] for r in curve if r[0]>=times[-1]-0.75]
    last = curve[-1]
    issues = []
    if not contacts:
        issues.append("no impact sound or track event")
    afloat = bool(wet and wet[-1]>.35)
    if t is None:
        issues.append("not settled by the end")
    elif t>=(89.95 if afloat else 13.95):
        issues.append("reached forced sleep")
    if min(h)<0:
        issues.append("spine below terrain")
    if last[-1] > 6:
        issues.append("still moving at last sample")
    if len(h_last)<2 or max(h_last)-min(h_last)>3.0:
        issues.append("trunk has not stabilised")
    if last[4]<-.8:
        issues.append("resting on its back")
    print(f"{tag} {species} {args['Place']}: contact {contacts[0] if contacts else '-'} s, rest {t} s, "
          f"spine {h[0]} -> {h[-1]} cm, up {last[4]}, speed {last[-1]} cm/s", ", ".join(issues))
    if wet:
        print(f"  submerged mass at start {wet[0]:.1%}, peak {max(wet):.1%}, end {wet[-1]:.1%}")
    return dict(species=species, place=args["Place"], seed=int(run_info["start"]["Seed"]),
                log_sha256=run_info["log"]["sha256"], impact_sample_s=contacts[0] if contacts else None, rest_s=t,
                start_height_cm=h[0], min_height_cm=min(h), end_height_cm=h[-1],
                end_up=last[3:6], end_speed_cm_s=last[-1], samples=len(times), issues=issues,
                **({"submerged":{"start":wet[0],"peak":max(wet),"end":wet[-1]}} if wet else {}))


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tests", nargs="*")
    cli.add_argument("--save", action="store_true")
    cli.add_argument("--verify", action="store_true")
    a = cli.parse_args()
    saved = json.loads(DEST.read_text(encoding="utf-8")) if DEST.is_file() else {}
    new = {tag:test(tag) for tag in a.tests}
    if a.verify:
        for tag,rec in saved.items():
            if (new[tag] if tag in new else test(tag)) != rec:
                raise RuntimeError(f"Evidence changed: {tag}")
    if a.save and new:
        saved.update(new)
        DEST.write_text(json.dumps(saved,sort_keys=True,indent=2)+"\n", encoding="utf-8")
    if any(row["issues"] for row in ((saved | new) if a.verify else new).values()):
        raise SystemExit(1)
