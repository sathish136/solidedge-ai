"""python -m wtt_design <command>

  skills                      list the WTT skills in this plugin
  tools [--skill S] [--find T] list every script (skill/name + what it does)
  run SKILL/SCRIPT [args...]  run a skill script (e.g. run wtt-ro-design/ro_sizing --help)
  rules [--area A] [--auto]   print the design rules (areas: limits piping flanges instruments vessels frames general)
  check-inputs JOB.json       validate RO skid inputs before a 3D build (exit 1 if anything blocks the build)
  check-build MEASURED.json   check a built skid against the rules (exit 1 on any ERROR)
  example inputs|build        print an example JSON for check-inputs / check-build
  duplicates                  scripts that exist in more than one skill
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys

from . import __version__, registry
from .rules import catalog
from .rules.checks import check_build, summary
from .rules.skid_inputs import validate_inputs

EXAMPLE_INPUTS = {
    "project": "WTT-0774", "skid_no": "300",
    "projection_sheet": "WTT-0774 IMSDesign.pdf",
    "pid": {"file": "WTT-0774-300-MAIN RO P&ID - REV01.pdf", "skid_limit_marked": True, "excluded_tags": []},
    "pumps": [{"tag": "HPP-C301", "model": "CRN 45-5", "cad_file": "CRN45-5.par"}],
    "vessel_brand": "PROTEC",
    "frame": {"main": "80x80x3", "pv_support": "60x40x3", "instrument_support": "50x30x3"},
    "skid_envelope": "standard",
    "cad_uploads": [],
    "sampling_side": "feed",
}
EXAMPLE_BUILD = {
    "skid_envelope": "standard", "skid_overall": [2135, 2135, 6917], "frame_top_z": 1486,
    "top_flanges": [{"tag": "OUT-PERM", "z": 1306}, {"tag": "OUT-REJ", "z": 1306}],
    "actuators": [{"tag": "XV-301", "top_z": 1380, "clearance_mm": 106}],
    "gauges": [{"tag": "PI-301", "z": 1100}],
    "flow_meters": [{"tag": "FIT-301", "z": 900}, {"tag": "FIT-302", "z": 900}],
    "emfm": [{"tag": "FIT-301", "gap": 204, "face_to_face": 200}],
    "lines": [{"tag": "300-HP-01", "dn": 100, "pump_end_dn": 100, "short_route": True, "sch": "SCH10",
               "pid_sch": "SCH10", "elbows": "SR", "tees": 0, "pressure": "HP", "flange": "PN25", "gasket": "metallic"}],
    "pumps": [{"tag": "HPP-C301", "model": "CRN 45-5", "cad_model": "CRN45-5", "upright": True}],
    "saddle_to_post": [60, 60], "rail_to_base_beam": 100, "floor_to_base_beam": 160,
    "facing_ports": [{"a": "V1-P3", "b": "V2-P1", "od_a": 114.3, "od_b": 114.3}],
}


def _load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="wtt_design", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("skills")
    p = sub.add_parser("tools"); p.add_argument("--skill"); p.add_argument("--find")
    p = sub.add_parser("run"); p.add_argument("ref"); p.add_argument("args", nargs=argparse.REMAINDER)
    p = sub.add_parser("rules"); p.add_argument("--area"); p.add_argument("--auto", action="store_true")
    p = sub.add_parser("check-inputs"); p.add_argument("file"); p.add_argument("--json", action="store_true")
    p = sub.add_parser("check-build"); p.add_argument("file"); p.add_argument("--json", action="store_true")
    p = sub.add_parser("example"); p.add_argument("kind", choices=["inputs", "build"])
    sub.add_parser("duplicates")
    a = ap.parse_args(argv)

    if a.cmd == "skills":
        for s in registry.skills():
            n = len(registry.tools(s.name, with_doc=False))
            print(f"{s.name:32} {n:4} scripts")
        return 0

    if a.cmd == "tools":
        for t in registry.tools(a.skill):
            line = f"{t.ref:48} {t.summary}"
            if not a.find or a.find.lower() in line.lower():
                print(line)
        return 0

    if a.cmd == "run":
        return registry.run(a.ref, a.args)

    if a.cmd == "rules":
        for r in catalog.rules(a.area, a.auto):
            flag = "auto" if r.auto else "    "
            print(f"{r.id:5} {r.area:12} {flag}  {r.text}   [{r.skill}]")
        return 0

    if a.cmd == "check-inputs":
        rep = validate_inputs(_load(a.file))
        if a.json:
            print(json.dumps({"ok": rep.ok, "resolved": rep.resolved,
                              "findings": [f.__dict__ for f in rep.findings]}, indent=2))
        else:
            for f in rep.findings:
                print(f)
            print("READY TO BUILD" if rep.ok else "NOT READY - fix the ERROR lines first")
        return 0 if rep.ok else 1

    if a.cmd == "check-build":
        fs = check_build(_load(a.file))
        if a.json:
            print(json.dumps([f.__dict__ for f in fs], indent=2))
        else:
            for f in fs:
                print(f)
            print(summary(fs))
        return 1 if any(f.level == "ERROR" for f in fs) else 0

    if a.cmd == "example":
        print(json.dumps(EXAMPLE_INPUTS if a.kind == "inputs" else EXAMPLE_BUILD, indent=2))
        return 0

    if a.cmd == "duplicates":
        for name, ts in sorted(registry.duplicates().items()):
            hashes = {hashlib.md5(t.path.read_bytes()).hexdigest() for t in ts}
            state = "identical" if len(hashes) == 1 else "DIFFERENT"
            print(f"{name:22} {state:10} " + ", ".join(t.skill for t in ts))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
