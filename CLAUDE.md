# WTT design automation (Claude Code project)

Windows PC with Solid Edge 2026 (ST), BricsCAD and Python 3.10 + pywin32. Design share: \\10.15.5.57\Design share

## Layout
- `plugins/wtt/` - the ONE plugin: 9 skills, the `wtt_design` Python package, the Solid Edge MCP server.
  Install: `/plugin marketplace add .` then `/plugin install wtt@wtt-local` (or run `setup.ps1`).
- `plugins/wtt/skills/` - ro-skid-3d-inputs, wtt-ro-skid-builder, ro-pv-frame-builder, ro-pressure-vessel-generator,
  st-piping-skill, wtt-ro-design, ro-pid-generator, wtt-civil-ga, solid-edge.
- `plugins/wtt/wtt_design/` - rules + checks + script registry. CLI: `python plugins/wtt/wtt.py -h`.
- `archive/` - the original exported skills and plugins, untouched (not loaded). Do not edit.

## Working rules
- RO skid 3D: `wtt.py check-inputs job.json` before building, `wtt.py check-build measured.json` after.
- A rule lives in two places: the SKILL.md text and `wtt_design/rules/` (catalog.py + standards.py). Change both.
- New script: put it in the skill's `scripts/`, first line a docstring (shown by `wtt.py tools`).
- Run tests after changing rules: `python -m pytest plugins/wtt/tests`.
- Solid Edge builds run on this PC only (Local session). Never quit the user's Solid Edge; long builds detached.
- Credentials only in `.env` on the PC (`plugins/wtt/skills/wtt-ro-design/.env`), never committed.
- Known duplicates (civil_dwg, civil_ga_sheet, costing_tool, manual_project differ between wtt-civil-ga and
  wtt-ro-design; the wtt-civil-ga copies are newer). `wtt.py duplicates` lists them - merge before editing them.
