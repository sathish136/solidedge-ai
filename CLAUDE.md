# WTT design automation (Claude Code project)

Windows PC with Solid Edge 2026 (ST), BricsCAD and Python 3.10 + pywin32.
Design share: \\10.15.5.57\Design share

## Skills in this repo
Project skills (`.claude/skills/`, load automatically when Claude Code is opened in this folder):
- wtt-ro-skid-builder - RO skid 3D builder, GUI/exe, WTT-0774 history (NEWEST copy, includes (09) build method)
- st-piping-skill - XpresRoute piping and tubing (NEWEST copy, has scripts/)
- ro-pv-frame-builder - PV frames, portals, runners, rails, holes
- ro-pressure-vessel-generator - PV parts, ports, saddles, vessel group
- ro-skid-3d-inputs - required inputs and design rules before any skid build
- ro-pid-generator - P&IDs for RO/UF/softener/DM/STP/ETP/ZLD
- wtt-civil-ga - civil GA / tank layout in BricsCAD

Plugin skills (`plugins/`, install once - see README): wtt-ro:wtt-ro-design, wtt-ro:solid-edge,
wtt-ro:solid-edge-xpresroute, wtt-ro:wtt-ro-skid-builder (older copies), plus the `solidedge` MCP server.

## Rules
- When a project skill and a plugin skill cover the same thing, use the project skill (it is newer).
- Credentials stay in `.env` on the PC, never in the repo.
- Edit a skill by editing its SKILL.md / scripts here and committing; keep SKILL.md frontmatter (name, description).
