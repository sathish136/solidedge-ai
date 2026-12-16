"""ro-skid-3d-inputs section 1 as code: collect and validate the inputs before any RO skid 3D build.

Input JSON (all keys optional except the required ones - the report says what is missing):

{
  "project": "WTT-0774", "skid_no": "300",
  "projection_sheet": "IMSDesign.pdf",                          # 1 required
  "pid": {"file": "PID.pdf", "skid_limit_marked": true,          # 2 required
          "excluded_tags": ["40-CIP-12"]},
  "pumps": [{"tag": "HPP-C301", "model": "CRN 45-5",             # 3 required
             "cad_file": "CRN45-5.par"}],
  "vessel_brand": "PROTEC",                                      # 4 required
  "frame": {"main": "80x80x3", "pv_support": "60x40x3",          # 5a-5c (defaults used if missing)
            "instrument_support": "50x30x3"},
  "skid_envelope": "standard" | "optional" | [W, H, L],          # 6 required
  "cad_uploads": ["auto globe valve.stp"],                       # 7
  "sampling_side": "feed", "permeate_hose_side": "reject"        # S3
}
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import standards as std


@dataclass
class Finding:
    level: str          # ERROR (blocks the build), WARN, INFO
    rule: str
    message: str

    def __str__(self) -> str:
        return f"[{self.level}] {self.rule}: {self.message}"


@dataclass
class InputReport:
    findings: list[Finding] = field(default_factory=list)
    resolved: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not any(f.level == "ERROR" for f in self.findings)

    def add(self, level: str, rule: str, msg: str) -> None:
        self.findings.append(Finding(level, rule, msg))


def envelope(value) -> tuple[int, int, int]:
    """'standard' / 'optional' / [W, H, L] -> (W, H, L) mm."""
    if value in (None, "standard"):
        return std.SKID_STANDARD
    if value == "optional":
        return std.SKID_OPTIONAL
    w, h, l = (int(v) for v in value)
    return (w, h, l)


def validate_inputs(data: dict) -> InputReport:
    r = InputReport()
    res = r.resolved
    res["project"] = data.get("project", "")

    # 1 projection sheet
    if data.get("projection_sheet"):
        r.add("INFO", "IN1", f"projection sheet: {data['projection_sheet']}")
    else:
        r.add("ERROR", "IN1", "RO projection sheet (IMSDesign / projection PDF) missing")

    # 2 P&ID with skid limit
    pid = data.get("pid") or {}
    if not pid.get("file"):
        r.add("ERROR", "IN2", "P&ID missing")
    elif not pid.get("skid_limit_marked"):
        r.add("ERROR", "IN2", "P&ID received but the SKID LIMIT is not marked")
    else:
        r.add("INFO", "IN2", f"P&ID: {pid['file']}")
        if pid.get("excluded_tags"):
            r.add("INFO", "P1", "excluded (not routed): " + ", ".join(pid["excluded_tags"]))

    # 3 pumps + CAD
    pumps = data.get("pumps") or []
    if not pumps:
        r.add("ERROR", "IN3", "pump model numbers + CAD models missing")
    for p in pumps:
        tag = p.get("tag", "?")
        if not p.get("model"):
            r.add("ERROR", "IN3", f"pump {tag}: model number missing")
        if not p.get("cad_file"):
            r.add("WARN", "R3", f"pump {tag}: no CAD file - needed before routing (add to CAD models required)")
        elif p.get("model") and _norm(p["model"]) not in _norm(p["cad_file"]):
            r.add("WARN", "R3", f"pump {tag}: CAD file '{p['cad_file']}' does not show model '{p['model']}' - check it matches")

    # 4 vessel brand
    brand = (data.get("vessel_brand") or "").upper()
    if not brand:
        r.add("ERROR", "IN4", "pressure vessel brand missing (PROTEC / PENTAIR / ROPV)")
    elif brand not in std.VESSEL_BRANDS:
        r.add("ERROR", "IN4", f"vessel brand '{brand}' not one of {', '.join(std.VESSEL_BRANDS)}")
    else:
        res["vessel_brand"] = brand
        res["sampling"] = ("direct DN8 sampling valve" if brand == "PROTEC"
                           else "DN25 connection -> DN8 with the coupling CAD model")
        r.add("INFO", "S1", f"{brand}: {res['sampling']}")

    # 5 frame tubes
    frame = data.get("frame") or {}
    for key, allowed, label in (("main", std.MAIN_FRAME_TUBES, "5a outer frame"),
                                ("pv_support", std.PV_SUPPORT_TUBES, "5b PV support frame"),
                                ("instrument_support", std.INSTRUMENT_SUPPORT_TUBES, "5c instrument / pipe support")):
        val = frame.get(key)
        if not val:
            res[key] = allowed[0]
            r.add("WARN", "IN5", f"{label} tube not given - default {allowed[0]}")
        elif val not in allowed:
            r.add("ERROR", "IN5", f"{label} tube {val} not allowed; use {' / '.join(allowed)}")
        else:
            res[key] = val

    # 6 envelope
    if data.get("skid_envelope") is None:
        r.add("ERROR", "IN6", "skid allowable dimensions missing (standard 2150x2150x7000 / optional 2150x2550x7000)")
    else:
        try:
            res["envelope"] = envelope(data["skid_envelope"])
            w, h, l = res["envelope"]
            r.add("INFO", "IN6", f"allowable W x H x L = {w} x {h} x {l} mm (+{std.SKID_MAX_EXCESS_MM} max)")
        except (TypeError, ValueError):
            r.add("ERROR", "IN6", f"skid envelope {data['skid_envelope']!r} not understood")

    # 7 CAD uploads
    if data.get("cad_uploads"):
        r.add("INFO", "IN7", "CAD uploads: " + ", ".join(data["cad_uploads"]))
    else:
        r.add("WARN", "IN7", "no CAD uploads - list models not in the WTT library in the report")

    # S3 sampling vs permeate side
    s, p = data.get("sampling_side"), data.get("permeate_hose_side")
    if s and p and s == p:
        r.add("ERROR", "S3", f"sampling and permeate hose both on the {s} side - they must be opposite")
    elif s and not p:
        res["permeate_hose_side"] = "reject" if s == "feed" else "feed"
        r.add("INFO", "S3", f"permeate hose side set to {res['permeate_hose_side']} (opposite of sampling)")
    return r


def _norm(s: str) -> str:
    return "".join(ch for ch in str(s).lower() if ch.isalnum())
