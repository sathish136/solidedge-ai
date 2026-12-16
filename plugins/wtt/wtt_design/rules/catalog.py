"""Every WTT design rule with its ID, source skill and text.

IDs follow the skills: L = skid limits, P = piping, F = flanges / fasteners, V = valves / instruments,
S = vessel sampling / permeate, R = frames / pumps (ro-skid-3d-inputs); FR = PV frame builder;
PV = pressure vessel generator; SB = skid builder user rules.
`auto=True` means wtt_design.rules.checks can test it from numbers; the rest are build / review rules.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    area: str
    skill: str
    text: str
    auto: bool = False


_I = "ro-skid-3d-inputs"
_F = "ro-pv-frame-builder"
_PV = "ro-pressure-vessel-generator"
_SB = "wtt-ro-skid-builder"

RULES: list[Rule] = [
    # --- skid limits
    Rule("L1", "limits", _I, "Skid within the allowable W x H x L; max tolerated excess = allowable + 100 mm, highlight it.", True),
    Rule("L2", "limits", _I, "PI-PT final heights, common air vent and all stage permeate lines inside the skid limits.", True),
    Rule("L3", "limits", _I, "Valve actuator heads never above the frame; 100 mm cushion between actuators and frames.", True),
    Rule("L4", "limits", _I, "Outlets top-facing by default; flange face 180 mm under the frame top, all one level, flange welded on pipe.", True),
    Rule("L5", "limits", _I, "Instruments (PI-PT sets, gauges, couplings) count in the length / height check; never past the vessel caps."),
    # --- piping
    Rule("P1", "piping", _I, "Lines in the excluded (marked) P&ID area are not routed; report them by tag."),
    Rule("P2", "piping", _I, "CIP SS316L -> PVC-U: stop SS316L routing at the conversion; skid scope SS316L / SS316 only."),
    Rule("P3", "piping", _I, "Do not reduce DN100 -> DN80 on a short route when the pump end is DN100.", True),
    Rule("P4", "piping", _I, "Schedule per P&ID: SCH10 high pressure, SCH05 where stated; never drop SCH10 to SCH05 on a short route.", True),
    Rule("P5", "piping", _I, "Every routing removable from one side; else split with a Victaulic sub-assembly."),
    Rule("P6", "piping", _I, "Avoid complex routings and extra elbows; keep pipes short."),
    Rule("P7", "piping", _I, "No tees: branches are set-on profile connections.", True),
    Rule("P8", "piping", _I, "No routing close to or above the pumps."),
    Rule("P9", "piping", _I, "Elbows SHORT RADIUS unless long radius is specified for the line.", True),
    Rule("P10", "piping", _I, "Every 3D route sketch fully constrained (all lines black with Relationship Colours ON)."),
    Rule("P11", "piping", _I, "Line sub-assemblies; branch / continuing lines linked to the upstream line end or valve port."),
    Rule("P12", "piping", _I, "Permeate high-point air vent = sampling valve at operating height."),
    Rule("P13", "piping", _I, "No stub ends at flow meters (EMFM gap = face-to-face + 2 x 2 mm gaskets) or at top outlets.", True),
    Rule("P14", "piping", _I, "3-way valves: process through the in-line ports, CIP on the 90 deg branch, joined as the P&ID shows."),
    Rule("P15", "piping", _I, "Nothing in front of the pressure-vessel end caps (membrane loading space)."),
    Rule("P16", "piping", _I, "Permeate system on one side (S1), all stage meters at one station."),
    # --- flanges / fasteners
    Rule("F1", "flanges", _I, "(WTT) flanges for normal pressure only; HP ends need ASME / EN flanges of the right rating.", True),
    Rule("F2", "flanges", _I, "Metallic gaskets only on HP connections; CLASS300 PBFV needs metallic, CLASS150 does not.", True),
    Rule("F3", "flanges", _I, "Pump foot bolts: two plain + spring washers and double nut."),
    Rule("F4", "flanges", _I, "One mated bolt-set sub-assembly per flange, other holes by pattern."),
    # --- valves / instruments
    Rule("V1", "instruments", _I, "Every valve / instrument reachable and supported by the skid frame."),
    Rule("V2", "instruments", _I, "Each valve / instrument its own sub-assembly with proper mates, no rigid sets."),
    Rule("V3", "instruments", _I, "Mate distances are plain editable values (no formulas)."),
    Rule("V4", "instruments", _I, "PI-PT near vessel inlet / outlet; gauge centre 0.7-1.5 m above skid base, never above frame top.", True),
    Rule("V5", "instruments", _I, "Flow meters of all stages at the same height.", True),
    Rule("V5a", "instruments", _I, "Permeate isolation, sampling valves and gauges each in one straight row; meters in one column."),
    Rule("V6", "instruments", _I, "Space for two panels 600x600x230; panel frame 50x30x3, vertical support 80x80x3 or 50x50x3."),
    Rule("V7", "instruments", _I, "Positions follow the piping (valve group mates, branch lines linked)."),
    Rule("V8", "instruments", _I, "After every routing change compare valves / instruments with the reference and P&ID tag list."),
    # --- sampling / permeate
    Rule("S1", "vessels", _I, "PROTEC: direct DN8 sampling valve; PENTAIR / ROPV: DN25 -> DN8 coupling.", True),
    Rule("S2", "vessels", _I, "Permeate hose DN25 + hose collar for all brands."),
    Rule("S3", "vessels", _I, "Sampling side and permeate hose side are opposite (feed <-> reject).", True),
    # --- frames / pumps
    Rule("R1", "frames", _I, "Frame planes linked to vessel-group variables; a vessel spacing change moves the frame."),
    Rule("R2", "frames", _I, "Vessel support frames at every row on the saddles; member ends trimmed, no overlaps."),
    Rule("R3", "frames", _I, "Vertical pumps upright, foot on the frame base; pump CAD = pump model number.", True),
    # --- PV frame builder
    Rule("FR1", "frames", _F, "Vessel group and frame group are separate sub-assemblies; frame edited in place."),
    Rule("FR2", "frames", _F, "Centre portal sketch from the vessels; feed / reject portals from the centre sketch."),
    Rule("FR3", "frames", _F, "Never project vessel geometry; reference vessel BODY or saddle bolts by dimensions only."),
    Rule("FR4", "frames", _F, "Every frame sketch fully constrained; equations = 4 x lines."),
    Rule("FR6a", "frames", _F, "Saddle to frame post inner face: 35 mm min, 100 mm max (default 60).", True),
    Rule("FR6b", "frames", _F, "Bottom PV rail underside -> base beam top: 100 mm minimum.", True),
    Rule("FR6c", "frames", _F, "Floor -> base beam underside: 150 mm minimum.", True),
    Rule("FR7", "frames", _F, "Three portal frames joined by runners, posts continue as legs, PV rails under every row, main SQ 80x80x3."),
    # --- PV generator
    Rule("PV1", "vessels", _PV, "Edit the one master PV part; never recreate."),
    Rule("PV3", "vessels", _PV, "Saddle, strap and bolts follow SADDLE_X."),
    Rule("PV7", "vessels", _PV, "Facing vessel-to-vessel ports have the SAME size (one Victaulic).", True),
    Rule("PV8", "vessels", _PV, "Never copy designer reference models; open read-only, Close(False)."),
    # --- skid builder
    Rule("SB1", "general", _SB, "Never copy model files from a reference project."),
    Rule("SB2", "general", _SB, "Model editable: named planes, variable-driven distances, parts held by relations."),
    Rule("SB4", "general", _SB, "Frames and routing done the GUI way (visible), never hidden."),
    Rule("SB6", "general", _SB, "Share-touching Python from PowerShell (python -I); never quit the user's Solid Edge."),
]

BY_ID = {r.id: r for r in RULES}


def rules(area: str | None = None, auto_only: bool = False) -> list[Rule]:
    out = [r for r in RULES if (area is None or r.area == area) and (r.auto or not auto_only)]
    return out
