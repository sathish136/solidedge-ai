# solidedge-ai - WTT skills as code

All WTT design skills in one Claude Code plugin (`wtt`) plus a Python package (`wtt_design`) holding the rules,
checks and a runner for every skill script.

## Setup on a PC (PowerShell, in this folder)
```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```
It adds Claude Code to PATH, removes the old project skills folder from the first export, registers this
marketplace and installs the `wtt` plugin. Then run `claude` here (or open the folder in the Claude desktop
Code tab / VS Code) and check `/skills` and `/mcp`.

Manual install instead: in Claude Code `/plugin marketplace add .` then `/plugin install wtt@wtt-local`.
Remove the old `wtt-ro` and `solidedge` plugins if they are installed, so Solid Edge tools are not listed twice.

## wtt_design CLI
```
python plugins/wtt/wtt.py skills                       # 9 skills, script counts
python plugins/wtt/wtt.py tools --find sizing          # find a script
python plugins/wtt/wtt.py run wtt-ro-design/ro_sizing ...
python plugins/wtt/wtt.py rules --area piping          # all rules by ID (L, P, F, V, S, R, FR, PV, SB)
python plugins/wtt/wtt.py example inputs > job.json
python plugins/wtt/wtt.py check-inputs job.json        # before a skid build
python plugins/wtt/wtt.py check-build measured.json    # after a build
python plugins/wtt/wtt.py duplicates
```
Use in Python: `from wtt_design.rules import validate_inputs, check_build, RULES`.

## Skills (nothing dropped)
| Skill | From | Notes |
|---|---|---|
| ro-skid-3d-inputs | account skill | rules also in wtt_design.rules |
| wtt-ro-skid-builder | account skill (newest, incl. WTT-0774 (09) method) | replaces the older wtt-ro copy |
| ro-pv-frame-builder | account skill | 6 scripts |
| ro-pressure-vessel-generator | account skill | 3 scripts |
| st-piping-skill | account skill (newest) | replaces solid-edge-xpresroute |
| ro-pid-generator | account skill | library + generator |
| wtt-civil-ga | account skill | 12 scripts, DWG templates |
| wtt-ro-design | wtt-ro plugin | 112 scripts, templates, assets |
| solid-edge | wtt-ro / solidedge plugins (identical) | MCP tool guide |

The originals are kept unchanged in `archive/`.

## Not in the repo
`.env` (API keys), `cache/`, generated designs, `Documents\api` scripts and the WTT library on the share.
