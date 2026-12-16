"""Post-build checks as code (ro-skid-3d-inputs section 8, PV frame builder rule 6, PV generator rule 7).

Feed it the numbers measured from the model (by a Solid Edge script, the MCP tools or by hand):

{
  "skid_envelope": "standard" | [W, H, L],
  "skid_overall": [W, H, L],
  "frame_top_z": 1486,
  "top_flanges":   [{"tag": "OUT-1", "z": 1306}],
  "actuators":     [{"tag": "XV-301", "top_z": 1350, "clearance_mm": 120}],
  "gauges":        [{"tag": "PI-301", "z": 1100}],                 # above skid base
  "flow_meters":   [{"tag": "FIT-1", "z": 900}],
  "emfm":          [{"tag": "FIT-1", "gap": 304, "face_to_face": 300}],
  "lines":         [{"tag": "300-HP-01", "dn": 100, "pid_dn": 80, "pump_end_dn": 100, "short_route": true,
                     "sch": "SCH10", "pid_sch": "SCH10", "elbows": "SR", "long_radius_specified": false,
                     "tees": 0, "pressure": "HP", "flange": "PN16", "gasket": "metallic", "valve": "PBFV CLASS300"}],
  "pumps":         [{"tag": "HPP-C301", "model": "CRN 45-5", "cad_model": "CRN45-5", "upright": true}],
  "saddle_to_post": [60, 60], "rail_to_base_beam": 100, "floor_to_base_beam": 160,
  "facing_ports":  [{"a": "V1-P3", "b": "V2-P1", "od_a": 114.3, "od_b": 114.3}]
}
Any key may be missing; only what is given is checked.
"""
from __future__ import annotations

from .skid_inputs import Finding, envelope, _norm
from . import standards as std


def check_build(m: dict) -> list[Finding]:
    out: list[Finding] = []
    add = lambda lvl, rule, msg: out.append(Finding(lvl, rule, msg))  # noqa: E731

    # L1 overall size
    if m.get("skid_overall"):
        allow = envelope(m.get("skid_envelope"))
        for name, have, lim in zip("WHL", m["skid_overall"], allow):
            excess = have - lim
            if excess > std.SKID_MAX_EXCESS_MM:
                add("ERROR", "L1", f"{name} {have} mm exceeds {lim} by {excess} (max +{std.SKID_MAX_EXCESS_MM})")
            elif excess > 0:
                add("WARN", "L1", f"{name} {have} mm is {excess} over {lim} - highlight in the report")
            else:
                add("PASS", "L1", f"{name} {have} <= {lim}")

    frame_top = m.get("frame_top_z")

    # L4 top flanges one level, 180 under frame top
    flanges = m.get("top_flanges") or []
    if flanges:
        zs = {round(f["z"]) for f in flanges}
        if len(zs) > 1:
            add("ERROR", "L4", f"top-facing flanges at different levels: {sorted(zs)}")
        if frame_top is not None:
            want = frame_top - std.TOP_FLANGE_BELOW_FRAME_TOP_MM
            bad = [f["tag"] for f in flanges if abs(f["z"] - want) > 1]
            add("ERROR" if bad else "PASS", "L4",
                f"flange faces must be z {want} ({std.TOP_FLANGE_BELOW_FRAME_TOP_MM} under frame top {frame_top})"
                + (f"; off: {', '.join(bad)}" if bad else ""))

    # L3 actuators
    for a in m.get("actuators") or []:
        if frame_top is not None and a.get("top_z", 0) > frame_top:
            add("ERROR", "L3", f"{a['tag']}: actuator top z {a['top_z']} above frame top {frame_top}")
        c = a.get("clearance_mm")
        if c is not None and c < std.ACTUATOR_CUSHION_MM:
            add("ERROR", "L3", f"{a['tag']}: {c} mm to frame < {std.ACTUATOR_CUSHION_MM} mm cushion")

    # V4 gauge height
    lo, hi = std.GAUGE_HEIGHT_MM
    for g in m.get("gauges") or []:
        z = g["z"]
        if not lo <= z <= hi:
            add("WARN", "V4", f"{g['tag']}: gauge centre {z} mm outside readable {lo}-{hi} mm")
        if frame_top is not None and z > frame_top:
            add("ERROR", "L2", f"{g['tag']}: gauge above frame top")

    # V5 flow meters same height
    fm = m.get("flow_meters") or []
    if len(fm) > 1:
        zs = {round(f["z"]) for f in fm}
        add("ERROR" if len(zs) > 1 else "PASS", "V5", f"flow meter heights {sorted(zs)}")

    # P13 EMFM gap
    for e in m.get("emfm") or []:
        want = e["face_to_face"] + 2 * std.GASKET_MM
        if abs(e["gap"] - want) > 0.5:
            add("ERROR", "P13", f"{e['tag']}: flange gap {e['gap']} should be {want} (F-F + 2 x {std.GASKET_MM} gaskets)")

    # Lines: P3 P4 P7 P9 F1 F2
    for ln in m.get("lines") or []:
        t = ln.get("tag", "?")
        if ln.get("short_route") and ln.get("pump_end_dn") and ln.get("dn") and ln["dn"] < ln["pump_end_dn"]:
            add("ERROR", "P3", f"{t}: reduced to DN{ln['dn']} on a short route; pump end is DN{ln['pump_end_dn']}")
        if ln.get("pid_sch") == "SCH10" and ln.get("sch") == "SCH05":
            add("ERROR", "P4", f"{t}: SCH05 used where P&ID says SCH10")
        if ln.get("tees", 0):
            add("ERROR", "P7", f"{t}: {ln['tees']} tee(s) - use set-on branches")
        if ln.get("elbows") == "LR" and not ln.get("long_radius_specified"):
            add("ERROR", "P9", f"{t}: long-radius elbows not specified for this line - use SR")
        fl = ln.get("flange")
        if ln.get("pressure") == "HP" and fl:
            if fl in std.WTT_FLANGE_TYPES:
                add("ERROR", "F1", f"{t}: {fl} flange on a high-pressure line")
            elif fl not in std.HP_FLANGE_RATINGS:
                add("WARN", "F1", f"{t}: flange '{fl}' not a known rating ({', '.join(std.HP_FLANGE_RATINGS)})")
        g = ln.get("gasket")
        if g == "metallic" and ln.get("pressure") != "HP":
            add("WARN", "F2", f"{t}: metallic gasket on a non-HP line")
        if "CLASS300" in str(ln.get("valve", "")) and "PBFV" in str(ln.get("valve", "")) and g != "metallic":
            add("ERROR", "F2", f"{t}: CLASS300 PBFV needs metallic gaskets")

    # R3 pumps
    for p in m.get("pumps") or []:
        if p.get("upright") is False:
            add("ERROR", "R3", f"{p['tag']}: vertical pump not upright")
        if p.get("cad_model") and p.get("model") and _norm(p["model"]) not in _norm(p["cad_model"]):
            add("ERROR", "R3", f"{p['tag']}: CAD '{p['cad_model']}' != model '{p['model']}'")

    # PV frame clearances
    lo, hi = std.SADDLE_TO_POST_MM
    for i, v in enumerate(m.get("saddle_to_post") or [], 1):
        if not lo <= v <= hi:
            add("ERROR", "FR6a", f"saddle {i} to post {v} mm outside {lo}-{hi}")
    if m.get("rail_to_base_beam") is not None:
        v = m["rail_to_base_beam"]
        add("ERROR" if v < std.RAIL_TO_BASE_BEAM_MIN_MM else "PASS", "FR6b",
            f"bottom rail -> base beam {v} mm (min {std.RAIL_TO_BASE_BEAM_MIN_MM})")
    if m.get("floor_to_base_beam") is not None:
        v = m["floor_to_base_beam"]
        add("ERROR" if v < std.FLOOR_TO_BASE_BEAM_MIN_MM else "PASS", "FR6c",
            f"floor -> base beam {v} mm (min {std.FLOOR_TO_BASE_BEAM_MIN_MM})")

    # PV7 facing ports
    for fp in m.get("facing_ports") or []:
        if abs(fp["od_a"] - fp["od_b"]) > 0.1:
            add("ERROR", "PV7", f"{fp['a']} OD {fp['od_a']} != {fp['b']} OD {fp['od_b']} (one Victaulic needs same size)")
    return out


def summary(findings: list[Finding]) -> str:
    n = {k: sum(f.level == k for f in findings) for k in ("ERROR", "WARN", "PASS", "INFO")}
    return f"{n['ERROR']} error(s), {n['WARN']} warning(s), {n['PASS']} pass"
